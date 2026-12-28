# -*- coding: utf-8 -*-
"""利用 2026-12-05 随机生成并填写的人工复核文件重算一致性与分歧。"""
import json
import os
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import openpyxl
import pandas as pd
from scipy.stats import beta
from sklearn.metrics import cohen_kappa_score

DATA = Path(os.environ.get(
    "P3_MANUAL_AUDIT_DIR",
    Path(__file__).resolve().parent.parent / "private_manual_audit",
))
OUT = DATA / "manual_audit_agreement_random.json"

DRIFT_W = DATA / "manual_audit_drift_200_random_w.xlsx"
DRIFT_Z = DATA / "manual_audit_drift_200_random_z.xlsx"
COLL_W = DATA / "manual_audit_collision_100_random_w.xlsx"
COLL_Z = DATA / "manual_audit_collision_100_random_z.xlsx"


def read_sheet_by_index(path, index):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[index]
    rows = []
    for r in range(2, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        rows.append(vals)
    wb.close()
    return rows, ws.title


def read_drift(path):
    rows, title = read_sheet_by_index(path, 2)
    return {
        str(r[1]): {"old": r[2], "new": r[3], "judge": r[8], "note": r[9]}
        for r in rows if r and r[8] is not None
    }, title


def read_coll(path):
    rows, title = read_sheet_by_index(path, 2)
    return {
        int(r[0]): {"name_cn": r[1], "n": r[2], "en": r[3], "pt": r[4],
                    "judge": r[5], "note": r[6]}
        for r in rows if r and r[5] is not None
    }, title


def ci_prop(k, n):
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return round(100 * lo, 2), round(100 * hi, 2)


def class_by_drift():
    df = pd.read_excel(DATA / "manual_audit_drift_200.xlsx", dtype=str)
    return {str(r["llt_code"]): r["class_space_onechar_other"] for _, r in df.iterrows()}


def class_by_coll():
    raw = pd.read_excel(DATA / "manual_audit_collision_100.xlsx", dtype=str)

    def key(s):
        return re.sub(r"[^a-z]", "", str(s).lower())

    out = {}
    for g, sub in raw.groupby("group_id"):
        ens = list(dict.fromkeys(sub["name_en"]))
        mn = 1.0
        for i in range(len(ens)):
            for j in range(i + 1, len(ens)):
                mn = min(mn, SequenceMatcher(None, key(ens[i]), key(ens[j])).ratio())
        out[int(g)] = "V" if mn >= 0.80 else ("D" if mn < 0.35 else "M")
    return out


def main():
    W, _ = read_drift(DRIFT_W)
    Z, _ = read_drift(DRIFT_Z)
    common = sorted(set(W) & set(Z))
    cls = class_by_drift()
    drift = {
        "n": len(common),
        "agree": sum(W[c]["judge"] == Z[c]["judge"] for c in common),
        "pct": round(100 * sum(W[c]["judge"] == Z[c]["judge"] for c in common) / len(common), 2),
        "kappa": round(float(cohen_kappa_score([W[c]["judge"] for c in common],
                                            [Z[c]["judge"] for c in common])), 4),
        "ci_agreement": ci_prop(sum(W[c]["judge"] == Z[c]["judge"] for c in common), len(common)),
        "expert_a_dist": dict(Counter(W[c]["judge"] for c in common)),
        "expert_b_dist": dict(Counter(Z[c]["judge"] for c in common)),
        "by_class": {
            "expert_a": {k: dict(Counter(W[c]["judge"] for c in common if cls.get(c) == k))
                         for k in ("space", "onechar", "other")},
            "expert_b": {k: dict(Counter(Z[c]["judge"] for c in common if cls.get(c) == k))
                         for k in ("space", "onechar", "other")},
        },
        "disagreements": [
            {"code": c, "w": [W[c]["judge"], W[c]["note"]],
             "z": [Z[c]["judge"], Z[c]["note"]],
             "old": W[c]["old"], "new": W[c]["new"]}
            for c in common if W[c]["judge"] != Z[c]["judge"]
        ],
    }

    CW, _ = read_coll(COLL_W)
    CZ, _ = read_coll(COLL_Z)
    ccommon = sorted(set(CW) & set(CZ))
    ccls = class_by_coll()
    collision = {
        "n": len(ccommon),
        "agree": sum(CW[g]["judge"] == CZ[g]["judge"] for g in ccommon),
        "pct": round(100 * sum(CW[g]["judge"] == CZ[g]["judge"] for g in ccommon) / len(ccommon), 2),
        "kappa": round(float(cohen_kappa_score([CW[g]["judge"] for g in ccommon],
                                            [CZ[g]["judge"] for g in ccommon])), 4),
        "ci_agreement": ci_prop(sum(CW[g]["judge"] == CZ[g]["judge"] for g in ccommon), len(ccommon)),
        "expert_a_dist": dict(Counter(CW[g]["judge"] for g in ccommon)),
        "expert_b_dist": dict(Counter(CZ[g]["judge"] for g in ccommon)),
        "by_class": {
            "expert_a": {k: dict(Counter(CW[g]["judge"] for g in ccommon if ccls.get(g) == k))
                         for k in ("V", "M", "D")},
            "expert_b": {k: dict(Counter(CZ[g]["judge"] for g in ccommon if ccls.get(g) == k))
                         for k in ("V", "M", "D")},
        },
        "disagreements": [
            {"group_id": g, "name_cn": CW[g]["name_cn"], "en": CW[g]["en"],
             "w": [CW[g]["judge"], CW[g]["note"]],
             "z": [CZ[g]["judge"], CZ[g]["note"]]}
            for g in ccommon if CW[g]["judge"] != CZ[g]["judge"]
        ],
    }
    OUT.write_text(json.dumps({"drift": drift, "collision": collision}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(json.dumps({"drift": drift, "collision": collision}, ensure_ascii=False, indent=1)[:5000])


if __name__ == "__main__":
    main()
