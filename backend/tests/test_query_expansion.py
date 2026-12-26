"""查询扩展与 RRF 融合测试（不调用真实 LLM）。"""
import asyncio

from app.knowledge.base import KnowledgeChunk, KnowledgeResult
from app.services import query_expansion_service as qe


class _FakeLLM:
    def __init__(self, content=None, exc=None, delay=0.0):
        self.content = content
        self.exc = exc
        self.delay = delay
        self.calls = 0

    async def chat(self, messages, temperature=0.2, max_tokens=200, **kwargs):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.exc:
            raise self.exc
        return {"choices": [{"message": {"content": self.content}}]}


def test_expand_queries_parses_json_and_filters():
    qe.clear_expansion_cache()
    llm = _FakeLLM(
        '```json\n["快速排序 最坏时间复杂度", "快速排序 退化 O(n^2)", '
        '"快速排序最坏情况为什么是 O(n^2)", ""]\n```'
    )
    q = "快速排序最坏情况为什么是 O(n^2)"
    res = asyncio.run(qe.expand_queries(llm, q, use_cache=False))
    assert res[0] == q
    assert res[1:] == ["快速排序 最坏时间复杂度", "快速排序 退化 O(n^2)"]
    assert llm.calls == 1


def test_expand_queries_falls_back_on_errors_and_timeout():
    q = "快速排序最坏情况为什么是 O(n^2)"
    assert asyncio.run(qe.expand_queries(_FakeLLM(exc=RuntimeError("boom")), q, use_cache=False)) == [q]
    assert asyncio.run(qe.expand_queries(_FakeLLM("不是 JSON"), q, use_cache=False)) == [q]
    assert asyncio.run(qe.expand_queries(_FakeLLM('["a"]', delay=1.0), q, timeout=0.05, use_cache=False)) == [q]
    assert asyncio.run(qe.expand_queries(None, q)) == [q]
    assert asyncio.run(qe.expand_queries(_FakeLLM('["x"]'), "很短")) == ["很短"]  # 过短不扩展


def test_expand_queries_cache_avoids_second_llm_call():
    qe.clear_expansion_cache()
    q = "红黑树的五条性质是什么"
    llm = _FakeLLM('["红黑树 性质", "红黑树 规则"]')
    first = asyncio.run(qe.expand_queries(llm, q))
    second = asyncio.run(qe.expand_queries(llm, q))
    assert first == second and llm.calls == 1
    qe.clear_expansion_cache()


def test_fuse_results_rrf_orders_shared_chunks_first():
    def chunk(cid, text):
        return KnowledgeChunk(text=text, score=0.5, source_type="major", source_name="CS",
                              chunk_id=cid, metadata={})

    r1 = KnowledgeResult(chunks=[chunk("a", "A"), chunk("b", "B")], graph_nodes=[{"id": "n1"}])
    r2 = KnowledgeResult(chunks=[chunk("b", "B"), chunk("c", "C")], graph_nodes=[{"id": "n1"}, {"id": "n2"}])
    fused = qe.fuse_results([r1, r2], top_k=5)
    assert [c.chunk_id for c in fused.chunks] == ["b", "a", "c"]
    assert [n["id"] for n in fused.graph_nodes] == ["n1", "n2"]
    assert fused.chunks[0].score > fused.chunks[1].score > fused.chunks[2].score


def test_agent_retrieve_knowledge_fuses_expanded_queries(monkeypatch):
    from app.agents import agent_service as mod
    from app.agents.agent_service import AgentService

    class FakeLLM:
        config = None

        async def chat(self, messages, **kwargs):
            return {"choices": [{"message": {"content": '["红黑树 性质"]'}}]}

    class FakeRouter:
        def __init__(self):
            self.queries = []

        async def retrieve(self, query, **kwargs):
            self.queries.append(query)
            return KnowledgeResult(chunks=[KnowledgeChunk(
                text=query, chunk_id=query, source_type="major", source_name="CS", metadata={},
            )])

    class FakeSettings:
        query_expansion_enabled = True
        query_expansion_max = 3
        query_expansion_timeout = 4.0

    monkeypatch.setattr(mod, "get_settings", lambda: FakeSettings())
    qe.clear_expansion_cache()
    agent = object.__new__(AgentService)
    agent.llm = FakeLLM()
    agent.user_id = None
    agent.knowledge_sources = ["major:cs"]
    agent.book_ids = []
    agent.knowledge = FakeRouter()

    result = asyncio.run(agent._retrieve_knowledge("红黑树有哪些性质"))
    assert sorted(agent.knowledge.queries) == sorted(["红黑树有哪些性质", "红黑树 性质"])
    assert result.chunks
    qe.clear_expansion_cache()
