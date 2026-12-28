# -*- coding: utf-8 -*-
"""
导出方案 B 预警集合（9,253）与 Expand 覆盖集合（9,249）的差集。

两个集合的口径：
- B：27.1 现行 LLT 查询集 ∩ (官方 LLT 更名 ∪ PT 同名展开候选)
- 覆盖：27.1 主链全部 LLT 的差分 ∩ (官方 LLT 更名 ∪ 展开且新名确实等于 PT 新名)

输出：b_vs_expand_gap.json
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
OUT = Path(__file__).resolve().parent / "b_vs_expand_gap.json"
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def norm(s):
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
    df["PT_NAME"] = df["PT_NAME"].map(norm)
    return df.set_index("LLT_CODE")


def read_vr(ev):
    hits = glob.glob(str(VRDIR / ev / "**" / "version_report_*_Chinese.xlsx"), recursive=True)
    wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
    name = next((s for s in wb.sheetnames if "名称变更" in s), None)
    rows = []
    for i, r in enumerate(wb[name].iter_rows(values_only=True)):
        if i == 0 or not r or r[0] in (None, ""):
            continue
        rows.append((str(r[0]).strip(), norm(r[1]), norm(r[2]), str(r[3]).strip()))
    wb.close()
    return rows


def build_follow(o, direct, pts):
    by_pt = {}
    for c, r in o.iterrows():
        by_pt.setdefault(r["PT_CODE"], []).append(c)
    follow = {}
    for pt, (pold, pnew) in pts.items():
        for llt in by_pt.get(pt, []):
            if llt in direct:
                continue
            if norm(o.at[llt, "LLT_NAME"]) == pold:
                follow[llt] = (pold, pnew, pt)
    return follow


def main():
    o_all = load("27.1")
    n = load("28.0")
    o_cur = o_all[o_all["LLT_CURRENCY"].astype(str).str.upper() == "Y"]

    vr = read_vr("28.0")
    direct = {c: (a, b) for c, a, b, lv in vr if lv == "LLT"}
    pts = {c: (a, b) for c, a, b, lv in vr if lv == "PT"}

    follow_all = build_follow(o_all, direct, pts)
    follow_cur = build_follow(o_cur, direct, pts)

    common = o_all.index.intersection(n.index)
    changed = {c for c in common if norm(o_all.at[c, "LLT_NAME"]) != norm(n.at[c, "LLT_NAME"])}

    # 方案 B
    A = set(o_cur.index) & set(direct)
    B = A | (set(o_cur.index) & set(follow_cur))

    # Expand 覆盖
    cov_direct = changed & set(direct)
    cov_follow = changed & set(follow_all)
    covered = cov_direct | cov_follow

    print("A:", len(A), "| B:", len(B), "| covered:", len(covered))
    print("follow_all:", len(follow_all), "| follow_cur:", len(follow_cur),
          "| cov_follow:", len(cov_follow))

    only_b = sorted(B - covered)
    only_cov = sorted(covered - B)
    print("B 有而覆盖无:", len(only_b), only_b)
    print("覆盖有而 B 无:", len(only_cov), only_cov)

    def detail(c):
        old = o_all.at[c, "LLT_NAME"] if c in o_all.index else None
        new = n.at[c, "LLT_NAME"] if c in n.index else None
        pt = o_all.at[c, "PT_CODE"] if c in o_all.index else None
        pt_old, pt_new = pts.get(pt, (None, None))
        cur27 = o_all.at[c, "LLT_CURRENCY"] if c in o_all.index else None
        cur28 = n.at[c, "LLT_CURRENCY"] if c in n.index else None
        return {
            "code": c,
            "old_name_27_1": old,
            "new_name_28_0": new,
            "changed": c in changed,
            "in_direct": c in direct,
            "in_follow_all": c in follow_all,
            "in_follow_cur": c in follow_cur,
            "pt_code": pt,
            "pt_old": pt_old,
            "pt_new": pt_new,
            "currency_27_1": cur27,
            "currency_28_0": cur28,
            "new_equals_pt_new": (new == pt_new) if new is not None and pt_new is not None else None,
        }

    rows_b = [detail(c) for c in only_b]
    rows_cov = [detail(c) for c in only_cov]

    for r in rows_b + rows_cov:
        print(json.dumps(r, ensure_ascii=False))

    out = {
        "pair": "27.1->28.0",
        "counts": {
            "A": len(A), "B": len(B), "covered": len(covered),
            "follow_all": len(follow_all), "follow_cur": len(follow_cur),
            "cov_follow": len(cov_follow),
            "only_B": len(only_b), "only_covered": len(only_cov),
            "diff": len(B) - len(covered),
        },
        "only_B": rows_b,
        "only_covered": rows_cov,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved", OUT)


if __name__ == "__main__":
    main()
