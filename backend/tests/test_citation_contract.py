# -*- coding: utf-8 -*-
"""引用契约测试：确保“有来源才可引用、编号不越界、无来源不冒充有据”。"""
from app.routers.chat import _citation_meta


def test_valid_markers_within_source_count():
    meta = _citation_meta("红黑树是自平衡树[片段1]，插入为 O(log n)[片段4]。", [None] * 4)
    assert meta["grounded"] is True
    assert meta["markers"] == 2
    assert meta["invalid_markers"] == 0
    assert meta["sources"] == 4


def test_out_of_range_marker_is_not_grounded():
    meta = _citation_meta("这个结论来自教材[片段5]。", [None] * 4)
    assert meta["grounded"] is False
    assert meta["invalid_markers"] == 1


def test_marker_without_sources_is_rejected():
    meta = _citation_meta("凭空引用[片段1]。", [])
    assert meta["grounded"] is False
    assert meta["sources"] == 0


def test_answer_without_marker_is_not_grounded():
    meta = _citation_meta("这是一段没有出处的回答。", [None] * 3)
    assert meta["grounded"] is False
    assert meta["markers"] == 0
