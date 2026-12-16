"""专业知识源 — 每个专业一个 GraphRAG 实例，来源标签使用专业名。"""
from __future__ import annotations

from typing import Optional

from app.knowledge.base import KnowledgeChunk, KnowledgeResult
from app.knowledge.majors import get_major


class MajorKnowledgeSource:
    kind = "major"

    def __init__(self, major_id: str):
        # 延迟导入：graphrag_service 会经 graph_service → knowledge.registry 反向依赖本模块，
        # 在模块顶层导入会形成循环（先 import graphrag_service 的脚本会直接 ImportError）
        from app.services.graphrag_service import get_graphrag

        major = get_major(major_id)
        if major is None:
            raise ValueError(f"未知专业: {major_id}")
        self.major_id = major.id
        self.id = f"major:{major.id}"
        self.name = major.name
        self.graphrag = get_graphrag(major.id)

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        config=None,
        user_id: Optional[str] = None,
        book_ids: Optional[list[str]] = None,
    ) -> KnowledgeResult:
        data = await self.graphrag.retrieve(query, vector_top_k=top_k, config=config)
        chunks = []
        for item in data.get("vector_chunks", []):
            meta = item.get("metadata") or {}
            chunks.append(KnowledgeChunk(
                text=item.get("text", ""),
                score=1.0 - float(item.get("distance", 1.0)),
                source_type="major",
                source_name=self.name,
                metadata=meta,
                chunk_id=str(item.get("id") or ""),
            ))
        return KnowledgeResult(
            chunks=chunks,
            graph_nodes=data.get("graph_nodes", []),
            graph_upstream=data.get("graph_upstream", {}),
            graph_downstream=data.get("graph_downstream", {}),
        )
