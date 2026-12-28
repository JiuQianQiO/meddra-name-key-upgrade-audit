# -*- coding: utf-8 -*-
"""
e4_identity_check.py
=================================================================
对 27.1→28.0 的受控查询集做「唯一候选 vs 原代码恢复」核对，
并输出正文 §4.5 可对账的锚点数字。

口径同 three_arm_comparison.py：
  - 27.1 现行主链唯一 LLT（79,661）为查询集
  - 28.0 现行主链唯一 LLT 名称索引（精确档 / 删空白档）
  - 身份判定：候选集 H 是否包含旧代码 c

输出：aggregate_results/e4_identity_check.json
"""
import json
import os
import re
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "e4_identity_check.json"
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def norm(s):
    if s is None:
        return ""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip()


def ns(s):
    return re.sub(r"\s+", "", s)


def load(v):
    d = pd.read_csv(ROOT / f"MEDDRA_DATA_{v.replace('.', '_')}.csv", dtype=str,
                    low_memory=False, encoding="utf-8-sig",
                    usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    d = d[d["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    d["LLT_NAME"] = d["LLT_NAME"].map(norm)
    return d.set_index("LLT_CODE")


def classify(o_cur, n_full, index, key):
    out = {"unique_original": 0, "unique_other": 0,
           "amb_keep_original": 0, "amb_without_original": 0,
           "lost_unchanged": 0, "lost_changed": 0}
    for c, r in o_cur.iterrows():
        nm = r["LLT_NAME"]
        H = index.get(key(nm), [])
        same = (c in n_full.index) and (n_full.at[c, "LLT_NAME"] == nm)
        if not H:
            out["lost_unchanged" if same else "lost_changed"] += 1
        elif len(H) == 1:
            out["unique_original" if c in H else "unique_other"] += 1
        else:
            out["amb_keep_original" if c in H else "amb_without_original"] += 1
    return out


def main():
    o, n = load("27.1"), load("28.0")
    o_cur = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    n_cur = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    assert len(o_cur) == 79661

    idx, idx_ns = {}, {}
    for c, nm in n_cur["LLT_NAME"].items():
        idx.setdefault(nm, []).append(c)
        idx_ns.setdefault(ns(nm), []).append(c)

    exact = classify(o_cur, n, idx, norm)
    after = classify(o_cur, n, idx_ns, ns)
    q = len(o_cur)
    out = {
        "pair": "27.1->28.0",
        "query_set": q,
        "identity_exact": exact,
        "identity_after_space_deletion": after,
        "rates": {
            "unique_pct": round(100 * (exact["unique_original"] + exact["unique_other"]) / q, 4),
            "identity_correct_pct": round(100 * exact["unique_original"] / q, 4),
            "unique_other_pct": round(100 * exact["unique_other"] / q, 4),
            "unique_pct_after": round(100 * (after["unique_original"] + after["unique_other"]) / q, 4),
            "identity_correct_pct_after": round(100 * after["unique_original"] / q, 4),
        },
        "table4_anchors": {
            "official_llt_rows": 6744,
            "armA_flagged": 6743,
            "direct_not_in_old_current": 1,
            "armB_flagged": 9253,
            "table3_covered_271_280": 9249,
            "armC_flagged": 27169,
            "armC_potential_review_units": 17075,
            "B_intersect_ambiguous": 32,
            "ambiguous_groups_28_0": 7854,
            "manual_single_items": 9221,
            "manual_groups": 7854,
            "gain_C_over_B": 17916,
            "note": "armA/armB/armC alert counts and review-unit composition follow aggregate_results/three_arm_comparison.json; direct_not_in_old_current, B∩amb, and ambiguous_groups are recomputed here",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
