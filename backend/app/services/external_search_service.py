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
import re
import time
from urllib.parse import quote

import httpx

from app.core.logger import get_logger

logger = get_logger("external_search")

_ALLOWED_LANGS = {"zh", "en"}
_TAG_RE = re.compile(r"<[^>]+>")
_CACHE_TTL = 300
_cache: dict[tuple[str, str, int], tuple[float, list[dict]]] = {}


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


def format_items(items: list[dict], limit: int = 3) -> str:
    lines = []
    for item in items[:limit]:
        snippet = item.get("snippet") or "（无摘要）"
        lines.append(f"- {item.get('title')}：{snippet}\n  链接：{item.get('url')}")
    return "\n".join(lines)


def clear_cache() -> None:
    """测试与运维使用：清空外部检索缓存。"""
    _cache.clear()
