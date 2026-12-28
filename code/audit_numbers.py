# -*- coding: utf-8 -*-
"""全稿数字与定义审计（2026-11-23）。

对论文 v2.0 中出现的每一个可复算数字与三个定义（空白类、精确档、A 基准），
从原始快照与官方报告重算，输出 audit_numbers.json 供逐项对拍。

运行：
  "/d/Program Files/Python313/python.exe" code/audit_numbers.py
"""
import glob
import json
import os
import re
from collections import Counter
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(r"D:/MedDRAData")
VRDIR = Path(os.environ.get("MEDDRA_VR_DIR", str(ROOT / "raw_version_reports")))
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "audit_numbers.json"

# 预处理替换集：U+3000/U+00A0/U+2028 本就在 re 的 \s 内，
# 真正需要预处理的是 U+200B 与 U+FEFF 两个零宽字符。
INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]
PAIRS = [("25.1", "26.0"), ("26.0", "26.1"), ("26.1", "27.0"), ("27.0", "27.1"),
         ("27.1", "28.0"), ("28.0", "28.1"), ("28.1", "29.0"), ("29.0", "29.1")]


def strip_invis(s):
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return s


def fold(s):
    """折叠连续空白（论文 §3.2 对空白类的定义）"""
    return re.sub(r"\s+", " ", strip_invis(s)).strip()


def delete_ws(s):
    r"""删除全部空白（代码 cls3 的实际实现）。
    删除集 = INVIS 五个字符 ∪ re 的 \s（Unicode）：
    U+0009-U+000D, U+001C-U+001F, U+0020, U+0085, U+00A0, U+1680, U+2000-U+200A,
    U+2028, U+2029, U+202F, U+205F, U+3000，以及预处理补入的 U+200B, U+FEFF。
    """
    return re.sub(r"\s+", "", strip_invis(s))


def exact(s):
    """仅去首尾空白"""
    return str(s).strip()


def load(ver, cols=("LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME",
                    "PRIMARY_SOC_FG", "LLT_CURRENCY")):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    d = pd.read_csv(p, dtype=str, low_memory=False, encoding="utf-8-sig", usecols=list(cols))
    d = d[d["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    return d


def cls_fold(a, b):
    """按论文文字：折叠空白后相同 → 空白类"""
    if fold(a) == fold(b):
        return "space"
    if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
        return "onechar"
    return "other"


def cls_delete(a, b):
    """按代码 cls3：删除全部空白后相同 → 空白类"""
    if delete_ws(a) == delete_ws(b):
        return "space"
    if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
        return "onechar"
    return "other"


def diff_pairs():
    rows = []
    for sv, ev in PAIRS:
        o, n = load(sv), load(ev)
        mo = dict(zip(o["LLT_CODE"], o["LLT_NAME"]))
        mn = dict(zip(n["LLT_CODE"], n["LLT_NAME"]))
        common = set(mo) & set(mn)
        chg = [(mo[c], mn[c]) for c in common if fold(mo[c]) != fold(mn[c])]
        c1 = Counter(cls_fold(a, b) for a, b in chg)
        c2 = Counter(cls_delete(a, b) for a, b in chg)
        rows.append({
            "pair": f"{sv}->{ev}",
            "changed": len(chg),
            "space_fold": c1["space"], "onechar_fold": c1["onechar"], "other_fold": c1["other"],
            "space_del": c2["space"], "onechar_del": c2["onechar"], "other_del": c2["other"],
            "space_pct_fold": round(100 * c1["space"] / len(chg), 1) if chg else 0,
            "space_pct_del": round(100 * c2["space"] / len(chg), 1) if chg else 0,
        })
    return rows


def collision_all():
    rows = []
    for v in [p[0] for p in PAIRS] + ["29.1"]:
        d = load(v)
        cur = d[d["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
        g = cur.groupby(cur["LLT_NAME"].map(lambda s: fold(s).lower())).size()
        multi = g[g >= 2]
        rows.append({
            "version": v, "total_active": int(len(cur)),
            "groups": int(len(multi)), "collided": int(multi.sum()),
            "pct": round(100 * multi.sum() / len(cur), 4),
        })
    return rows


def pt_layer(v="29.1"):
    d = load(v)
    uniq = d.drop_duplicates("PT_CODE")
    k = uniq["PT_NAME"].map(fold)
    g = k.value_counts()
    return {"version": v, "pt_total": int(len(uniq)),
            "pt_groups": int((g >= 2).sum()), "pt_codes": int(g[g >= 2].sum())}


def cross_pt(v):
    """撞名组是否跨首选术语（论文 §3.2/§4.3 的关键前提）"""
    d = load(v)
    cur = d[d["LLT_CURRENCY"].astype(str).str.upper() == "Y"].copy()
    cur["k"] = cur["LLT_NAME"].map(lambda s: fold(s).lower())
    g = cur.groupby("k")
    multi = [(name, sub) for name, sub in g if len(sub) >= 2]
    cross = [(name, sub["PT_CODE"].nunique()) for name, sub in multi if sub["PT_CODE"].nunique() > 1]
    return {"version": v, "groups": len(multi), "cross_pt_groups": len(cross),
            "examples": cross[:5]}


def states_271_280():
    o, n = load("27.1"), load("28.0")
    o = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    n = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    idx = {}
    for c, nm in zip(n["LLT_CODE"], n["LLT_NAME"]):
        idx.setdefault(fold(nm), set()).add(c)
    st = Counter()
    amb_names = set()
    for nm in o["LLT_NAME"]:
        h = idx.get(fold(nm), ())
        if not h:
            st["lost"] += 1
        elif len(h) == 1:
            st["unique"] += 1
        else:
            st["ambiguous"] += 1
            amb_names.add(fold(nm))
    return {"query": int(len(o)), "states": dict(st), "ambiguous_names": len(amb_names)}


def english_states():
    """同一协议对英文名（§4.4 的 99.98% 对照）"""
    o, n = load("27.1"), load("28.0")
    o = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    n = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    cols_en = ["LLT_CODE", "LLT_NAME_EN", "PT_CODE", "PT_NAME_EN",
               "PRIMARY_SOC_FG", "LLT_CURRENCY"]
    o = pd.read_csv(ROOT / "MEDDRA_DATA_27_1.csv", dtype=str, low_memory=False,
                    encoding="utf-8-sig", usecols=cols_en)
    n = pd.read_csv(ROOT / "MEDDRA_DATA_28_0.csv", dtype=str, low_memory=False,
                    encoding="utf-8-sig", usecols=cols_en)
    o = o[(o.PRIMARY_SOC_FG == "Y") & (o.LLT_CURRENCY == "Y")].drop_duplicates("LLT_CODE")
    n = n[n.LLT_CURRENCY == "Y"].drop_duplicates("LLT_CODE")
    idx = {}
    for c, nm in zip(n["LLT_CODE"], n["LLT_NAME_EN"]):
        idx.setdefault(fold(nm), set()).add(c)
    st = Counter()
    for nm in o["LLT_NAME_EN"]:
        h = idx.get(fold(nm), ())
        st["lost" if not h else ("unique" if len(h) == 1 else "ambiguous")] += 1
    q = len(o)
    return {"query": q, **{k: v for k, v in st.items()},
            "unique_pct": round(100 * st["unique"] / q, 2)}


def exact_vs_fold():
    """检验「精确档」与「折叠档」是否真的天然重合：统计首尾空白/不可见字符/连续空白"""
    out = {}
    for v in ("27.1", "28.0", "29.1"):
        d = load(v)
        names = d["LLT_NAME"].tolist()
        n_lead = sum(1 for s in names if str(s) != str(s).lstrip())
        n_trail = sum(1 for s in names if str(s) != str(s).rstrip())
        n_inv = sum(1 for s in names if any(ch in str(s) for ch in INVIS))
        n_double = sum(1 for s in names if re.search(r"\s{2,}", str(strip_invis(s))))
        n_fold_ne_exact = sum(1 for s in names if fold(s) != exact(s))
        out[v] = {"total": len(names), "leading_ws": n_lead, "trailing_ws": n_trail,
                  "invisible": n_inv, "double_space": n_double,
                  "fold_ne_exact": n_fold_ne_exact}
    return out


def official_levels():
    """官方 27.1→28.0 报告的分层行数（§4.5 的 9,294 = 6,744+2,505+41+4）"""
    hits = glob.glob(str(VRDIR / "28.0" / "**" / "version_report_*_Chinese.xlsx"), recursive=True)
    wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
    name = next((s for s in wb.sheetnames if "名称变更" in s), None)
    c = Counter()
    for i, r in enumerate(wb[name].iter_rows(values_only=True)):
        if i == 0 or not r or r[0] in (None, ""):
            continue
        c[str(r[3]).strip()] += 1
    wb.close()
    return {"sheet": name, "by_level": dict(c), "total": sum(c.values())}


def sheet_rowcounts(ver="28.0"):
    """中英文版本报告逐 sheet 行数，用于核对「除 SMQ 外逐版一致」"""
    out = {}
    for lang in ("Chinese", "English"):
        hits = glob.glob(str(VRDIR / ver / "**" / f"version_report_*_{lang}.xlsx"), recursive=True)
        wb = openpyxl.load_workbook(hits[0], read_only=True, data_only=True)
        seq = []
        for s in wb.sheetnames:
            cnt = 0
            for i, r in enumerate(wb[s].iter_rows(values_only=True)):
                if i == 0 or not r or r[0] in (None, ""):
                    continue
                cnt += 1
            seq.append({"sheet": s, "rows": cnt})
        wb.close()
        out[lang] = seq
    return out


# ---------------- 追加：大小写口径 ----------------
def collision_case():
    """撞名 20,190 vs 20,184 的真实来源：lower() 合并 3 组 6 码"""
    d = load("29.1")
    cur = d[d["LLT_CURRENCY"].astype(str).str.upper() == "Y"].copy()
    cur["k_cs"] = cur["LLT_NAME"].map(fold)
    cur["k_ci"] = cur["LLT_NAME"].map(lambda s: fold(s).lower())
    g_cs = cur.groupby("k_cs").size()
    g_ci = cur.groupby("k_ci").size()
    merged = []
    for k, sub in cur.groupby("k_ci"):
        if len(sub) >= 2 and sub["k_cs"].nunique() > 1:
            merged.append({"key": k, "variants": sorted(sub["k_cs"].unique()),
                           "codes": sorted(sub["LLT_CODE"])})
    return {
        "cs_groups": int((g_cs >= 2).sum()), "cs_codes": int(g_cs[g_cs >= 2].sum()),
        "ci_groups": int((g_ci >= 2).sum()), "ci_codes": int(g_ci[g_ci >= 2].sum()),
        "case_only_groups": merged,
    }


def states_case():
    """三态在大小写敏感/不敏感两种口径下的差"""
    o, n = load("27.1"), load("28.0")
    o = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    n = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    out = {}
    for low in (False, True):
        idx = {}
        for c, nm in zip(n["LLT_CODE"], n["LLT_NAME"]):
            k = fold(nm).lower() if low else fold(nm)
            idx.setdefault(k, set()).add(c)
        st = Counter()
        for nm in o["LLT_NAME"]:
            k = fold(nm).lower() if low else fold(nm)
            h = idx.get(k, ())
            st["lost" if not h else ("unique" if len(h) == 1 else "ambiguous")] += 1
        out["ci" if low else "cs"] = dict(st)
    return out


def english_variants():
    """英文唯一解析率：不同归一化口径（用于核对 99.98% 的出处）"""
    cols = ["LLT_CODE", "LLT_NAME_EN", "PRIMARY_SOC_FG", "LLT_CURRENCY"]
    o = pd.read_csv(ROOT / "MEDDRA_DATA_27_1.csv", dtype=str, low_memory=False,
                    encoding="utf-8-sig", usecols=cols)
    n = pd.read_csv(ROOT / "MEDDRA_DATA_28_0.csv", dtype=str, low_memory=False,
                    encoding="utf-8-sig", usecols=cols)
    o = o[(o["PRIMARY_SOC_FG"] == "Y") & (o["LLT_CURRENCY"] == "Y")].drop_duplicates("LLT_CODE")
    n = n[n["LLT_CURRENCY"] == "Y"].drop_duplicates("LLT_CODE")
    out = {}
    for label, fn in (("exact", lambda s: str(s)),
                      ("fold", fold),
                      ("fold_lower", lambda s: fold(s).lower())):
        idx = {}
        for c, nm in zip(n["LLT_CODE"], n["LLT_NAME_EN"]):
            idx.setdefault(fn(nm), set()).add(c)
        st = Counter()
        for nm in o["LLT_NAME_EN"]:
            h = idx.get(fn(nm), ())
            st["lost" if not h else ("unique" if len(h) == 1 else "ambiguous")] += 1
        out[label] = {"states": dict(st), "unique_pct": round(100 * st["unique"] / len(o), 4),
                      "query": int(len(o))}
    return out


def vr_compare():
    """九版中英文版本报告：名称变更与 SMQ 变更行数"""
    import os
    rows = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        files = [f for f in glob.glob(str(VRDIR / v / "**" / "*.xlsx"), recursive=True)
                 if "version_report" in os.path.basename(f).lower()]
        cn = [f for f in files if "chinese" in f.lower() and "english" not in f.lower()]
        en = [f for f in files if "english" in f.lower() or os.path.basename(f).startswith("000916")]

        def one(p, keys):
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            val = None
            for s in wb.sheetnames:
                if any(k in s for k in keys):
                    c = 0
                    for i, r in enumerate(wb[s].iter_rows(values_only=True)):
                        if i == 0 or not r or r[0] in (None, ""):
                            continue
                        c += 1
                    val = c
                    break
            wb.close()
            return val

        rows.append({
            "version": v,
            "name_cn": one(cn[0], ["名称变更"]) if cn else None,
            "name_en": one(en[0], ["Name Changes"]) if en else None,
            "smq_cn": one(cn[0], ["SMQ 变更", "SMQ变更"]) if cn else None,
            "smq_en": one(en[0], ["SMQ Changes"]) if en else None,
        })
    return rows


def residual_kinds():
    """108 条残余的机制拆分（复现论文「标点 101 / 生僻字 6 / 不可见 1」）"""
    import difflib
    PUNCT = set("（）()，,。.、；;：:·・「」『』《》〈〉—–-－/／\\|！!？?…*#&@'\"“”‘’[]【】{}％%+＋=＝<>＜＞～~")
    pairs = []

    def vr(ev):
        p = glob.glob(str(VRDIR / ev / "**" / "version_report_*_Chinese.xlsx"), recursive=True)
        wb = openpyxl.load_workbook(p[0], read_only=True, data_only=True)
        s = next(x for x in wb.sheetnames if "名称变更" in x)
        out = []
        for i, r in enumerate(wb[s].iter_rows(values_only=True)):
            if i == 0 or not r or r[0] in (None, ""):
                continue
            out.append((str(r[0]).strip(), fold(r[1]), fold(r[2]), str(r[3]).strip()))
        wb.close()
        return out

    for sv, ev in PAIRS:
        o, n = load(sv).set_index("LLT_CODE"), load(ev).set_index("LLT_CODE")
        rows = vr(ev)
        direct = {c: (a, b) for c, a, b, lv in rows if lv == "LLT"}
        pts = {c: (a, b) for c, a, b, lv in rows if lv == "PT"}
        by_pt = {}
        for c, r in o.iterrows():
            by_pt.setdefault(r["PT_CODE"], []).append(c)
        follow = {}
        for pc, (po, pn) in pts.items():
            for l in by_pt.get(pc, []):
                if l in direct:
                    continue
                if fold(o.at[l, "LLT_NAME"]) == po:
                    follow[l] = pn
        common = o.index.intersection(n.index)
        changed = {c for c in common if fold(o.at[c, "LLT_NAME"]) != fold(n.at[c, "LLT_NAME"])}
        for c in changed - set(direct) - set(follow):
            pairs.append((f"{sv}->{ev}", c, o.at[c, "LLT_NAME"], n.at[c, "LLT_NAME"]))

    def kind(a, b):
        a, b = str(a), str(b)
        if "\u200c" in a + b or "\u200d" in a + b or any(ch in a + b for ch in INVIS):
            return "不可见字符"
        sm = difflib.SequenceMatcher(None, a, b)
        chars = ""
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != "equal":
                chars += a[i1:i2] + b[j1:j2]
        if chars and all(ch in PUNCT or ch.isspace() for ch in chars):
            return "标点"
        if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
            return "生僻字/其他单字符"
        return "其他"

    cnt = Counter(kind(a, b) for _, _, a, b in pairs)
    return {"total": len(pairs), "by_kind": dict(cnt),
            "examples_non_punct": [{"old": a, "new": b, "kind": kind(a, b)}
                                   for _, _, a, b in pairs if kind(a, b) != "标点"][:12]}





# ---------------- 追加：v2.1 新增四项支撑分析 ----------------
def supp_analyses():
    """四项补入论文的分析：1440 构成、PT 上移代价、英文撞名、停用术语敏感性"""
    import pandas as pd
    o = load("27.1")
    n = load("28.0")
    oc = o[o["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    nc = n[n["LLT_CURRENCY"].astype(str).str.upper() == "Y"]

    # (1) 删空白后仍失效的 1,440 条构成
    idx_del = {}
    for c, nm in zip(nc["LLT_CODE"], nc["LLT_NAME"]):
        idx_del.setdefault(delete_ws(nm), set()).add(c)
    name28 = dict(zip(n["LLT_CODE"], n["LLT_NAME"]))
    cur28 = dict(zip(n["LLT_CODE"], n["LLT_CURRENCY"]))
    still = [r for _, r in oc.iterrows() if not idx_del.get(delete_ws(r["LLT_NAME"]), ())]
    changed = [r for r in still if r["LLT_CODE"] in name28
               and fold(name28[r["LLT_CODE"]]) != fold(r["LLT_NAME"])]
    unchanged = [r for r in still if r["LLT_CODE"] in name28
                 and fold(name28[r["LLT_CODE"]]) == fold(r["LLT_NAME"])]

    def cls(a, b):
        if delete_ws(a) == delete_ws(b):
            return "space"
        if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
            return "onechar"
        return "other"

    kinds = Counter(cls(fold(r["LLT_NAME"]), fold(name28[r["LLT_CODE"]])) for r in changed)
    part1 = {
        "still_lost": len(still),
        "changed": len(changed),
        "changed_onechar": kinds["onechar"],
        "changed_other": kinds["other"],
        "unchanged_but_retired": [
            {"code": r["LLT_CODE"], "name": r["LLT_NAME"],
             "currency_in_28": cur28.get(r["LLT_CODE"])} for r in unchanged
        ],
    }

    # (2) 上移到 PT 的代价
    name2codes = {}
    for c, nm in zip(nc["LLT_CODE"], nc["LLT_NAME"]):
        name2codes.setdefault(fold(nm), []).append(c)
    pt28 = dict(zip(n["LLT_CODE"], n["PT_CODE"]))
    amb = 0
    diff_pt = 0
    for _, r in oc.iterrows():
        h = name2codes.get(fold(r["LLT_NAME"]), [])
        if len(h) < 2:
            continue
        amb += 1
        if r["PT_CODE"] not in {pt28[c] for c in h}:
            diff_pt += 1
    part2 = {"ambiguous_records": amb, "pt_changed": diff_pt,
             "pct": round(100 * diff_pt / amb, 2)}

    # (3) 英文撞名（29.1，现用主链）
    d_en = pd.read_csv(ROOT / "MEDDRA_DATA_29_1.csv", dtype=str, low_memory=False,
                       encoding="utf-8-sig",
                       usecols=["LLT_CODE", "LLT_NAME_EN", "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    d_en = d_en[(d_en["PRIMARY_SOC_FG"] == "Y") & (d_en["LLT_CURRENCY"] == "Y")]
    d_en = d_en.drop_duplicates("LLT_CODE")
    g_en = d_en.groupby(d_en["LLT_NAME_EN"].map(fold)).size()
    part3 = {"total": int(len(d_en)), "collision_groups": int((g_en >= 2).sum()),
             "collided": int(g_en[g_en >= 2].sum())}

    # (4) 停用术语纳入候选域的敏感性
    out = {}
    for lab, sub in (("current_only", nc), ("include_retired", n)):
        idx = {}
        for c, nm in zip(sub["LLT_CODE"], sub["LLT_NAME"]):
            idx.setdefault(fold(nm), set()).add(c)
        st = Counter()
        for nm in oc["LLT_NAME"]:
            h = idx.get(fold(nm), ())
            st["lost" if not h else ("unique" if len(h) == 1 else "ambiguous")] += 1
        out[lab] = dict(st)
    part4 = out

    # (5) 撞名 100 组的分层加权（总体 V/M/D 组数 4,715/3,946/176）
    pop = {"V": 4715, "M": 3946, "D": 176}
    samp = {"V": 51, "M": 45, "D": 4}
    pos = {"V": 0, "M": 0, "D": 0}
    tot = sum(pop.values())
    weighted = sum(pop[h] / tot * pos[h] / samp[h] for h in pop)
    part5 = {"unweighted_pct": round(100 * sum(pos.values()) / sum(samp.values()), 2),
             "weighted_pct": round(100 * weighted, 2),
             "pop_share": {h: round(pop[h] / tot, 4) for h in pop},
             "sample": samp, "positive": pos}

    return {"still_lost_composition": part1, "pt_upshift": part2,
            "english_collision": part3, "retired_sensitivity": part4,
            "collision_weighting": part5}


if __name__ == "__main__":
    res = {}
    print("== 1. 八对差分与空白类定义 ==")
    res["diff_pairs"] = diff_pairs()
    for r in res["diff_pairs"]:
        print(f"  {r['pair']}: {r['changed']:5d} | fold space {r['space_fold']:5d} "
              f"({r['space_pct_fold']}%) | del space {r['space_del']:5d} ({r['space_pct_del']}%)")

    print("== 2. 撞名九版 ==")
    res["collision_9"] = collision_all()
    for r in res["collision_9"]:
        print(f"  {r['version']}: {r['collided']:,}/{r['total_active']:,} = {r['pct']}% "
              f"({r['groups']:,} 组)")

    print("== 3. PT 层撞名 ==")
    res["pt_29_1"] = pt_layer()
    print("  ", res["pt_29_1"])

    print("== 4. 撞名是否跨 PT（九版）==")
    res["cross_pt"] = [cross_pt(v) for v in ["25.1", "26.0", "26.1", "27.0", "27.1",
                                             "28.0", "28.1", "29.0", "29.1"]]
    for r in res["cross_pt"]:
        print(f"  {r['version']}: {r['groups']:,} 组，跨 PT {r['cross_pt_groups']} 组")

    print("== 5. 27.1→28.0 三态 ==")
    res["states"] = states_271_280()
    print("  ", res["states"])

    print("== 6. 英文对照 ==")
    res["english"] = english_states()
    print("  ", res["english"])

    print("== 7. 精确档 vs 折叠档的字符学前提 ==")
    res["exact_vs_fold"] = exact_vs_fold()
    for k, v in res["exact_vs_fold"].items():
        print(f"  {k}: {v}")

    print("== 8. 官方 27.1→28.0 分层行数 ==")
    res["official_levels"] = official_levels()
    print("  ", res["official_levels"])

    print("== 9. 版本报告中英逐 sheet 行数（28.0）==")
    res["sheet_rows"] = sheet_rowcounts("28.0")
    for a, b in zip(res["sheet_rows"]["Chinese"], res["sheet_rows"]["English"]):
        flag = "" if a["rows"] == b["rows"] else "  <-- 不等"
        print(f"  {a['sheet'][:26]:26s} {a['rows']:>6} | {b['sheet'][:28]:28s} {b['rows']:>6}{flag}")

    print("== 10. 撞名大小写口径 ==")
    res["collision_case"] = collision_case()
    cc = res["collision_case"]
    print(f"  case-sensitive {cc['cs_groups']} 组 / {cc['cs_codes']} 码；"
          f"case-insensitive {cc['ci_groups']} 组 / {cc['ci_codes']} 码")
    for g in cc["case_only_groups"]:
        print("   仅大小写合并:", g["variants"], g["codes"])

    print("== 11. 三态的大小写敏感性 ==")
    res["states_case"] = states_case()
    print("  ", res["states_case"])

    print("== 12. 英文唯一解析率的不同口径 ==")
    res["english_variants"] = english_variants()
    for k, v in res["english_variants"].items():
        print(f"  {k}: {v['states']} -> {v['unique_pct']}%")

    print("== 13. 九版中英文报告：名称变更与 SMQ 变更 ==")
    res["vr_compare"] = vr_compare()
    for r in res["vr_compare"]:
        print(f"  {r['version']:5s} 名称变更 {r['name_cn']}/{r['name_en']} | "
              f"SMQ 变更 {r['smq_cn']}/{r['smq_en']}")

    print("== 14. 108 条残余的机制拆分 ==")
    res["residual_kinds"] = residual_kinds()
    print("  ", res["residual_kinds"]["by_kind"])

    print("== 15. v2.1 新增四项支撑分析 ==")
    res["supp"] = supp_analyses()
    sp = res["supp"]
    print("  1440 构成:", sp["still_lost_composition"]["still_lost"],
          "= 变名", sp["still_lost_composition"]["changed"],
          f"(一字 {sp['still_lost_composition']['changed_onechar']} / 其他 {sp['still_lost_composition']['changed_other']})",
          "+ 未变但停用", len(sp["still_lost_composition"]["unchanged_but_retired"]))
    print("  PT 上移:", sp["pt_upshift"])
    print("  英文撞名:", sp["english_collision"])
    print("  停用敏感性:", sp["retired_sensitivity"])
    print("  撞名分层加权:", sp["collision_weighting"])

    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", OUT)
