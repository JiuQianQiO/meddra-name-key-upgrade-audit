#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NCIt 首选名层九版解析；首选名按原始字符串精确比较，输出 aggregate_results/ncit_name_layer.json。"""
import collections
import io
import json
import os
import zipfile
from pathlib import Path

BASE = Path(os.environ.get("NCIT_DATA_DIR", r"D:/MedDRAData/NCIt 九版"))
VERSIONS = ["22.09d", "23.03d", "23.09d", "24.03d", "24.09e",
            "25.03e", "25.09e", "26.03e", "26.09d"]
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "ncit_name_layer.json"


def load(ver):
    path = BASE / f"Thesaurus_{ver}.FLAT.zip"
    active = {}
    with zipfile.ZipFile(path) as z:
        with z.open("Thesaurus.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8", errors="replace"):
                p = line.rstrip("\n").split("\t")
                if len(p) < 8:
                    continue
                if p[6] == "":
                    preferred = p[3].split("|")[0] if p[3] else ""
                    active[p[0]] = preferred
    return active


def resolve_pair(old, new):
    old_codes = set(old)
    new_codes = set(new)
    common = old_codes & new_codes
    renamed = sum(1 for c in common if old[c] != new[c])

    idx = collections.defaultdict(set)
    for c in new_codes:
        if new[c]:
            idx[new[c]].add(c)
    groups = {k: v for k, v in idx.items() if len(v) >= 2}
    coll_terms = set()
    for v in groups.values():
        coll_terms |= v

    unique = multi = lost = 0
    for c in old_codes:
        hits = idx.get(old[c], set())
        if not hits:
            lost += 1
        elif len(hits) == 1:
            unique += 1
        else:
            multi += 1

    n = len(old_codes)
    return {
        "old_active": n,
        "new_active": len(new_codes),
        "common": len(common),
        "renamed": renamed,
        "rename_pct": round(100 * renamed / len(common), 2) if common else 0,
        "coll_groups": len(groups),
        "coll_terms": len(coll_terms),
        "coll_pct": round(100 * len(coll_terms) / len(new_codes), 4) if new_codes else 0,
        "unique": unique,
        "unique_pct": round(100 * unique / n, 2) if n else 0,
        "multi": multi,
        "multi_pct": round(100 * multi / n, 2) if n else 0,
        "lost": lost,
        "lost_pct": round(100 * lost / n, 2) if n else 0,
    }


def main():
    maps = [load(v) for v in VERSIONS]
    rows = []
    for i in range(len(maps) - 1):
        pair = f"{VERSIONS[i]}->{VERSIONS[i+1]}"
        row = resolve_pair(maps[i], maps[i + 1])
        row["pair"] = pair
        rows.append(row)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
