# -*- coding: utf-8 -*-
"""
expand_official_rename.py
=================================================================
PT→LLT 展开算子：把官方「术语名称变更」从 PT 级台账展开成 LLT 级清单。

为什么需要
----------
官方对「与 PT 同名的 LLT」不单列改名记录——PT 改名时同名 LLT 自动跟随，
官方只在 PT 层记一条（实测：独立译名 LLT 覆盖 98.8%，同名副本只 13.9%）。
但下游系统是按 LLT 名逐条匹配的，需要展开后的清单。

规则
----
对官方每一条 PT 级改名记录（pt_code, pt_old, pt_new）：
    在旧版快照中找所有满足
        PT_CODE == pt_code  且  LLT_NAME == pt_old
    的 LLT，记为「随 PT 改名」，其新名取 pt_new。
这些 LLT 若官方已有直接的 LLT 记录，以直接记录为准（不重复展开）。

输出
----
1) official_rename_expanded_<v>.xlsx
     sheet "data"  : LLT 级展开清单（含 source: direct / pt_follow）
     sheet "stats" : 覆盖统计
2) official_rename_expanded_<v>.json
3) 控制台打印覆盖前后对比

用法
----
    python expand_official_rename.py 28.0
    python expand_official_rename.py            # 跑全部八对
"""
import glob
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
VRDIR = Path(os.environ.get("MEDDRA_VR_DIR", str(ROOT / "raw_version_reports")))
OUT = Path(os.environ.get(
    "MEDDRA_ANALYSIS_OUTPUT_DIR",
    Path(__file__).resolve().parent.parent / "outputs",
))
AGG_OUT = Path(os.environ.get(
    "MEDDRA_AGGREGATE_OUTPUT_DIR",
    Path(__file__).resolve().parent.parent / "aggregate_results",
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
                     usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME",
                              "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    df = df[df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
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
        return None
    wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
    name = None
    for s in wb.sheetnames:
        if "名称变更" in s:
            name = s
            break
    rows = []
    if name:
        for i, r in enumerate(wb[name].iter_rows(values_only=True)):
            if i == 0 or not r or r[0] in (None, ""):
                continue
            rows.append((str(r[0]).strip(), norm(r[1]), norm(r[2]), str(r[3]).strip()))
    wb.close()
    return rows


def expand(sv, ev, write=True):
    vr = read_vr(ev)
    if vr is None:
        return None
    o, n = load_snap(sv), load_snap(ev)

    direct = {c: (a, b) for c, a, b, lv in vr if lv == "LLT"}
    pts = {c: (a, b) for c, a, b, lv in vr if lv == "PT"}

    # LLT 按 PT 分组（旧版）
    by_pt = {}
    for c, r in o.iterrows():
        by_pt.setdefault(r["PT_CODE"], []).append(c)

    candidates = {}
    for pt_code, (pt_old, pt_new) in pts.items():
        for llt in by_pt.get(pt_code, []):
            if llt in direct:
                continue
            if norm(o.at[llt, "LLT_NAME"]) == pt_old:
                candidates[llt] = (pt_old, pt_new, pt_code)

    status_counts = Counter()
    follow = {}
    for llt, (pt_old, pt_new, pt_code) in candidates.items():
        if llt not in n.index:
            status = "code_absent"
        elif str(n.at[llt, "LLT_CURRENCY"]).upper() != "Y":
            status = "retired"
        elif str(n.at[llt, "PT_CODE"]) != pt_code:
            status = "parent_changed"
        elif norm(n.at[llt, "LLT_NAME"]) == pt_new:
            status = "followed"
            follow[llt] = (pt_old, pt_new, pt_code)
        elif norm(n.at[llt, "LLT_NAME"]) == pt_old:
            status = "name_unchanged"
        else:
            status = "name_changed_other"
        status_counts[status] += 1

    common = o.index.intersection(n.index)
    changed = {c for c in common if norm(o.at[c, "LLT_NAME"]) != norm(n.at[c, "LLT_NAME"])}

    cov_direct = changed & set(direct)
    cov_follow = changed & set(follow)
    cov_all = cov_direct | cov_follow
    left = changed - cov_all

    stats = {
        "pair": f"{sv}->{ev}",
        "official_llt_direct": len(direct),
        "official_pt": len(pts),
        "expanded_from_pt": len(candidates),
        "expanded_correct": len(follow),
        "expanded_correct_pct": round(100 * len(follow) / len(candidates), 1) if candidates else None,
        "expanded_failed": len(candidates) - len(follow),
        "failure_categories": {
            key: value for key, value in status_counts.items() if key != "followed"
        },
        "changed": len(changed),
        "covered_direct": len(cov_direct),
        "covered_by_expansion": len(cov_follow),
        "covered_total": len(cov_all),
        "coverage_before_pct": round(100 * len(cov_direct) / len(changed), 1),
        "coverage_after_pct": round(100 * len(cov_all) / len(changed), 1),
        "still_missing": len(left),
        "missing_is_PT_same_name": sum(
            1 for c in left if norm(o.at[c, "LLT_NAME"]) == norm(o.at[c, "PT_NAME"])),
    }

    if write:
        OUT.mkdir(parents=True, exist_ok=True)
        recs = []
        for c in sorted(cov_direct):
            recs.append({"llt_code": c, "old_name": norm(o.at[c, "LLT_NAME"]),
                         "new_name": norm(n.at[c, "LLT_NAME"]),
                         "source": "direct", "pt_code": o.at[c, "PT_CODE"],
                         "pt_old": o.at[c, "PT_NAME"], "pt_new": ""})
        for c in sorted(cov_follow):
            recs.append({"llt_code": c, "old_name": norm(o.at[c, "LLT_NAME"]),
                         "new_name": follow[c][1],
                         "source": "pt_follow", "pt_code": follow[c][2],
                         "pt_old": follow[c][0], "pt_new": follow[c][1]})
        df = pd.DataFrame(recs)
        xp = OUT / f"official_rename_expanded_{ev}.xlsx"
        with pd.ExcelWriter(xp, engine="openpyxl") as w:
            df.to_excel(w, sheet_name="data", index=False)
            pd.DataFrame([stats]).T.reset_index().rename(
                columns={"index": "指标", 0: "值"}).to_excel(w, sheet_name="stats", index=False)
        (OUT / f"official_rename_expanded_{ev}.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    return stats


if __name__ == "__main__":
    args = sys.argv[1:]
    pairs = [(a, b) for a, b in PAIRS if (not args or b == args[0])]
    print(f"{'版本对':14s} {'官方LLT':>8s} {'展开':>6s} {'展开正确':>8s} "
          f"{'覆盖前':>7s} {'覆盖后':>7s} {'仍缺':>6s}")
    allst = []
    for sv, ev in pairs:
        st = expand(sv, ev, write=True)
        if not st:
            print(f"{sv}->{ev}: 无 VR")
            continue
        allst.append(st)
        print(f"{st['pair']:14s} {st['official_llt_direct']:8d} {st['expanded_from_pt']:6d} "
              f"{st['expanded_correct_pct']:7.1f}% {st['coverage_before_pct']:6.1f}% "
              f"{st['coverage_after_pct']:6.1f}% {st['still_missing']:6d}")
    if len(allst) > 1:
        AGG_OUT.mkdir(parents=True, exist_ok=True)
        (AGG_OUT / "official_rename_expanded_all.json").write_text(
            json.dumps(allst, ensure_ascii=False, indent=2), encoding="utf-8")
