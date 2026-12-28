"""Aggregate-only reconciliation for the 31 PT-attachment changes in 27.1->28.0."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from _paths import DATA_DIR, OUT_DIR


ROOT = DATA_DIR
OUT = OUT_DIR / "_audit_pt_breakdown.json"


def norm(text: str | None) -> str:
    if text is None:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def load(version: str) -> pd.DataFrame:
    path = ROOT / f"MEDDRA_DATA_{version.replace('.', '_')}.csv"
    df = pd.read_csv(
        path,
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "PT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    return df[(df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y")]


def main() -> None:
    old = load("27.1")
    new = load("28.0")
    old = old[old["LLT_CURRENCY"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    new = new[new["LLT_CURRENCY"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")

    code_to_pt = dict(zip(new["LLT_CODE"], new["PT_CODE"]))
    index: dict[str, list[str]] = defaultdict(list)
    for code, name in zip(new["LLT_CODE"], new["LLT_NAME"]):
        index[norm(name)].append(code)

    ambiguous = 0
    pt_changed = []
    original_in_candidates = Counter()
    group_size = Counter()
    changed_names = set()
    for code, old_pt, name in zip(old["LLT_CODE"], old["PT_CODE"], old["LLT_NAME"]):
        hits = index.get(norm(name), [])
        if len(hits) < 2:
            continue
        ambiguous += 1
        candidate_pts = {code_to_pt.get(hit) for hit in hits}
        if old_pt in candidate_pts:
            continue
        pt_changed.append(code)
        original_in_candidates["in_candidates" if code in hits else "not_in_candidates"] += 1
        group_size[len(hits)] += 1
        changed_names.add(norm(name))

    payload = {
        "unit": "27.1 current primary LLT entries in the ambiguous state",
        "ambiguous_entries": ambiguous,
        "pt_changed_entries": len(pt_changed),
        "pt_changed_pct": round(100 * len(pt_changed) / ambiguous, 4),
        "unique_names_in_pt_changed": len(changed_names),
        "original_code_in_candidates": dict(original_in_candidates),
        "candidate_group_size_distribution": {str(k): v for k, v in sorted(group_size.items())},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
