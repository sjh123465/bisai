"""BKT 贝叶斯知识追踪 — 标准四参数模型

每个知识点维护「已掌握」的概率，参数见 ``bkt_model.py``：
初始掌握 p_l0、学习转移 p_transit、猜对 p_guess、失误 p_slip。
一次答题后按贝叶斯公式更新后验，再做学习转移（见 bkt_model.observe）。

参数由 ``scripts/fit_bkt.py`` 在答题日志上拟合，写入
``data/models/bkt_params.json``；文件不存在时使用默认参数，保证可用。
"""
import json
import os
from app.core.config import get_settings
from app.core.jsonio import atomic_write_json, path_lock
from app.core.logger import get_logger
from app.services.bkt_model import (
    BKTParams,
    DEFAULT_PARAMS,
    load_params,
    observe,
)

logger = get_logger("bkt")


class BKTService:
    def __init__(self):
        self.cfg = get_settings()
        self.data_file = os.path.join(self.cfg.data_dir, "bkt_data.json")
        self._data: dict[str, dict[str, float]] = {}  # {student_id: {concept_id: mastery_score}}
        self._history: dict[str, list[dict]] = {}  # {student_id: [{concept_id, correct, timestamp}]}
        self.params: BKTParams = load_params(
            os.path.join(self.cfg.data_dir, "models", "bkt_params.json")
        )
        self._load()

    def _load(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self._data = d.get("mastery", {})
                self._history = d.get("history", {})
                logger.info(f"📂 BKT 数据加载完成: {len(self._data)} 个学生")
            except Exception as e:
                logger.error(f"BKT 加载失败: {e}")

    def save(self):
        with path_lock(self.data_file):
            atomic_write_json(
                self.data_file, {"mastery": self._data, "history": self._history}
            )

    def record_answer(self, student_id: str, concept_id: str, correct: bool):
        """记录答题，按 BKT 公式更新掌握概率"""
        if student_id not in self._data:
            self._data[student_id] = {}
        if concept_id not in self._data[student_id]:
            self._data[student_id][concept_id] = self.params.p_l0

        prev = self._data[student_id][concept_id]
        self._data[student_id][concept_id] = observe(prev, correct, self.params)

        # 历史
        from datetime import datetime
        if student_id not in self._history:
            self._history[student_id] = []
        self._history[student_id].append({
            "concept_id": concept_id,
            "correct": correct,
            "time": datetime.now().isoformat(),
        })

        self.save()
        logger.info(f"BKT 更新: {student_id} / {concept_id} → {self._data[student_id][concept_id]:.2%}")

    def get_mastery(self, student_id: str) -> dict[str, float]:
        """获取学生所有知识点掌握度"""
        return self._data.get(student_id, {})

    def get_daily_trend(self, student_id: str, days: int = 7) -> list[dict]:
        """近 N 天答题趋势：每日答题数、正确数、正确率、当日结束时平均掌握度

        掌握度通过重放答题历史得到，因此不需要额外存时间序列。
        """
        from datetime import datetime, timedelta
        from collections import defaultdict

        today = datetime.now().date()
        start = today - timedelta(days=days - 1)
        buckets = defaultdict(lambda: {"answered": 0, "correct": 0})
        replay: dict[str, float] = {}
        daily_mastery: dict = {}

        records = sorted(self._history.get(student_id, []), key=lambda r: r.get("time", ""))
        for r in records:
            cid = r.get("concept_id")
            if not cid:
                continue
            try:
                d = datetime.fromisoformat(r["time"]).date()
            except (KeyError, ValueError):
                continue
            correct = bool(r.get("correct"))
            base = replay.get(cid, self.params.p_l0)
            replay[cid] = observe(base, correct, self.params)
            if d < start:
                continue  # 窗口外的历史只用于重放初值
            buckets[d]["answered"] += 1
            buckets[d]["correct"] += int(correct)
            daily_mastery[d] = dict(replay)

        trend = []
        last_mastery = dict(replay)
        for i in range(days):
            d = start + timedelta(days=i)
            b = buckets.get(d, {"answered": 0, "correct": 0})
            if d in daily_mastery:
                last_mastery = daily_mastery[d]
            trend.append({
                "date": d.isoformat(),
                "label": f"{d.month}/{d.day}",
                "answered": b["answered"],
                "correct": b["correct"],
                "accuracy": round(b["correct"] / b["answered"], 3) if b["answered"] else None,
                "mastery": round(sum(last_mastery.values()) / len(last_mastery), 4) if last_mastery else 0.0,
            })
        return trend

    def get_today_stats(self, student_id: str) -> dict:
        """今日练习统计：答题数 / 正确率 / 当前连续答对"""
        from datetime import datetime

        today = datetime.now().date()
        recs = []
        for r in self._history.get(student_id, []):
            try:
                if datetime.fromisoformat(r["time"]).date() == today:
                    recs.append(r)
            except (KeyError, ValueError):
                continue

        answered = len(recs)
        correct = sum(1 for r in recs if r.get("correct"))
        streak = 0
        for r in reversed(recs):
            if r.get("correct"):
                streak += 1
            else:
                break
        return {
            "answered": answered,
            "correct": correct,
            "accuracy": round(correct / answered, 3) if answered else None,
            "streak": streak,
        }

    def get_all_students(self) -> list[str]:
        """获取所有学生 ID"""
        return list(self._data.keys())

    def get_mastery_for(self, student_id: str, concept_id: str) -> float:
        return self._data.get(student_id, {}).get(concept_id, self.params.p_l0)

    def get_weak_points(self, student_id: str, threshold: float = 0.6) -> list[dict]:
        """获取薄弱知识点（掌握度低于阈值）"""
        mastery = self.get_mastery(student_id)
        weak = []
        for cid, score in sorted(mastery.items(), key=lambda x: x[1]):
            if score < threshold:
                weak.append({"concept_id": cid, "mastery": round(score, 3)})
        return weak

    def get_class_heatmap(self) -> dict:
        """全班薄弱热力图（教师端用）"""
        aggregate: dict[str, list[float]] = {}
        for _sid, concepts in self._data.items():
            for cid, score in concepts.items():
                aggregate.setdefault(cid, []).append(score)
        return {
            cid: {
                "avg": sum(scores) / len(scores),
                "count": len(scores),
                "low_rate": sum(1 for s in scores if s < 0.6) / len(scores),
            }
            for cid, scores in aggregate.items()
        }


_bkt = None


def get_bkt() -> BKTService:
    global _bkt
    if _bkt is None:
        _bkt = BKTService()
    return _bkt
