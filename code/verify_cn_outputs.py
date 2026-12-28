# -*- coding: utf-8 -*-
"""
verify_cn_outputs.py
=================================================================
核对「脚本生成的中文产物」与 D:/MedDRAData 现有数据是否一致。

四组核对
--------
A. 中文 VR 长表 vs 英文 VR 长表（同源不同语言，结构应一致）
   -> 按 (版本对, source) 比行数

B. 官方 VR vs 快照差分（官方记录 vs 我方独立计算）
   B1 新增 LLT：官方记录集 vs 快照端到端新增码集（代码级 join）
   B2 现行状态变更：官方 vs 快照 currency Y->N
   B3 术语名称变更：官方 LLT 层 vs 我方中文名差分（主链/共码/规范化）

C. CR 明细中文化 vs 快照（映射自洽性）
   -> 反向校验：每个中文名能否在对应快照里查回同一 code

D. 行数守恒：原 Detail Report vs _CN 文件

输出
----
D:/MedDRAData/cn_consistency_report.md
D:/MedDRAData/cn_consistency_report.json
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(r"D:/MedDRAData")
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


def snapshot(ver, cols):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    df = pd.read_csv(p, dtype=str, low_memory=False, encoding="utf-8-sig", usecols=cols)
    return df


def main():
    R = {}
    print("加载中文 VR 长表 ...")
    cn = pd.read_excel(ROOT / "version_report_all.long.cn.xlsx", sheet_name="data", dtype=str, keep_default_na=False)
    print(f"  {len(cn)} 行")

    # ---------------- A ----------------
    print("\n[A] 中文 VR vs 英文 VR 长表结构")
    A = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        f = ROOT / f"version_report_{v}.long.en.xlsx"
        if not f.exists():
            A.append({"version": v, "en_rows": None, "cn_rows": None, "note": "英文长表缺失"})
            continue
        en = pd.read_excel(f, dtype=str, keep_default_na=False)
        en_g = en.groupby("source").size().to_dict()
        cn_g = cn[cn["new_version"] == v].groupby("source").size().to_dict()
        for s in sorted(set(en_g) | set(cn_g)):
            A.append({"version": v, "source": s,
                      "en_rows": en_g.get(s, 0), "cn_rows": cn_g.get(s, 0),
                      "delta": cn_g.get(s, 0) - en_g.get(s, 0)})
    R["A_vr_structure"] = A
    diff_a = [x for x in A if x.get("delta") not in (0, None)]
    print(f"  {len(A)} 个 (版本,source) 组合，行数不同的 {len(diff_a)} 个")

    # ---------------- B1 ----------------
    print("\n[B1] 新增 LLT：官方记录 vs 快照端到端新增")
    B1 = []
    for sv, ev in PAIRS:
        off = set(cn[(cn["new_version"] == ev) & (cn["source"] == "New LLTs including New PTs")]["new_code"])
        off.discard("")
        a = snapshot(sv, ["LLT_CODE"])["LLT_CODE"].dropna().unique()
        b = snapshot(ev, ["LLT_CODE"])["LLT_CODE"].dropna().unique()
        mine = set(b) - set(a)
        B1.append({"pair": f"{sv}->{ev}", "official": len(off), "snapshot_new": len(mine),
                   "both": len(off & mine), "only_official": len(off - mine),
                   "only_snapshot": len(mine - off)})
        print(f"  {sv}->{ev}: 官方 {len(off):5d} / 快照 {len(mine):5d} / 交集 {len(off & mine):5d}")
    R["B1_new_llt"] = B1

    # ---------------- B2 ----------------
    print("\n[B2] 现行状态变更：官方 vs 快照 currency Y->N")
    B2 = []
    for sv, ev in PAIRS:
        o = snapshot(sv, ["LLT_CODE", "LLT_CURRENCY"]).drop_duplicates("LLT_CODE").set_index("LLT_CODE")
        n = snapshot(ev, ["LLT_CODE", "LLT_CURRENCY"]).drop_duplicates("LLT_CODE").set_index("LLT_CODE")
        common = o.index.intersection(n.index)
        y2n = int(((o.loc[common, "LLT_CURRENCY"].str.upper() == "Y") &
                   (n.loc[common, "LLT_CURRENCY"].str.upper() == "N")).sum())
        n2y = int(((o.loc[common, "LLT_CURRENCY"].str.upper() == "N") &
                   (n.loc[common, "LLT_CURRENCY"].str.upper() == "Y")).sum())
        off = int((cn[(cn["new_version"] == ev) & (cn["change_type"] == "obsolete")]).shape[0])
        B2.append({"pair": f"{sv}->{ev}", "official_obsolete": off, "snapshot_y2n": y2n, "snapshot_n2y": n2y,
                   "delta": off - y2n})
        print(f"  {sv}->{ev}: 官方 {off:4d} / 快照 Y->N {y2n:4d} / 差 {off - y2n:+d}")
    R["B2_currency"] = B2

    # ---------------- B3 ----------------
    print("\n[B3] 术语名称变更：官方 LLT 层 vs 我方中文名差分")
    B3 = []
    for sv, ev in PAIRS:
        sub = cn[(cn["new_version"] == ev) & (cn["source"] == "MedDRA Term Name Changes")]
        lvl = sub["detail"].str.extract(r'"([\d.]+ 层级)": "(\w+)"')
        level_col = lvl[1] if lvl.shape[1] > 1 else pd.Series([], dtype=str)
        off_llt = set(sub.loc[level_col == "LLT", "old_code"])
        off_pt = set(sub.loc[level_col == "PT", "old_code"])
        o = snapshot(sv, ["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG"])
        n = snapshot(ev, ["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG"])
        o = o[o["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE").set_index("LLT_CODE")
        n = n[n["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE").set_index("LLT_CODE")
        common = o.index.intersection(n.index)
        changed = {c for c in common if norm(o.at[c, "LLT_NAME"]) != norm(n.at[c, "LLT_NAME"])}
        B3.append({"pair": f"{sv}->{ev}",
                   "official_total": int(len(sub)), "official_llt": len(off_llt), "official_pt": len(off_pt),
                   "snapshot_llt_changed": len(changed),
                   "covered": len(changed & off_llt), "missed": len(changed - off_llt),
                   "official_only": len(off_llt - changed),
                   "coverage_pct": round(100 * len(changed & off_llt) / len(changed), 1) if changed else None})
        print(f"  {sv}->{ev}: 官方 LLT {len(off_llt):5d} / 我方 {len(changed):5d} / 覆盖 {len(changed & off_llt):5d}"
              f" ({B3[-1]['coverage_pct']}%) / 漏 {len(changed - off_llt)}")
    R["B3_rename"] = B3

    # ---------------- C ----------------
    print("\n[C] CR 明细中文化自洽性")
    C = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        f = ROOT / f"MedDRA_{v}_Detail_Report.cn.xlsx"
        if not f.exists():
            C.append({"version": v, "note": "文件缺失"})
            continue
        x = pd.ExcelFile(f)
        main_sheet = "变更请求主表" if "变更请求主表" in x.sheet_names else x.sheet_names[0]
        ref = pd.read_excel(f, sheet_name="术语对照", dtype=str, keep_default_na=False)
        snap = snapshot(v, ["LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME",
                            "HLT_CODE", "HLT_NAME", "HLGT_CODE", "HLGT_NAME",
                            "SOC_CODE", "SOC_NAME"])
        m = {}
        # 五层都要建：CR 明细里会出现 HLT/HLGT/SOC 级术语
        for cc, nc in [("LLT_CODE", "LLT_NAME"), ("PT_CODE", "PT_NAME"),
                       ("HLT_CODE", "HLT_NAME"), ("HLGT_CODE", "HLGT_NAME"),
                       ("SOC_CODE", "SOC_NAME")]:
            for c_, n_ in zip(snap[cc], snap[nc]):
                if pd.notna(c_) and pd.notna(n_):
                    m.setdefault(str(c_).strip(), str(n_).strip())
        ok = sum(1 for _, r in ref.iterrows() if m.get(r["code"]) == r["中文名"])
        C.append({"version": v, "ref_rows": len(ref), "verified": ok,
                  "mismatch": len(ref) - ok,
                  "pass_pct": round(100 * ok / len(ref), 1) if len(ref) else None})
        print(f"  {v}: 术语对照 {len(ref):5d} 条，反查一致 {ok:5d}（{C[-1]['pass_pct']}%）")
    R["C_localize"] = C

    # ---------------- D ----------------
    print("\n[D] 行数守恒：原明细 vs _CN")
    D = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        a, b = ROOT / f"MedDRA_{v}_Detail_Report.en.xlsx", ROOT / f"MedDRA_{v}_Detail_Report.cn.xlsx"
        if not (a.exists() and b.exists()):
            continue
        na = len(pd.read_excel(a, sheet_name=0, dtype=str))
        nb = len(pd.read_excel(b, sheet_name=0, dtype=str))
        D.append({"version": v, "orig_rows": na, "cn_rows": nb, "delta": nb - na})
    R["D_rows"] = D
    print("  " + "  ".join(f"{x['version']}:{x['orig_rows']}={x['cn_rows']}" for x in D))

    # ---------------- E ----------------
    print("\n[E] 英文抽取质量（Detail Report 本体）")
    E = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        f = ROOT / f"MedDRA_{v}_Detail_Report.en.xlsx"
        if not f.exists():
            E.append({"version": v, "note": "文件缺失"})
            continue
        pages = None
        try:
            note = pd.read_excel(f, sheet_name="说明", header=None, dtype=str, keep_default_na=False)
            for _, r in note.iterrows():
                txt = " ".join(str(x) for x in r)
                m = re.search(r"(\d+)\s*页", txt)
                if m:
                    pages = int(m.group(1))
                    break
        except Exception:
            pass
        d = pd.read_excel(f, sheet_name="变更请求主表", dtype=str, keep_default_na=False)
        req_col = [c for c in d.columns if "请求信息" in c and not c.endswith("_CN")]
        fin_col = [c for c in d.columns if "最终放置" in c and not c.endswith("_CN")]
        has_code = d[fin_col[0]].str.contains(r"\(\d{6,9}\)", regex=True).sum() if fin_col else 0
        rec = {
            "version": v, "pages": pages, "rows": len(d),
            "unique_cr": int(d["CR编号"].nunique()),
            "empty_type": int((d["变更类型"] == "").sum()),
            "empty_disp": int((d["最终处置"] == "").sum()),
            "empty_req": int((d[req_col[0]] == "").sum()) if req_col else None,
            "empty_fin": int((d[fin_col[0]] == "").sum()) if fin_col else None,
            "fin_with_code": int(has_code),
            "fin_with_code_pct": round(100 * has_code / len(d), 1) if len(d) else None,
        }
        E.append(rec)
        print(f"  {v}: {pages} 页 / {len(d)} 条 / CR唯一 {rec['unique_cr']} / "
              f"空类型 {rec['empty_type']} 空处置 {rec['empty_disp']} / 带代码 {rec['fin_with_code_pct']}%")
    R["E_en_quality"] = E

    # ---------------- F ----------------
    print("\n[F] 中英配对（命名与行数一致性）")
    F = []
    for v in ["25.1", "26.0", "26.1", "27.0", "27.1", "28.0", "28.1", "29.0", "29.1"]:
        a, b = ROOT / f"MedDRA_{v}_Detail_Report.en.xlsx", ROOT / f"MedDRA_{v}_Detail_Report.cn.xlsx"
        if not (a.exists() and b.exists()):
            F.append({"version": v, "note": "缺文件"})
            continue
        da = pd.read_excel(a, sheet_name="变更请求主表", dtype=str, keep_default_na=False)
        db = pd.read_excel(b, sheet_name="变更请求主表", dtype=str, keep_default_na=False)
        same = set(da["CR编号"]) == set(db["CR编号"])
        # 命名成对：MedDRA_<v>_Detail_Report.en.xlsx  <->  MedDRA_<v>_Detail_Report.cn.xlsx
        stem_en = a.stem[:-3] if a.stem.endswith(".en") else a.stem
        naming_ok = (stem_en + ".cn") == b.stem
        F.append({"version": v, "en_rows": len(da), "cn_rows": len(db),
                  "cr_set_same": bool(same), "naming_ok": naming_ok})
        print(f"  {v}: en {len(da)} / cn {len(db)} / CR集合相同 {same} / 命名成对 {naming_ok}")
    R["F_pairing"] = F

    (ROOT / "cn_consistency_report.json").write_text(
        json.dumps(R, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已写 cn_consistency_report.json")


if __name__ == "__main__":
    main()
