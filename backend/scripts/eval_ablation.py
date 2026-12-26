# -*- coding: utf-8 -*-
"""检索消融评测：拆分向量、图谱扩展、词法重排与完整混合链路的贡献

运行：
    cd backend && python scripts/eval_ablation.py
    cd backend && python scripts/eval_ablation.py --major math

输出：backend/data/eval_ablation.json（供教师端「学情」展示）
说明：不需要任何外部 Key，与无智谱 Key 时的真实链路一致。
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.seed_knowledge import init_knowledge_base  # noqa: E402
from app.services.graphrag_service import get_graphrag  # noqa: E402
from scripts.eval_retrieval import CASES, combined_ranking  # noqa: E402

TOP_K = 5
MODES = [
    ("vector", "纯向量"),
    ("vector_graph", "向量 + 图谱扩展"),
    ("vector_graph_lexical", "向量 + 图谱 + 词法重排"),
    ("full", "完整混合（+图谱加权）"),
]


async def eval_mode(major_id: str, cases: list, mode: str) -> dict:
    graphrag = get_graphrag(major_id)
    hits = 0
    rr_sum = 0.0
    for question, expected in cases:
        data = await graphrag.retrieve(question, vector_top_k=TOP_K, mode=mode, use_cross_encoder=False)
        ranked = combined_ranking(data)
        rank = ranked.index(expected) + 1 if expected in ranked else 0
        hits += 1 if rank else 0
        rr_sum += (1.0 / rank) if rank else 0.0
    total = len(cases)
    return {
        "recall": round(hits / float(total), 4) if total else 0.0,
        "mrr": round(rr_sum / float(total), 3) if total else 0.0,
        "hits": hits,
        "total": total,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="GraphRAG 检索消融评测")
    parser.add_argument("--major", default="all", choices=["all", *CASES.keys()])
    args = parser.parse_args()

    await init_knowledge_base()
    majors = list(CASES) if args.major == "all" else [args.major]

    result = {
        "top_k": TOP_K,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "suite": args.major,
        "modes": {},
    }
    for mode, label in MODES:
        mode_rows = {}
        total_hits = total_cases = 0
        mrr_weighted = 0.0
        for major_id in majors:
            row = await eval_mode(major_id, CASES[major_id], mode)
            mode_rows[major_id] = row
            total_hits += row["hits"]
            total_cases += row["total"]
            mrr_weighted += row["mrr"] * row["total"]
        result["modes"][mode] = {
            "label": label,
            "recall_at_5": round(total_hits / float(total_cases), 4) if total_cases else 0.0,
            "mrr": round(mrr_weighted / float(total_cases), 3) if total_cases else 0.0,
            "total": total_cases,
            "majors": mode_rows,
        }
        print("%-12s recall@%d=%.1f%%  mrr=%.3f  (%d 条)" % (
            mode, TOP_K,
            result["modes"][mode]["recall_at_5"] * 100,
            result["modes"][mode]["mrr"],
            total_cases,
        ))

    out = Path(__file__).resolve().parent.parent / "data" / "eval_ablation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("消融结果已写入:", out)


if __name__ == "__main__":
    asyncio.run(main())
