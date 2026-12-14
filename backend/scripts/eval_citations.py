# -*- coding: utf-8 -*-
"""引用准确率抽检：统计回答中的有效引用、越界引用与无来源回答占比

输入 JSONL，每行：
    {"id": "case-1", "answer": "...[片段1]...", "sources": 4}

运行：
    cd backend && python scripts/eval_citations.py --input data/citation_samples.jsonl
输出：backend/data/citation_eval.json

说明：回答需要由真实模型生成后再人工/脚本抽检，本脚本只做确定性统计，
      不会伪造样本；没有输入文件时直接退出并给出采集说明。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.routers.chat import _citation_meta  # noqa: E402


def _source_count(value) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        return len(value)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="引用准确率抽检")
    parser.add_argument("--input", required=True, help="JSONL：answer + sources")
    parser.add_argument("--min-grounded", type=float, default=0.0,
                        help="有效引用率低于该值时退出码 1（如 0.8）")
    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print("未找到输入文件。请先用真实 Key 采集 50 条回答，再按 README 的格式写入 JSONL。")
        sys.exit(2)

    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    if not rows:
        print("输入为空。")
        sys.exit(2)

    total_valid = total_invalid = grounded = with_sources = 0
    for row in rows:
        meta = _citation_meta(row.get("answer", ""), [None] * _source_count(row.get("sources")))
        total_valid += meta["markers"]
        total_invalid += meta["invalid_markers"]
        grounded += 1 if meta["grounded"] else 0
        with_sources += 1 if meta["sources"] else 0

    total = len(rows)
    result = {
        "total": total,
        "with_sources": with_sources,
        "grounded": grounded,
        "grounded_rate": round(grounded / total, 4),
        "valid_markers": total_valid,
        "invalid_markers": total_invalid,
        "avg_valid_markers": round(total_valid / total, 3),
    }
    out = Path(__file__).resolve().parent.parent / "data" / "citation_eval.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("引用抽检结果已写入:", out)
    if args.min_grounded and result["grounded_rate"] < args.min_grounded:
        print("❌ 有效引用率低于阈值 %.0f%%" % (args.min_grounded * 100))
        sys.exit(1)


if __name__ == "__main__":
    main()
