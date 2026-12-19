"""BKT 知识追踪单元测试（标准四参数模型）"""
import json
import uuid

from app.services.bkt_model import (
    DEFAULT_PARAMS,
    MAX_MASTERY,
    MIN_MASTERY,
    BKTParams,
    load_params,
    observe,
    sequence_log_likelihood,
)
from app.services.bkt_service import BKTService


def _fresh_bkt():
    """每次用新的 BKTService 实例 + 随机学生 ID，避免测试间污染"""
    return BKTService(), f"t_{uuid.uuid4().hex[:8]}"


def test_initial_mastery_after_wrong():
    bkt, sid = _fresh_bkt()
    bkt.record_answer(sid, "quick_sort", False)
    expected = observe(DEFAULT_PARAMS.p_l0, False, DEFAULT_PARAMS)
    assert abs(bkt.get_mastery(sid)["quick_sort"] - expected) < 1e-6
    assert MIN_MASTERY < expected < DEFAULT_PARAMS.p_l0


def test_correct_increases():
    bkt, sid = _fresh_bkt()
    bkt.record_answer(sid, "link", True)
    expected = observe(DEFAULT_PARAMS.p_l0, True, DEFAULT_PARAMS)
    assert abs(bkt.get_mastery(sid)["link"] - expected) < 1e-6
    assert expected > DEFAULT_PARAMS.p_l0


def test_clamped_bounds():
    bkt, sid = _fresh_bkt()
    for _ in range(50):
        bkt.record_answer(sid, "graph", False)
    assert MIN_MASTERY <= bkt.get_mastery(sid)["graph"] <= MAX_MASTERY
    for _ in range(50):
        bkt.record_answer(sid, "graph", True)
    assert MIN_MASTERY <= bkt.get_mastery(sid)["graph"] <= MAX_MASTERY


def test_monotonic_update():
    """同一先验下，答对后的掌握概率总是高于答错后。"""
    for prior in (0.05, 0.3, 0.6, 0.9):
        assert observe(prior, True) > observe(prior, False)


def test_probability_in_range():
    for prior in (0.0, 0.3, 1.0):
        for correct in (True, False):
            value = observe(prior, correct)
            assert 0.0 < value < 1.0


def test_weak_points_ordering():
    bkt, sid = _fresh_bkt()
    bkt.record_answer(sid, "easy_topic", True)
    bkt.record_answer(sid, "easy_topic", True)
    bkt.record_answer(sid, "hard_topic", False)
    bkt.record_answer(sid, "hard_topic", False)
    weak = bkt.get_weak_points(sid)
    assert weak and weak[0]["concept_id"] == "hard_topic"


def test_history_recorded():
    bkt, sid = _fresh_bkt()
    bkt.record_answer(sid, "dp", True)
    assert len(bkt._history.get(sid, [])) == 1


def test_wrongbook_does_not_double_deduct_bkt():
    """回归：错题本 add() 不应再次联动 BKT，否则答错会扣两次分。"""
    from app.services.wrongbook_service import WrongBookService
    from app.services.bkt_service import get_bkt

    sid = f"t_{uuid.uuid4().hex[:8]}"
    wb = WrongBookService()
    wb.record_result(sid, "quick_sort", {"question": "test"}, "A", False)
    bkt = get_bkt()
    expected = observe(DEFAULT_PARAMS.p_l0, False, DEFAULT_PARAMS)
    assert abs(bkt.get_mastery(sid)["quick_sort"] - expected) < 1e-6
    assert len(bkt._history.get(sid, [])) == 1


def test_load_params_from_file(tmp_path):
    path = tmp_path / "bkt_params.json"
    path.write_text(json.dumps({
        "params": {"p_l0": 0.22, "p_transit": 0.18, "p_guess": 0.12, "p_slip": 0.07},
    }), encoding="utf-8")
    params = load_params(str(path))
    assert params == BKTParams(p_l0=0.22, p_transit=0.18, p_guess=0.12, p_slip=0.07)


def test_load_params_fallback(tmp_path):
    assert load_params(str(tmp_path / "missing.json")) == DEFAULT_PARAMS
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert load_params(str(bad)) == DEFAULT_PARAMS
    out_of_range = tmp_path / "range.json"
    out_of_range.write_text(json.dumps({
        "p_l0": 2.0, "p_transit": 0.1, "p_guess": 0.2, "p_slip": 0.1,
    }), encoding="utf-8")
    assert load_params(str(out_of_range)) == DEFAULT_PARAMS


def test_sequence_log_likelihood_prefers_likely_sequence():
    likely = [1] * 30
    unlikely = [0] * 30
    assert sequence_log_likelihood(likely, DEFAULT_PARAMS) > sequence_log_likelihood(unlikely, DEFAULT_PARAMS)
