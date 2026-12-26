"""cross-encoder 精排服务：融合排序、top_n 截断、失败回退（不加载真实模型）。"""
from types import SimpleNamespace

import app.services.reranker_service as rr


class _FakeModel:
    def __init__(self, scores=None, fail=False):
        self.scores = scores or []
        self.fail = fail
        self.calls = []

    def rerank(self, query, texts):
        self.calls.append((query, list(texts)))
        if self.fail:
            raise RuntimeError("boom")
        return iter(self.scores[:len(texts)])


def _fake_cfg(**kwargs):
    base = dict(
        reranker_enabled=True,
        reranker_model="fake-model",
        embedding_cache_dir=".",
        reranker_top_n=3,
        reranker_weight=0.8,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_apply_cross_encoder_reorders_top_n_and_keeps_rest(monkeypatch):
    fake = _FakeModel(scores=[-10.0, 5.0, -1.0, 99.0])
    monkeypatch.setattr(rr, "get_settings", lambda: _fake_cfg())
    monkeypatch.setattr(rr, "_get_model", lambda: fake)
    cands = [{"id": f"c{i}", "text": f"doc {i}"} for i in range(5)]
    base = [0.9, 0.8, 0.7, 0.6, 0.5]

    out = rr.apply_cross_encoder("q", cands, base, top_n=3, weight=0.8)

    assert out[0]["id"] == "c1"                  # 精排分最高的到第一
    assert out[0]["ce_score"] > 0.99
    assert [c["id"] for c in out[3:]] == ["c3", "c4"]  # 未参与精排的保持原顺序
    assert len(fake.calls[0][1]) == 3            # 只把前 top_n 个交给模型


def test_apply_cross_encoder_falls_back_when_disabled_or_failed(monkeypatch):
    cands = [{"id": "a", "text": "x"}, {"id": "b", "text": "y"}]
    base = [0.9, 0.8]

    monkeypatch.setattr(rr, "get_settings", lambda: _fake_cfg(reranker_enabled=False))
    assert rr.rerank_scores("q", ["x"]) is None
    assert rr.apply_cross_encoder("q", cands, base) == cands

    monkeypatch.setattr(rr, "get_settings", lambda: _fake_cfg())
    monkeypatch.setattr(rr, "_get_model", lambda: _FakeModel(fail=True))
    assert rr.apply_cross_encoder("q", cands, base) == cands


def test_rerank_scores_validates_input_and_count(monkeypatch):
    monkeypatch.setattr(rr, "get_settings", lambda: _fake_cfg())
    monkeypatch.setattr(rr, "_get_model", lambda: _FakeModel(scores=[1.0]))
    assert rr.rerank_scores("q", ["a", "b"]) is None   # 数量不符视为失败
    assert rr.rerank_scores("", ["a"]) is None         # 空 query 不精排

    monkeypatch.setattr(rr, "_get_model", lambda: _FakeModel(scores=[1.0, 2.0]))
    assert rr.rerank_scores("q", ["a", "b"]) == [1.0, 2.0]


def test_rerank_scores_skips_when_busy(monkeypatch):
    monkeypatch.setattr(rr, "get_settings", lambda: _fake_cfg())
    monkeypatch.setattr(rr, "_get_model", lambda: _FakeModel(scores=[1.0, 2.0]))
    assert rr._infer_slot.acquire(blocking=False)
    try:
        assert rr.rerank_scores("q", ["a", "b"]) is None  # 已有精排在跑 → 跳过
    finally:
        rr._infer_slot.release()
    assert rr.rerank_scores("q", ["a", "b"]) == [1.0, 2.0]
