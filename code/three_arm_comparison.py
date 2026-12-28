# -*- coding: utf-8 -*-
"""
three_arm_comparison.py
=================================================================
三臂对照：官方台账、官方台账+展开、本文协议，谁更能提前预警升级失效？

为什么需要
----------
JBI 要求「与现有方法对比」。本文的对照对象不是模型，而是**下游现在能拿到的两种做法**：
  A  只用官方 Version Report 的 LLT 改名记录
  B  A + PT→LLT 展开（本文提出的算子）
  C  B + 撞名检测（本文完整协议）

真实状态按**系统实际行为**定义：系统存的是 (code, name)，升级后按 name 去新词典查。
  lost       新词典里查不到这个名字
  ambiguous  查得到，但对应多个 code，无法自动判定
  unique     查得到且唯一（不论是否同一 code）

注意 lost ≠ name changed：一个名字改了，旧名仍可能作为别的术语的名存在（撞名），
那时系统不会「查不到」，而是「查歧义」。这正是 C 臂要区分的。

输出
----
three_arm_comparison_<pair>.xlsx  三臂指标表 + 逐条明细
three_arm_comparison.json         汇总
"""
import glob
import json
import os
import re
from collections import Counter
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
VRDIR = Path(os.environ.get("MEDDRA_VR_DIR", str(ROOT / "raw_version_reports")))
OUT = Path(os.environ.get(
    "MEDDRA_ANALYSIS_OUTPUT_DIR",
    Path(__file__).resolve().parent.parent / "aggregate_results",
))
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def norm(s):
    if s is None:
        return ""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip()


def load(ver):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    df = pd.read_csv(p, dtype=str, low_memory=False, encoding="utf-8-sig",
                     usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME",
                              "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    df = df[df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    df["LLT_NAME"] = df["LLT_NAME"].map(norm)
    return df.set_index("LLT_CODE")


def read_vr(ev):
    long_report = ROOT / f"version_report_{ev}.long.cn.xlsx"
    if long_report.exists():
        df = pd.read_excel(long_report, dtype=str)
        df = df[df["change_type"] == "rename"].copy()
        df["lvl"] = df["detail"].map(
            lambda d: json.loads(d).get(f"{ev} 层级", "") if isinstance(d, str) else ""
        )
        return [
            (str(r.old_code).strip(), norm(r.old_name), norm(r.new_name), str(r.lvl).strip())
            for r in df.itertuples(index=False)
        ]

    hits = glob.glob(str(VRDIR / ev / "**" / f"version_report_*_Chinese.xlsx"), recursive=True)
    if not hits:
        raise FileNotFoundError(
            f"Missing {long_report.name} in {ROOT} and no raw version report under {VRDIR}"
        )
    wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
    name = next((s for s in wb.sheetnames if "名称变更" in s), None)
    rows = []
    for i, r in enumerate(wb[name].iter_rows(values_only=True)):
        if i == 0 or not r or r[0] in (None, ""):
            continue
        rows.append((str(r[0]).strip(), norm(r[1]), norm(r[2]), str(r[3]).strip()))
    wb.close()
    return rows


def run(sv="27.1", ev="28.0"):
    o, n = load(sv), load(ev)
    # 只对照「现行」LLT：停用词本就不该被预警，纳入会虚增 lost
    o = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    vr = read_vr(ev)
    direct = {c: (a, b) for c, a, b, lv in vr if lv == "LLT"}
    pts = {c: (a, b) for c, a, b, lv in vr if lv == "PT"}

    # 展开：PT 改名 → 旧版中与 PT 同名的 LLT
    by_pt = {}
    for c, r in o.iterrows():
        by_pt.setdefault(r["PT_CODE"], []).append(c)
    follow = {}
    for pt, (pold, pnew) in pts.items():
        for llt in by_pt.get(pt, []):
            if llt in direct:
                continue
            if norm(o.at[llt, "LLT_NAME"]) == pold:
                follow[llt] = pnew

    # 28.0 的名字索引（只收现行）
    name2codes = {}
    cur = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    for c, r in cur.iterrows():
        name2codes.setdefault(r["LLT_NAME"], []).append(c)

    # 真实状态：模拟「只能按名字查」的系统
    rows = []
    for c, r in o.iterrows():
        nm = r["LLT_NAME"]
        hits = name2codes.get(nm, [])
        state = "lost" if not hits else ("unique" if len(hits) == 1 else "ambiguous")
        rows.append({
            "code": c, "name": nm, "state": state,
            "n_hits": len(hits),
            "in_direct": c in direct, "in_follow": c in follow,
            "changed": (c in direct) or (c in follow),
        })
    t = pd.DataFrame(rows).set_index("code")
    print(f"{sv} 现行 LLT {len(t)} 条")
    print("真实状态分布:", t["state"].value_counts().to_dict(), "\n")

    lost = set(t.index[t["state"] == "lost"])
    amb = set(t.index[t["state"] == "ambiguous"])
    uniq = set(t.index[t["state"] == "unique"])

    arms = {
        "A 官方 VR（不展开）": set(t.index[t["in_direct"]]),
        "B 官方 VR + PT 展开": set(t.index[t["in_direct"] | t["in_follow"]]),
        "C B + 撞名检测": set(t.index[t["in_direct"] | t["in_follow"]]) | amb,
    }
    ambiguous_groups = int(t.loc[t["state"] == "ambiguous", "name"].nunique())
    record_level_units_c = len(arms["B 官方 VR + PT 展开"] - amb)
    potential_review_units_c = record_level_units_c + ambiguous_groups

    out = []
    for label, pred in arms.items():
        hit_lost = len(pred & lost)
        hit_amb = len(pred & amb)
        is_c = label.startswith("C ")
        potential_units = potential_review_units_c if is_c else len(pred)
        review_unit_type = "mixed_record_and_name_group" if is_c else "record"
        out.append({
            "arm": label,
            "flagged": len(pred),
            "alert_records": len(pred),
            "potential_review_units": potential_units,
            "review_unit_type": review_unit_type,
            **({"record_level_units": record_level_units_c,
                "multiple_candidate_name_groups": ambiguous_groups} if is_c else {}),
            "hit_lost": hit_lost,
            "lost_recall_pct": round(100 * hit_lost / len(lost), 1),
            "hit_ambiguous": hit_amb,
            "amb_recall_pct": round(100 * hit_amb / len(amb), 1) if amb else None,
            "false_alarm": len(pred & uniq),
            "flag_precision_pct": round(100 * (hit_lost + hit_amb) / len(pred), 1),
        })

    df = pd.DataFrame(out)
    print(df.to_string(index=False))

    # C 臂相对 B 的增量
    inc = out[2]["hit_ambiguous"] - out[1]["hit_ambiguous"]
    print(f"\nC 相对 B 的增量：多识别 {inc} 条歧义条目（B 完全无法预警这类）")
    print(f"B 相对 A 的增量：多识别 {out[1]['hit_lost'] - out[0]['hit_lost']} 条失效")

    OUT.mkdir(parents=True, exist_ok=True)
    t.reset_index().to_excel(OUT / f"three_arm_detail_{ev}.xlsx", index=False, sheet_name="detail")
    with pd.ExcelWriter(OUT / f"three_arm_comparison_{ev}.xlsx", engine="openpyxl") as w:
        df.to_excel(w, sheet_name="summary", index=False)
        t.reset_index().to_excel(w, sheet_name="detail", index=False)

    stats = {
        "pair": f"{sv}->{ev}",
        "total_active": len(t),
        "states": t["state"].value_counts().to_dict(),
        "ambiguous_groups": ambiguous_groups,
        "arms": out,
        "gain_B_over_A": out[1]["hit_lost"] - out[0]["hit_lost"],
        "gain_C_over_B": inc,
        "manual_units_C": {
            "record_level_units": record_level_units_c,
            "multiple_candidate_name_groups": ambiguous_groups,
            "potential_review_units": potential_review_units_c,
        },
    }
    (OUT / "three_arm_comparison.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已写 three_arm_comparison_28.0.xlsx / .json")


if __name__ == "__main__":
    run()
