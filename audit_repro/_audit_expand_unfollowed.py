# -*- coding: utf-8 -*-
"""复算 Expand 候选中未实际跟随 PT 新名的条目，并按可观察原因分类。

输出写到 OUT_DIR（默认为本脚本同目录）的 _audit_expand_unfollowed.json。
"""
import json
import re
from collections import Counter
import pandas as pd
from _paths import DATA_DIR, OUT_DIR

OUT = OUT_DIR / "_audit_expand_unfollowed.json"

PAIRS = [
    ("25_1", "26_0", "26.0"),
    ("26_0", "26_1", "26.1"),
    ("26_1", "27_0", "27.0"),
    ("27_0", "27_1", "27.1"),
    ("27_1", "28_0", "28.0"),
    ("28_0", "28_1", "28.1"),
    ("28_1", "29_0", "29.0"),
    ("29_0", "29_1", "29.1"),
]


def fold(s):
    s = str(s)
    for ch in ("\u200b", "\ufeff", "\u200c", "\u200d", "\u2060"):
        s = s.replace(ch, "")
    return re.sub(r"\s+", " ", s).strip()


def category(old, new, new_ctx):
    if new_ctx == "code_absent":
        return "code_absent"
    if new_ctx == "retired":
        return "retired"
    if fold(old) == fold(new):
        return "name_unchanged"
    return "name_changed_other"


def main():
    all_rows = []
    total = Counter()
    for sv, ev, label in PAIRS:
        old = pd.read_csv(
            DATA_DIR / f"MEDDRA_DATA_{sv}.csv", dtype=str, low_memory=False,
            encoding="utf-8-sig",
            usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "PT_NAME", "PRIMARY_SOC_FG"],
        )
        new = pd.read_csv(
            DATA_DIR / f"MEDDRA_DATA_{ev}.csv", dtype=str, low_memory=False,
            encoding="utf-8-sig",
            usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "LLT_CURRENCY", "PRIMARY_SOC_FG"],
        )
        old = old[old.PRIMARY_SOC_FG == "Y"].drop_duplicates("LLT_CODE").set_index("LLT_CODE")
        new = new[new.PRIMARY_SOC_FG == "Y"].drop_duplicates("LLT_CODE").set_index("LLT_CODE")

        off = pd.read_excel(DATA_DIR / f"version_report_{label}.long.cn.xlsx", dtype=str)
        off = off[off.change_type == "rename"].copy()
        off["lvl"] = off["detail"].map(
            lambda x: json.loads(x).get(f"{label} 层级", "") if isinstance(x, str) else ""
        )
        direct = set(off.loc[off.lvl == "LLT", "old_code"])
        pts = off[off.lvl == "PT"]

        by_pt = {}
        for code, row in old.iterrows():
            by_pt.setdefault(row.PT_CODE, []).append(code)

        for _, p in pts.iterrows():
            for code in by_pt.get(p.old_code, []):
                if code in direct:
                    continue
                if fold(old.at[code, "LLT_NAME"]) != fold(p.old_name):
                    continue
                if code not in new.index:
                    cat, observed = "code_absent", ""
                elif new.at[code, "LLT_CURRENCY"] != "Y":
                    cat, observed = "retired", ""
                elif new.at[code, "PT_CODE"] != p.new_code:
                    cat, observed = "parent_changed", new.at[code, "LLT_NAME"]
                else:
                    observed = new.at[code, "LLT_NAME"]
                    cat = "followed" if fold(observed) == fold(p.new_name) else category(
                        p.old_name, observed, ""
                    )
                total[cat] += 1
                if cat != "followed":
                    all_rows.append({
                        "pair": f"{sv.replace('_', '.')}->{ev.replace('_', '.')}",
                        "llt_code": code,
                        "pt_code": p.old_code,
                        "pt_old": p.old_name,
                        "pt_new": p.new_name,
                        "llt_old": old.at[code, "LLT_NAME"],
                        "llt_new": observed,
                        "reason": cat,
                    })

    out = {"counts": dict(total), "unfollowed": all_rows}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(total), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
