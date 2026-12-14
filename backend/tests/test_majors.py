"""多专业知识库测试：规模约束、图谱隔离、API 参数与多选检索。"""
import asyncio

import pytest

from app.knowledge.majors import MAJORS
from app.knowledge.registry import DEFAULT_MAJOR_SOURCE_ID, resolve_source_ids
from app.knowledge.router import get_knowledge_router


def _ids(major):
    return [n[0] for n in major.nodes]


def test_each_major_has_50_to_80_nodes_and_consistent_references():
    assert set(MAJORS) == {"cs", "math", "physics", "econ"}
    for major in MAJORS.values():
        ids = _ids(major)
        assert 50 <= len(ids) <= 80, (major.id, len(ids))
        assert len(ids) == len(set(ids)), f"{major.id} 存在重复节点"
        for src, tgt, _ in major.edges:
            assert src in ids and tgt in ids, (major.id, src, tgt)
        for nid in major.aliases:
            assert nid in ids, (major.id, nid)
        for doc in major.vector_docs:
            assert doc["metadata"]["chapter"] in ids, (major.id, doc["id"])


def test_majors_endpoint_lists_four_majors(client):
    data = client.get("/api/knowledge/majors").json()
    assert {m["id"] for m in data["majors"]} == {"cs", "math", "physics", "econ"}
    assert all(50 <= m["nodes"] <= 80 for m in data["majors"])


def test_graphs_are_isolated_per_major(client):
    cs = client.get("/api/knowledge/graph").json()
    math = client.get("/api/knowledge/graph?major=math").json()
    cs_ids = {n["id"] for n in cs["nodes"]}
    math_ids = {n["id"] for n in math["nodes"]}
    assert "red_black_tree" in cs_ids
    assert "lagrange_mvt" in math_ids
    assert not cs_ids & math_ids


def test_search_is_scoped_to_selected_major(client):
    math_ids = [n["id"] for n in client.get(
        "/api/knowledge/search?query=拉格朗日中值定理&major=math").json()]
    assert math_ids[0] == "lagrange_mvt"

    cs_ids = [n["id"] for n in client.get(
        "/api/knowledge/search?query=拉格朗日中值定理&major=cs").json()]
    assert "lagrange_mvt" not in cs_ids


def test_unknown_major_returns_404(client):
    assert client.get("/api/knowledge/graph?major=unknown").status_code == 404
    assert client.get("/api/knowledge/search?query=x&major=unknown").status_code == 404


def test_source_resolution_supports_names_and_legacy_ids():
    assert resolve_source_ids(["高等数学"], None) == ["major:math"]
    assert resolve_source_ids(None, ["builtin"]) == [DEFAULT_MAJOR_SOURCE_ID]
    assert resolve_source_ids(["math", "physics"], ["books"]) == ["major:math", "major:physics", "books"]
    # 显式不选专业时只保留书架，不回退到默认专业
    assert resolve_source_ids([], ["books"]) == ["books"]


def test_router_defaults_to_computer_science():
    result = asyncio.run(get_knowledge_router().retrieve("红黑树", top_k=2))
    assert result.graph_nodes
    assert all(c.source_name == "计算机科学" for c in result.chunks)


def test_router_merges_multiple_majors(client):
    router = get_knowledge_router()
    result = asyncio.run(router.retrieve(
        "拉格朗日中值定理与光电效应", source_ids=["major:math", "major:physics"], top_k=3,
    ))
    assert {"高等数学", "大学物理"} <= {c.source_name for c in result.chunks}
    text = router.format_for_llm(result)
    assert "高等数学知识片段" in text and "大学物理知识片段" in text


def test_source_summary_uses_major_names():
    text = get_knowledge_router().source_summary(["major:math", "major:physics"])
    assert "高等数学" in text and "大学物理" in text


def test_graph_write_requires_teacher(client, student_headers, teacher_headers):
    payload = {"node_id": "tmp_auth_node", "name": "权限测试节点", "major": "cs"}
    assert client.post("/api/knowledge/nodes", json=payload).status_code == 401
    assert client.post(
        "/api/knowledge/nodes", json=payload, headers=student_headers,
    ).status_code == 403
    ok = client.post("/api/knowledge/nodes", json=payload, headers=teacher_headers)
    assert ok.status_code == 200
    assert ok.json()["major"] == "cs"


def test_graph_edge_write_requires_teacher_and_takes_effect(
    client, student_headers, teacher_headers,
):
    payload = {
        "source": "array", "target": "linked_list",
        "relation": "similar", "major": "cs",
    }
    assert client.post("/api/knowledge/edges", json=payload).status_code == 401
    assert client.post(
        "/api/knowledge/edges", json=payload, headers=student_headers,
    ).status_code == 403

    ok = client.post("/api/knowledge/edges", json=payload, headers=teacher_headers)
    assert ok.status_code == 200

    detail = client.get("/api/knowledge/node/array?major=cs").json()
    assert "linked_list" in {n["id"] for n in detail["downstream"]}


def test_graph_write_rejects_unknown_major_with_teacher(client, teacher_headers):
    resp = client.post(
        "/api/knowledge/nodes",
        json={"node_id": "x", "name": "x", "major": "../escape"},
        headers=teacher_headers,
    )
    assert resp.status_code == 404


def test_graph_reads_remain_public(client):
    assert client.get("/api/knowledge/majors").status_code == 200
    assert client.get("/api/knowledge/graph").status_code == 200
    assert client.get("/api/knowledge/node/array?major=cs").status_code == 200


def test_graph_etag_supports_conditional_request(client):
    first = client.get("/api/knowledge/graph?major=math")
    assert first.status_code == 200
    etag = first.headers.get("etag")
    assert etag

    none_if_match = client.get(
        "/api/knowledge/graph?major=math", headers={"If-None-Match": etag},
    )
    assert none_if_match.status_code == 304


def test_chat_stream_emits_sources_event(client, monkeypatch):
    from app.agents.agent_service import SOURCES_SENTINEL
    from app.routers import chat as chat_module

    class _FakeAgent:
        async def chat_stream(self, message, code, history, profile, mode="direct", hint_level=1):
            yield SOURCES_SENTINEL + '{"items":[{"name":"高等数学","source":"第3章","type":"major"}]}'
            yield "答案"

    monkeypatch.setattr(chat_module, "get_agent", lambda *a, **k: _FakeAgent())
    with client.stream(
        "POST", "/api/chat/stream",
        json={"message": "什么是拉格朗日中值定理", "majors": ["math"]},
        headers={"X-LLM-Key": "sk-test-12345678", "X-LLM-Provider": "deepseek"},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert '"type": "sources"' in body
    assert "高等数学" in body


def test_knowledge_openapi_declares_response_models(client):
    schema = client.get("/openapi.json").json()
    assert "MajorInfo" in schema["components"]["schemas"]
    assert "GraphStats" in schema["components"]["schemas"]
    assert "GraphPayload" in schema["components"]["schemas"]


def test_service_layer_rejects_unknown_major():
    from app.services.graph_service import get_graph
    from app.services.vector_service import VectorStore

    with pytest.raises(ValueError):
        get_graph("../escape")
    with pytest.raises(ValueError):
        VectorStore("../escape")


def test_agent_service_resolves_multi_major_scope():
    from app.agents.agent_service import AgentService
    from app.core.llm_config import LLMConfig

    cfg = LLMConfig(
        provider="deepseek",
        api_key="sk-test-12345678",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
    )
    agent = AgentService(cfg, majors=["math", "高等数学", "physics"])
    assert agent.majors == ["math", "physics"]
    assert agent.knowledge_sources == ["major:math", "major:physics"]
    assert agent.primary_major == "math"
    assert agent.graph.major_id == "math"


def test_eval_ablation_endpoint(client):
    """/eval/ablation 无论是否跑过评测都要可安全访问。"""
    resp = client.get("/api/knowledge/eval/ablation")
    assert resp.status_code == 200
    data = resp.json()
    assert "available" in data
    if data.get("available"):
        modes = data.get("modes") or {}
        assert modes
        for mode in modes.values():
            assert 0.0 <= float(mode["recall_at_5"]) <= 1.0
            assert 0.0 <= float(mode["mrr"]) <= 1.0
            assert mode["total"] > 0


def test_chat_quick_passes_majors_to_agent(client, monkeypatch):
    from app.routers import chat as chat_module

    captured = {}

    class _FakeAgent:
        async def quick_answer(self, message):
            captured["message"] = message
            return "ok"

    def _fake_get_agent(config, user_id=None, majors=None,
                        knowledge_sources=None, book_ids=None):
        captured.update(
            majors=majors,
            knowledge_sources=knowledge_sources,
            book_ids=book_ids,
        )
        return _FakeAgent()

    monkeypatch.setattr(chat_module, "get_agent", _fake_get_agent)
    resp = client.post(
        "/api/chat/quick",
        json={
            "message": "什么是拉格朗日中值定理",
            "majors": ["math", "physics"],
            "knowledge_sources": ["books"],
            "book_ids": ["book-1"],
        },
        headers={"X-LLM-Key": "sk-test-12345678", "X-LLM-Provider": "deepseek"},
    )
    assert resp.status_code == 200
    assert resp.json()["answer"] == "ok"
    assert captured["majors"] == ["math", "physics"]
    assert captured["knowledge_sources"] == ["books"]
    assert captured["book_ids"] == ["book-1"]
    assert captured["message"] == "什么是拉格朗日中值定理"
