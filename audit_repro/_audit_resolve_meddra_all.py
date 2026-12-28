# -*- coding: utf-8 -*-
"""Recompute the eight-pair MedDRA Resolve table used in S7."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
from _paths import DATA_DIR, OUT_DIR


ROOT = DATA_DIR
OUT = OUT_DIR / "_audit_resolve_meddra_all.json"
PAIRS = [
    ("25_1", "26_0"),
    ("26_0", "26_1"),
    ("26_1", "27_0"),
    ("27_0", "27_1"),
    ("27_1", "28_0"),
    ("28_0", "28_1"),
    ("28_1", "29_0"),
    ("29_0", "29_1"),
]
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def fold(value: object) -> str:
    text = str(value)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def load(version: str) -> pd.DataFrame:
    frame = pd.read_csv(
        ROOT / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    frame = frame[frame["PRIMARY_SOC_FG"] == "Y"].drop_duplicates("LLT_CODE")
    return frame


def main() -> None:
    rows = []
    for source, target in PAIRS:
        old = load(source)
        new = load(target)
        current = new[new["LLT_CURRENCY"] == "Y"].drop_duplicates("LLT_CODE")
        index: dict[str, list[str]] = defaultdict(list)
        for code, name in zip(current["LLT_CODE"], current["LLT_NAME"]):
            index[fold(name)].append(code)
        queries = old[old["LLT_CURRENCY"] == "Y"].drop_duplicates("LLT_CODE")
        unique = ambiguous = lost = recovered = 0
        for code, name in zip(queries["LLT_CODE"], queries["LLT_NAME"]):
            hits = index.get(fold(name), [])
            if not hits:
                lost += 1
            elif len(hits) == 1:
                unique += 1
                recovered += int(hits[0] == code)
            else:
                ambiguous += 1
        total = len(queries)
        rows.append(
            {
                "pair": f"{source.replace('_', '.')}->{target.replace('_', '.')}",
                "queries": total,
                "unique": unique,
                "unique_pct": round(100 * unique / total, 2),
                "ambiguous": ambiguous,
                "ambiguous_pct": round(100 * ambiguous / total, 2),
                "lost": lost,
                "lost_pct": round(100 * lost / total, 2),
                "recovered": recovered,
                "recovered_pct": round(100 * recovered / total, 2),
            }
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
