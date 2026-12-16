"""向量检索服务 — ChromaDB + FastEmbed bge-small-zh-v1.5（512 维）

ChromaDB 固定用 bge-small 512 维向量，保证维度稳定、无需 Key。
Reranker 阶段的 embedding-3 增强在 graphrag_service 中处理。
"""
import os
from typing import Optional

import chromadb
from app.core.config import get_settings
from app.core.logger import get_logger
from app.services.embedding_service import embed_local, embedding_signature

# 注意：不要在模块顶层 import app.knowledge.majors。
# knowledge 包会加载 registry → major_source → graphrag_service → 本模块，
# 在「先 import vector_service」的场景下会形成循环引用并报 ImportError。
# 专业校验改为在 __init__ 内延迟导入。

logger = get_logger("vector")

# 索引结构版本：模型/归一化策略变化时用于触发重建
INDEX_VERSION = "bge512-v3"


_clients: dict = {}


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
    chroma_path = os.path.abspath(path or get_settings().chroma_dir)
    client = _clients.get(chroma_path)
    if client is None:
        os.makedirs(chroma_path, exist_ok=True)
        client = chromadb.PersistentClient(path=chroma_path)
        _clients[chroma_path] = client
    return client


class VectorStore:
    def __init__(self, major_id: str = "cs"):
        if major_id not in _major_ids():
            raise ValueError(f"未知专业: {major_id}")
        self.cfg = get_settings()
        self.major_id = major_id
        self.collection_name = f"major_{major_id}"
        self.client = get_chroma_client()
        model_name, dim = embedding_signature()
        self._meta = {
            "hnsw:space": "cosine",
            "embedding_model": model_name,
            "embedding_dim": dim,
            "index_version": INDEX_VERSION,
        }
        self.collection = self._open_collection(model_name, dim)
        logger.info(
            f"📚 [{major_id}] ChromaDB 集合加载: "
            f"{self.collection.count()} 条文档（{model_name} {dim} 维）"
        )

    def _open_collection(self, model_name: str, dim: int):
        """打开现有集合；模型/维度/索引版本不匹配时自动清空重建。"""
        name = self.collection_name
        try:
            collection = self.client.get_or_create_collection(
                name=name, metadata=self._meta,
            )
        except Exception as e:
            logger.warning(f"向量库打开失败，尝试重建: {e}")
            try:
                self.client.delete_collection(name)
            except Exception:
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

    async def add_document(self, doc_id: str, text: str, metadata: Optional[dict] = None):
        embeddings = embed_local([text], is_query=False)
        meta = metadata or {}
        meta["chunk_id"] = doc_id
        self.collection.add(
            ids=[doc_id], documents=[text], metadatas=[meta], embeddings=embeddings,
        )

    async def add_documents(self, docs: list[dict]):
        if not docs:
            return
        texts = [d["text"] for d in docs]
        embeddings = embed_local(texts, is_query=False)
        ids = [d["id"] for d in docs]
        metadatas = [d.get("metadata", {}) for d in docs]
        for m in metadatas:
            m.setdefault("chunk_id", "")
        self.collection.add(
            ids=ids, documents=texts, metadatas=metadatas, embeddings=embeddings,
        )
        logger.info(f"📥 批量添加 {len(docs)} 条文档（bge-small）")

    async def query(self, query_text: str, top_k: int = 5) -> list[dict]:
        embeddings = embed_local([query_text], is_query=True)
        try:
            total = self.collection.count()
            if total == 0:
                return []
            results = self.collection.query(
                query_embeddings=embeddings,
                n_results=min(top_k, total),
                include=["documents", "metadatas", "distances"],
            )
        except Exception as e:
            # 集合句柄可能因重建/并发写入失效：重新打开一次再试，
            # 避免一次瞬时错误直接让回答丢掉全部检索来源
            logger.warning(f"向量检索失败，尝试重新打开集合: {e}")
            try:
                self.collection = self.client.get_collection(self.collection_name)
                total = self.collection.count()
                if total == 0:
                    return []
                results = self.collection.query(
                    query_embeddings=embeddings,
                    n_results=min(top_k, total),
                    include=["documents", "metadatas", "distances"],
                )
            except Exception as retry_err:
                logger.error(f"向量检索失败（需要重建 data/chroma）: {retry_err}")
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
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name, metadata=self._meta,
        )
        logger.info(f"🗑️ [{self.major_id}] 向量库已清空")

    def count(self) -> int:
        return self.collection.count()


_vectors: dict[str, VectorStore] = {}


def get_vector(major_id: str = "cs") -> VectorStore:
    """按专业取向量库实例；缺省为计算机科学。"""
    if major_id not in _vectors:
        _vectors[major_id] = VectorStore(major_id)
    return _vectors[major_id]
