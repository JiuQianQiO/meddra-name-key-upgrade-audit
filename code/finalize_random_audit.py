# -*- coding: utf-8 -*-
"""将固定种子 20261205 的新人工复核轮作为论文主样本，并按 42 文件建议仲裁。"""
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
DRIFT_W = DATA / "manual_audit_drift_200_random_w.xlsx"
DRIFT_Z = DATA / "manual_audit_drift_200_random_z.xlsx"
COLL_W = DATA / "manual_audit_collision_100_random_w.xlsx"
COLL_Z = DATA / "manual_audit_collision_100_random_z.xlsx"

DRIFT_ADJ = {"10090146": ("否", "罗马数字符号Ⅱ与ASCII II互换，属编码规范化")}
COLL_ADJ = {
    39: ("是", "Telangiosis 与 Capillary disorder 均指毛细血管疾病；与毛细血管扩张区分"),
    67: ("是", "dilatation 在疾病语境取管腔增宽义；手术义由 PT 10057203 单独承载"),
}


def ci(k, n):
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return round(100 * lo, 2), round(100 * hi, 2)


def read_drift(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"]
    out = {}
    for r in range(2, ws.max_row + 1):
        code = str(ws.cell(r, 2).value)
        out[code] = {
            "pair": ws.cell(r, 1).value,
            "old": ws.cell(r, 3).value,
            "new": ws.cell(r, 4).value,
            "judge": ws.cell(r, 9).value,
            "note": ws.cell(r, 10).value,
        }
    wb.close()
    return out


def read_coll(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["组级判定"]
    out = {}
    for r in range(2, ws.max_row + 1):
        gid = int(ws.cell(r, 1).value)
        out[gid] = {
            "name_cn": ws.cell(r, 2).value,
            "n": ws.cell(r, 3).value,
            "en": ws.cell(r, 4).value,
            "pt": ws.cell(r, 5).value,
            "judge": ws.cell(r, 6).value,
            "note": ws.cell(r, 7).value,
        }
    wb.close()
    return out


def drift_classes():
    src = pd.read_excel(DATA / "resample" / "drift_200_resampled_s20261205.xlsx", dtype={"llt_code": str})
    return {str(r.llt_code): r.class_space_onechar_other for _, r in src.iterrows()}


def coll_classes():
    src = pd.read_excel(DATA / "resample" / "collision_100_resampled_s20261205.xlsx", dtype={"llt_code": str})
    out = {}
    for gid, sub in src.groupby("group_id"):
        ens = list(dict.fromkeys(sub.name_en))
        def key(s):
            return re.sub(r"[^a-z]", "", str(s).lower())
        ratios = [SequenceMatcher(None, key(a), key(b)).ratio()
                  for i, a in enumerate(ens) for b in ens[i + 1:]]
        lo = min(ratios)
        hi = max(ratios)
        out[int(gid)] = "V" if lo >= 0.80 else ("D" if hi < 0.35 else "M")
    return out


def make_deidentified(W, Z, CW, CZ, final_d, final_c, dc, cc):
    drift_rows = []
    for code in sorted(W):
        drift_rows.append({
            "pair": W[code]["pair"],
            "llt_code": code,
            "old_cn": W[code]["old"],
            "new_cn": W[code]["new"],
            "class": dc.get(code, "?"),
            "expert_A": W[code]["judge"],
            "expert_B": Z[code]["judge"],
            "agree": W[code]["judge"] == Z[code]["judge"],
            "final": final_d[code],
            "adjudication_note": DRIFT_ADJ.get(code, ("", ""))[1] if W[code]["judge"] != Z[code]["judge"] else None,
            "note_A": W[code]["note"],
            "note_B": Z[code]["note"],
        })
    coll_rows = []
    for gid in sorted(CW):
        coll_rows.append({
            "group_id": gid,
            "name_cn": CW[gid]["name_cn"],
            "n_members": CW[gid]["n"],
            "name_en_all": CW[gid]["en"],
            "pt_name": CW[gid]["pt"],
            "expert_A": CW[gid]["judge"],
            "expert_B": CZ[gid]["judge"],
            "agree": CW[gid]["judge"] == CZ[gid]["judge"],
            "final": final_c[gid],
            "adjudication_note": COLL_ADJ.get(gid, ("", ""))[1] if CW[gid]["judge"] != CZ[gid]["judge"] else None,
            "note_A": CW[gid]["note"],
            "note_B": CZ[gid]["note"],
        })
    with pd.ExcelWriter(DATA / "manual_audit_deidentified.xlsx", engine="openpyxl") as w:
        pd.DataFrame(drift_rows).to_excel(w, sheet_name="名称变化200条", index=False)
        pd.DataFrame(coll_rows).to_excel(w, sheet_name="同名多码100组", index=False)


def main():
    W, Z = read_drift(DRIFT_W), read_drift(DRIFT_Z)
    CW, CZ = read_coll(COLL_W), read_coll(COLL_Z)
    dc, cc = drift_classes(), coll_classes()

    final_d = {c: v["judge"] for c, v in Z.items()}
    final_d["10090146"] = DRIFT_ADJ["10090146"][0]
    final_c = {g: v["judge"] for g, v in CZ.items()}
    for g, (j, _) in COLL_ADJ.items():
        final_c[g] = j

    assert set(W) == set(Z) == set(final_d)
    assert set(CW) == set(CZ) == set(final_c)

    agree_d = sum(W[c]["judge"] == Z[c]["judge"] for c in W)
    agree_c = sum(CW[g]["judge"] == CZ[g]["judge"] for g in CW)
    by_d = defaultdict(Counter)
    for c, j in final_d.items():
        by_d[dc[c]][j] += 1
    by_c = defaultdict(Counter)
    for g, j in final_c.items():
        by_c[cc[g]][j] += 1

    diff = sum(j == "否" for j in final_c.values())
    out = {
        "source": "seed 20261205 resampled audit; arbitration per paper/42_待仲裁三条分析_2026-12-05.md",
        "drift": {
            "n": len(W),
            "expert_a_dist": dict(Counter(v["judge"] for v in W.values())),
            "expert_b_dist": dict(Counter(v["judge"] for v in Z.values())),
            "agreement": {
                "agree": agree_d,
                "pct": round(100 * agree_d / len(W), 2),
                "kappa": round(float(cohen_kappa_score(
                    [W[c]["judge"] for c in sorted(W)],
                    [Z[c]["judge"] for c in sorted(Z)])), 4),
                "ci": ci(agree_d, len(W)),
            },
            "dist": dict(Counter(final_d.values())),
            "by_class": {k: dict(v) for k, v in by_d.items()},
            "disagreements": [
                {"code": c, "w": [W[c]["judge"], W[c]["note"]],
                 "z": [Z[c]["judge"], Z[c]["note"]], "final": final_d[c],
                 "reason": DRIFT_ADJ[c][1]}
                for c in sorted(W) if W[c]["judge"] != Z[c]["judge"]
            ],
        },
        "collision": {
            "n": len(CW),
            "expert_a_dist": dict(Counter(v["judge"] for v in CW.values())),
            "expert_b_dist": dict(Counter(v["judge"] for v in CZ.values())),
            "agreement": {
                "agree": agree_c,
                "pct": round(100 * agree_c / len(CW), 2),
                "kappa": round(float(cohen_kappa_score(
                    [CW[g]["judge"] for g in sorted(CW)],
                    [CZ[g]["judge"] for g in sorted(CZ)])), 4),
                "ci": ci(agree_c, len(CW)),
            },
            "dist": dict(Counter(final_c.values())),
            "by_class": {k: dict(v) for k, v in by_c.items()},
            "disagreements": [
                {"group_id": g, "w": [CW[g]["judge"], CW[g]["note"]],
                 "z": [CZ[g]["judge"], CZ[g]["note"]], "final": final_c[g],
                 "reason": COLL_ADJ[g][1]}
                for g in sorted(CW) if CW[g]["judge"] != CZ[g]["judge"]
            ],
            "different": diff,
            "different_pct": round(100 * diff / len(CW), 2),
            "ci_different": ci(diff, len(CW)),
        },
    }
    (DATA / "manual_audit_agreement.json").write_text(
        json.dumps({"drift": out["drift"], "collision": out["collision"]},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "manual_audit_adjudicated.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    make_deidentified(W, Z, CW, CZ, final_d, final_c, dc, cc)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
