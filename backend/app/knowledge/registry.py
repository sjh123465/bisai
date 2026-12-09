"""知识源注册表 — 新增知识源时只改这里 + 实现 KnowledgeSource。

当前内置：
- major:<id>：四个专业知识库（计算机科学 / 高等数学 / 大学物理 / 经济学）
- books     ：用户上传电子书

未来的 Obsidian/Notion/网页语料等，实现协议后 register_knowledge_source 即可，
Agent / 对话路由 / 前端都不需要改动。
"""
from __future__ import annotations

from typing import Callable

from app.knowledge.base import KnowledgeSource
from app.knowledge.book_source import BookKnowledgeSource
from app.knowledge.major_source import MajorKnowledgeSource
from app.knowledge.majors import DEFAULT_MAJOR_ID, MAJORS, get_major
from app.core.logger import get_logger

logger = get_logger("knowledge")

MAJOR_SOURCE_PREFIX = "major:"
BOOK_SOURCE_ID = "books"
DEFAULT_MAJOR_SOURCE_ID = f"{MAJOR_SOURCE_PREFIX}{DEFAULT_MAJOR_ID}"

# 旧客户端仍可能发送 builtin，统一映射到默认专业
_LEGACY_SOURCES = {"builtin": DEFAULT_MAJOR_SOURCE_ID}


def major_source_id(major_id: str) -> str:
    return f"{MAJOR_SOURCE_PREFIX}{major_id}"


def _build_factories() -> dict[str, Callable[[], KnowledgeSource]]:
    factories: dict[str, Callable[[], KnowledgeSource]] = {
        major_source_id(m.id): (lambda mid=m.id: MajorKnowledgeSource(mid))
        for m in MAJORS.values()
    }
    factories[BOOK_SOURCE_ID] = BookKnowledgeSource
    return factories


_FACTORIES: dict[str, Callable[[], KnowledgeSource]] = _build_factories()
_INSTANCES: dict[str, KnowledgeSource] = {}
_DESCRIPTORS = {
    **{
        major_source_id(m.id): {"id": major_source_id(m.id), "name": m.name, "kind": "major"}
        for m in MAJORS.values()
    },
    BOOK_SOURCE_ID: {"id": BOOK_SOURCE_ID, "name": "我的书架", "kind": "books"},
}


def register_knowledge_source(
    source_id: str,
    factory: Callable[[], KnowledgeSource],
    *,
    name: str,
    kind: str,
) -> None:
    """注册知识源插件（进程内）。"""
    if not source_id or not callable(factory):
        raise ValueError("知识源 id / factory 无效")
    _FACTORIES[source_id] = factory
    _DESCRIPTORS[source_id] = {"id": source_id, "name": name, "kind": kind}
    _INSTANCES.pop(source_id, None)
    logger.info(f"🔌 已注册知识源: {source_id} ({name})")


def get_knowledge_source(source_id: str) -> KnowledgeSource | None:
    if source_id not in _FACTORIES:
        return None
    if source_id not in _INSTANCES:
        _INSTANCES[source_id] = _FACTORIES[source_id]()
    return _INSTANCES[source_id]


def list_knowledge_sources() -> list[dict]:
    return [dict(_DESCRIPTORS[sid]) for sid in _FACTORIES]


def source_label(source_id: str) -> str | None:
    descriptor = _DESCRIPTORS.get(source_id)
    return descriptor["name"] if descriptor else None


def resolve_source_ids(
    majors: list[str] | None = None,
    knowledge_sources: list[str] | None = None,
) -> list[str]:
    """把「专业 ID 列表 + 旧知识源 ID」解析为可用知识源 ID。

    专业支持 ID 或中文名；未知值忽略。最终为空时回退到默认专业，
    保证任何请求都有可检索的知识范围。
    """
    ids: list[str] = []
    for raw in majors or []:
        major = get_major(raw)
        if major:
            ids.append(major_source_id(major.id))
    for raw in knowledge_sources or []:
        sid = _LEGACY_SOURCES.get(str(raw), str(raw))
        if sid in _FACTORIES:
            ids.append(sid)
    if not ids:
        ids.append(DEFAULT_MAJOR_SOURCE_ID)
    return list(dict.fromkeys(ids))
