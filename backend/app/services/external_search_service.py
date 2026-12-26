# -*- coding: utf-8 -*-
"""外部知识源：中文/英文维基百科搜索（MCP 与 Agent 共用）

设计约束：
- 只查询维基百科官方 API，不接受任意 URL，避免 SSRF；
- 6 秒超时，失败返回明确错误，由 Agent 决定是否继续用内置知识库回答；
- 结果做 5 分钟内存缓存，减少重复请求；
- 只发送用户问题文本，不发送账号、Key 或本地学情。
"""
from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from app.core.logger import get_logger

logger = get_logger("external_search")

_ALLOWED_LANGS = {"zh", "en"}
_TAG_RE = re.compile(r"<[^>]+>")
_CACHE_TTL = 300
_cache: dict[tuple[str, str, int], tuple[float, list[dict]]] = {}
# 离线镜像属于仓库自带的静态内容，放在包内随 Git 分发（backend/data/ 是运行时数据，不入库）
_LOCAL_FILE = Path(__file__).resolve().parents[1] / "knowledge" / "external_refs.json"
_local_refs: list[dict] | None = None


def _clean_snippet(value: str) -> str:
    """维基百科搜索片段带 <span class="searchmatch">，去掉标签并解码实体。"""
    text = _TAG_RE.sub("", str(value or ""))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_items(payload: dict, lang: str) -> list[dict]:
    query = payload.get("query") if isinstance(payload, dict) else None
    rows = (query or {}).get("search") if isinstance(query, dict) else None
    if not isinstance(rows, list):
        return []
    items: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        items.append({
            "title": title,
            "snippet": _clean_snippet(row.get("snippet") or ""),
            "url": f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
        })
    return items


async def _fetch_json(url: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
        resp = await client.get(url, params=params, headers={
            "User-Agent": "CodeMentor/3.1 (education demo; contact: local)",
            "Accept": "application/json",
        })
        resp.raise_for_status()
        return resp.json()


async def search_wikipedia(query: str, limit: int = 3, lang: str = "zh") -> dict:
    """查询维基百科，返回 {ok, items, error?, cached?}；失败不抛异常。"""
    query = re.sub(r"\s+", " ", str(query or "")).strip()
    if not query:
        return {"ok": False, "items": [], "error": "查询词为空"}
    if len(query) > 80:
        query = query[:80]
    if lang not in _ALLOWED_LANGS:
        lang = "zh"
    limit = max(1, min(5, int(limit or 3)))

    key = (lang, query.lower(), limit)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < _CACHE_TTL:
        return {"ok": True, "items": hit[1], "source": "wikipedia", "cached": True}

    url = f"https://{lang}.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": limit,
        "format": "json",
        "utf8": 1,
        "origin": "*",
    }
    try:
        payload = await _fetch_json(url, params)
        items = _parse_items(payload, lang)
        if not items:
            return {"ok": True, "items": [], "source": "wikipedia", "cached": False}
        _cache[key] = (time.monotonic(), items)
        return {"ok": True, "items": items, "source": "wikipedia", "cached": False}
    except Exception as exc:  # 网络不可用时不阻断主回答
        logger.warning(f"维基百科检索失败: {exc}")
        return {"ok": False, "items": [], "error": f"外部检索暂不可用（{type(exc).__name__}）"}


def _load_local_refs() -> list[dict]:
    global _local_refs
    if _local_refs is not None:
        return _local_refs
    try:
        data = json.loads(_LOCAL_FILE.read_text(encoding="utf-8"))
        _local_refs = [row for row in data if isinstance(row, dict) and row.get("title")]
    except (OSError, json.JSONDecodeError):
        _local_refs = []
    return _local_refs


def _bigrams(text: str) -> set[str]:
    clean = re.sub(r"\s+", "", str(text or "").lower())
    return {clean[i:i + 2] for i in range(max(0, len(clean) - 1))} if len(clean) > 1 else {clean}


def search_local_refs(query: str, limit: int = 3) -> list[dict]:
    """离线镜像：按关键词与字符二元组匹配公开文档链接，保证断网演示可用。"""
    q = str(query or "").strip().lower()
    if not q:
        return []
    q_grams = _bigrams(q)
    scored: list[tuple[float, dict]] = []
    for ref in _load_local_refs():
        keywords = [str(k).lower() for k in ref.get("keywords") or []]
        hit_score = sum(3.0 for kw in keywords if kw and kw in q)
        text = f"{ref.get('title', '')} {ref.get('snippet', '')}"
        overlap = len(q_grams & _bigrams(text))
        if hit_score <= 0 and overlap < 2:
            continue
        scored.append((hit_score + overlap * 0.1, {
            "title": ref.get("title", ""),
            "snippet": ref.get("snippet", ""),
            "url": ref.get("url", ""),
        }))
    scored.sort(key=lambda item: -item[0])
    return [item for _, item in scored[:max(1, min(5, int(limit or 3)))]]


async def search_external(query: str, limit: int = 3) -> dict:
    """外部检索入口：优先维基百科，失败时回退到本地公开文档镜像。"""
    wiki = await search_wikipedia(query, limit=limit)
    if wiki.get("ok") and wiki.get("items"):
        return {**wiki, "source": "wikipedia", "provider": "维基百科"}
    local = search_local_refs(query, limit=limit)
    if local:
        return {
            "ok": True,
            "items": local,
            "source": "local_mirror",
            "provider": "本地公开文档镜像",
            "cached": True,
            "note": "外部站点暂不可用，已回退到本地镜像",
        }
    return {
        "ok": False,
        "items": [],
        "error": wiki.get("error") or "未找到相关外部条目",
    }


def format_items(items: list[dict], limit: int = 3) -> str:
    lines = []
    for item in items[:limit]:
        snippet = item.get("snippet") or "（无摘要）"
        lines.append(f"- {item.get('title')}：{snippet}\n  链接：{item.get('url')}")
    return "\n".join(lines)


def clear_cache() -> None:
    """测试与运维使用：清空外部检索缓存。"""
    _cache.clear()
