# -*- coding: utf-8 -*-
"""Render the fuzzy-matching threshold table from fuzzy_baseline.json."""
import json
from pathlib import Path

from _paths import OUT_DIR

ROOT = Path(__file__).resolve().parent
SRC = ROOT.parent / "aggregate_results" / "fuzzy_thresholds.json"
OUT = OUT_DIR / "_fuzzy_threshold_table.json"
MD = OUT_DIR / "_fuzzy_threshold_table.md"


def main():
    doc = json.loads(SRC.read_text(encoding="utf-8"))
    th = doc["thresholds"]
    rows = []
    lines = [
        "# Fuzzy thresholds on 9,279 exact lost queries",
        "",
        "阈值由归一化编辑距离（rapidfuzz.ratio）定义，候选域为 28.0 现行 LLT。",
        "",
        "| 阈值 | resolved | resolved% of lost | correct | falsely resolved | precision% |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k in sorted(th, key=int):
        row = th[k]
        item = {
            "threshold": int(k),
            "resolved": row["resolved"],
            "resolved_pct_of_lost": row["resolved_pct_of_lost"],
            "correct": row["correct"],
            "falsely_resolved": row["falsely_resolved"],
            "precision": row["precision"],
        }
        rows.append(item)
        lines.append(
            f"| {int(k)} | {row['resolved']:,} | {row['resolved_pct_of_lost']:.2f} | "
            f"{row['correct']:,} | {row['falsely_resolved']:,} | "
            + (f"{row['precision']:.2f}" if row["precision"] is not None else "NA")
            + " |"
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    MD.write_text("\n".join(lines), encoding="utf-8")
    print(OUT)
    print(MD)


if __name__ == "__main__":
    main()
