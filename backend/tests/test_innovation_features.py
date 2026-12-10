"""创新性增强：引用校验与知识缺口诊断的单元测试。"""
from app.routers.chat import _citation_meta


class _GapGraphStub:
    major_id = "math"

    def get_upstream(self, _cid):
        return [{"id": "function_limit", "name": "函数极限"}]


def test_citation_meta_detects_markers_and_graph_links():
    meta = _citation_meta("见 [片段1] 与 [数组](graph:array)。", [{"name": "知识库"}])
    assert meta["markers"] == 1
    assert meta["graph_links"] == 1
    assert meta["grounded"] is True

    empty = _citation_meta("这段回答没有任何标注。", [{"name": "知识库"}])
    assert empty["grounded"] is False

    # 超出实际来源编号的标注不算有效引用，避免模型编造来源
    out_of_range = _citation_meta("见 [片段9]。", [{"name": "知识库"}])
    assert out_of_range["markers"] == 0
    assert out_of_range["invalid_markers"] == 1
    assert out_of_range["grounded"] is False


def test_knowledge_gaps_endpoint_marks_missing_prerequisite(client, monkeypatch):
    def fake_find(concept_id, _majors=None):
        return _GapGraphStub(), {"id": concept_id, "name": "导数定义"}

    monkeypatch.setattr("app.routers.knowledge._find_node_any", fake_find)
    r = client.post(
        "/api/knowledge/gaps",
        json={
            "concepts": ["derivative_definition"],
            "mastery": {"derivative_definition": 0.3},
            "majors": ["math"],
        },
    )
    assert r.status_code == 200, r.text
    gap = r.json()["gaps"][0]
    assert gap["concept_name"] == "导数定义"
    assert gap["major"] == "math"
    assert gap["prerequisites"][0]["concept_id"] == "function_limit"
    assert gap["prerequisites"][0]["missing"] is True


def test_knowledge_gaps_skips_unknown_concept(client, monkeypatch):
    monkeypatch.setattr(
        "app.routers.knowledge._find_node_any", lambda _cid, _majors=None: (None, None)
    )
    r = client.post("/api/knowledge/gaps", json={"concepts": ["not-exist"]})
    assert r.status_code == 200
    assert r.json()["gaps"] == []
