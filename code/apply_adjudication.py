# -*- coding: utf-8 -*-
"""应用仲裁结论，生成最终计数（漂移/撞名）。"""
import json
import os
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import openpyxl
import pandas as pd
from scipy.stats import beta

DATA = Path(os.environ.get(
    "P3_MANUAL_AUDIT_DIR",
    Path(__file__).resolve().parent.parent / "private_manual_audit",
))
BLIND = Path(os.environ.get("P3_BLIND_AUDIT_DIR", DATA))
ADJ = DATA / "manual_audit_adjudication.xlsx"
OUT = DATA / "manual_audit_adjudicated.json"


def read_adj():
    wb = openpyxl.load_workbook(ADJ, data_only=True)
    ws = wb["待仲裁"]
    out = []
    for i in range(2, ws.max_row + 1):
        out.append({
            "id": ws.cell(row=i, column=1).value,
            "type": ws.cell(row=i, column=2).value,
            "table": ws.cell(row=i, column=3).value,
            "key": ws.cell(row=i, column=4).value,
            "judge": ws.cell(row=i, column=10).value,
            "note": ws.cell(row=i, column=11).value,
        })
    wb.close()
    return out


def read_drift(p):
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["Sheet1"]
    d = {}
    for i in range(2, ws.max_row + 1):
        c = str(ws.cell(row=i, column=2).value)
        d[c] = ws.cell(row=i, column=9).value
    wb.close()
    return d


def read_coll(p):
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["组级判定"]
    d = {}
    for i in range(2, ws.max_row + 1):
        g = int(ws.cell(row=i, column=1).value)
        d[g] = ws.cell(row=i, column=6).value
    wb.close()
    return d


def ci(k, n):
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return round(100 * lo, 2), round(100 * hi, 2)


def main():
    adj = read_adj()
    A = read_drift(BLIND / "w_manual_audit_drift_200_blind.xlsx")
    B = read_drift(BLIND / "z_manual_audit_drift_200_blind - 副本（已填写）.xlsx")
    CA = read_coll(BLIND / "w_manual_audit_collision_100_group_level.xlsx")
    CB = read_coll(BLIND / "z_manual_audit_collision_100_group_level - 副本（已填写）.xlsx")

    final_drift = dict(B)
    final_coll = dict(CB)
    for x in adj:
        if x["table"] == "漂移":
            final_drift[str(x["key"])] = x["judge"]
        elif x["table"] == "撞名":
            final_coll[int(x["key"])] = x["judge"]

    orig = pd.read_excel(DATA / "manual_audit_drift_200.xlsx", dtype=str)
    cls = {str(r["llt_code"]): r["class_space_onechar_other"] for _, r in orig.iterrows()}
    by_cls = defaultdict(Counter)
    for c, j in final_drift.items():
        by_cls[cls.get(c, "?")][j] += 1

    raw = pd.read_excel(DATA / "manual_audit_collision_100.xlsx")

    def key(s):
        return re.sub(r"[^a-z]", "", str(s).lower())

    classes = {}
    for g, sub in raw.groupby("group_id"):
        ens = list(dict.fromkeys(sub["name_en"]))
        mn = 1.0
        for i in range(len(ens)):
            for j in range(i + 1, len(ens)):
                mn = min(mn, SequenceMatcher(None, key(ens[i]), key(ens[j])).ratio())
        classes[int(g)] = "V" if mn >= 0.80 else ("D" if mn < 0.35 else "M")

    coll_cls = defaultdict(Counter)
    for g, j in final_coll.items():
        coll_cls[classes[g]][j] += 1

    n = len(final_coll)
    diff = sum(1 for j in final_coll.values() if j == "否")
    unc = sum(1 for j in final_coll.values() if j == "不确定")

    out = {
        "source": "manual_audit_adjudication.xlsx (two independent PV experts; ARB-01 third independent adjudicator)",
        "drift": {
            "n": len(final_drift),
            "dist": dict(Counter(final_drift.values())),
            "by_class": {k: dict(v) for k, v in by_cls.items()},
            "agreement_after_adjudication": {
                "n": len(final_drift),
                "agree_with_b": sum(1 for c in final_drift if final_drift[c] == B[c]),
            },
        },
        "collision": {
            "n": n,
            "dist": dict(Counter(final_coll.values())),
            "by_class": {k: dict(v) for k, v in coll_cls.items()},
            "different": diff,
            "uncertain": unc,
            "different_pct": round(100 * diff / n, 2),
            "ci_different": ci(diff, n),
            "ci_different_including_uncertain": ci(diff + unc, n),
        },
        "changes": adj,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1)[:2500])


if __name__ == "__main__":
    main()
