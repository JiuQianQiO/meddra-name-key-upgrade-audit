# -*- coding: utf-8 -*-
"""English-name-layer Resolve sensitivity analysis for the eight MedDRA pairs.

Same query sets, candidate domains, normalization rules and three-state logic as
_audit_resolve2.py, applied to the official English names (LLT_NAME_EN) in the
same distribution files. Also reports code-level English Differ events per pair.
Aggregate copy: aggregate_results/resolve_en_sensitivity.json (manuscript S7).
"""
import json
import re
from collections import defaultdict

import pandas as pd

from _paths import DATA_DIR, OUT_DIR

PAIRS = [("25_1", "26_0"), ("26_0", "26_1"), ("26_1", "27_0"), ("27_0", "27_1"),
         ("27_1", "28_0"), ("28_0", "28_1"), ("28_1", "29_0"), ("29_0", "29_1")]
ZW = dict.fromkeys(map(ord, "\u200b\ufeff"), " ")


def fw(s):
    return re.sub(r"\s+", " ", s.translate(ZW)).strip() if isinstance(s, str) else ""


def nd(s):
    return re.sub(r"\s+", "", str(s).translate(ZW)) if isinstance(s, str) else ""


def load(v):
    df = pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv", dtype=str,
                     usecols=["LLT_CODE", "LLT_NAME", "LLT_NAME_EN", "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE")


def resolve(old, new, col, nf):
    ncur = new[new.LLT_CURRENCY == "Y"]
    idx = defaultdict(list)
    for c, nm in zip(ncur.LLT_CODE, ncur[col]):
        idx[nf(nm)].append(c)
    ocur = old[old.LLT_CURRENCY == "Y"]
    u = a = l = uo = ao = an = 0
    for c, nm in zip(ocur.LLT_CODE, ocur[col]):
        H = idx.get(nf(nm), [])
        if not H:
            l += 1
        elif len(H) == 1:
            u += 1
            uo += H[0] == c
        else:
            a += 1
            ao += c in H
            an += c not in H
    n = len(ocur)
    return dict(n=n, unique=u, ambiguous=a, lost=l, unique_original=uo, unique_other=u - uo,
                ambiguous_with_original=ao, ambiguous_without_original=an,
                unique_pct=round(u / n * 100, 2), ambiguous_pct=round(a / n * 100, 2),
                lost_pct=round(l / n * 100, 2),
                identity_concordance_pct=round(uo / u * 100, 2), recovery_pct=round(uo / n * 100, 2))


def differ(old, new, col, nf):
    a = old.set_index("LLT_CODE")[col]
    b = new.set_index("LLT_CODE")[col]
    shared = a.index.intersection(b.index)
    diff = [c for c in shared if nf(a[c]) != nf(b[c])]
    ws = sum(1 for c in diff if nd(a[c]) == nd(b[c]))
    return dict(shared=len(shared), differences=len(diff), whitespace=ws,
                whitespace_pct=round(ws / len(diff) * 100, 1) if diff else None)


def main():
    out = {"pairs": []}
    for v_old, v_new in PAIRS:
        old, new = load(v_old), load(v_new)
        row = {"pair": f"{v_old.replace('_', '.')}->{v_new.replace('_', '.')}"}
        for layer, col in (("zh", "LLT_NAME"), ("en", "LLT_NAME_EN")):
            row[layer] = {"norm_diff": resolve(old, new, col, fw),
                          "norm_del": resolve(old, new, col, nd),
                          "differ": differ(old, new, col, fw)}
        out["pairs"].append(row)
    pair_28 = out["pairs"][4]["en"]["norm_diff"]
    assert (pair_28["n"], pair_28["unique"], pair_28["lost"]) == (79661, 79658, 3), pair_28
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "_audit_resolve_en.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("English layer 27.1->28.0:", pair_28)


if __name__ == "__main__":
    main()
