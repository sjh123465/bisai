"""我的书架 — 用户上传电子书的解析、切片、向量化与检索。

隔离策略：
- 每个用户一个 Chroma collection：user_books_<sha1(username)[:12]>；
- 同一 collection 内用 book_id 元数据过滤，删除/检索都带 book_id；
- 原始文件与切片结果保存在 data/books/<user_key>/<book_id>/，索引 data/books/index.json；
- 书籍只对上传者可见，接口层每次校验 owner。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.core.logger import get_logger
from app.core.retrieval_metrics import retrieval_metrics
from app.services.book_parser import (
    SUPPORTED_EXTENSIONS,
    BookParseError,
    chunk_blocks,
    parse_book,
)
from app.services.book_text_index import BookTextIndex
from app.services.concept_extractor import extract_concepts
from app.services.embedding_service import embed_local, embed_query, embedding_signature
from app.services.reranker_service import apply_cross_encoder, is_enabled as reranker_enabled

logger = get_logger("books")

BOOK_INDEX_VERSION = "book-v1"
INDEX_FILE = "index.json"
# 知识点抽取结果版本：上限/算法变化时递增，旧书首次访问会按新版本自动重抽
CONCEPTS_VERSION = 2


class BookError(Exception):
    """业务错误基类。"""


class BookValidationError(BookError):
    pass


class BookTooLargeError(BookError):
    pass


class BookDuplicateError(BookError):
    def __init__(self, existing: dict):
        super().__init__(f"这本书已经上传过了：{existing.get('title', '')}")
        self.existing = existing


class BookNotFoundError(BookError):
    pass


class BookPermissionError(BookError):
    pass


class BookService:
    def __init__(self):
        self.cfg = get_settings()
        self.books_dir = Path(self.cfg.books_dir)
        self.books_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.books_dir / INDEX_FILE
        self._lock = threading.RLock()
        self._ingesting: set[str] = set()
        self._books: dict[str, dict] = self._load_index()
        self._recover_interrupted()
        # 与专业知识库共用同一个 Chroma client，避免同目录多 client 互相失效。
        # 延迟导入：knowledge 注册表 → book_source → 本模块 → vector_service 会构成循环引用。
        from app.services.vector_service import (
            get_chroma_client,
            get_chroma_lock,
            is_hnsw_reader_error,
            reset_chroma_client,
        )
        self.client = get_chroma_client(self.cfg.chroma_dir)
        # 与专业知识库共用同一把读写锁：读查询并发，写入（入库 / 删除 / 重建）独占
        self.chroma_lock = get_chroma_lock(self.cfg.chroma_dir)
        self._is_hnsw_reader_error = is_hnsw_reader_error
        self._reset_chroma_client = reset_chroma_client
        # 集合句柄缓存：user -> (client, collection)。client 变化（reset 后）自动失效重建
        self._collections: dict[str, tuple[object, object]] = {}
        # 每用户书架词法索引（SQLite FTS5），懒加载
        self._text_indexes: dict[str, BookTextIndex] = {}

    def _with_retry(self, fn, *, write: bool = False, user: str | None = None):
        """持 Chroma 读写锁执行操作；HNSW reader 失效时重建客户端后重试一次。

        读操作走读锁（多个查询可并发）；写操作（入库 / 删除 / 建集合）走写锁独占。
        HNSW 失效时先在写锁内重建客户端并刷新集合句柄，再重试一次。
        """
        if write:
            with self.chroma_lock.write():
                try:
                    return fn()
                except Exception as e:
                    if not self._is_hnsw_reader_error(e):
                        raise
                    logger.warning(f"Chroma 书架集合操作失败，重建客户端后重试: {e}")
                    self._reset_chroma_client(self.cfg.chroma_dir)
                    if user:
                        self._ensure_collection(user)
                    return fn()
        with self.chroma_lock.read():
            try:
                return fn()
            except Exception as e:
                if not self._is_hnsw_reader_error(e):
                    raise
                failure = e
        with self.chroma_lock.write():
            logger.warning(f"Chroma 书架集合操作失败，重建客户端后重试: {failure}")
            self._reset_chroma_client(self.cfg.chroma_dir)
            if user:
                self._ensure_collection(user)
            return fn()

    def _cached_collection(self, user: str):
        """读锁内取已缓存的集合句柄（调用前必须已经 _ensure_collection 过）。"""
        client = self._get_client()
        cached = self._collections.get(user)
        if cached is not None and cached[0] is client:
            return cached[1]
        raise RuntimeError("书架集合句柄尚未就绪")

    # ---------------- 书架词法索引（FTS5） ----------------
    def _text_index_for(self, user: str) -> BookTextIndex:
        key = self.user_key(user)
        idx = self._text_indexes.get(key)
        if idx is None:
            with self._lock:
                idx = self._text_indexes.get(key)
                if idx is None:
                    idx = BookTextIndex(self.books_dir / key / "fts.sqlite3")
                    self._text_indexes[key] = idx
        return idx

    def _load_chunks_payload(self, record: dict) -> dict | None:
        try:
            with open(self._chunks_path(record), "r", encoding="utf-8") as f:
                payload = json.load(f)
            if isinstance(payload, dict) and isinstance(payload.get("chunks"), list):
                return payload
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"读取切片文件失败，跳过词法索引: {e}")
        return None

    def _sync_text_index(self, user: str, book_ids: list[str]) -> BookTextIndex:
        """确保给定书籍已写入词法索引（新书在 ingest 时已写；老书首次查询时懒加载补齐）。"""
        idx = self._text_index_for(user)
        with self._lock:
            records = [
                dict(self._books[b]) for b in book_ids
                if b in self._books and self._books[b].get("status") == "ready"
            ]
        for rec in records:
            expected = int(rec.get("chunk_count") or 0)
            if expected <= 0:
                continue
            try:
                if idx.count_book(rec["id"]) == expected:
                    continue
            except Exception as e:  # noqa: BLE001 — 词法索引不可用时不影响向量检索
                logger.warning(f"书架词法索引检查失败: {e}")
                break
            payload = self._load_chunks_payload(rec)
            if not payload:
                continue
            try:
                idx.upsert_book(rec["id"], payload.get("title") or rec.get("title", ""), payload["chunks"])
                logger.info(f"📇 书架词法索引补齐: {rec.get('title', rec['id'])} ({len(payload['chunks'])} 片)")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"书架词法索引写入失败（忽略）: {e}")
                break
        return idx

    def _recover_interrupted(self):
        """单进程 JSON 存储：重启后把中断的处理任务标记失败，允许重建索引。"""
        with self._lock:
            changed = False
            for rec in self._books.values():
                if rec.get("status") in ("pending", "parsing", "embedding"):
                    rec["status"] = "failed"
                    rec["progress"] = 0
                    rec["error"] = "服务重启导致处理中断，请点击「重建索引」重新处理"
                    rec["updated_at"] = _now()
                    changed = True
            if changed:
                self._save_index_locked()
                logger.warning("检测到未完成的书架任务，已标记为失败，可重建索引")

    # ---------------- 索引持久化 ----------------
    def _load_index(self) -> dict[str, dict]:
        if not self.index_path.exists():
            return {}
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            books = data.get("books") if isinstance(data, dict) else {}
            return {k: v for k, v in (books or {}).items() if isinstance(v, dict)}
        except Exception as e:
            logger.error(f"书架索引读取失败: {e}")
            return {}

    def _save_index_locked(self):
        data = {"version": 1, "books": self._books}
        tmp = self.index_path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.index_path)

    def _update_record(self, book_id: str, **fields):
        with self._lock:
            rec = self._books.get(book_id)
            if not rec:
                return None
            rec.update(fields)
            rec["updated_at"] = _now()
            self._save_index_locked()
            return dict(rec)

    # ---------------- 用户与路径 ----------------
    @staticmethod
    def user_key(user: str) -> str:
        return hashlib.sha1(str(user or "").lower().encode("utf-8")).hexdigest()[:12]

    def collection_name(self, user: str) -> str:
        return f"user_books_{self.user_key(user)}"

    def _book_dir(self, record: dict) -> Path:
        return self.books_dir / self.user_key(record["user"]) / record["id"]

    def _original_path(self, record: dict) -> Path:
        return self._book_dir(record) / f"original{record['format']}"

    def _chunks_path(self, record: dict) -> Path:
        return self._book_dir(record) / "chunks.json"

    def _concepts_path(self, record: dict) -> Path:
        return self._book_dir(record) / "concepts.json"

    def _write_concepts(self, record: dict, concepts: list[dict]) -> None:
        path = self._concepts_path(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": CONCEPTS_VERSION, "concepts": concepts}, f, ensure_ascii=False)
        os.replace(tmp, path)

    # ---------------- 列表 / 查询记录 ----------------
    @staticmethod
    def _public(record: dict) -> dict:
        keys = (
            "id", "title", "filename", "format", "size", "status", "progress",
            "chunk_count", "concept_count", "error", "created_at", "updated_at",
        )
        out = {k: record.get(k) for k in keys}
        out["format"] = str(record.get("format") or "").lstrip(".").upper()
        return out

    def list_books(self, user: str) -> list[dict]:
        with self._lock:
            rows = [dict(r) for r in self._books.values() if r.get("user") == user]
        rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
        return [self._public(r) for r in rows]

    def get_book(self, user: str, book_id: str) -> dict:
        with self._lock:
            rec = self._books.get(book_id)
        if not rec:
            raise BookNotFoundError("书籍不存在")
        if rec.get("user") != user:
            raise BookPermissionError("无权访问这本书")
        return self._public(rec)

    def get_book_concepts(self, user: str, book_id: str) -> dict:
        """返回某本书的知识点候选（章节标题 + 高频术语）；旧书首次访问时懒抽取并缓存。"""
        with self._lock:
            rec = self._books.get(book_id)
        if not rec:
            raise BookNotFoundError("书籍不存在")
        if rec.get("user") != user:
            raise BookPermissionError("无权访问这本书")
        title = rec.get("title", "")
        concepts: list[dict] = []
        path = self._concepts_path(rec)
        if rec.get("status") == "ready" and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("version") == CONCEPTS_VERSION:
                    raw = data.get("concepts")
                    if isinstance(raw, list):
                        concepts = raw
            except (OSError, json.JSONDecodeError):
                concepts = []
        if rec.get("status") == "ready" and not concepts:
            payload = self._load_chunks_payload(rec)
            if payload:
                concepts = extract_concepts(payload["chunks"])
                try:
                    self._write_concepts(rec, concepts)
                    self._update_record(book_id, concept_count=len(concepts))
                except OSError as e:
                    logger.warning(f"写入书架知识点失败: {e}")
        return {"book_id": book_id, "title": title, "concepts": concepts}

    def ready_titles(self, user: str, book_ids: list[str] | None = None) -> list[str]:
        ids = set(book_ids or [])
        with self._lock:
            rows = [dict(r) for r in self._books.values()
                    if r.get("user") == user and r.get("status") == "ready"
                    and (not ids or r.get("id") in ids)]
        rows.sort(key=lambda r: r.get("created_at", ""))
        return [r.get("title", "") for r in rows if r.get("title")]

    @staticmethod
    def supported_formats() -> list[str]:
        return sorted({label for label in SUPPORTED_EXTENSIONS.values()})

    # ---------------- 上传 ----------------
    def create_book(
        self,
        user: str,
        filename: str,
        temp_path: str | Path,
        size: int,
        sha256: str = "",
    ) -> dict:
        """登记已落盘的临时上传文件；成功后把它移动到书籍目录。"""
        if not user:
            raise BookPermissionError("请先登录后再上传书籍")
        max_bytes = int(self.cfg.book_max_mb) * 1024 * 1024
        size = int(size or 0)
        if size <= 0:
            raise BookValidationError("文件为空")
        if size > max_bytes:
            raise BookTooLargeError(f"文件超过 {self.cfg.book_max_mb}MB 上限")

        safe_name = os.path.basename(str(filename or "")).replace("\x00", "").strip()[:160]
        if not safe_name:
            safe_name = "book.txt"
        ext = Path(safe_name).suffix.lower()
        if ext == ".doc":
            raise BookValidationError("暂不支持旧版 .doc，请在 Word 中另存为 .docx 后上传")
        if ext not in SUPPORTED_EXTENSIONS:
            raise BookValidationError(
                f"暂不支持 {ext or '该'} 格式，支持: " + "、".join(SUPPORTED_EXTENSIONS)
            )

        source = Path(temp_path)
        if not source.is_file():
            raise BookValidationError("上传文件已失效，请重试")
        if not sha256:
            digest = hashlib.sha256()
            with open(source, "rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
            sha256 = digest.hexdigest()

        with self._lock:
            for rec in self._books.values():
                if rec.get("user") == user and rec.get("sha256") == sha256 and rec.get("status") != "failed":
                    raise BookDuplicateError(self._public(rec))

        book_id = uuid.uuid4().hex[:16]
        title = Path(safe_name).stem.strip() or safe_name
        now = _now()
        record = {
            "id": book_id,
            "user": user,
            "title": title,
            "filename": safe_name,
            "format": ext,
            "size": size,
            "sha256": sha256,
            "status": "pending",
            "progress": 0,
            "chunk_count": 0,
            "error": "",
            "created_at": now,
            "updated_at": now,
        }
        book_dir = self.books_dir / self.user_key(user) / book_id
        book_dir.mkdir(parents=True, exist_ok=True)
        os.replace(source, book_dir / f"original{ext}")

        with self._lock:
            self._books[book_id] = record
            self._save_index_locked()
        logger.info(f"📚 新书上传: {user} / {title} ({size/1024/1024:.1f}MB, {ext})")
        return self._public(record)

    # ---------------- 解析 / 入库 ----------------
    def _parse_progress_cb(self, book_id: str):
        """OCR 页级进度 → 解析阶段 5%~19%，只在整数百分比变化时写索引。"""
        last = -1

        def cb(ratio: float):
            nonlocal last
            pct = 5 + int(14 * max(0.0, min(1.0, float(ratio))))
            if pct == last:
                return
            last = pct
            self._update_record(book_id, progress=pct)

        return cb

    async def ingest(self, book_id: str):
        with self._lock:
            rec = self._books.get(book_id)
            if not rec:
                logger.warning(f"入库失败，书籍不存在: {book_id}")
                return
            if book_id in self._ingesting:
                logger.info(f"书籍已在入库中，跳过重复任务: {book_id}")
                return
            self._ingesting.add(book_id)
            record = dict(rec)

        try:
            self._update_record(book_id, status="parsing", progress=5, error="")
            parsed = await asyncio.to_thread(
                parse_book,
                self._original_path(record),
                record["format"],
                record.get("title", ""),
                ocr_mode=str(self.cfg.book_ocr_mode),
                ocr_dpi=int(self.cfg.book_ocr_dpi),
                ocr_max_pages=int(self.cfg.book_ocr_max_pages),
                progress_cb=self._parse_progress_cb(book_id),
                ocr_cache_path=self._book_dir(record) / "ocr_pages.json",
            )
            chunks = chunk_blocks(
                parsed.blocks,
                chunk_size=int(self.cfg.book_chunk_size),
                overlap=int(self.cfg.book_chunk_overlap),
                max_chunks=max(1, int(self.cfg.book_max_chunks)),
            )
            if not chunks:
                raise BookParseError("没有可用的文字片段")

            payload = {
                "version": 1,
                "title": parsed.title or record.get("title", ""),
                "format": parsed.format,
                "chunks": [asdict(c) for c in chunks],
            }
            chunks_path = self._chunks_path(record)
            chunks_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = chunks_path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, chunks_path)

            self._update_record(
                book_id,
                title=payload["title"] or record.get("title", ""),
                chunk_count=len(chunks),
                status="embedding",
                progress=20,
            )

            # 词法索引（SQLite FTS5）：与向量库独立，写入失败不影响入库主流程
            try:
                await asyncio.to_thread(
                    self._text_index_for(record["user"]).upsert_book,
                    book_id, payload["title"] or record.get("title", ""), payload["chunks"],
                )
            except Exception as e:  # noqa: BLE001
                logger.warning(f"书架词法索引写入失败（忽略）: {e}")

            # 知识点抽取（章节标题 + 高频术语，离线；失败不影响入库）
            try:
                concepts = await asyncio.to_thread(extract_concepts, payload["chunks"])
                await asyncio.to_thread(self._write_concepts, record, concepts)
                self._update_record(book_id, concept_count=len(concepts))
                logger.info(f"🧩 书架知识点抽取: {payload['title']} → {len(concepts)} 个候选")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"书架知识点抽取失败（忽略）: {e}")

            def _delete_existing():
                self._with_retry(
                    lambda: self._ensure_collection(record["user"]).delete(where={"book_id": book_id}),
                    write=True, user=record["user"],
                )

            try:
                await asyncio.to_thread(_delete_existing)
            except Exception:
                pass

            batch_size = max(1, int(self.cfg.book_embed_batch))
            total = len(chunks)
            last_progress = 20
            for start in range(0, total, batch_size):
                batch = chunks[start:start + batch_size]
                texts = [c.text for c in batch]
                metas = [{
                    "book_id": book_id,
                    "title": payload["title"] or record.get("title", ""),
                    "user": record["user"],
                    "chapter": c.chapter or "",
                    "page": int(c.page or 0),
                    "kind": c.kind or "text",
                    "chunk_index": int(c.index),
                    "source": payload["title"] or record.get("title", ""),
                } for c in batch]
                ids = [f"{book_id}:{c.index}" for c in batch]
                vecs = await asyncio.to_thread(embed_local, texts, is_query=False)

                def _add_batch(_ids=ids, _texts=texts, _metas=metas, _vecs=vecs,
                               _user=record["user"]):
                    self._with_retry(
                        lambda: self._ensure_collection(_user).add(
                            ids=_ids, documents=_texts, metadatas=_metas, embeddings=_vecs
                        ),
                        write=True, user=_user,
                    )

                await asyncio.to_thread(_add_batch)
                progress = 20 + int(75 * min(total, start + len(batch)) / max(total, 1))
                # 进度只在整数百分比变化时落盘，避免大书每批都重写 index.json
                if progress != last_progress:
                    self._update_record(book_id, progress=progress)
                    last_progress = progress

            self._update_record(book_id, status="ready", progress=100, error="")
            logger.info(f"✅ 书籍入库完成: {record['user']} / {payload['title']} ({total} 片)")
        except Exception as e:
            message = str(e) if isinstance(e, BookParseError) else f"解析/入库失败: {e}"
            logger.error(f"❌ 书籍入库失败 {book_id}: {message}")
            self._update_record(book_id, status="failed", progress=0, error=message[:500])
        finally:
            with self._lock:
                self._ingesting.discard(book_id)

    # ---------------- Chroma collection ----------------
    def _ensure_collection(self, user: str):
        name = self.collection_name(user)
        model_name, dim = embedding_signature()
        from app.services.vector_service import HNSW_META
        meta = {
            "hnsw:space": "cosine",
            "embedding_model": model_name,
            "embedding_dim": dim,
            "index_version": BOOK_INDEX_VERSION,
            **HNSW_META,
        }
        with self.chroma_lock.write():
            # 每次取当前缓存的最新 client：HNSW reader 失效后 reset 会替换 client
            client = self._get_client()
            cached = self._collections.get(user)
            if cached is not None and cached[0] is client:
                return cached[1]
            try:
                collection = client.get_or_create_collection(name=name, metadata=meta)
            except Exception as e:
                logger.warning(f"书籍向量库打开失败，重建: {e}")
                try:
                    client.delete_collection(name)
                except Exception:
                    pass
                collection = client.get_or_create_collection(name=name, metadata=meta)
                self._collections[user] = (client, collection)
                return collection

            old = collection.metadata or {}
            old_model = str(old.get("embedding_model", ""))
            old_version = str(old.get("index_version", ""))
            try:
                old_dim = int(old.get("embedding_dim") or 0)
            except (TypeError, ValueError):
                old_dim = 0
            if old_model != model_name or old_dim != dim or old_version != BOOK_INDEX_VERSION:
                logger.warning(
                    f"书籍向量库标识不匹配（{old_model or '旧索引'} {old_dim or '?'} 维 / "
                    f"{old_version or '旧版本'}），清空并标记旧书待重建"
                )
                client.delete_collection(name)
                collection = client.get_or_create_collection(name=name, metadata=meta)
                with self._lock:
                    for rec in self._books.values():
                        if rec.get("user") == user and rec.get("status") == "ready":
                            rec["status"] = "needs_reindex"
                            rec["progress"] = 0
                            rec["updated_at"] = _now()
                    self._save_index_locked()
            self._collections[user] = (client, collection)
            return collection

    def _get_client(self):
        """取当前缓存的最新 Chroma client（reset 后旧引用会失效）。"""
        from app.services.vector_service import get_chroma_client
        self.client = get_chroma_client(self.cfg.chroma_dir)
        return self.client

    # ---------------- 检索 ----------------
    @staticmethod
    def _candidate_score(vector_score: float, lexical: float) -> float:
        # 归一化到 0–1，保持与其它知识源（余弦相似度）同一量纲
        return (vector_score + 0.6 * lexical) / 1.6

    @staticmethod
    def _dot(a, b) -> float:
        if a is None or b is None:
            return 0.0
        return sum(x * y for x, y in zip(a, b, strict=False))

    def _fetch_embeddings(self, user: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        """读取 FTS-only 候选的向量，用于给出与向量候选同一量纲的余弦相似度。"""
        if not chunk_ids:
            return {}

        def _do():
            collection = self._cached_collection(user)
            data = collection.get(ids=chunk_ids, include=["embeddings"])
            out: dict[str, list[float]] = {}
            embs = data.get("embeddings")
            ids = data.get("ids") or []
            if embs is None:
                return out
            for cid, emb in zip(ids, embs, strict=False):
                out[str(cid)] = list(emb)
            return out

        try:
            return self._with_retry(_do, user=user)
        except Exception as e:  # noqa: BLE001 — 读不到向量时 FTS 候选按纯词法打分
            logger.warning(f"读取候选向量失败（忽略）: {e}")
            return {}

    async def query(
        self,
        user: str,
        book_ids: list[str],
        query_text: str,
        top_k: int = 5,
    ) -> list[dict]:
        """书架混合检索：向量候选 + FTS5 词法候选 → 统一重排。

        - 向量召回：Chroma top ``max(top_k*6, 40)``，覆盖语义相近的片段；
        - 词法召回：SQLite FTS5（CJK bigram）取 ``max(top_k*3, 20)``，补回专名/术语；
        - FTS-only 候选会补查一次向量余弦，保证公平比较后统一按
          ``(余弦 + 0.6×词法重叠) / 1.6`` 打分（与旧公式一致，便于跨知识源融合）。
        """
        if not user or not book_ids:
            return []
        ids = list(dict.fromkeys(str(b) for b in book_ids if b))
        with self._lock:
            ready = {
                rec["id"] for rec in self._books.values()
                if rec.get("user") == user and rec.get("status") == "ready" and rec.get("id") in ids
            }
        ids = [b for b in ids if b in ready]
        if not ids:
            return []

        started = time.perf_counter()
        timings: dict[str, float] = {}

        t_embed = time.perf_counter()
        try:
            q_vec = await asyncio.to_thread(embed_query, query_text)
        except Exception as e:  # noqa: BLE001 — 向量化失败时仍可只用词法检索
            logger.warning(f"书架查询向量化失败，退回词法检索: {e}")
            q_vec = None
        timings["embed_ms"] = (time.perf_counter() - t_embed) * 1000

        where = {"book_id": ids[0]} if len(ids) == 1 else {"book_id": {"$in": ids}}
        fetch_k = max(int(top_k) * 6, 40)

        try:
            await asyncio.to_thread(self._ensure_collection, user)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"书籍向量库打开失败，仅用词法检索: {e}")

        def _vector_query():
            if q_vec is None:
                return None

            def _do():
                collection = self._cached_collection(user)
                return collection.query(
                    query_embeddings=[q_vec],
                    n_results=fetch_k,
                    where=where,
                    include=["documents", "metadatas", "distances"],
                )

            try:
                return self._with_retry(_do, user=user)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"书籍检索失败（继续用词法结果）: {e}")
                return None

        def _fts_query():
            t_fts = time.perf_counter()
            try:
                idx = self._sync_text_index(user, ids)
                rows = idx.search(query_text, ids, top_k=max(int(top_k) * 3, 20))
            except Exception as e:  # noqa: BLE001
                logger.warning(f"书架词法检索失败（忽略）: {e}")
                rows = []
            timings["fts_ms"] = (time.perf_counter() - t_fts) * 1000
            return rows

        t_search = time.perf_counter()
        result, fts_rows = await asyncio.gather(
            asyncio.to_thread(_vector_query),
            asyncio.to_thread(_fts_query),
        )
        timings["search_ms"] = (time.perf_counter() - t_search) * 1000

        from app.services.graphrag_service import _lexical_score

        t_rerank = time.perf_counter()
        candidates: dict[str, dict] = {}
        if result:
            docs = (result.get("documents") or [[]])[0]
            metas = (result.get("metadatas") or [[]])[0]
            dists = (result.get("distances") or [[]])[0]
            ids_out = (result.get("ids") or [[]])[0]
            for i, doc in enumerate(docs):
                meta = metas[i] if i < len(metas) and metas[i] else {}
                dist = float(dists[i]) if i < len(dists) else 1.0
                cid = str(ids_out[i]) if i < len(ids_out) else ""
                if not cid:
                    continue
                candidates[cid] = {"id": cid, "text": doc or "", "metadata": meta, "distance": dist}

        missing = [row for row in fts_rows if row["chunk_key"] not in candidates]
        if missing:
            emb_map = await asyncio.to_thread(
                self._fetch_embeddings, user, [r["chunk_key"] for r in missing],
            ) if q_vec is not None else {}
            for row in missing:
                key = row["chunk_key"]
                sim = max(0.0, min(1.0, self._dot(q_vec, emb_map.get(key)))) if key in emb_map else 0.0
                candidates[key] = {
                    "id": key,
                    "text": row["text"],
                    "metadata": {
                        "book_id": row["book_id"], "title": row["title"],
                        "chapter": row["chapter"], "page": row["page"],
                        "kind": row["kind"], "chunk_index": row["chunk_index"],
                        "source": row["title"],
                    },
                    "distance": max(0.0, 1.0 - sim),
                }

        out = []
        for cid, c in candidates.items():
            meta = c["metadata"]
            dist = float(c.get("distance", 1.0))
            sim = max(0.0, min(1.0, 1.0 - dist))
            text = c["text"] or ""
            lexical = _lexical_score(query_text, text)
            out.append({
                "id": cid,
                "text": text,
                "metadata": meta,
                "distance": dist,
                "score": self._candidate_score(sim, lexical),
                "vector_score": sim,
                "lexical_score": lexical,
                "source_type": "book",
                "source_name": meta.get("title", "我的书架"),
            })
        out.sort(key=lambda item: -item["score"])
        if out and reranker_enabled():
            cfg = get_settings()
            out = await asyncio.to_thread(
                apply_cross_encoder, query_text, out, [item["score"] for item in out],
                top_n=int(getattr(cfg, "reranker_top_n", 8)),
                weight=float(getattr(cfg, "reranker_weight", 0.7)),
            )
        timings["rerank_ms"] = (time.perf_counter() - t_rerank) * 1000
        retrieval_metrics.record("books", (time.perf_counter() - started) * 1000, stages=timings)
        return out[:max(1, int(top_k))]

    # ---------------- 删除 / 重建 ----------------
    def delete_book(self, user: str, book_id: str) -> None:
        with self._lock:
            rec = self._books.get(book_id)
        if not rec:
            raise BookNotFoundError("书籍不存在")
        if rec.get("user") != user:
            raise BookPermissionError("无权删除这本书")

        try:
            self._with_retry(
                lambda: self._ensure_collection(user).delete(where={"book_id": book_id}),
                write=True, user=user,
            )
        except Exception as e:
            logger.warning(f"删除书籍向量失败（继续删除文件）: {e}")
        try:
            self._text_index_for(user).remove_book(book_id)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"删除书籍词法索引失败（继续）: {e}")
        try:
            shutil.rmtree(self._book_dir(rec), ignore_errors=True)
        except Exception:
            pass
        with self._lock:
            self._books.pop(book_id, None)
            self._save_index_locked()
        logger.info(f"🗑️ 已删除书籍: {user} / {rec.get('title')}")

    async def reindex_book(self, user: str, book_id: str) -> dict:
        with self._lock:
            rec = self._books.get(book_id)
        if not rec:
            raise BookNotFoundError("书籍不存在")
        if rec.get("user") != user:
            raise BookPermissionError("无权重建这本书")
        if rec.get("status") not in ("ready", "needs_reindex", "failed"):
            raise BookValidationError("书籍正在处理中，请稍后再试")
        with self._lock:
            if book_id in self._ingesting:
                raise BookValidationError("书籍正在处理中，请稍后再试")
            self._books[book_id]["status"] = "pending"
            self._books[book_id]["progress"] = 0
            self._books[book_id]["error"] = ""
            self._save_index_locked()
        await self.ingest(book_id)
        return self.get_book(user, book_id)


_book_service: BookService | None = None


def get_book_service() -> BookService:
    global _book_service
    if _book_service is None:
        _book_service = BookService()
    return _book_service


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
