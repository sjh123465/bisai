"""内置专业知识库注册表。

每个专业一个数据模块，暴露统一的四个常量：
- ``ID`` / ``NAME``：专业标识与展示名（界面、检索来源一律用展示名）
- ``NODES``：``(node_id, name, category, description)`` 四元组
- ``EDGES``：``(source_id, target_id, relation)``
- ``ALIASES``：``node_id -> [别名]``
- ``VECTOR_DOCS``：``{id, text, metadata}``，metadata.chapter 指向节点 ID
"""
from __future__ import annotations

from dataclasses import dataclass

from app.knowledge.majors import computer_science, economics, mathematics, physics


@dataclass(frozen=True)
class Major:
    id: str
    name: str
    nodes: list
    edges: list
    aliases: dict
    vector_docs: list
    obsolete: tuple = ()


DEFAULT_MAJOR_ID = computer_science.ID

MAJORS: dict[str, Major] = {
    m.ID: Major(
        id=m.ID,
        name=m.NAME,
        nodes=m.NODES,
        edges=m.EDGES,
        aliases=m.ALIASES,
        vector_docs=m.VECTOR_DOCS,
        obsolete=getattr(m, "OBSOLETE", ()),
    )
    for m in (computer_science, mathematics, physics, economics)
}

# 中文专业名 / 常见写法 → 专业 ID
_ALIASES = {
    "计算机": computer_science.ID,
    "计算机科学": computer_science.ID,
    "cs": computer_science.ID,
    "高数": mathematics.ID,
    "高等数学": mathematics.ID,
    "数学": mathematics.ID,
    "大学物理": physics.ID,
    "物理": physics.ID,
    "经济学": economics.ID,
    "经济": economics.ID,
}


def get_major(major_id: str | None) -> Major | None:
    """按 ID 或常见中文名取专业；未知返回 None。"""
    key = str(major_id or "").strip().lower()
    if not key:
        return None
    if key in MAJORS:
        return MAJORS[key]
    mapped = _ALIASES.get(key)
    return MAJORS.get(mapped) if mapped else None


def normalize_major_id(major_id: str | None) -> str | None:
    major = get_major(major_id)
    return major.id if major else None


def list_majors() -> list[dict]:
    """供 API / 前端选择器使用的专业摘要。"""
    return [
        {
            "id": m.id,
            "name": m.name,
            "nodes": len(m.nodes),
            "edges": len(m.edges),
            "documents": len(m.vector_docs),
        }
        for m in MAJORS.values()
    ]
