"""本地 cross-encoder 精排 — FastEmbed TextCrossEncoder（bge-reranker-v2-m3-int8）。

为什么需要它：
- 现有重排是「向量余弦 + 词法重叠 + 图谱加权」的浅层信号，速度快但排序较粗；
- cross-encoder 把 query 与候选文档拼在一起过模型，能更准确地判断「这段是否真的回答了这个问题」。

工程取舍：
- 只对前 ``reranker_top_n`` 个候选做精排（默认 6–8 个），其余候选保持原顺序，控制耗时；
- 模型懒加载；未安装/未下载/加载失败/推理异常一律返回 None，调用方回退原排序；
- 由 ``settings.reranker_enabled`` 控制（默认开启，测试 / CI / 低配机器可设 ``RERANKER_ENABLED=0``）；
- 融合公式： ``final = weight * sigmoid(logit) + (1 - weight) * base_norm``，
  ``base_norm`` 为原分数按段内最大值归一化；保留一部分原有排序信号，避免精排把强图谱信号冲掉。
"""
from __future__ import annotations

import math
import os
import threading
from typing import Optional

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("reranker")

_model = None
_model_failed = False
_load_lock = threading.Lock()
# 精排是 CPU 密集的 best-effort 增强：同一时刻只跑一个推理，并发的其它请求直接跳过精排
# （回退原排序），否则 N 个并发请求会把 CPU 占满、单请求延迟从 ~200ms 退化到秒级。
_infer_slot = threading.Lock()


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(value, 60.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(value, -60.0))
    return z / (1.0 + z)


def _get_model():
    global _model, _model_failed
    if _model is None and not _model_failed:
        with _load_lock:
            if _model is None and not _model_failed:
                try:
                    from fastembed.rerank.cross_encoder import TextCrossEncoder

                    cfg = get_settings()
                    cache_dir = cfg.embedding_cache_dir
                    os.makedirs(cache_dir, exist_ok=True)
                    _model = TextCrossEncoder(model_name=cfg.reranker_model, cache_dir=cache_dir)
                    logger.info(f"🧠 Cross-encoder 模型加载: {cfg.reranker_model} (FastEmbed/ONNX INT8)")
                except Exception as e:  # noqa: BLE001 — 任何加载失败都降级为规则重排
                    _model_failed = True
                    logger.warning(f"Cross-encoder 加载失败，回退规则重排（重启后可重试）: {e}")
    return _model


def _reset_model() -> None:
    """测试 / 排查用：清空懒加载状态。"""
    global _model, _model_failed
    _model = None
    _model_failed = False


def rerank_scores(query: str, texts: list[str]) -> Optional[list[float]]:
    """返回每个候选的 cross-encoder 原始分数（logit）；不可用 / 失败返回 None。"""
    if not texts or not (query or "").strip():
        return None
    try:
        cfg = get_settings()
        if not getattr(cfg, "reranker_enabled", False):
            return None
    except Exception:  # noqa: BLE001
        return None
    model = _get_model()
    if model is None:
        return None
    # 并发保护：已有精排在跑 → 本次跳过（返回 None，调用方保持原排序），保证检索不被精排拖垮
    if not _infer_slot.acquire(blocking=False):
        return None
    try:
        scores = [float(x) for x in model.rerank(query, texts)]
        if len(scores) != len(texts):
            logger.warning(f"Cross-encoder 返回分数数量不符: {len(scores)} != {len(texts)}")
            return None
        return scores
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Cross-encoder 推理失败，回退原排序: {e}")
        return None
    finally:
        _infer_slot.release()


def apply_cross_encoder(
    query: str,
    candidates: list[dict],
    base_scores: list[float],
    *,
    top_n: int = 8,
    weight: float = 0.7,
) -> list[dict]:
    """对 ``candidates[:top_n]`` 做 cross-encoder 精排并与原分数融合。

    ``candidates`` 与 ``base_scores`` 一一对应且已按原分数降序排列；
    返回完整候选列表（top_n 内重新排序，其余保持原顺序）。失败时原样返回。
    """
    n = min(int(top_n), len(candidates))
    if n <= 1:
        return candidates
    # 截断到前 180 字：cross-encoder 延迟与 token 数近似线性（500 字≈159ms/篇 → 180 字≈45ms/篇），
    # 开头部分通常已包含片段主题与关键信息
    texts = [str(c.get("text") or "")[:180] for c in candidates[:n]]
    ce = rerank_scores(query, texts)
    if ce is None:
        return candidates
    max_base = max((float(s) for s in base_scores[:n]), default=0.0) or 1.0
    scored = []
    for i in range(n):
        ce_norm = _sigmoid(ce[i])
        base_norm = float(base_scores[i]) / max_base
        final = weight * ce_norm + (1.0 - weight) * base_norm
        item = dict(candidates[i])
        item["ce_score"] = round(ce_norm, 4)
        item["base_score"] = round(float(base_scores[i]), 4)
        scored.append((item, final))
    scored.sort(key=lambda pair: -pair[1])
    reordered = [item for item, _ in scored]
    return reordered + list(candidates[n:])


def is_enabled() -> bool:
    try:
        return bool(getattr(get_settings(), "reranker_enabled", False))
    except Exception:  # noqa: BLE001
        return False


def warm_up() -> tuple[bool, str]:
    """预热 cross-encoder（部署 / 离线演示前调用）；返回 (是否就绪, 说明)。"""
    if not is_enabled():
        return False, "已禁用（RERANKER_ENABLED=0）"
    model = _get_model()
    if model is None:
        return False, "模型加载失败（将回退规则重排）"
    try:
        model.rerank("预热", ["预热文本"])
        return True, "已就绪"
    except Exception as e:  # noqa: BLE001
        return False, f"推理失败: {e}"
