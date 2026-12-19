"""标准贝叶斯知识追踪（BKT）四参数模型。

相比原来的线性加减分（答对 +0.15 / 答错 -0.10），BKT 把「是否掌握」看成
潜在二值状态，用四个参数描述作答与学习过程：

- ``p_l0``      初始已掌握概率 P(L0)
- ``p_transit`` 学会转移概率 P(T)：未掌握者在一次练习后掌握的概率
- ``p_guess``   猜测概率 P(G)：未掌握却答对的概率
- ``p_slip``    失误概率 P(S)：已掌握却答错的概率

一次作答后的掌握概率更新：
1) 观测后验
   P(L|对) = P(L)(1-S) / [P(L)(1-S) + (1-P(L))G]
   P(L|错) = P(L)S     / [P(L)S     + (1-P(L))(1-G)]
2) 学习转移
   P(L_next) = P(L|obs) + (1 - P(L|obs)) * T

参数由 ``scripts/fit_bkt.py`` 拟合后写入 ``data/models/bkt_params.json``；
缺失或非法时回退到默认值，保证无数据环境下服务照常可用。
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass
from typing import Optional

# 掌握度显示的裁剪范围（与原实现保持一致，避免前端进度条越界）
MIN_MASTERY = 0.05
MAX_MASTERY = 0.98


@dataclass(frozen=True)
class BKTParams:
    p_l0: float = 0.30
    p_transit: float = 0.15
    p_guess: float = 0.20
    p_slip: float = 0.10

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_PARAMS = BKTParams()


def clamp_mastery(value: float) -> float:
    return max(MIN_MASTERY, min(MAX_MASTERY, float(value)))


def correct_probability(mastery: float, params: BKTParams = DEFAULT_PARAMS) -> float:
    """当前掌握概率下，预测下一题答对的概率。"""
    return mastery * (1.0 - params.p_slip) + (1.0 - mastery) * params.p_guess


def observe(mastery: float, correct: bool, params: BKTParams = DEFAULT_PARAMS) -> float:
    """一次答题后的掌握概率：观测后验 + 学习转移，再裁剪到显示范围。"""
    mastery = max(0.0, min(1.0, float(mastery)))
    if correct:
        num = mastery * (1.0 - params.p_slip)
        den = num + (1.0 - mastery) * params.p_guess
    else:
        num = mastery * params.p_slip
        den = num + (1.0 - mastery) * (1.0 - params.p_guess)
    posterior = num / den if den > 0 else mastery
    nxt = posterior + (1.0 - posterior) * params.p_transit
    return clamp_mastery(nxt)


def sequence_log_likelihood(sequence: list[int], params: BKTParams = DEFAULT_PARAMS) -> float:
    """单个答题序列的对数似然（前向算法），sequence 为 0/1 列表。"""
    p_mastered = max(0.0, min(1.0, params.p_l0))
    total = 0.0
    for obs in sequence:
        correct = bool(obs)
        if correct:
            e_mastered = 1.0 - params.p_slip
            e_unmastered = params.p_guess
        else:
            e_mastered = params.p_slip
            e_unmastered = 1.0 - params.p_guess
        p_obs = p_mastered * e_mastered + (1.0 - p_mastered) * e_unmastered
        if p_obs <= 0:
            return -math.inf
        total += math.log(p_obs)
        posterior = p_mastered * e_mastered / p_obs
        p_mastered = posterior + (1.0 - posterior) * params.p_transit
    return total


VALID_RANGES = {
    "p_l0": (0.001, 0.999),
    "p_transit": (0.0, 1.0),
    "p_guess": (0.001, 0.999),
    "p_slip": (0.001, 0.999),
}


def _valid(params: dict) -> bool:
    try:
        for key, (lo, hi) in VALID_RANGES.items():
            if not (lo <= float(params[key]) <= hi):
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def load_params(path: Optional[str] = None) -> BKTParams:
    """从 JSON 文件读取拟合参数；文件不存在或内容非法时返回默认参数。

    兼容两种结构：``{"params": {...}}`` 或直接 ``{"p_l0": ...}``。
    """
    if not path or not os.path.exists(path):
        return DEFAULT_PARAMS
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict) and isinstance(raw.get("params"), dict):
            raw = raw["params"]
        if not isinstance(raw, dict) or not _valid(raw):
            return DEFAULT_PARAMS
        return BKTParams(
            p_l0=float(raw["p_l0"]),
            p_transit=float(raw["p_transit"]),
            p_guess=float(raw["p_guess"]),
            p_slip=float(raw["p_slip"]),
        )
    except (OSError, ValueError, TypeError):
        return DEFAULT_PARAMS
