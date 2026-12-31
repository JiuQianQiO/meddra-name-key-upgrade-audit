# -*- coding: utf-8 -*-
"""Recompute current primary-path LLT name-key collision groups for nine releases."""
from __future__ import annotations

import json
import re
from collections import defaultdict

import pandas as pd

from _paths import DATA_DIR, OUT_DIR


VERSIONS = ["25_1", "26_0", "26_1", "27_0", "27_1", "28_0", "28_1", "29_0", "29_1"]


def fold(value: object) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()


def name_key(value: object) -> str:
    return fold(value).lower()


def load_current(version: str) -> pd.DataFrame:
    frame = pd.read_csv(
        DATA_DIR / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    primary = frame["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"
    current = frame["LLT_CURRENCY"].astype(str).str.upper() == "Y"
    return frame[primary & current].drop_duplicates("LLT_CODE")


def main() -> None:
    payload = {}
    for version in VERSIONS:
        frame = load_current(version)
        groups: dict[str, int] = defaultdict(int)
        for name in frame["LLT_NAME"]:
            groups[name_key(name)] += 1
        total = int(len(frame))
        colliding = sum(count for count in groups.values() if count >= 2)
        label = version.replace("_", ".")
        payload[label] = {
            "n": total,
            "groups": sum(1 for count in groups.values() if count >= 2),
            "coll": colliding,
            "pct": round(100 * colliding / total, 2),
        }
        print(f"{label}: n={total} groups={payload[label]['groups']} coll={colliding}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "_audit_collision_9versions.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
