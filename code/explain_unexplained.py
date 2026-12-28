# -*- coding: utf-8 -*-
"""
explain_unexplained.py
=================================================================
归因：展开官方台账后仍然对不上的 108 条，到底是什么？

逐条判定每条「我方判为变化、展开后仍无官方记录」的 LLT，落入哪一类：

  A  PT 名变了、PT 在官方 PT 记录里，但展开没匹配上
     （说明该 LLT 名与 PT 旧名并不相同，只是看着像）
  B  PT 名变了、但 PT 不在官方 PT 记录里
     （PT 层漏记 → 下游自然无法跟随）
  C  PT 名没变，是 LLT 自己改名
     （纯 LLT 层变更，官方完全未记）
  D  其他（旧名在新版已不存在、代码消失等）

输出
----
1) official_rename_unexplained.xlsx  逐条明细（含分类与判定依据）
2) official_rename_unexplained.json  分类统计
"""
import glob
import json
import os
import re
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(r"D:/MedDRAData")
VRDIR = Path(os.environ.get("MEDDRA_VR_DIR", str(ROOT / "raw_version_reports")))
OUT = Path(os.environ.get(
    "MEDDRA_ANALYSIS_OUTPUT_DIR",
    Path(__file__).resolve().parent.parent / "outputs",
))
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]
PAIRS = [("25.1", "26.0"), ("26.0", "26.1"), ("26.1", "27.0"), ("27.0", "27.1"),
         ("27.1", "28.0"), ("28.0", "28.1"), ("28.1", "29.0"), ("29.0", "29.1")]


def norm(s):
    if s is None:
        return ""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip()


def load_snap(ver):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    df = pd.read_csv(p, dtype=str, low_memory=False, encoding="utf-8-sig",
                     usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME", "PRIMARY_SOC_FG"])
    df = df[df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    return df.set_index("LLT_CODE")


def read_vr(ev):
    hits = glob.glob(str(VRDIR / ev / "**" / f"version_report_*_Chinese.xlsx"), recursive=True)
    if not hits:
        return None
    wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
    name = next((s for s in wb.sheetnames if "名称变更" in s), None)
    rows = []
    if name:
        for i, r in enumerate(wb[name].iter_rows(values_only=True)):
            if i == 0 or not r or r[0] in (None, ""):
                continue
            rows.append((str(r[0]).strip(), norm(r[1]), norm(r[2]), str(r[3]).strip()))
    wb.close()
    return rows


def run(sv, ev):
    vr = read_vr(ev)
    if vr is None:
        return None
    o, n = load_snap(sv), load_snap(ev)
    direct = {c: (a, b) for c, a, b, lv in vr if lv == "LLT"}
    pts = {c: (a, b) for c, a, b, lv in vr if lv == "PT"}

    by_pt = {}
    for c, r in o.iterrows():
        by_pt.setdefault(r["PT_CODE"], []).append(c)

    follow = {}
    for pt_code, (pt_old, pt_new) in pts.items():
        for llt in by_pt.get(pt_code, []):
            if llt in direct:
                continue
            if norm(o.at[llt, "LLT_NAME"]) == pt_old:
                follow[llt] = pt_code

    common = o.index.intersection(n.index)
    changed = {c for c in common if norm(o.at[c, "LLT_NAME"]) != norm(n.at[c, "LLT_NAME"])}
    missing = changed - set(direct) - set(follow)

    recs = []
    for c in sorted(missing):
        llt_old, llt_new = norm(o.at[c, "LLT_NAME"]), norm(n.at[c, "LLT_NAME"])
        pt_code = o.at[c, "PT_CODE"]
        pt_old, pt_new = norm(o.at[c, "PT_NAME"]), norm(n.at[c, "PT_NAME"])
        pt_changed = pt_old != pt_new
        pt_in_off = pt_code in pts
        if pt_in_off and pt_changed:
            kind = "A_PT已记_但LLT名不同"
        elif pt_changed and not pt_in_off:
            kind = "B_PT层漏记"
        elif not pt_changed:
            kind = "C_纯LLT改名"
        else:
            kind = "D_其他"
        recs.append({
            "pair": f"{sv}->{ev}", "llt_code": c,
            "llt_old": llt_old, "llt_new": llt_new,
            "pt_code": pt_code, "pt_old": pt_old, "pt_new": pt_new,
            "pt_changed": pt_changed, "pt_in_official": pt_in_off,
            "kind": kind,
            "old_eq_pt_old": llt_old == pt_old,
            "edit_len": len(llt_new) - len(llt_old),
        })
    return recs


if __name__ == "__main__":
    allrecs = []
    for sv, ev in PAIRS:
        r = run(sv, ev)
        if r:
            allrecs.extend(r)
    df = pd.DataFrame(allrecs)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_excel(OUT / "official_rename_unexplained.xlsx", index=False)

    print(f"展开后仍缺合计 {len(df)} 条\n")
    print("按类型：")
    print(df["kind"].value_counts().to_string())
    print("\n按版本对：")
    print(df.groupby("pair").size().to_string())

    if len(df):
        print("\n各类样例：")
        for k, g in df.groupby("kind"):
            print(f"\n--- {k}（{len(g)} 条）---")
            for _, r in g.head(3).iterrows():
                print(f"  {r['llt_code']} {r['llt_old']!r} -> {r['llt_new']!r}"
                      f" | PT: {r['pt_old']!r} -> {r['pt_new']!r}")

    stats = {
        "total": len(df),
        "by_kind": df["kind"].value_counts().to_dict() if len(df) else {},
        "by_pair": df.groupby("pair").size().to_dict() if len(df) else {},
        "old_eq_pt_old": int(df["old_eq_pt_old"].sum()) if len(df) else 0,
    }
    (OUT / "official_rename_unexplained.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已写 official_rename_unexplained.xlsx / .json")
