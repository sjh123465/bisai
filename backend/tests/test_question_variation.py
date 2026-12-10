"""出题变体：同一知识点重复出题时，Prompt 必须换角度并携带最近题干去重。"""
import asyncio
import json

import pytest

from app.core.llm_config import LLMConfig
from app.services.exam_service import ExamService, VARIATION_ANGLES


QUESTION = {
    "type": "choice",
    "question": "插入排序在最好情况下的时间复杂度是？",
    "options": ["A. O(n)", "B. O(n log n)", "C. O(n^2)", "D. O(1)"],
    "answer": "A",
    "explanation": "最好情况是数组已有序，只需比较 n-1 次。",
    "grading_plan": {
        "version": 1,
        "method": "objective",
        "answer_key": "A",
        "accepted_answers": ["A", "A. O(n)"],
        "pass_threshold": 0.6,
        "criteria": [{
            "id": "correctness",
            "description": "答案匹配",
            "weight": 1.0,
            "kind": "answer",
            "params": {},
            "auto": True,
        }],
    },
}


class _MathGraphStub:
    """只包含一个数学节点的图谱桩，避免测试依赖真实图谱种子与向量库。"""

    def __init__(self):
        self.node = {
            "id": "derivative_definition",
            "name": "导数定义",
            "category": "concept",
            "description": "函数在某点处导数的极限定义",
        }

    def get_node(self, node_id):
        return dict(self.node) if node_id == self.node["id"] else None

    def search_nodes(self, query, top_k=1):
        return [dict(self.node)] if "导数" in query else []

    def get_upstream(self, node_id):
        return []

    def all_nodes(self):
        return [dict(self.node)]


@pytest.fixture
def exam_with_fake_llm(monkeypatch):
    config = LLMConfig(
        provider="deepseek",
        api_key="sk-test-key-12345678",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
    )
    exam = ExamService(config)
    captured = []

    async def fake_chat(messages, temperature=0.7, **kwargs):
        captured.append({"messages": messages, "temperature": temperature})
        return {"choices": [{"message": {"content": json.dumps(QUESTION, ensure_ascii=False)}}]}

    monkeypatch.setattr(exam.llm, "chat", fake_chat)
    return exam, captured


def test_repeated_question_rotates_angles_without_full_stems(exam_with_fake_llm):
    exam, captured = exam_with_fake_llm

    first = asyncio.run(exam.generate_question("插入排序", "choice", "easy"))
    assert "error" not in first
    assert len(first["variation"]) == 2

    # 只回传角度指纹，不再传完整题干
    second = asyncio.run(
        exam.generate_question("插入排序", "choice", "easy", avoid_variants=first["variation"])
    )
    assert "error" not in second
    assert not set(first["variation"]) & set(second["variation"])

    prompt1 = captured[0]["messages"][1]["content"]
    prompt2 = captured[1]["messages"][1]["content"]

    # 温度提高，增加采样差异
    assert captured[0]["temperature"] == 1.0
    # 每次至少命中一个随机切入角度
    assert any(angle in prompt1 for angle in VARIATION_ANGLES)
    # 明确要求重复出题必须换题干与考查角度
    assert "题干、选项与考查角度必须有明显差异" in prompt1
    # 第二次只带角度指纹：有避让说明，但不出现完整题干
    assert "最近已经使用过这些切入角度" in prompt2
    assert all(key in prompt2 for key in first["variation"])
    assert QUESTION["question"] not in prompt2


def test_question_uses_selected_major_graph(exam_with_fake_llm, monkeypatch):
    """选择高等数学后，出题 Prompt 与知识点都来自 math 图谱，而不是计算机图谱。"""
    monkeypatch.setattr("app.services.exam_service.get_graph", lambda _major: _MathGraphStub())
    exam, captured = exam_with_fake_llm

    result = asyncio.run(exam.generate_question("导数", "choice", "medium", major="math"))
    assert "error" not in result
    assert result["concept_id"] == "derivative_definition"

    prompt = captured[0]["messages"][1]["content"]
    assert "高等数学" in prompt
    assert "计算机出题专家" not in prompt


def test_paper_uses_aligned_major_ids(exam_with_fake_llm, monkeypatch):
    """试卷请求里 concepts 与 majors 按下标对齐，逐题使用对应专业。"""
    monkeypatch.setattr("app.services.exam_service.get_graph", lambda _major: _MathGraphStub())
    exam, captured = exam_with_fake_llm

    out = asyncio.run(
        exam.generate_paper(concepts=["导数"], majors=["math"], count=1, qtypes=["choice"])
    )
    assert out["generated"] == 1
    assert "高等数学" in captured[0]["messages"][1]["content"]


class _MultiMathGraphStub(_MathGraphStub):
    """包含多个数学节点的图谱桩，用于按题数抽取的测试。"""

    def all_nodes(self):
        return [
            {"id": f"math_node_{i}", "name": f"数学节点{i}", "category": "concept"}
            for i in range(4)
        ]


def test_math_paper_default_types_skip_code(monkeypatch):
    """未指定题型时，数学作业不应默认生成编程题。"""
    exam = object.__new__(ExamService)
    seen = []

    async def fake_question(concept, qtype="any", difficulty="medium", **kwargs):
        seen.append(qtype)
        return {"question": "q", "type": qtype, "concept_id": concept}

    monkeypatch.setattr(exam, "generate_question", fake_question)
    monkeypatch.setattr("app.services.exam_service.get_graph", lambda _major: _MultiMathGraphStub())

    out = asyncio.run(exam.generate_paper(majors=["math"], count=4))
    assert out["generated"] == 4
    assert "code" not in seen
