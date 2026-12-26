"""书架全文索引 — SQLite FTS5 + 应用层 CJK bigram 分词。

为什么需要它：
- Chroma 向量召回擅长语义近似，但对专有名词、编号、罕见术语（如「萨奇图」「潘卡来」
  这类教材里的专名）容易漏召；纯向量在 10 万级语料上召回也受 HNSW 参数影响。
- SQLite FTS5 是 Python 标准库自带的全文检索引擎，不引入新依赖、不需要编译扩展。

为什么自己做 CJK 分词：
- FTS5 内置只有 unicode61 / ascii / porter / trigram；unicode61 会把一整段连续中文
  当成一个 token（查不到），trigram 对两字中文词无效；
- 三方 ``cjk`` / ``cjk_bigram`` 扩展需要加载 C 动态库（Windows / Docker 需要编译器），
  与「克隆即可运行」冲突；这里在应用层做与 cjk_bigram 等价的重叠二元切分：
  连续 CJK 文本 → 相邻双字 bigram；拉丁/数字 → 小写单词。写入与查询共用同一个
  切词函数，用标准 unicode61 建索引，离线 / 跨平台开箱即用。
- 每个用户一个 SQLite 文件：``books_dir/<user_key>/fts.sqlite3``，WAL 模式，
  读连接线程本地复用，写入用锁串行（与 Chroma 的读写锁互不影响）。
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Iterable, Optional

# 连续 CJK 片段（汉字、扩展 A、平假名/片假名、谚文）
_CJK_RUN_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯]+")
_LATIN_WORD_RE = re.compile(r"[a-z0-9]+")

# 常见疑问词 bigram：几乎所有问句都会带，作为查询词只会稀释 BM25，检索时过滤（写入不过滤）
_QUERY_STOP_GRAMS = {
    "什么", "怎么", "如何", "为什", "哪些", "哪个", "是否", "可以", "请问",
    "一下", "的是", "是什", "么是", "有哪", "有什", "样才", "么样", "怎样",
}

# FETCH 限制上限，避免极端长问句生成超长 MATCH 表达式
_MAX_QUERY_TERMS = 48

# 词法索引只服务「稀有/精确术语」补召回：最稀有查询词的全库文档数超过该阈值时，
# 说明查询词在语料里过于常见（词法无区分度），直接交给向量检索，避免一次 BM25
# 扫描上万条文档（10 万级语料实测这会带来 50–100ms 的慢查询）。
MAX_LEXICAL_DOCS = 4000


def cjk_tokens(text: str) -> list[str]:
    """CJK 重叠 bigram + 拉丁/数字小写单词；写入与查询必须使用同一函数。"""
    lowered = (text or "").lower()
    tokens: list[str] = []
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    tokens.extend(_LATIN_WORD_RE.findall(lowered))
    return tokens


def tokenize_for_index(text: str) -> str:
    """把原文转成以空格分隔的 token 串，供 FTS5 unicode61 建索引。"""
    return " ".join(cjk_tokens(text))


def query_tokens(text: str) -> list[str]:
    """查询侧词元：去重、去疑问词；全部被过滤时回退为全部 token。"""
    tokens = cjk_tokens(text)
    seen: list[str] = []
    for tok in tokens:
        if tok in _QUERY_STOP_GRAMS or tok in seen:
            continue
        seen.append(tok)
    if not seen:
        seen = list(dict.fromkeys(tokens))
    return seen[:_MAX_QUERY_TERMS]


def build_match_query(text: str) -> str:
    """把自然语言查询转成 FTS5 MATCH 表达式（OR 连接，任一词命中即进候选）。

    例：「红黑树的性质是什么」→ ``"红黑" OR "黑树" OR "树的" OR "的性" OR "性质" ...``
    带疑问词的 bigram 会被过滤；全部被过滤时回退为全部 token。
    """
    tokens = query_tokens(text)
    return " OR ".join('"' + tok.replace('"', '""') + '"' for tok in tokens)


class BookTextIndex:
    """单个用户的书架词法索引。线程安全的读连接（thread-local）+ 写锁。"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.RLock()
        self._init_schema()

    # ---------------- 连接 / 建表 ----------------
    def _new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
        except sqlite3.Error:  # pragma: no cover — 某些只读文件系统（测试）可能不支持
            pass
        return conn

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._new_connection()
            self._local.conn = conn
        return conn

    def _init_schema(self) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
                    chunk_key TEXT UNIQUE NOT NULL,
                    book_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    chapter TEXT NOT NULL DEFAULT '',
                    page INTEGER NOT NULL DEFAULT 0,
                    kind TEXT NOT NULL DEFAULT 'text',
                    chunk_index INTEGER NOT NULL DEFAULT 0,
                    text TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_book ON chunks(book_id);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    tokens,
                    tokenize = 'unicode61 remove_diacritics 2'
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_vocab USING fts5vocab('chunks_fts', 'row');
                """
            )
            conn.commit()

    # ---------------- 写入 ----------------
    def _delete_rows(self, conn: sqlite3.Connection, book_id: str) -> int:
        rowids = [row[0] for row in conn.execute(
            "SELECT rowid FROM chunks WHERE book_id = ?", (book_id,)
        )]
        if rowids:
            conn.executemany("DELETE FROM chunks_fts WHERE rowid = ?", [(rid,) for rid in rowids])
            conn.execute("DELETE FROM chunks WHERE book_id = ?", (book_id,))
        return len(rowids)

    def upsert_book(self, book_id: str, title: str, chunks: Iterable[dict]) -> int:
        """重建一本书的索引（删除旧行再批量写入）；返回写入的切片数。"""
        rows = list(chunks)
        with self._write_lock:
            conn = self._conn()
            try:
                self._delete_rows(conn, book_id)
                chunk_rows = []
                fts_rows = []
                for c in rows:
                    index = int(c.get("index", 0))
                    key = f"{book_id}:{index}"
                    text = str(c.get("text", ""))
                    chunk_rows.append((
                        key, book_id, str(title or ""), str(c.get("chapter", "") or ""),
                        int(c.get("page", 0) or 0), str(c.get("kind", "text") or "text"),
                        index, text,
                    ))
                    fts_rows.append((key, tokenize_for_index(text)))
                # 逐行插入 chunks 以便拿 rowid；FTS 用同一 rowid 关联，查询时 JOIN
                for i, row in enumerate(chunk_rows):
                    cur = conn.execute(
                        "INSERT INTO chunks(chunk_key, book_id, title, chapter, page, kind, "
                        "chunk_index, text) VALUES (?,?,?,?,?,?,?,?)",
                        row,
                    )
                    conn.execute(
                        "INSERT INTO chunks_fts(rowid, tokens) VALUES (?, ?)",
                        (cur.lastrowid, fts_rows[i][1]),
                    )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return len(rows)

    def remove_book(self, book_id: str) -> int:
        with self._write_lock:
            conn = self._conn()
            try:
                deleted = self._delete_rows(conn, book_id)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return deleted

    # ---------------- 查询 ----------------
    def count_book(self, book_id: str) -> int:
        row = self._conn().execute(
            "SELECT COUNT(*) FROM chunks WHERE book_id = ?", (book_id,)
        ).fetchone()
        return int(row[0]) if row else 0

    def _term_doc_counts(self, conn: sqlite3.Connection, tokens: list[str]) -> dict[str, int]:
        """查询词的全库文档频次（fts5vocab，走索引）— 用来挑最稀有、最有区分度的词。"""
        if not tokens:
            return {}
        placeholders = ",".join("?" for _ in tokens)
        try:
            rows = conn.execute(
                f"SELECT term, doc FROM chunks_vocab WHERE term IN ({placeholders})", tokens
            ).fetchall()
        except sqlite3.Error:
            return {}
        return {str(r[0]): int(r[1]) for r in rows}

    def _run_match(self, conn: sqlite3.Connection, match: str, book_ids: list[str],
                   top_k: int) -> list[dict]:
        placeholders = ",".join("?" for _ in book_ids)
        sql = (
            "SELECT c.chunk_key, c.book_id, c.title, c.chapter, c.page, c.kind, "
            "       c.chunk_index, c.text, bm25(chunks_fts) AS rank "
            "FROM chunks_fts JOIN chunks c ON c.rowid = chunks_fts.rowid "
            f"WHERE chunks_fts MATCH ? AND c.book_id IN ({placeholders}) "
            "ORDER BY rank LIMIT ?"
        )
        try:
            rows = conn.execute(sql, [match, *book_ids, max(1, int(top_k))]).fetchall()
        except sqlite3.Error:
            return []
        out = []
        for r in rows:
            out.append({
                "chunk_key": r[0],
                "book_id": r[1],
                "title": r[2],
                "chapter": r[3],
                "page": int(r[4] or 0),
                "kind": r[5],
                "chunk_index": int(r[6] or 0),
                "text": r[7],
                "bm25": -float(r[8]),  # FTS5 bm25 越小越好；取负后越大越相关
            })
        return out

    def search(self, query_text: str, book_ids: list[str], top_k: int = 20) -> list[dict]:
        """返回按 BM25 排序的候选（只查给定 book_ids）。

        策略（10 万级语料仍保持毫秒级）：
        1. 用 ``fts5vocab`` 查每个查询词的文档频次，按稀有度升序排序；
           最稀有的词仍过于常见（> MAX_LEXICAL_DOCS）→ 词法无区分度，直接返回空，
           交给向量检索，避免 BM25 扫描上万条文档；
        2. 依次尝试「最稀有 3 词 AND → 2 词 AND → 1 词」的 MATCH；
           AND 使匹配集受最稀有词的上界约束，可提前结束，延迟可控；
        3. 合并去重后按 BM25 返回 top_k。
        """
        if not book_ids:
            return []
        tokens = query_tokens(query_text)
        if not tokens:
            return []
        conn = self._conn()
        counts = self._term_doc_counts(conn, tokens)
        if not counts:
            return []
        ranked = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]))
        if ranked[0][1] > MAX_LEXICAL_DOCS:
            return []

        merged: dict[str, dict] = {}
        target = max(1, int(top_k))
        tried: set[tuple[str, ...]] = set()
        for k in (3, 2, 1):
            chosen = tuple(term for term, _ in ranked[:k])
            if not chosen or chosen in tried:
                continue
            tried.add(chosen)
            match = " AND ".join('"' + t.replace('"', '""') + '"' for t in chosen)
            for row in self._run_match(conn, match, book_ids, target):
                prev = merged.get(row["chunk_key"])
                if prev is None or row["bm25"] > prev["bm25"]:
                    merged[row["chunk_key"]] = row
            if len(merged) >= min(target, 5):
                break
        return sorted(merged.values(), key=lambda r: -r["bm25"])[:target]

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:  # pragma: no cover
                pass
            self._local.conn = None


# 便捷函数：纯函数级接口（脚本 / 测试可直接用）
def index_stats(db_path: str | Path) -> Optional[dict]:
    """读取索引统计（调试 / 基准脚本用）。"""
    path = Path(db_path)
    if not path.exists():
        return None
    conn = sqlite3.connect(str(path))
    try:
        chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        books = conn.execute("SELECT COUNT(DISTINCT book_id) FROM chunks").fetchone()[0]
        return {"chunks": chunks, "books": books, "size_bytes": os.path.getsize(path)}
    finally:
        conn.close()
