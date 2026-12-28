import json
import sys

import pandas as pd

from _paths import DATA_DIR, OUT_DIR

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VERSIONS = ["25_1", "26_0", "26_1", "27_0", "27_1", "28_0", "28_1", "29_0", "29_1"]
COLS = ["LLT_CODE", "LLT_NAME", "LLT_CURRENCY", "PT_CODE", "PRIMARY_SOC_FG"]

out = {}
for version in VERSIONS:
    df = pd.read_csv(
        DATA_DIR / f"MEDDRA_DATA_{version}.csv",
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=COLS,
    )
    df["PRIMARY_SOC_FG"] = df["PRIMARY_SOC_FG"].astype(str).str.upper()
    primary = df[df["PRIMARY_SOC_FG"] == "Y"]
    result = {}
    for tag, frame in [("primary", primary), ("all", df)]:
        dup_mask = frame.duplicated("LLT_CODE", keep=False)
        dup_codes = frame.loc[dup_mask, "LLT_CODE"].nunique()
        dup_rows = int(dup_mask.sum())
        conflict = 0
        if dup_codes:
            grouped = frame.loc[dup_mask].groupby("LLT_CODE")
            for _, group in grouped:
                for col in ["LLT_NAME", "LLT_CURRENCY", "PT_CODE"]:
                    if group[col].astype(str).str.strip().nunique() > 1:
                        conflict += 1
                        break
        result[f"{tag}_dup_codes"] = int(dup_codes)
        result[f"{tag}_dup_rows"] = dup_rows
        result[f"{tag}_field_conflict_groups"] = int(conflict)
    out[version.replace("_", ".")] = result
    print(version.replace("_", "."), result, flush=True)

OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_primary_key_check.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1),
    encoding="utf-8",
)
print("WROTE _primary_key_check.json")
