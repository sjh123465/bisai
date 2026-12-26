"""向量检索服务 — ChromaDB + FastEmbed bge-small-zh-v1.5（512 维）

ChromaDB 固定用 bge-small 512 维向量，保证维度稳定、无需 Key。
Reranker 阶段的 embedding-3 增强在 graphrag_service 中处理。
"""
import asyncio
import os
import threading
import time
from contextlib import contextmanager
from typing import Optional

import chromadb
from app.core.config import get_settings
from app.core.logger import get_logger
from app.services.embedding_service import embed_local, embed_query, embedding_signature

# 注意：不要在模块顶层 import app.knowledge.majors。
# knowledge 包会加载 registry → major_source → graphrag_service → 本模块，
# 在「先 import vector_service」的场景下会形成循环引用并报 ImportError。
# 专业校验改为在 __init__ 内延迟导入。

logger = get_logger("vector")

# 索引结构版本：模型/归一化策略变化时用于触发重建
INDEX_VERSION = "bge512-v3"

# 新集合的 HNSW 参数（写进 collection metadata；Chroma 1.5.9 支持这些键）。
# 老集合不受影响（不参与版本校验），新集合获得更好的大语料召回/延迟平衡。
# 实测（scripts/benchmark_retrieval.py，合成 512 维聚类向量，noise=0.15）：
#   5 万片段：默认参数 recall@10 0.645 → 本配置 0.988，p50 11.2ms；
#   10 万片段：search_ef 300/1000/2000 对应 recall@10 0.463 / 0.815 / 0.948，
#              p50 4.6 / 10.2 / 15.8ms —— 调高 search_ef 是召回提升的关键，
#              延迟仍远低于 embedding 与重排开销（端到端 p95 目标 < 300ms）。
HNSW_META = {
    "hnsw:M": 32,
    "hnsw:construction_ef": 200,
    "hnsw:search_ef": 2000,
    "hnsw:batch_size": 200,
    "hnsw:sync_threshold": 2000,
}


_clients: dict = {}
_clients_guard = threading.Lock()
_locks: dict[str, "ChromaRWLock"] = {}
_vectors: dict[str, "VectorStore"] = {}
_vectors_guard = threading.Lock()


# ---------------------------------------------------------------------------
# 读写锁：查询可并发，写入/重建独占
# ---------------------------------------------------------------------------
class ChromaRWLock:
    """按 Chroma 持久化目录的读写锁。

    - 读操作（向量查询 / count）可并发：多个查询线程不必互相排队；
    - 写操作（入库 / 删除 / 重建客户端 / 建删集合）独占，保证 Chroma 1.5.9
      在并发读写同一 PersistentClient 时不出现 HNSW reader 失效（此前用一把
      RLock 把所有操作都串行化，读多写少场景下延迟被放大）；
    - 同一线程可重入读、可重入写；写锁包含读权限；
    - 持有读锁的线程尝试升级为写锁会显式报错（避免读→写等待导致死锁）；
    - 写优先：有写线程等待时新来的读线程排队，避免写入饥饿。
    """

    def __init__(self) -> None:
        self._cond = threading.Condition(threading.Lock())
        self._readers = 0
        self._read_depths: dict[int, int] = {}
        self._writer_tid: Optional[int] = None
        self._writer_depth = 0
        self._waiting_writers = 0

    @contextmanager
    def read(self):
        tid = threading.get_ident()
        with self._cond:
            if self._writer_tid != tid:
                # 已持有读锁的线程可重入；否则在写线程（含等待中的写线程）之后排队
                while self._writer_tid is not None or (
                    self._waiting_writers > 0 and tid not in self._read_depths
                ):
                    self._cond.wait()
                self._readers += 1
                self._read_depths[tid] = self._read_depths.get(tid, 0) + 1
        try:
            yield
        finally:
            with self._cond:
                if self._writer_tid != tid:
                    depth = self._read_depths.get(tid, 1) - 1
                    if depth <= 0:
                        self._read_depths.pop(tid, None)
                    else:
                        self._read_depths[tid] = depth
                    self._readers -= 1
                    if self._readers <= 0:
                        self._readers = 0
                        self._cond.notify_all()

    @contextmanager
    def write(self):
        tid = threading.get_ident()
        with self._cond:
            if self._writer_tid == tid:
                self._writer_depth += 1
            else:
                if tid in self._read_depths:
                    raise RuntimeError("不能在持有读锁时升级为写锁")
                self._waiting_writers += 1
                try:
                    while self._writer_tid is not None or self._readers > 0:
                        self._cond.wait()
                finally:
                    self._waiting_writers -= 1
                self._writer_tid = tid
                self._writer_depth = 1
        try:
            yield
        finally:
            with self._cond:
                self._writer_depth -= 1
                if self._writer_depth <= 0:
                    self._writer_tid = None
                    self._writer_depth = 0
                    self._cond.notify_all()


# ---------------------------------------------------------------------------
# 路径与客户端
# ---------------------------------------------------------------------------
def _canonical_chroma_path(path: Optional[str] = None) -> str:
    """缓存键用的规范绝对路径。"""
    return os.path.abspath(path or get_settings().chroma_dir)


def _windows_short_path(path: str) -> Optional[str]:
    """尝试取得 Windows 8.3 短路径（部分系统禁用了短名，失败返回 None）。"""
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetShortPathNameW(wintypes.LPCWSTR(path), buf, len(buf))
        if n and buf.value and buf.value.isascii():
            return buf.value
    except Exception:  # noqa: BLE001 — 非 Windows / 调用失败时走其他兜底
        pass
    return None


def chroma_runtime_path(path: Optional[str] = None) -> str:
    """传给 Chroma 客户端的持久化目录路径。

    Chroma 1.5.9 的持久化 HNSW 在 Windows 上加载 ``index_metadata.pickle`` 时，
    如果路径是**含非 ASCII 字符的绝对路径**（如 ``C:\\Users\\杨文才\\...``），
    会报 ``Error loading hnsw index``，此后该集合的 count / query 全部失败，
    而且重启进程也无法恢复。同一目录用相对路径（路径字符串为 ASCII）访问正常，
    因此这里在 Windows 上把非 ASCII 绝对路径优先换算成相对当前工作目录的路径
    （常见项目布局 ``…/bisai/backend`` 下就是 ``./data/chroma``）；仍非 ASCII
    时尝试 8.3 短路径，最后退回绝对路径。
    """
    abs_path = _canonical_chroma_path(path)
    if os.name != "nt" or abs_path.isascii():
        return abs_path
    try:
        rel = os.path.relpath(abs_path, os.getcwd())
    except ValueError:  # 不同盘符无法换算相对路径
        rel = abs_path
    if rel.isascii():
        return rel
    return _windows_short_path(abs_path) or abs_path


def get_chroma_lock(path: Optional[str] = None) -> ChromaRWLock:
    """按持久化目录返回进程内读写锁（同一目录共用一个锁对象）。"""
    chroma_path = _canonical_chroma_path(path)
    with _clients_guard:
        lock = _locks.get(chroma_path)
        if lock is None:
            lock = ChromaRWLock()
            _locks[chroma_path] = lock
        return lock


def is_hnsw_reader_error(exc: BaseException) -> bool:
    """判断异常是否为 HNSW 索引/reader 失效（可重建客户端恢复）。"""
    msg = str(exc).lower()
    if "hnsw" not in msg:
        return False
    return (
        "nothing found on disk" in msg
        or "segment reader" in msg
        or "loading hnsw index" in msg
    )


def _major_ids() -> set[str]:
    """延迟导入专业知识列表，避免模块级循环引用。"""
    from app.knowledge.majors import MAJORS

    return set(MAJORS)


def get_chroma_client(path: Optional[str] = None):
    """按持久化目录缓存 PersistentClient（同一目录只开一个）。

    Chroma 的持久化目录不能被多个 client 同时持有：书架与四专业知识库
    如果各建一个 client，删除/新增集合会让另一方缓存的 segment reader 失效，
    表现为 “Error creating hnsw segment reader: Nothing found on disk”。
    按目录缓存既能共用，又保证不同目录（如单测临时目录）互不干扰。
    """
    chroma_path = _canonical_chroma_path(path)
    with _clients_guard:
        client = _clients.get(chroma_path)
        if client is None:
            runtime_path = chroma_runtime_path(path)
            if runtime_path != chroma_path:
                logger.info(f"Chroma 持久化目录改用相对路径访问（规避中文绝对路径问题）: {runtime_path}")
            os.makedirs(chroma_path, exist_ok=True)
            client = chromadb.PersistentClient(path=runtime_path)
            _clients[chroma_path] = client
        return client


def reset_chroma_client(path: Optional[str] = None) -> None:
    """关闭并重建指定目录的 Chroma 客户端，并刷新所有已缓存集合句柄。

    Chroma 1.5.9 在同一进程里操作多个集合后偶发 HNSW reader 失效，
    close 后重新创建 client 即可恢复（重试由调用方完成）。本函数内部持有
    写锁（可重入），调用方可以在写锁或读锁外的恢复路径中调用。
    """
    chroma_path = _canonical_chroma_path(path)
    with get_chroma_lock(chroma_path).write():
        old = _clients.pop(chroma_path, None)
        if old is not None:
            try:
                old.close()
            except Exception:  # noqa: BLE001 — close 失败不阻断重建
                pass
        os.makedirs(chroma_path, exist_ok=True)
        runtime_path = chroma_runtime_path(path)
        client = chromadb.PersistentClient(path=runtime_path)
        _clients[chroma_path] = client
        for store in list(_vectors.values()):
            if store.chroma_path != chroma_path:
                continue
            store.client = client
            try:
                store.collection = client.get_collection(store.collection_name)
            except Exception:  # noqa: BLE001 — 集合缺失时按当前元数据重建
                try:
                    store.collection = store._open_collection(store._model_name, store._dim)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"重建集合句柄失败 [{store.collection_name}]: {exc}")


class VectorStore:
    def __init__(self, major_id: str = "cs"):
        if major_id not in _major_ids():
            raise ValueError(f"未知专业: {major_id}")
        self.cfg = get_settings()
        self.major_id = major_id
        self.collection_name = f"major_{major_id}"
        self.chroma_path = _canonical_chroma_path()
        self.client = get_chroma_client()
        self.lock = get_chroma_lock(self.chroma_path)
        model_name, dim = embedding_signature()
        self._model_name = model_name
        self._dim = dim
        self._meta = {
            "hnsw:space": "cosine",
            "embedding_model": model_name,
            "embedding_dim": dim,
            "index_version": INDEX_VERSION,
            **HNSW_META,
        }
        self.collection = self._open_collection(model_name, dim)
        logger.info(
            f"📚 [{major_id}] ChromaDB 集合加载: "
            f"{self.collection.count()} 条文档（{model_name} {dim} 维）"
        )

    def _open_collection(self, model_name: str, dim: int):
        """打开现有集合；模型/维度/索引版本不匹配时自动清空重建。"""
        name = self.collection_name
        with self.lock.write():
            try:
                collection = self.client.get_or_create_collection(
                    name=name, metadata=self._meta,
                )
            except Exception as e:
                logger.warning(f"向量库打开失败，尝试重建: {e}")
                try:
                    self.client.delete_collection(name)
                except Exception:  # noqa: BLE001
                    pass
                return self.client.get_or_create_collection(name=name, metadata=self._meta)

            meta = collection.metadata or {}
            old_model = str(meta.get("embedding_model", ""))
            old_version = str(meta.get("index_version", ""))
            try:
                old_dim = int(meta.get("embedding_dim") or 0)
            except (TypeError, ValueError):
                old_dim = 0
            if old_model != model_name or old_dim != dim or old_version != INDEX_VERSION:
                logger.warning(
                    f"向量库 embedding 标识不匹配（{old_model or '旧索引'} {old_dim or '?'} 维 "
                    f"/ {old_version or '旧版本'} -> {model_name} {dim} 维 / {INDEX_VERSION}），清空并重建"
                )
                self.client.delete_collection(name)
                collection = self.client.get_or_create_collection(name=name, metadata=self._meta)
            return collection

    def _refresh_handle(self) -> None:
        """reset_chroma_client 之后刷新本实例缓存（未注册在 _vectors 里的实例也能恢复）。"""
        self.client = get_chroma_client(self.chroma_path)
        try:
            self.collection = self.client.get_collection(self.collection_name)
        except Exception:  # noqa: BLE001
            self.collection = self._open_collection(self._model_name, self._dim)

    def _with_recovery(self, fn, *, write: bool = False):
        """读操作持读锁（可并发）；HNSW reader 失效时改用写锁重建客户端并重试一次。"""
        if write:
            with self.lock.write():
                try:
                    return fn()
                except Exception as e:
                    if not is_hnsw_reader_error(e):
                        raise
                    logger.warning(f"Chroma 集合操作失败，重建客户端后重试: {e}")
                    reset_chroma_client(self.chroma_path)
                    self._refresh_handle()
                    return fn()
        with self.lock.read():
            try:
                return fn()
            except Exception as e:
                if not is_hnsw_reader_error(e):
                    raise
                failure = e
        # 读锁已释放，按写锁独占执行重建 + 重试（避免读锁内升级）
        with self.lock.write():
            logger.warning(f"Chroma 集合操作失败，重建客户端后重试: {failure}")
            reset_chroma_client(self.chroma_path)
            self._refresh_handle()
            return fn()

    async def add_document(self, doc_id: str, text: str, metadata: Optional[dict] = None):
        embeddings = await asyncio.to_thread(embed_local, [text], is_query=False)
        meta = metadata or {}
        meta["chunk_id"] = doc_id
        self._with_recovery(lambda: self.collection.add(
            ids=[doc_id], documents=[text], metadatas=[meta], embeddings=embeddings,
        ), write=True)

    async def add_documents(self, docs: list[dict]):
        if not docs:
            return
        texts = [d["text"] for d in docs]
        embeddings = await asyncio.to_thread(embed_local, texts, is_query=False)
        ids = [d["id"] for d in docs]
        metadatas = [d.get("metadata", {}) for d in docs]
        for m in metadatas:
            m.setdefault("chunk_id", "")
        self._with_recovery(lambda: self.collection.add(
            ids=ids, documents=texts, metadatas=metadatas, embeddings=embeddings,
        ), write=True)
        logger.info(f"📥 批量添加 {len(docs)} 条文档（bge-small）")

    async def query(self, query_text: str, top_k: int = 5,
                    timings: Optional[dict] = None) -> list[dict]:
        """向量检索；可传入 ``timings`` 字典回填 embed_ms / vector_ms 阶段耗时。"""
        t0 = time.perf_counter()
        embeddings = await asyncio.to_thread(embed_query, query_text)
        if timings is not None:
            timings["embed_ms"] = (time.perf_counter() - t0) * 1000

        t1 = time.perf_counter()

        def _run():
            # 不先 count()：Chroma 在 n_results 大于集合数时直接返回实际数量，
            # 省掉每次查询一次跨 FFI 的 count 调用
            return self.collection.query(
                query_embeddings=[embeddings],
                n_results=max(1, int(top_k)),
                include=["documents", "metadatas", "distances"],
            )

        try:
            results = self._with_recovery(_run)
        except Exception as e:
            logger.error(f"向量检索失败（已尝试重建客户端）: {e}")
            return []
        if timings is not None:
            timings["vector_ms"] = (time.perf_counter() - t1) * 1000
        if results is None:
            return []
        out = []
        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]
        for i in range(len(ids)):
            out.append({
                "id": ids[i],
                "text": docs[i] if docs else "",
                "metadata": metas[i] if metas else {},
                "distance": dists[i] if dists else 1.0,
            })
        return out

    def clear(self):
        def _clear():
            self.client.delete_collection(self.collection_name)
            self.collection = self.client.get_or_create_collection(
                name=self.collection_name, metadata=self._meta,
            )

        self._with_recovery(_clear, write=True)
        logger.info(f"🗑️ [{self.major_id}] 向量库已清空")

    def count(self) -> int:
        return self._with_recovery(lambda: self.collection.count())


def get_vector(major_id: str = "cs") -> VectorStore:
    """按专业取向量库实例；缺省为计算机科学。"""
    store = _vectors.get(major_id)
    if store is None:
        with _vectors_guard:
            store = _vectors.get(major_id)
            if store is None:
                store = VectorStore(major_id)
                _vectors[major_id] = store
    return store
