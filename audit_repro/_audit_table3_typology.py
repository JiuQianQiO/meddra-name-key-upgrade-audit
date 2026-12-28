# -*- coding: utf-8 -*-
"""Recompute current Table 3: composition of code-level LLT name differences."""
from __future__ import annotations

import json
import re
from collections import Counter

import pandas as pd

from _paths import DATA_DIR, OUT_DIR


INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]
PAIRS = [
    ("25_1", "26_0", "25.1->26.0"),
    ("26_0", "26_1", "26.0->26.1"),
    ("26_1", "27_0", "26.1->27.0"),
    ("27_0", "27_1", "27.0->27.1"),
    ("27_1", "28_0", "27.1->28.0"),
    ("28_0", "28_1", "28.0->28.1"),
    ("28_1", "29_0", "28.1->29.0"),
    ("29_0", "29_1", "29.0->29.1"),
]


def fold(value: object) -> str:
    text = str(value)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def remove_whitespace(value: object) -> str:
    text = str(value)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", "", text)


def classify(old: str, new: str) -> str:
    if remove_whitespace(old) == remove_whitespace(new):
        return "space"
    if len(old) == len(new) and sum(a != b for a, b in zip(old, new)) == 1:
        return "onechar"
    return "other"


def load(version: str) -> dict[str, str]:
    frame = pd.read_csv(
        DATA_DIR / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG"],
    )
    frame = (
        frame[frame["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"]
        .drop_duplicates("LLT_CODE")
        .copy()
    )
    return dict(zip(frame["LLT_CODE"], frame["LLT_NAME"].map(fold)))


def main() -> None:
    rows = []
    total = Counter()
    for source, target, label in PAIRS:
        old = load(source)
        new = load(target)
        common = set(old) & set(new)
        counts = Counter(
            classify(old[code], new[code])
            for code in common
            if old[code] != new[code]
        )
        changed = sum(counts.values())
        total.update(counts)
        rows.append(
            {
                "pair": label,
                "changed": changed,
                "space": counts["space"],
                "space_pct": round(100 * counts["space"] / changed, 1),
                "onechar": counts["onechar"],
                "onechar_pct": round(100 * counts["onechar"] / changed, 1),
                "other": counts["other"],
                "other_pct": round(100 * counts["other"] / changed, 1),
            }
        )

    changed_total = sum(total.values())
    payload = {
        "pairs": rows,
        "total": {
            "changed": changed_total,
            "space": total["space"],
            "space_pct": round(100 * total["space"] / changed_total, 1),
            "onechar": total["onechar"],
            "onechar_pct": round(100 * total["onechar"] / changed_total, 1),
            "other": total["other"],
            "other_pct": round(100 * total["other"] / changed_total, 1),
        },
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "_audit_table3_typology.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(payload["total"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
