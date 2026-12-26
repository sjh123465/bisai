"""检索观测指标 — 按来源记录检索总耗时与阶段耗时（线程安全，环形样本）。

通过 ``GET /api/metrics`` 的 ``retrieval`` 字段暴露，供教师端 / 调试脚本查看
「检索快不快、哪个阶段慢」，不影响检索结果与主流程。

每个来源保留最近 ``MAX_SAMPLES`` 条耗时样本，快照时给出 count / errors /
avg / p50 / p95 / p99 / max（毫秒）。
"""
from __future__ import annotations

import math
import threading
from collections import defaultdict, deque

MAX_SAMPLES = 1000


def _percentile(sorted_values: list[float], ratio: float) -> float:
    """最近秩百分位（无需 numpy）；空列表返回 0。"""
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, max(0, math.ceil(ratio * len(sorted_values)) - 1))
    return sorted_values[idx]


def _summarize(values: list[float], percentiles: tuple[float, ...]) -> dict:
    ordered = sorted(values)
    total = sum(ordered)
    out = {
        "count": len(ordered),
        "avg_ms": round(total / len(ordered), 2) if ordered else 0.0,
        "max_ms": round(ordered[-1], 2) if ordered else 0.0,
    }
    for ratio in percentiles:
        label = f"p{int(round(ratio * 100))}_ms"
        out[label] = round(_percentile(ordered, ratio), 2)
    return out


class RetrievalMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._samples: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=MAX_SAMPLES))
        self._stage_samples: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=MAX_SAMPLES))
        self._counts: dict[str, int] = defaultdict(int)
        self._errors: dict[str, int] = defaultdict(int)

    def record(self, source: str, total_ms: float, stages: dict[str, float] | None = None,
               error: bool = False) -> None:
        """记录一次检索：``source`` 为 major:cs / books / router 等，``stages`` 为阶段耗时（毫秒）。"""
        with self._lock:
            self._counts[source] += 1
            if error:
                self._errors[source] += 1
            self._samples[source].append(float(total_ms))
            for name, ms in (stages or {}).items():
                self._stage_samples[f"{source}.{name}"].append(float(ms))

    def reset(self) -> None:
        """测试 / 运维用：清空全部样本。"""
        with self._lock:
            self._samples.clear()
            self._stage_samples.clear()
            self._counts.clear()
            self._errors.clear()

    def snapshot(self) -> dict:
        with self._lock:
            sources = {}
            for source, dq in self._samples.items():
                summary = _summarize(list(dq), (0.5, 0.95, 0.99))
                summary["errors"] = self._errors.get(source, 0)
                sources[source] = summary
            stages = {
                key: _summarize(list(dq), (0.5, 0.95))
                for key, dq in self._stage_samples.items()
            }
        return {
            "sources": dict(sorted(sources.items())),
            "stages": dict(sorted(stages.items())),
        }


retrieval_metrics = RetrievalMetrics()
