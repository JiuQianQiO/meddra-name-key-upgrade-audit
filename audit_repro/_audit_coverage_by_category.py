# -*- coding: utf-8 -*-
"""Recompute official and rule-constrained coverage by Differ category (Table 2 x Table 3)."""
from __future__ import annotations

import json
import re
from collections import Counter

import pandas as pd

from _paths import DATA_DIR, OUT_DIR


INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]
PAIRS = [
    ("25_1", "26_0", "26.0"),
    ("26_0", "26_1", "26.1"),
    ("26_1", "27_0", "27.0"),
    ("27_0", "27_1", "27.1"),
    ("27_1", "28_0", "28.0"),
    ("28_0", "28_1", "28.1"),
    ("28_1", "29_0", "29.0"),
    ("29_0", "29_1", "29.1"),
]
CATEGORIES = ["whitespace", "single_char", "other"]
STATES = ["direct", "pt_follow", "uncovered"]


def fold(value: object) -> str:
    text = str(value)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def remove_whitespace(value: object) -> str:
    return re.sub(r"\s+", "", fold(value))


def classify(old: str, new: str) -> str:
    if remove_whitespace(old) == remove_whitespace(new):
        return "whitespace"
    if len(old) == len(new) and sum(a != b for a, b in zip(old, new)) == 1:
        return "single_char"
    return "other"


def load_full(version: str) -> pd.DataFrame:
    frame = pd.read_csv(
        DATA_DIR / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "PT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    return (
        frame[frame["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"]
        .drop_duplicates("LLT_CODE")
        .set_index("LLT_CODE")
    )


def read_official(label: str) -> pd.DataFrame:
    frame = pd.read_excel(DATA_DIR / f"version_report_{label}.long.cn.xlsx", dtype=str)
    frame = frame[frame["change_type"] == "rename"].copy()
    frame["lvl"] = frame["detail"].map(
        lambda detail: json.loads(detail).get(f"{label} 层级", "")
        if isinstance(detail, str)
        else ""
    )
    return frame


def validated_follow(old: pd.DataFrame, new: pd.DataFrame, official: pd.DataFrame) -> set[str]:
    """Return candidate LLT codes that pass the three target-state checks in the manuscript."""
    direct_codes = set(official.loc[official["lvl"] == "LLT", "old_code"].astype(str))
    by_pt: dict[str, list[str]] = {}
    for code, row in old.iterrows():
        by_pt.setdefault(str(row["PT_CODE"]), []).append(code)

    validated: set[str] = set()
    for pt in official[official["lvl"] == "PT"].itertuples(index=False):
        old_pt_code = str(pt.old_code)
        new_pt_code = str(pt.new_code)
        old_pt_name = fold(pt.old_name)
        new_pt_name = fold(pt.new_name)
        for llt in by_pt.get(old_pt_code, []):
            if llt in direct_codes or fold(old.at[llt, "LLT_NAME"]) != old_pt_name:
                continue
            if llt not in new.index:
                continue
            if str(new.at[llt, "LLT_CURRENCY"]).upper() != "Y":
                continue
            if str(new.at[llt, "PT_CODE"]) != new_pt_code:
                continue
            if fold(new.at[llt, "LLT_NAME"]) == new_pt_name:
                validated.add(llt)
    return validated


def main() -> None:
    rows = []
    totals = {category: Counter() for category in CATEGORIES}
    for source, target, label in PAIRS:
        old = load_full(source)
        new = load_full(target)
        official = read_official(label)
        direct_codes = set(official.loc[official["lvl"] == "LLT", "old_code"].astype(str))
        follow_codes = validated_follow(old, new, official)

        common = old.index.intersection(new.index)
        cells = {category: Counter() for category in CATEGORIES}
        for code in common:
            old_name = fold(old.at[code, "LLT_NAME"])
            new_name = fold(new.at[code, "LLT_NAME"])
            if old_name == new_name:
                continue
            if code in direct_codes:
                state = "direct"
            elif code in follow_codes:
                state = "pt_follow"
            else:
                state = "uncovered"
            cells[classify(old_name, new_name)][state] += 1

        differ = sum(sum(cell.values()) for cell in cells.values())
        direct = sum(cell["direct"] for cell in cells.values())
        covered = sum(cell["direct"] + cell["pt_follow"] for cell in cells.values())
        for category in CATEGORIES:
            totals[category].update(cells[category])
        rows.append(
            {
                "pair": f"{source.replace('_', '.')}->{target.replace('_', '.')}",
                "differ": differ,
                "direct": direct,
                "covered_after": covered,
                "uncovered": differ - covered,
                "by_category": {
                    category: {state: cells[category][state] for state in STATES}
                    for category in CATEGORIES
                },
            }
        )
        print(f"{rows[-1]['pair']}: n={differ} after={covered} left={differ - covered}")

    total_by_category = {}
    for category in CATEGORIES:
        n = sum(totals[category].values())
        direct = totals[category]["direct"]
        covered = direct + totals[category]["pt_follow"]
        total_by_category[category] = {
            "n": n,
            "direct": direct,
            "pt_follow": totals[category]["pt_follow"],
            "uncovered": totals[category]["uncovered"],
            "coverage_direct_pct": round(100 * direct / n, 1),
            "coverage_after_pct": round(100 * covered / n, 1),
        }
    payload = {"pairs": rows, "total_by_category": total_by_category}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "_audit_coverage_by_category.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(total_by_category, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
