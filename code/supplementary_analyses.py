# -*- coding: utf-8 -*-
"""
supplementary_analyses.py
=================================================================
P0 剩余三项一次性补齐：
  ③ PT 层撞名          —— 「上移到 PT 即可消歧」是否成立的前提
  ① 八对漂移类型学      —— 28.0 的 83.7% 能不能代表其余七对
  ② norm 四档敏感性矩阵 —— 只报首尾三点是否隐藏了中间行为

输出
----
supp_pt_collision.json        ③
supp_pair_typology.json       ①
supp_norm_matrix.json         ②
supplementary_report.md       三者合并的人读版
"""
import json
import os
import re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
OUT = Path(os.environ.get(
    "MEDDRA_ANALYSIS_OUTPUT_DIR",
    Path(__file__).resolve().parent.parent / "aggregate_results",
))
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]
PAIRS = [("25.1", "26.0"), ("26.0", "26.1"), ("26.1", "27.0"), ("27.0", "27.1"),
         ("27.1", "28.0"), ("28.0", "28.1"), ("28.1", "29.0"), ("29.0", "29.1")]


def strip_invis(s):
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return s


def n0(s):                       # 精确
    return str(s).strip()


def n1(s):                       # 折叠空白
    return re.sub(r"\s+", " ", strip_invis(s)).strip()


def n2(s):                       # 仅删半角空格
    return strip_invis(s).replace(" ", "")


def n3(s):                       # 删全空白
    return re.sub(r"\s+", "", strip_invis(s))


NORMS = {"norm_0 精确": n0, "norm_1 折叠空白": n1, "norm_2 删U+0020": n2, "norm_3 删全空白": n3}


def load(ver, cols=("LLT_CODE", "LLT_NAME", "PT_CODE", "PRIMARY_SOC_FG", "LLT_CURRENCY")):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    d = pd.read_csv(p, dtype=str, low_memory=False, encoding="utf-8-sig", usecols=list(cols))
    d = d[d["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    return d


def cls3(a, b):
    if n3(a) == n3(b):
        return "space"
    if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
        return "onechar"
    return "other"


# ---------------- ③ PT 层撞名 ----------------
def pt_collision(ver="29.1"):
    cols = ("PT_CODE", "PT_NAME")
    d = pd.read_csv(ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv",
                    dtype=str, low_memory=False, encoding="utf-8-sig", usecols=list(cols))
    uniq = d.drop_duplicates("PT_CODE")
    uniq["k"] = uniq["PT_NAME"].map(n1)
    g = uniq.groupby("k").size()
    multi = g[g >= 2]
    out = {
        "version": ver,
        "pt_total": int(len(uniq)),
        "pt_name_collisions_groups": int(len(multi)),
        "pt_codes_in_collision": int(multi.sum()),
        "collision_pct": round(100 * multi.sum() / len(uniq), 3),
        "max_group": int(multi.max()) if len(multi) else 0,
        "examples": [{"name": k, "n": int(v)} for k, v in multi.sort_values(ascending=False).head(5).items()],
    }
    return out


# ---------------- ① 八对类型学 ----------------
def pair_typology():
    rows = []
    for sv, ev in PAIRS:
        o, n = load(sv), load(ev)
        o["k"] = o["LLT_NAME"].map(n1)
        n["k"] = n["LLT_NAME"].map(n1)
        mo = dict(zip(o["LLT_CODE"], o["k"]))
        mn = dict(zip(n["LLT_CODE"], n["k"]))
        common = set(mo) & set(mn)
        chg = [(mo[c], mn[c]) for c in common if mo[c] != mn[c]]
        cnt = Counter(cls3(a, b) for a, b in chg)
        tot = len(chg)
        rows.append({
            "pair": f"{sv}->{ev}", "changed": tot,
            "space": cnt["space"], "space_pct": round(100 * cnt["space"] / tot, 1),
            "onechar": cnt["onechar"], "onechar_pct": round(100 * cnt["onechar"] / tot, 1),
            "other": cnt["other"], "other_pct": round(100 * cnt["other"] / tot, 1),
        })
        print(f"  {sv}->{ev}: {tot:5d} 条 | 空白 {cnt['space']:5d} "
              f"({100*cnt['space']/tot:4.1f}%) 一字 {cnt['onechar']:4d} ({100*cnt['onechar']/tot:4.1f}%) "
              f"其他 {cnt['other']:4d} ({100*cnt['other']/tot:4.1f}%)")
    return rows


# ---------------- ② norm 四档矩阵 ----------------
def norm_matrix():
    rows = []
    for sv, ev in PAIRS:
        o, n = load(sv), load(ev)
        o = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
        n = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
        rec = {"pair": f"{sv}->{ev}", "queries": int(len(o))}
        for label, fn in NORMS.items():
            idx = {}
            for code, nm in zip(n["LLT_CODE"], n["LLT_NAME"]):
                idx.setdefault(fn(nm), set()).add(code)
            uniq = lost = amb = 0
            for nm in o["LLT_NAME"]:
                hits = idx.get(fn(nm), ())
                if len(hits) == 0:
                    lost += 1
                elif len(hits) == 1:
                    uniq += 1
                else:
                    amb += 1
            q = len(o)
            rec[label] = {"unique_pct": round(100 * uniq / q, 2),
                          "ambiguous_pct": round(100 * amb / q, 2),
                          "lost_pct": round(100 * lost / q, 2)}
        rows.append(rec)
        labels = list(NORMS.keys())
        print(f"  {sv}->{ev}: " + " | ".join(
            f"{lb.split()[0]} {rec[lb]['unique_pct']:.2f}%" for lb in labels))
    return rows


if __name__ == "__main__":
    print("=== ③ PT 层撞名（29.1）===")
    pt = pt_collision()
    print(f"  PT 总数 {pt['pt_total']}，撞名 {pt['pt_name_collisions_groups']} 组 "
          f"/ {pt['pt_codes_in_collision']} 个 code（{pt['collision_pct']}%）")
    for e in pt["examples"]:
        print(f"    {e['name']!r}: {e['n']}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "supp_pt_collision.json").write_text(json.dumps(pt, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== ① 八对漂移类型学 ===")
    typ = pair_typology()
    (OUT / "supp_pair_typology.json").write_text(json.dumps(typ, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== ② norm 四档敏感性 ===")
    nm = norm_matrix()
    (OUT / "supp_norm_matrix.json").write_text(json.dumps(nm, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n已写 supp_pt_collision.json / supp_pair_typology.json / supp_norm_matrix.json")
