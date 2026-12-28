# -*- coding: utf-8 -*-
"""
make_simulated_data.py — SIMULATED 演示数据生成器（合成数据，非真实 MedDRA 内容）
================================================================================
用途：
  1) 无订阅许可的读者/审稿人也能运行六步协议的运算流程（演示运算，不演示真实统计）。
  2) 每条记录带 synthetic=TRUE 标记；所有数字为小型构造值，与论文真实结果无关。

产出（相对路径 data_simulated/）：
  SIMULATED_terms_v1.csv        v1 术语表（150 个构造词条）
  SIMULATED_terms_v2.csv        v2 术语表（注入四类事件）
  SIMULATED_inventory.csv       存储清单（71 条记录，含 1 条歧义演示记录）
  SIMULATED_audit_report.json   协议运行结果（含免责声明）
"""
import json
import random
import re
from difflib import get_close_matches

import pandas as pd

from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / "data_simulated"
OUT.mkdir(parents=True, exist_ok=True)
random.seed(20261119)
N = 150

codes = [f"SIM{10000+i:05d}" for i in range(N)]
pt_of = {i: f"PTSIM{i//3:03d}" for i in range(N)}
pt_name_v1 = {i // 3: f"Exemplar class {i//3:02d}" for i in range(N)}
pt_name_v2 = dict(pt_name_v1)
pt_name_v2[6] = "Illustrative class 06"          # PT 级改名（演示展开算子）


def v1name(i):
    if i in (18, 19, 20):                        # 与 PT 同名的 LLT（演示跟随）
        return pt_name_v1[6]
    if i < 5:
        return f"Exemplar {i:03d} syndrome"      # 名称中含单个空格（演示空白类：v2 删该空格）
    if 5 <= i < 10:
        return f"Exemplar {i:03d} syndrome"      # 不变组（对照）
    if 10 <= i < 16:
        return f"Exempler {i:03d} syndrome"      # 一字类（等长替换 1 字符）
    if i in (40, 41):
        return f"Exemplar {i:03d} eruption"
    return f"Exemplar {i:03d} syndrome"


def v2name(i):
    if i in (18, 19, 20):
        return pt_name_v2[6]                     # 跟随 PT 改名（官方只在 PT 层记账）
    if i < 5:
        return f"Exemplar {i:03d}syndrome"       # 删除单个空格（空白类）
    if 5 <= i < 10:
        return f"Exemplar {i:03d} syndrome"      # 不变
    if 10 <= i < 16:
        return f"Exemplar {i:03d} syndrome"      # 一字修正
    if 16 <= i < 36:
        return f"Illustrative {i:03d} syndrome"  # 实质改写
    if i in (40, 41):
        return "Merged label syndrome"           # 两个 code 共名（撞名演示）
    return f"Exemplar {i:03d} syndrome"


t1 = pd.DataFrame([{"code": codes[i], "pt_code": pt_of[i], "name": v1name(i),
                    "current": "Y", "synthetic": "TRUE"} for i in range(N)])
t2 = pd.DataFrame([{"code": codes[i], "pt_code": pt_of[i], "pt_name": pt_name_v2[i // 3],
                    "name": v2name(i), "current": "Y", "synthetic": "TRUE"} for i in range(N)])


def fold(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


m1f = dict(zip(t1["code"], t1["name"].map(fold)))
m2f = dict(zip(t2["code"], t2["name"].map(fold)))
changed = [c for c in m1f if c in m2f and m1f[c] != m2f[c]]
space = one = other = 0
other_renamed = []
for c in changed:
    if m1f[c].replace(" ", "") == m2f[c].replace(" ", ""):
        space += 1
    elif len(m1f[c]) == len(m2f[c]) and sum(a != b for a, b in zip(m1f[c], m2f[c])) == 1:
        one += 1
    else:
        other += 1
        if m1f[c] != fold(pt_name_v1[6]).lower():
            other_renamed.append(c)
differ = {"changed": len(changed), "space_only": space, "one_char": one, "other": other}

# ---- ② 撞名分组（v2） ----
g = t2.groupby(t2["name"].map(fold))
collide = [{"name": k, "codes": list(t2.iloc[v]["code"]), "n": len(v)}
           for k, v in g.groups.items() if len(v) >= 2]

# ---- ③ 官方台账模拟（记录范围比代码级差分更窄） ----
# 官方记账：与正文方向一致 —— 官方不记空白规范化、不记 PT 同名 LLT 跟随，
# 对实质改写全部记账（含"其他"类）；且官方记的每条都在代码级差分内（零错误/零多余，演示方向一致性）
official_reported = other + 0                       # 实质改写全记（不含一字类，说明记账更保守）
official_new = 0

direct = official_reported / len(changed) * 100 if changed else 0.0
expansion_adds = 3                                  # PT 同名 LLT 跟随
expanded = (official_reported + expansion_adds) / len(changed) * 100

# ---- ④ 查询解析（存储清单 → v2 名称索引） ----
inv_rows = [{"record_id": f"R{i:03d}", "code_hint": codes[i], "stored_name": v1name(i)}
            for i in range(70)]
inv_rows.append({"record_id": "R099", "code_hint": "", "stored_name": "Merged label syndrome"})

idx = {}
for code, nm in zip(t2["code"], t2["name"]):
    idx.setdefault(fold(nm), set()).add(code)

unique = ambiguous = norm_rec = expand_rec = 0
flagged_rows = []
for r in inv_rows:
    hits = idx.get(fold(r["stored_name"]), ())
    if len(hits) == 1:
        unique += 1
    elif len(hits) >= 2:
        ambiguous += 1
    elif r["code_hint"]:
        c_i = codes.index(r["code_hint"])
        if c_i < 5:
            norm_rec += 1                        # 单空格删除 → 宽松归一化可救
        elif c_i in (18, 19, 20) and fold(r["stored_name"]) == fold(pt_name_v1[6]):
            expand_rec += 1                      # 与 PT 同名、PT 已改名 → 展开可救
        else:
            flagged_rows.append(r)
    else:
        flagged_rows.append(r)
flagged = len(flagged_rows)                      # = 其他 strike（保守端点计数）
assert unique + ambiguous + norm_rec + expand_rec + flagged == len(inv_rows), "守恒破缺!"

report = {
    "dataset": "SIMULATED",
    "disclaimer": (
        "Synthetic demonstration data. No real MedDRA content. All numbers are small "
        "constructed values that illustrate the protocol flow only and must not be quoted "
        "as real MedDRA statistics. See README.md in this folder."
    ),
    "v1_terms": int(len(t1)), "v2_terms": int(len(t2)),
    "differ": differ,
    "collision_groups_v2": collide,
    "official_accounting": {
        "official_llt_rows": official_reported,
        "direct_coverage_pct": round(direct, 1),
        "coverage_after_pt_follow_expansion_pct": round(expanded, 1),
        "expansion_adds_llt_rows": expansion_adds,
        "note": "官方不记空白规范化与 PT 同名跟随（演示记账粒度差异）",
    },
    "inventory_resolution": {
        "records": len(inv_rows),
        "unique": unique, "ambiguous": ambiguous,
        "recovered_by_norm_ladder": norm_rec,
        "recovered_by_pt_follow": expand_rec,
        "flagged_for_manual_review": flagged,
    },
}

t1.to_csv(f"{OUT}/SIMULATED_terms_v1.csv", index=False, encoding="utf-8-sig")
t2.to_csv(f"{OUT}/SIMULATED_terms_v2.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(inv_rows).assign(synthetic="TRUE").to_csv(
    f"{OUT}/SIMULATED_inventory.csv", index=False, encoding="utf-8-sig")
with open(f"{OUT}/SIMULATED_audit_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(json.dumps(report, ensure_ascii=False, indent=1))