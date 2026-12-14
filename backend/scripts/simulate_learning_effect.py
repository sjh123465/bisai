# -*- coding: utf-8 -*-
"""学习闭环机制仿真：对比「随机练习」与「缺口定向练习」的掌握度增益

注意：这是基于 BKT 更新规则的机制仿真，不是真实学生实验。
用途是验证「诊断 → 前置 → 补练」闭环在逻辑上是否优于随机刷题；
真实教学效果仍需按 docs/eval-report.md 中的试点方案采集。

运行：
    cd backend && python scripts/simulate_learning_effect.py
输出：backend/data/learning_effect.json
"""
import asyncio
import json
import os
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.seed_knowledge import init_knowledge_base  # noqa: E402
from app.services.graph_service import get_graph  # noqa: E402

SEEDS = 200
LEARNERS_PER_ARM = 12
ROUNDS = 40
GUESS = 0.2
SLIP = 0.1
TRANSIT = 0.15


def _concepts() -> list[str]:
    graph = get_graph("math")
    return [
        nid for nid, attrs in graph.graph.nodes(data=True)
        if attrs.get("category") != "chapter"
    ]


def _prereqs(concept: str) -> list[str]:
    graph = get_graph("math")
    return [u.get("id") for u in graph.get_upstream(concept) if u.get("id")]


def _bkt_update(p_mastery: float, correct: bool) -> float:
    if correct:
        posterior = (p_mastery * (1 - SLIP)) / (
            p_mastery * (1 - SLIP) + (1 - p_mastery) * GUESS
        )
    else:
        posterior = (p_mastery * SLIP) / (
            p_mastery * SLIP + (1 - p_mastery) * (1 - GUESS)
        )
    return posterior + (1 - posterior) * TRANSIT


def _run_arm(seed: int, targeted: bool, concepts: list[str], prereq_map: dict) -> dict:
    rng = random.Random(seed)
    true_mastery = {c: rng.uniform(0.2, 0.55) for c in concepts}
    estimated = {c: true_mastery[c] for c in concepts}
    initial = dict(true_mastery)
    weak = sorted(concepts, key=lambda c: initial[c])[:max(1, len(concepts) // 4)]
    correct_count = 0
    practiced = []
    for _ in range(ROUNDS):
        if targeted:
            weakest = min(concepts, key=lambda c: estimated[c])
            missing = [p for p in prereq_map.get(weakest, []) if estimated.get(p, 0) < 0.6]
            target = rng.choice(missing) if missing and rng.random() < 0.6 else weakest
        else:
            target = rng.choice(concepts)
        practiced.append(target)
        correct = rng.random() < true_mastery[target]
        correct_count += 1 if correct else 0
        true_mastery[target] = min(0.95, true_mastery[target] + (0.05 if correct else 0.015))
        estimated[target] = min(0.95, _bkt_update(estimated[target], correct))
    final = statistics.mean(true_mastery.values())
    return {
        "final_mastery": final,
        "weak_mastery_gain": statistics.mean(true_mastery[c] - initial[c] for c in weak),
        "gap_closure": statistics.mean(1.0 if true_mastery[c] >= 0.6 else 0.0 for c in weak),
        "accuracy": correct_count / float(ROUNDS),
        "distinct_concepts": len(set(practiced)),
    }


def _ci(values: list[float]) -> dict:
    mean = statistics.mean(values)
    if len(values) < 2:
        return {"mean": round(mean, 4), "ci95": [round(mean, 4), round(mean, 4)]}
    sd = statistics.stdev(values)
    half = 1.96 * sd / (len(values) ** 0.5)
    return {"mean": round(mean, 4), "ci95": [round(mean - half, 4), round(mean + half, 4)]}


def main() -> None:
    asyncio.run(init_knowledge_base())
    concepts = _concepts()
    concept_set = set(concepts)
    # 只保留概念型前置，章节节点不参与练习
    prereq_map = {
        c: [p for p in _prereqs(c) if p in concept_set]
        for c in concepts
    }

    arms = {"control": [], "targeted": []}
    for seed in range(SEEDS):
        arms["control"].append(_run_arm(seed, False, concepts, prereq_map))
        arms["targeted"].append(_run_arm(seed, True, concepts, prereq_map))

    def summarize(rows: list[dict]) -> dict:
        return {
            "final_mastery": _ci([r["final_mastery"] for r in rows]),
            "weak_mastery_gain": _ci([r["weak_mastery_gain"] for r in rows]),
            "gap_closure": _ci([r["gap_closure"] for r in rows]),
            "accuracy": _ci([r["accuracy"] for r in rows]),
            "distinct_concepts": _ci([float(r["distinct_concepts"]) for r in rows]),
            "learners_per_arm": LEARNERS_PER_ARM,
        }

    control = summarize(arms["control"])
    targeted = summarize(arms["targeted"])
    gain = targeted["weak_mastery_gain"]["mean"] - control["weak_mastery_gain"]["mean"]
    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "type": "bkt_simulation",
        "note": "机制仿真，非真实学生实验；真实效果需按 docs/eval-report.md 试点方案采集",
        "config": {
            "seeds": SEEDS,
            "learners_per_arm": LEARNERS_PER_ARM,
            "rounds": ROUNDS,
            "concepts": len(concepts),
        },
        "control": control,
        "targeted": targeted,
        "weak_mastery_gain_diff": round(gain, 4),
    }
    out = Path(__file__).resolve().parent.parent / "data" / "learning_effect.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("仿真结果已写入:", out)


if __name__ == "__main__":
    main()
