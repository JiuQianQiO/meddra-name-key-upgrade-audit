# -*- coding: utf-8 -*-
"""
e4_breakdown_authoritative.py
=================================================================
E4 拆解口径统一：在权威口径 9,279 下重算
「名称未变 / 已变 × 删空格后：唯一复活 / 落撞名组 / 仍失效」。

口径与 three_arm_comparison.py 完全一致：
  - 载入：PRIMARY_SOC_FG='Y' 主链，drop_duplicates('LLT_CODE')
  - 名称 norm：不可见字符→空格、折叠连续空白、strip
  - 查询集：27.1 现行（LLT_CURRENCY='Y'）全部 LLT
  - 新版索引：28.0 **现行** LLT 名称
  - 精确状态：lost / ambiguous / unique
  - 删空白档：把名称中的全部空白删除后重查（四档中最宽松一档）

输出：aggregate_results/e4_breakdown_authoritative.json
"""
import json
import os
import re
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "e4_breakdown_authoritative.json"
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def norm(s):
    if s is None:
        return ""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip()


def nospace(s):
    return re.sub(r"\s+", "", s)


def load(ver):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    df = pd.read_csv(
        p, dtype=str, low_memory=False, encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    df = df[df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    df["LLT_NAME"] = df["LLT_NAME"].map(norm)
    return df.set_index("LLT_CODE")


def main():
    o = load("27.1")
    n = load("28.0")
    o_cur = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    n_cur = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    assert len(o_cur) == 79661, f"查询集应为 79,661，实际 {len(o_cur)}"

    idx_exact, idx_ns = {}, {}
    for c, nm in n_cur["LLT_NAME"].items():
        idx_exact.setdefault(nm, []).append(c)
        idx_ns.setdefault(nospace(nm), []).append(c)

    rows = []
    for c, r in o_cur.iterrows():
        nm = r["LLT_NAME"]
        hits = idx_exact.get(nm, [])
        state = "lost" if not hits else ("unique" if len(hits) == 1 else "ambiguous")
        ns = idx_ns.get(nospace(nm), [])
        state_after = "lost" if not ns else ("unique" if len(ns) == 1 else "ambiguous")
        if state != "lost":
            rec = "not_lost"
        else:
            rec = "still_lost" if state_after == "lost" else ("recovered_unique" if state_after == "unique" else "recovered_ambiguous")
        name_same = (c in n.index) and (n.at[c, "LLT_NAME"] == nm)
        rows.append({"code": c, "state": state, "state_after": state_after, "rec": rec, "name_same": bool(name_same)})

    t = pd.DataFrame(rows).set_index("code")
    states = {k: int(v) for k, v in t["state"].value_counts().items()}
    states_after = {k: int(v) for k, v in t["state_after"].value_counts().items()}
    lost = t[t["state"] == "lost"]
    lost_n = len(lost)
    no_space = sum(1 for c in lost.index if " " not in o_cur.at[c, "LLT_NAME"])
    spaced = lost_n - no_space
    spaced_idx = [c for c in lost.index if " " in o_cur.at[c, "LLT_NAME"]]
    rec_counts = {k: int(v) for k, v in lost["rec"].value_counts().items()}
    spaced_counts = {k: int(v) for k, v in lost.loc[spaced_idx, "rec"].value_counts().items()}
    out = {
        "caliber": "three_arm_comparison.py load()/norm(); 27.1 current primary-chain LLT vs 28.0 current names; 删空白档=删除名称中全部空白后重查",
        "query_set": len(o_cur),
        "states_exact": states,
        "states_after_space_deletion": states_after,
        "unique_pct_after": round(100 * states_after.get("unique", 0) / len(o_cur), 4),
        "lost_total": lost_n,
        "lost_no_space_name": no_space,
        "lost_spaced_name": spaced,
        "space_deletion_outcome_lost_rows": rec_counts,
        "space_deletion_outcome_spaced_only": spaced_counts,
        "after_space_deletion_lost": states_after.get("lost", 0),
        "recovered_unique_row_level": rec_counts.get("recovered_unique", 0),
        "recovered_ambiguous": rec_counts.get("recovered_ambiguous", 0),
        "still_lost_spaced": spaced_counts.get("still_lost", 0),
        "net_unique_gain": states_after.get("unique", 0) - states.get("unique", 0),
        "unique_to_ambiguous_conversions": rec_counts.get("recovered_unique", 0) - (states_after.get("unique", 0) - states.get("unique", 0)),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
