# -*- coding: utf-8 -*-
"""Recompute Expand candidates with target-status validation and coverage."""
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


def fold(value: object) -> str:
    text = str(value)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def load_full(version: str) -> pd.DataFrame:
    frame = pd.read_csv(
        DATA_DIR / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=[
            "LLT_CODE",
            "PT_CODE",
            "LLT_NAME",
            "PT_NAME",
            "PRIMARY_SOC_FG",
            "LLT_CURRENCY",
        ],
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


def main() -> None:
    rows = []
    failure_totals: Counter[str] = Counter()

    for source, target, label in PAIRS:
        old = load_full(source)
        new = load_full(target)
        common = old.index.intersection(new.index)
        changed = {
            code
            for code in common
            if fold(old.at[code, "LLT_NAME"]) != fold(new.at[code, "LLT_NAME"])
        }

        official = read_official(label)
        official_llt = official[official["lvl"] == "LLT"]
        official_pt = official[official["lvl"] == "PT"]
        direct_codes = set(official_llt["old_code"].astype(str))

        by_pt: dict[str, list[str]] = {}
        for code, row in old.iterrows():
            by_pt.setdefault(str(row["PT_CODE"]), []).append(code)

        candidates: dict[str, tuple[str, str, str, str]] = {}
        for pt in official_pt.itertuples(index=False):
            old_pt_code = str(pt.old_code)
            new_pt_code = str(pt.new_code)
            old_pt_name = fold(pt.old_name)
            new_pt_name = fold(pt.new_name)
            for llt in by_pt.get(old_pt_code, []):
                if llt in direct_codes:
                    continue
                if fold(old.at[llt, "LLT_NAME"]) != old_pt_name:
                    continue
                candidates[llt] = (
                    old_pt_code,
                    new_pt_code,
                    old_pt_name,
                    new_pt_name,
                )

        status_counts: Counter[str] = Counter()
        validated: set[str] = set()
        for code, (_, new_pt_code, old_pt_name, new_pt_name) in candidates.items():
            if code not in new.index:
                status = "code_absent"
            elif str(new.at[code, "LLT_CURRENCY"]).upper() != "Y":
                status = "retired"
            elif str(new.at[code, "PT_CODE"]) != new_pt_code:
                status = "parent_changed"
            elif fold(new.at[code, "LLT_NAME"]) == new_pt_name:
                status = "followed"
                validated.add(code)
            elif fold(new.at[code, "LLT_NAME"]) == old_pt_name:
                status = "name_unchanged"
            else:
                status = "name_changed_other"
            status_counts[status] += 1

        failure_counts = Counter(
            {key: value for key, value in status_counts.items() if key != "followed"}
        )
        failure_totals.update(failure_counts)

        direct_hit = changed & direct_codes
        expanded_hit = changed & validated
        covered = direct_hit | expanded_hit
        missing = changed - covered

        rows.append(
            {
                "pair": f"{source.replace('_', '.')}->{target.replace('_', '.')}",
                "official_llt_rows": int(len(official_llt)),
                "official_pt_rows": int(len(official_pt)),
                "differ_changed": len(changed),
                "direct_covered": len(direct_hit),
                "direct_coverage_pct": round(100 * len(direct_hit) / len(changed), 1),
                "expand_candidates": len(candidates),
                "target_validated_followed": len(validated),
                "target_validation_failures": len(candidates) - len(validated),
                "failure_categories": dict(failure_counts),
                "covered_total": len(covered),
                "rule_constrained_coverage_pct": round(100 * len(covered) / len(changed), 1),
                "still_missing": len(missing),
            }
        )

    total_changed = sum(row["differ_changed"] for row in rows)
    total_direct = sum(row["direct_covered"] for row in rows)
    total_covered = sum(row["covered_total"] for row in rows)
    payload = {
        "pairs": rows,
        "total": {
            "official_llt_rows": sum(row["official_llt_rows"] for row in rows),
            "differ_changed": total_changed,
            "direct_covered": total_direct,
            "direct_coverage_pct": round(100 * total_direct / total_changed, 1),
            "expand_candidates": sum(row["expand_candidates"] for row in rows),
            "target_validated_followed": sum(
                row["target_validated_followed"] for row in rows
            ),
            "target_validation_failures": sum(
                row["target_validation_failures"] for row in rows
            ),
            "failure_categories": dict(failure_totals),
            "covered_total": total_covered,
            "rule_constrained_coverage_pct": round(
                100 * total_covered / total_changed, 1
            ),
            "still_missing": sum(row["still_missing"] for row in rows),
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "_audit_expand.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(payload["total"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
