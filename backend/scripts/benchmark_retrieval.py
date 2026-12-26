# -*- coding: utf-8 -*-
"""检索性能与召回基准 — Chroma HNSW / SQLite FTS5 / 端到端链路。

用法（在 backend/ 目录下）：
    python scripts/benchmark_retrieval.py --quick          # 约 10–20 秒
    python scripts/benchmark_retrieval.py                  # 1 万 / 5 万 / 10 万级
    python scripts/benchmark_retrieval.py --scales 100000 --queries 60
    python scripts/benchmark_retrieval.py --skip-hnsw --skip-fts     # 只看端到端

基准使用合成数据（固定随机种子，可复现），不读写真实知识库：
- HNSW：N 条 512 维聚类向量（聚类中心 + 高斯噪声，模拟 embedding 的簇结构），
  使用与生产一致的新集合 HNSW 配置（vector_service.HNSW_META），测：
  入库吞吐、单线程查询 p50/p95/p99、相对 numpy 精确余弦 Top-10 的 ANN Recall@10、
  16 线程并发 QPS/p95、按 book_id 过滤查询延迟；
- FTS5：N 条中文切片写入 BookTextIndex（应用层 CJK bigram），测建索引耗时、
  索引体积、查询 p50/p95；
- 端到端：若 backend/data 有现成书架书籍，测 BookService.query 的实际延迟；
  专业 GraphRAG 用典型问句测延迟（未初始化图谱时自动跳过）。

输出：backend/data/eval/retrieval_benchmark.json（可用 --json-out 指定）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.book_text_index import BookTextIndex, index_stats  # noqa: E402
from app.services.vector_service import HNSW_META  # noqa: E402

DIM = 512
HNSW_BATCH = 2000
FTS_BOOK_CHUNKS = 1000

# 典型专业问句（不依赖评测集文件）
_MAJOR_QUERIES = [
    "红黑树和 AVL 树有什么区别",
    "快速排序最坏情况为什么是 O(n^2)",
    "哈希表冲突怎么解决",
    "二叉树的中序遍历",
    "堆排序的时间复杂度",
    "动态规划状态转移方程",
    "TCP 三次握手过程",
    "死锁的四个必要条件",
    "进程和线程的区别",
    "B+ 树为什么适合做数据库索引",
]

# FTS 合成语料词表（覆盖常见计算机/数学/物理/经济术语）
_FTS_VOCAB = [
    "数据结构", "算法分析", "动态规划", "贪心算法", "回溯法", "分治", "图论", "最短路",
    "最小生成树", "拓扑排序", "红黑树", "平衡二叉树", "哈希表", "散列冲突", "栈", "队列",
    "链表", "数组", "递归", "时间复杂度", "空间复杂度", "进程", "线程", "死锁", "信号量",
    "页表", "虚拟内存", "缓存", "三次握手", "拥塞控制", "滑动窗口", "路由", "交换机",
    "数据库", "索引", "事务", "隔离级别", "范式", "关系代数", "操作系统", "文件系统",
    "调度算法", "银行家算法", "机器学习", "神经网络", "梯度下降", "反向传播", "过拟合",
    "正则化", "支持向量机", "决策树", "随机森林", "聚类", "主成分分析", "条件概率",
    "贝叶斯", "期望", "方差", "极限", "导数", "积分", "级数", "微分方程", "矩阵", "特征值",
    "线性变换", "向量空间", "力学", "电磁学", "热力学", "光学", "量子", "相对论", "博弈论",
    "供求", "弹性", "边际效用", "市场结构", "宏观政策", "经济增长", "通货膨胀", "财政政策",
]


def _norm_rows(arr: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms


def _percentiles(values: list[float]) -> dict:
    ordered = sorted(values)
    if not ordered:
        return {"count": 0, "avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    n = len(ordered)

    def pick(p: float) -> float:
        idx = min(n - 1, max(0, int(np.ceil(p * n)) - 1))
        return round(ordered[idx], 2)

    return {
        "count": n,
        "avg_ms": round(sum(ordered) / n, 2),
        "p50_ms": pick(0.5),
        "p95_ms": pick(0.95),
        "p99_ms": pick(0.99),
        "max_ms": round(ordered[-1], 2),
    }


class _SyntheticCorpus:
    """可复现的聚类向量语料：聚类中心 + 高斯噪声后归一化。"""

    def __init__(self, n: int, seed: int = 42, noise: float = 0.15):
        self.n = n
        self.rng = np.random.default_rng(seed)
        self.clusters = max(64, min(2000, n // 50))
        self.noise = noise
        self.centers = _norm_rows(
            self.rng.standard_normal((self.clusters, DIM)).astype(np.float32)
        )

    def vectors(self) -> np.ndarray:
        idx = self.rng.integers(0, self.clusters, self.n)
        noise = self.rng.standard_normal((self.n, DIM)).astype(np.float32)
        return _norm_rows(self.centers[idx] + self.noise * noise)

    def queries(self, count: int) -> np.ndarray:
        idx = self.rng.integers(0, self.clusters, count)
        noise = self.rng.standard_normal((count, DIM)).astype(np.float32)
        return _norm_rows(self.centers[idx] + self.noise * noise)


def _bench_hnsw_scale(n: int, queries: int, threads: int, seed: int, root: Path,
                      hnsw_meta: dict | None = None) -> dict:
    import chromadb

    work = root / f"_bench_chroma_{n}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(work, os.getcwd())
    client = chromadb.PersistentClient(path=rel)
    meta = {"hnsw:space": "cosine", **(hnsw_meta or HNSW_META)}
    col = client.get_or_create_collection(name="bench", metadata=meta)

    corpus = _SyntheticCorpus(n, seed=seed)
    t0 = time.perf_counter()
    vecs = corpus.vectors()
    gen_s = time.perf_counter() - t0
    qs = corpus.queries(queries)
    ids = [f"v{i}" for i in range(n)]
    metas = [{"book_id": f"b{i % 100}"} for i in range(n)]

    t0 = time.perf_counter()
    for start in range(0, n, HNSW_BATCH):
        end = min(n, start + HNSW_BATCH)
        col.add(
            ids=ids[start:end],
            embeddings=vecs[start:end].tolist(),
            documents=["chunk"] * (end - start),
            metadatas=metas[start:end],
        )
    add_s = time.perf_counter() - t0
    count = col.count()

    # 单线程查询延迟 + 与精确余弦 Top-10 对比的 ANN 召回
    exact = np.argpartition(-(qs @ vecs.T), 10, axis=1)[:, :10]
    lat: list[float] = []
    hits = 0
    for i in range(queries):
        t = time.perf_counter()
        res = col.query(query_embeddings=[qs[i].tolist()], n_results=10, include=["distances"])
        lat.append((time.perf_counter() - t) * 1000)
        got = {int(x[1:]) for x in res["ids"][0]}
        hits += len(got & {int(x) for x in exact[i]})
    recall = hits / (queries * 10) if queries else 0.0

    # 并发查询：threads 个线程共打 queries*2 次（每线程内测单次延迟）
    tasks = [i % queries for i in range(max(32, queries * 2))]
    conc_lat: list[float] = []
    lock = threading.Lock()

    def worker(qid: int) -> None:
        q = qs[qid]
        t = time.perf_counter()
        col.query(query_embeddings=[q.tolist()], n_results=10, include=["distances"])
        ms = (time.perf_counter() - t) * 1000
        with lock:
            conc_lat.append(ms)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as ex:
        list(ex.map(worker, tasks))
    conc_s = time.perf_counter() - t0

    # 过滤查询（模拟书架按 book_id $in 过滤）
    filt_lat: list[float] = []
    where = {"book_id": {"$in": ["b1", "b2", "b3"]}}
    for i in range(min(queries, 20)):
        t = time.perf_counter()
        col.query(query_embeddings=[qs[i].tolist()], n_results=10, where=where, include=["distances"])
        filt_lat.append((time.perf_counter() - t) * 1000)

    try:
        client.close()
    except Exception:  # noqa: BLE001
        pass
    shutil.rmtree(work, ignore_errors=True)

    return {
        "chunks": n,
        "dim": DIM,
        "clusters": corpus.clusters,
        "noise": corpus.noise,
        "vector_gen_seconds": round(gen_s, 2),
        "add_seconds": round(add_s, 2),
        "add_vectors_per_sec": round(n / add_s) if add_s > 0 else 0,
        "collection_count": count,
        "query_single": _percentiles(lat),
        "ann_recall_at_10": round(recall, 4),
        "concurrent": {
            "threads": threads,
            "queries": len(tasks),
            "wall_seconds": round(conc_s, 2),
            "qps": round(len(tasks) / conc_s, 1) if conc_s > 0 else 0,
            **_percentiles(conc_lat),
        },
        "query_filtered_book_ids": _percentiles(filt_lat),
        "hnsw_meta": meta,
    }


_RARE_CHARS = "镕鑫淼焱垚犇骉羴鱻歮孨惢掱嫑烎砳嘦勥巭兲氼忈忎"


def _make_rare_terms(rng: random.Random, count: int = 500) -> list[str]:
    """生成 500 个互不相同的三字「专名」——模拟教材里的罕见术语，用于 FTS 精确召回基准。"""
    terms: list[str] = []
    seen: set[str] = set()
    while len(terms) < count:
        term = "".join(rng.choice(_RARE_CHARS) for _ in range(3))
        if term not in seen:
            seen.add(term)
            terms.append(term)
    return terms


def _make_fts_chunk(rng: random.Random, index: int, rare_terms: list[str]) -> tuple[dict, str]:
    words = rng.sample(_FTS_VOCAB, k=rng.randint(8, 14))
    text = "，".join(words) + f"。第 {index} 条切片，用于检索基准测试。"
    rare_used = ""
    if rng.random() < 0.02:  # 约 2% 的切片嵌入一个罕见术语（每个术语约落在 4 条切片）
        rare_used = rng.choice(rare_terms)
        text += f" 本节讨论{rare_used}的应用。"
    return {
        "index": index,
        "text": text,
        "chapter": rng.choice(_FTS_VOCAB),
        "page": index % 500 + 1,
        "kind": "text",
    }, rare_used


def _bench_fts(n_chunks: int, queries: int, seed: int, root: Path) -> dict:
    db_path = root / "_bench_fts.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()
    idx = BookTextIndex(db_path)
    rng = random.Random(seed)
    rare_terms = _make_rare_terms(rng)
    used_rare: set[str] = set()
    books = max(1, n_chunks // FTS_BOOK_CHUNKS)
    per_book = max(1, n_chunks // books)

    t0 = time.perf_counter()
    for b in range(books):
        bid = f"b{b}"
        chunks = []
        for i in range(per_book):
            chunk, rare_used = _make_fts_chunk(rng, i, rare_terms)
            chunks.append(chunk)
            if rare_used:
                used_rare.add(rare_used)
        idx.upsert_book(bid, f"基准书籍 {b}", chunks)
    build_s = time.perf_counter() - t0

    book_ids = [f"b{b}" for b in range(books)]
    half = max(1, queries // 2)
    rare_q = ["请解释" + t + "的含义" for t in sorted(used_rare)[:half]]
    common_q = [
        "请解释" + "与".join(rng.sample(_FTS_VOCAB, k=rng.randint(2, 4))) + "的关系"
        for _ in range(half)
    ]
    # 混合查询顺序，避免顺序偏置
    qmix = [item for pair in zip(rare_q, common_q, strict=False) for item in pair]
    qmix += rare_q[len(common_q):] + common_q[len(rare_q):]

    def run_queries(qlist: list[str]) -> tuple[dict, int]:
        lat: list[float] = []
        hits = 0
        for q in qlist:
            t = time.perf_counter()
            rows = idx.search(q, book_ids, top_k=20)
            lat.append((time.perf_counter() - t) * 1000)
            if rows:
                hits += 1
        return _percentiles(lat), hits

    all_stats, all_hits = run_queries(qmix)
    rare_stats, rare_hits = run_queries(rare_q)
    common_stats, common_hits = run_queries(common_q)

    stats = index_stats(db_path) or {}
    idx.close()
    size_bytes = int(stats.get("size_bytes", 0))
    for suffix in ("-wal", "-shm"):  # WAL 里可能还有未 checkpoint 的页
        p = Path(str(db_path) + suffix)
        if p.exists():
            size_bytes += p.stat().st_size
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()
    return {
        "chunks": books * per_book,
        "books": books,
        "build_seconds": round(build_s, 2),
        "chunks_per_sec": round(books * per_book / build_s) if build_s > 0 else 0,
        "index_size_mb": round(size_bytes / 1024 / 1024, 2),
        "query": all_stats,
        "queries_with_hits": all_hits,
        "rare_terms": {
            "query": rare_stats,
            "queries": len(rare_q),
            "queries_with_hits": rare_hits,
        },
        "common_terms": {
            "query": common_stats,
            "queries": len(common_q),
            "queries_with_hits": common_hits,
        },
    }


def _bench_e2e(queries: list[str]) -> dict:
    """使用 backend/data 中已有数据测真实链路（不存在时跳过对应项）。"""
    out: dict = {}
    try:
        from app.services.book_service import get_book_service

        svc = get_book_service()
        with svc._lock:
            ready = [dict(r) for r in svc._books.values() if r.get("status") == "ready"]
        if ready:
            user = ready[0]["user"]
            book_ids = [r["id"] for r in ready if r.get("user") == user]
            qs = [q for q in queries if q]

            async def run_books() -> list[dict]:
                await svc.query(user, book_ids, qs[0], top_k=5)
                rows = []
                for q in qs:
                    t = time.perf_counter()
                    hits = await svc.query(user, book_ids, q, top_k=5)
                    rows.append({"ms": (time.perf_counter() - t) * 1000, "hits": len(hits)})
                return rows

            rows = asyncio.run(run_books())
            out["books"] = {
                "available": True,
                "user": user,
                "books": len(book_ids),
                "chunks": sum(int(r.get("chunk_count") or 0) for r in ready if r.get("user") == user),
                "query": _percentiles([r["ms"] for r in rows]),
                "all_queries_have_hits": all(r["hits"] > 0 for r in rows),
            }
        else:
            out["books"] = {"available": False, "reason": "backend/data 没有 ready 状态的书籍"}
    except Exception as exc:  # noqa: BLE001
        out["books"] = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}

    try:
        from app.services.graphrag_service import get_graphrag

        async def run_major() -> list[float]:
            g = get_graphrag("cs")
            await g.retrieve(_MAJOR_QUERIES[0])
            lat = []
            for q in _MAJOR_QUERIES:
                t = time.perf_counter()
                await g.retrieve(q)
                lat.append((time.perf_counter() - t) * 1000)
            return lat

        lat = asyncio.run(run_major())
        out["major_cs"] = {"available": True, "queries": len(lat), "query": _percentiles(lat)}
    except Exception as exc:  # noqa: BLE001
        out["major_cs"] = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="CodeMentor 检索性能与召回基准")
    parser.add_argument("--quick", action="store_true", help="快速模式（5 千片段）")
    parser.add_argument("--scales", default="10000,50000,100000", help="HNSW 规模列表（逗号分隔）")
    parser.add_argument("--queries", type=int, default=40, help="每个规模的查询数")
    parser.add_argument("--fts-chunks", type=int, default=100000, help="FTS5 基准切片数")
    parser.add_argument("--threads", type=int, default=16, help="并发查询线程数")
    parser.add_argument("--search-ef", type=int, default=0, help="覆盖 HNSW search_ef（调参实验用，0=用生产配置）")
    parser.add_argument("--min-recall", type=float, default=0.0,
                        help="ANN Recall@10 门禁：低于该值返回非零退出码（CI 用）")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--skip-hnsw", action="store_true")
    parser.add_argument("--skip-fts", action="store_true")
    parser.add_argument("--skip-e2e", action="store_true")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    scales = [5000] if args.quick else [int(x) for x in args.scales.split(",") if x.strip()]
    queries = 20 if args.quick else args.queries
    fts_chunks = 5000 if args.quick else args.fts_chunks
    root = Path(__file__).resolve().parent.parent / "data"
    root.mkdir(parents=True, exist_ok=True)

    result: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": args.seed,
        "scales": scales,
        "quick": args.quick,
        "hnsw": [],
    }
    if not args.skip_hnsw:
        hnsw_meta = dict(HNSW_META)
        if args.search_ef:
            hnsw_meta["hnsw:search_ef"] = args.search_ef
        result["hnsw_meta"] = hnsw_meta
        for n in scales:
            t0 = time.perf_counter()
            row = _bench_hnsw_scale(n, queries, args.threads, args.seed, root, hnsw_meta)
            row["wall_seconds"] = round(time.perf_counter() - t0, 1)
            result["hnsw"].append(row)
            print(
                f"[HNSW {n:>7d}] add={row['add_seconds']:.1f}s "
                f"({row['add_vectors_per_sec']} vec/s) "
                f"p50={row['query_single']['p50_ms']}ms p95={row['query_single']['p95_ms']}ms "
                f"recall@10={row['ann_recall_at_10']:.3f} "
                f"concurrent={row['concurrent']['qps']}qps p95={row['concurrent']['p95_ms']}ms "
                f"filtered p95={row['query_filtered_book_ids']['p95_ms']}ms"
            )
    if not args.skip_fts:
        result["fts"] = _bench_fts(fts_chunks, queries, args.seed, root)
        f = result["fts"]
        print(
            f"[FTS5 {f['chunks']:>7d}] build={f['build_seconds']:.1f}s ({f['chunks_per_sec']} chunk/s) "
            f"size={f['index_size_mb']}MB "
            f"rare p95={f['rare_terms']['query']['p95_ms']}ms ({f['rare_terms']['queries_with_hits']}"
            f"/{f['rare_terms']['queries']} hit) "
            f"common p95={f['common_terms']['query']['p95_ms']}ms"
        )
    if not args.skip_e2e:
        result["e2e"] = _bench_e2e(_MAJOR_QUERIES)
        for name, row in result["e2e"].items():
            if row.get("available"):
                print(
                    f"[E2E {name}] p50={row['query']['p50_ms']}ms "
                    f"p95={row['query']['p95_ms']}ms (n={row['query'].get('count', row.get('queries', 0))})"
                )
            else:
                print(f"[E2E {name}] 跳过: {row.get('reason')}")

    if args.json_out:
        out_path = Path(args.json_out)
    elif args.quick:
        out_path = root / "eval" / "retrieval_benchmark_quick.json"
    else:
        out_path = root / "eval" / "retrieval_benchmark.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果已写入: {out_path}")
    if args.min_recall:
        recalls = [row["ann_recall_at_10"] for row in result.get("hnsw", [])]
        if recalls and min(recalls) < args.min_recall:
            print(f"❌ ANN Recall@10 低于门禁 {args.min_recall}: {min(recalls):.4f}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
