# -*- coding: utf-8 -*-
"""Generate the section 4.5 alert-strategy reconciliation directly from the
27.1->28.0 snapshots and the 28.0 Chinese version report.

Output:
  OUT_DIR/_audit_alert_reconciliation.json
  OUT_DIR/_audit_alert_reconciliation.md
"""
import json
import re
from collections import defaultdict

import pandas as pd
from _paths import DATA_DIR, OUT_DIR

ROOT = DATA_DIR
OUT_JSON = OUT_DIR / "_audit_alert_reconciliation.json"
OUT_MD = OUT_DIR / "_audit_alert_reconciliation.md"


def fold(s):
    """Fold whitespace only; matches normalisation used in section 4.5."""
    s = str(s)
    s = s.replace("\u200b", " ").replace("\ufeff", " ").replace("\u3000", " ")
    s = s.replace("\u00a0", " ").replace("\u2028", " ")
    return re.sub(r"\s+", " ", s).strip()


def load(ver):
    p = ROOT / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv"
    df = pd.read_csv(
        p,
        dtype=str,
        low_memory=False,
        encoding="utf-8-sig",
        usecols=[
            "LLT_CODE",
            "LLT_NAME",
            "PT_CODE",
            "PT_NAME",
            "PRIMARY_SOC_FG",
            "LLT_CURRENCY",
        ],
    )
    return (
        df[df["PRIMARY_SOC_FG"].astype(str).str.upper() == "Y"]
        .drop_duplicates("LLT_CODE")
        .set_index("LLT_CODE")
    )


def official_rename_parts():
    path = ROOT / "version_report_28.0.long.cn.xlsx"
    off = pd.read_excel(path, dtype=str)
    off = off[off["change_type"] == "rename"].copy()
    off["lvl"] = off["detail"].map(
        lambda d: json.loads(d).get("28.0 层级", "") if isinstance(d, str) else ""
    )
    return off


def main():
    d27 = load("27.1")
    d28 = load("28.0")
    q = d27[d27["LLT_CURRENCY"].astype(str).str.upper() == "Y"]
    qcodes = set(q.index)
    qname = q["LLT_NAME"].to_dict()
    ncur = d28[d28["LLT_CURRENCY"].astype(str).str.upper() == "Y"]

    index = defaultdict(list)
    for code, name in zip(ncur.index, ncur["LLT_NAME"]):
        index[fold(name)].append(code)

    def state_of(code):
        hits = index.get(fold(qname[code]), [])
        if not hits:
            return "lost"
        if len(hits) > 1:
            return "ambiguous"
        return "unique_original" if hits[0] == code else "unique_wrong"

    states = {code: state_of(code) for code in qcodes}

    off = official_rename_parts()
    ollt = off[off["lvl"] == "LLT"]
    opt = off[off["lvl"] == "PT"]
    A = set(ollt["old_code"]) & qcodes

    by_pt = defaultdict(list)
    for code, pt in zip(d27.index, d27["PT_CODE"]):
        by_pt[pt].append(code)

    A_pt = set(ollt["old_code"])
    follow_q = set()
    for _, row in opt.iterrows():
        for llt in by_pt.get(row["old_code"], []):
            if llt in A_pt:
                continue
            try:
                if fold(d27.at[llt, "LLT_NAME"]) == fold(row["old_name"]):
                    follow_q.add(llt)
            except KeyError:
                continue
    follow_q &= qcodes

    B = A | follow_q
    C = B | {code for code, state in states.items() if state == "ambiguous"}
    arms = {"A": A, "B": B, "C": C}
    state_order = ["lost", "ambiguous", "unique_original", "unique_wrong"]

    table = {}
    for arm_name, arm_codes in arms.items():
        counts = {}
        for st in state_order:
            codes = {c for c, s in states.items() if s == st}
            counts[st] = len(arm_codes & codes)
        flagged = len(arm_codes)
        lost = sum(1 for c in arm_codes if states[c] == "lost")
        ambiguous = sum(1 for c in arm_codes if states[c] == "ambiguous")
        wrong = sum(
            1 for c in arm_codes if states[c] in {"unique_original", "unique_wrong"}
        )
        table[arm_name] = {
            "flagged": flagged,
            "by_state": counts,
            "hit_lost": lost,
            "hit_ambiguous": ambiguous,
            "hit_unique_or_wrong": wrong,
            "no_match_alert_coverage_pct": round(100 * lost / 9279, 1),
            "multiple_candidate_alert_coverage_pct": round(100 * ambiguous / 17948, 1),
            "precision_lost_pct": round(100 * lost / flagged, 1),
            "precision_ambiguous_pct": round(100 * ambiguous / flagged, 1),
            "not_lost_or_ambiguous": wrong,
        }

    total_lost = sum(1 for s in states.values() if s == "lost")
    total_ambiguous = sum(1 for s in states.values() if s == "ambiguous")
    total_unique_original = sum(
        1 for s in states.values() if s == "unique_original"
    )
    total_unique_wrong = sum(1 for s in states.values() if s == "unique_wrong")
    unassigned = 79661 - total_lost - total_ambiguous - total_unique_original - total_unique_wrong

    overlap = {
        "A_and_B": len(A & B),
        "B_not_A": len(B - A),
        "C_not_B": len(C - B),
        "B_and_amb": len(B & {c for c, s in states.items() if s == "ambiguous"}),
        "C_and_amb": len(C & {c for c, s in states.items() if s == "ambiguous"}),
    }

    result = {
        "pair": "27.1->28.0",
        "query_active": 79661,
        "state_totals": {
            "lost": total_lost,
            "ambiguous": total_ambiguous,
            "unique_original": total_unique_original,
            "unique_wrong": total_unique_wrong,
            "unassigned": unassigned,
        },
        "arms": table,
        "overlap": overlap,
        "ambiguous_groups_for_manual_units": len(
            {
                fold(qname[code])
                for code, state in states.items()
                if state == "ambiguous"
            }
        ),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = []
    lines.append("# Alert-strategy reconciliation (27.1->28.0)")
    lines.append("")
    lines.append("状态均按 28.0 现行 LLT 候选域和折叠空白名称比较；")
    lines.append("状态单位为旧版现行 LLT 条目。")
    lines.append("")
    lines.append(
        "| 真实状态 | A 官方 VR | B 官方 VR+Expand | C B+撞名检测 | 总查询 |"
    )
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for st in state_order:
        lines.append(
            f"| {st} | {table['A']['by_state'][st]:,} | "
            f"{table['B']['by_state'][st]:,} | "
            f"{table['C']['by_state'][st]:,} | "
            f"{sum(1 for s in states.values() if s == st):,} |"
        )
    lines.append(
        "| unassigned | 0 | 0 | 0 | "
        f"{unassigned:,} |"
    )
    lines.append("")
    lines.append("解释：")
    lines.append(
        f"- A 官方 LLT 记录不含展开，命中 lost={table['A']['by_state']['lost']:,}，"
        f"命中 ambiguous={table['A']['by_state']['ambiguous']:,}，"
        f"唯一/误命中={table['A']['by_state']['unique_original'] + table['A']['by_state']['unique_wrong']:,}。"
    )
    lines.append(
        f"- B 由 A + Expand 得到，较 A 多 {overlap['B_not_A']:,} 条；"
        f"lost 命中升至 {table['B']['by_state']['lost']:,}，"
        f"ambiguous 命中 {table['B']['by_state']['ambiguous']:,}。"
    )
    lines.append(
        f"- C 由 B + 撞名检测得到，较 B 多 {overlap['C_not_B']:,} 条，"
        "刚好补足 B 尚未覆盖的 ambiguous 条目。"
    )
    lines.append(
        f"- B∩ambiguous={overlap['B_and_amb']:,} 条，C∩ambiguous={overlap['C_and_amb']:,} 条；"
        "因此 C 相对 B 的新增数用于单独的 ambiguous 预警，不等同于从 17,916 条额外条目的并集。"
    )
    lines.append(
        f"- 唯一 but wrong 条目为 {total_unique_wrong:,}，"
        "该表只预警 lost/ambiguous，故这些条目出现在非丢失/非歧义的误命中中，不计入两类预警覆盖率。"
    )
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(OUT_JSON)
    print(OUT_MD)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
