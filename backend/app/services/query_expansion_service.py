"""查询扩展（Query Expansion）— 用用户自带 Key 的小 LLM 调用改写检索式，多路检索 RRF 融合。

动机：
- 学生提问是口语化长问句（「快速排序最坏情况为什么是 O(n^2)」），教材/图谱术语更短更规范；
- 用一次很小的 LLM 调用生成 2–3 条检索式（同义改写 / 关键术语 / 英文缩写），与原问句并行检索，
  按 RRF（Reciprocal Rank Fusion）融合，长问句、同义问法更容易命中；
- 所有检索仍走同一套 KnowledgeRouter / GraphRAG / 书架，融合只做排序合并，不引入外部服务。

工程约束：
- 使用请求携带的用户 LLM Key（与对话同一个 LLMService），不额外保存任何 Key；
- 超时（默认 4s）、解析失败、无 Key、关闭开关 → 回退为 [原问句]，调用方无感知；
- 结果按问句做 30 分钟进程内缓存（LRU 256），同一问句不重复消耗 token；
- 过短的问题（< 6 字）不做扩展，避免无意义的 token 消耗。
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from collections import OrderedDict
from typing import Optional

from app.core.logger import get_logger
from app.knowledge.base import KnowledgeChunk, KnowledgeResult

logger = get_logger("query_expansion")

_EXPANSION_CACHE_MAX = 256
_EXPANSION_TTL_SECONDS = 1800.0
_cache: "OrderedDict[str, tuple[float, list[str]]]" = OrderedDict()

_SYSTEM_PROMPT = (
    "你是检索查询改写器。把学生的问题改写成 2-3 条适合在教材/知识库中检索的短查询，"
    "分别覆盖：同义改写、关键术语（中文学术用语）、可能的英文缩写或别名。\n"
    "要求：每条不超过 24 个字；不要包含解释；不要重复原问题；"
    "只输出一个 JSON 字符串数组，例如 [\"查询1\", \"查询2\"]。"
)


def _normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def clear_expansion_cache() -> None:
    """测试 / 运维用：清空查询扩展缓存。"""
    _cache.clear()


def expansion_cache_stats() -> dict:
    return {"size": len(_cache), "max": _EXPANSION_CACHE_MAX, "ttl_seconds": _EXPANSION_TTL_SECONDS}


def _parse_queries(raw: str, original: str, max_queries: int = 3) -> list[str]:
    """从 LLM 输出里稳健地抽出改写查询列表（容忍 ```json 代码块与噪声）。"""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    data = None
    try:
        data = json.loads(text)
    except Exception:  # noqa: BLE001 — 尝试从文本中截取第一个 JSON 数组
        m = re.search(r"\[.*\]", text, flags=re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
            except Exception:  # noqa: BLE001
                data = None
    if isinstance(data, dict):
        data = data.get("queries") or []
    if not isinstance(data, list):
        return []
    orig = original.lower()
    out: list[str] = []
    for item in data:
        if isinstance(item, dict):
            item = item.get("query") or ""
        if not isinstance(item, str):
            continue
        query = _normalize_query(item)
        if not query or len(query) > 60 or query.lower() == orig or query in out:
            continue
        out.append(query)
        if len(out) >= max_queries:
            break
    return out


async def expand_queries(
    llm,
    question: str,
    *,
    max_queries: int = 3,
    timeout: float = 4.0,
    use_cache: bool = True,
) -> list[str]:
    """返回 [原问句, 改写查询...]；无法扩展时只返回 [原问句]。"""
    original = _normalize_query(question)
    if not original:
        return []
    if len(original) < 6 or llm is None:
        return [original]
    key = original.lower()
    now = time.monotonic()
    if use_cache:
        hit = _cache.get(key)
        if hit is not None and now - hit[0] < _EXPANSION_TTL_SECONDS:
            _cache.move_to_end(key)
            return [original] + list(hit[1])
    try:
        resp = await asyncio.wait_for(
            llm.chat(
                [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": f"学生问题：{original}"},
                ],
                temperature=0.2,
                max_tokens=200,
            ),
            timeout=float(timeout),
        )
        content = str(resp["choices"][0]["message"]["content"] or "")
    except Exception as e:  # noqa: BLE001 — 超时 / 解析失败 / 网络错误都回退原查询
        logger.info(f"查询扩展失败，回退原查询: {type(e).__name__}: {e}")
        return [original]
    extras = _parse_queries(content, original, max_queries=max_queries)
    if extras and use_cache:
        _cache[key] = (now, extras)
        _cache.move_to_end(key)
        while len(_cache) > _EXPANSION_CACHE_MAX:
            _cache.popitem(last=False)
    if extras:
        logger.info(f"查询扩展: {original!r} → +{[q for q in extras]}")
    return [original] + extras


def _chunk_key(chunk: KnowledgeChunk) -> str:
    if chunk.chunk_id:
        return f"{chunk.source_type}:{chunk.chunk_id}"
    return f"{chunk.source_type}:{chunk.text[:80]}"


def fuse_results(results: list[Optional[KnowledgeResult]], *, top_k: int = 5, k: int = 60) -> KnowledgeResult:
    """RRF 融合多路检索结果（results[0] 为原问句的结果，权重相同）。

    - 文本块：``score = Σ 1/(k + rank)``，按 RRF 分降序去重合并；
    - 图谱节点 / 前置后继：保持首次出现的顺序去重合并；
    - 返回新的 KnowledgeResult（不修改入参）。
    """
    merged = KnowledgeResult()
    seen_nodes: set[str] = set()
    chunk_scores: dict[str, float] = {}
    chunk_items: dict[str, KnowledgeChunk] = {}
    chunk_order: dict[str, int] = {}
    seq = 0
    for result in results:
        if result is None:
            continue
        for node in result.graph_nodes or []:
            nid = str(node.get("id", ""))
            if nid and nid not in seen_nodes:
                seen_nodes.add(nid)
                merged.graph_nodes.append(node)
        merged.graph_upstream.update(result.graph_upstream or {})
        merged.graph_downstream.update(result.graph_downstream or {})
        for rank, chunk in enumerate(result.chunks or []):
            key = _chunk_key(chunk)
            chunk_scores[key] = chunk_scores.get(key, 0.0) + 1.0 / (k + rank + 1)
            if key not in chunk_items:
                chunk_items[key] = chunk
                chunk_order[key] = seq
                seq += 1
    ranked_keys = sorted(chunk_scores, key=lambda key: (-chunk_scores[key], chunk_order[key]))
    limit = max(1, int(top_k) * 2)
    for key in ranked_keys[:limit]:
        base = chunk_items[key]
        merged.chunks.append(KnowledgeChunk(
            text=base.text,
            score=round(chunk_scores[key], 6),
            source_type=base.source_type,
            source_name=base.source_name,
            metadata=base.metadata,
            chunk_id=base.chunk_id,
        ))
    return merged
