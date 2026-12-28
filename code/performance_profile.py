"""Profile the 79,661-term MedDRA 27.1 -> 28.0 resolve benchmark.

This is the timing evidence for the claim in Section 3.6 that one target
version comparison completes in under one minute on a local single-thread run.
Only public column names and aggregate counts are written; no MedDRA term
contents are exported.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd
import psutil


ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "performance_profile.json"
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def norm(name: str | None) -> str:
    if name is None:
        return ""
    text = str(name)
    for char in INVIS:
        text = text.replace(char, " ")
    return re.sub(r"\s+", " ", text).strip()


def load_frame(version: str) -> pd.DataFrame:
    path = ROOT / f"MEDDRA_DATA_{version.replace('.', '_')}.csv"
    df = pd.read_csv(
        path,
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    df = df[(df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y")]
    return df.drop_duplicates("LLT_CODE")


def run_once() -> dict[str, float | int]:
    t0 = time.perf_counter()
    old = load_frame("27.1")
    new = load_frame("28.0")
    old = old[old["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    new = new[new["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    t_load = time.perf_counter() - t0

    t1 = time.perf_counter()
    index: dict[str, list[str]] = defaultdict(list)
    for code, name in zip(new["LLT_CODE"], new["LLT_NAME"]):
        index[norm(name)].append(code)
    t_index = time.perf_counter() - t1

    t2 = time.perf_counter()
    unique = ambiguous = lost = 0
    for _, name in old["LLT_NAME"].items():
        hits = index.get(norm(name), [])
        if not hits:
            lost += 1
        elif len(hits) == 1:
            unique += 1
        else:
            ambiguous += 1
    t_query = time.perf_counter() - t2

    return {
        "load_s": round(t_load, 4),
        "index_s": round(t_index, 4),
        "query_s": round(t_query, 4),
        "total_s": round(t_load + t_index + t_query, 4),
        "query_count": int(len(old)),
        "unique": unique,
        "ambiguous": ambiguous,
        "lost": lost,
    }


def main() -> int:
    env = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "logical_cpus": psutil.cpu_count(logical=True),
        "physical_cpus": psutil.cpu_count(logical=False),
        "total_ram_gb": round(psutil.virtual_memory().total / 2**30, 2),
    }
    runs = []
    peak_rss_mb = 0
    for _ in range(3):
        result = run_once()
        peak_rss_mb = max(peak_rss_mb, psutil.Process().memory_info().rss / 2**20)
        runs.append(result)

    totals = [run["total_s"] for run in runs]
    totals.sort()
    payload = {
        "environment": env,
        "full_runs": runs,
        "median_total_s": round(totals[1], 4),
        "min_total_s": round(totals[0], 4),
        "max_total_s": round(totals[-1], 4),
        "peak_process_rss_mb": round(peak_rss_mb, 2),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
