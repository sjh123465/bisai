# -*- coding: utf-8 -*-
"""外部知识源（维基百科）解析、缓存与降级测试；不访问真实网络。"""
import asyncio

from app.services import external_search_service as ext


def test_parse_items_strips_html_and_builds_url():
    payload = {
        "query": {
            "search": [
                {"title": "红黑树", "snippet": '一种<span class="searchmatch">自平衡</span>二叉查找树 &amp; 结构'},
            ]
        }
    }
    items = ext._parse_items(payload, "zh")
    assert len(items) == 1
    assert items[0]["title"] == "红黑树"
    assert "<span" not in items[0]["snippet"]
    assert "&" in items[0]["snippet"]
    assert items[0]["url"].startswith("https://zh.wikipedia.org/wiki/")


def test_search_wikipedia_caches_success(monkeypatch):
    async def fake_fetch(url, params):
        assert "srsearch" in params
        return {"query": {"search": [{"title": "快速排序", "snippet": "<b>分治</b>算法"}]}}

    ext.clear_cache()
    monkeypatch.setattr(ext, "_fetch_json", fake_fetch)
    first = asyncio.run(ext.search_wikipedia("快速排序", limit=3))
    second = asyncio.run(ext.search_wikipedia("快速排序", limit=3))
    assert first["ok"] is True
    assert first["cached"] is False
    assert second["cached"] is True
    assert first["items"][0]["title"] == "快速排序"


def test_search_wikipedia_degrades_without_network(monkeypatch):
    async def fail_fetch(url, params):
        raise RuntimeError("dns blocked")

    ext.clear_cache()
    monkeypatch.setattr(ext, "_fetch_json", fail_fetch)
    result = asyncio.run(ext.search_wikipedia("测试"))
    assert result["ok"] is False
    assert result["items"] == []
    assert "暂不可用" in result["error"]


def test_search_local_refs_matches_keyword():
    ext.clear_cache()
    items = ext.search_local_refs("红黑树为什么是 O(log n)")
    assert items
    assert "红黑树" in items[0]["title"]
    assert items[0]["url"].startswith("https://")


def test_search_external_falls_back_to_local_mirror(monkeypatch):
    async def fail_fetch(url, params):
        raise RuntimeError("blocked")

    ext.clear_cache()
    monkeypatch.setattr(ext, "_fetch_json", fail_fetch)
    result = asyncio.run(ext.search_external("快速排序"))
    assert result["ok"] is True
    assert result["source"] == "local_mirror"
    assert "快速排序" in result["items"][0]["title"]


def test_mcp_search_external_uses_service(monkeypatch):
    from app.mcp import server

    async def fake_search(query, limit=3):
        return {"ok": True, "items": [{"title": "图灵奖", "snippet": "计算机领域奖项", "url": "https://zh.wikipedia.org/wiki/x"}]}

    monkeypatch.setattr(ext, "search_wikipedia", fake_search)
    out = asyncio.run(server._call_tool("search_external", {"query": "图灵奖"}))
    assert "图灵奖" in out
    assert "https://zh.wikipedia.org" in out
