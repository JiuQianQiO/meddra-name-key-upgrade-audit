#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
模糊匹配基线（P0-3 试跑，不上稿）

问题：通用模糊匹配（Levenshtein 类）能否替代本文的四算子框架？
口径与正文一致：
  - 查询集：27.1 主链、现用（LLT_CURRENCY=Y）的 LLT，79,661 条
  - 候选集：28.0 主链、现用 LLT，82,124 条
  - 名称归一：fold（零宽→空格、折叠连续空白、去首尾），与 norm_diff 一致

测三件事：
  E1 复现精确基线（unique / multi / lost）
  E2 对 lost 做模糊 top-1：阈值扫描、top-1 命中率、recall@10
  E3 对 multi：组内候选名称完全相同，模糊是否提供任何区分信号
  E4 合成"模糊替代全流程"的总体解析率与准确率

输出：aggregate_results/fuzzy_baseline.json
"""
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

DATA = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
OUT = Path(__file__).resolve().parent.parent / "aggregate_results" / "fuzzy_baseline.json"

INV = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


def fold(s):
    s = str(s)
    for ch in INV:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip()


def dele(s):
    s = str(s)
    for ch in INV:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", "", s)


def load(ver):
    d = pd.read_csv(
        DATA / f"MEDDRA_DATA_{ver.replace('.', '_')}.csv",
        dtype=str, low_memory=False, encoding="utf-8-sig",
        usecols=["LLT_CODE", "LLT_NAME", "PT_CODE", "PRIMARY_SOC_FG", "LLT_CURRENCY"],
    )
    d = d[d.PRIMARY_SOC_FG.astype(str).str.upper() == "Y"].drop_duplicates("LLT_CODE")
    return d.set_index("LLT_CODE")


q_all = load("27.1")
c_all = load("28.0")
q = q_all[q_all.LLT_CURRENCY.astype(str).str.upper() == "Y"]
c = c_all[c_all.LLT_CURRENCY.astype(str).str.upper() == "Y"]

qname = {code: fold(n) for code, n in q.LLT_NAME.items()}
cname = {code: fold(n) for code, n in c.LLT_NAME.items()}

# 候选名称 -> 代码集合（现用口径）
name2codes = defaultdict(list)
for code, name in cname.items():
    name2codes[name].append(code)

uniq_names = sorted(name2codes)

# ---------- E1 精确基线 ----------
state = {}
for code in qname:
    hits = name2codes.get(qname[code], [])
    state[code] = "unique" if len(hits) == 1 else ("multi" if len(hits) > 1 else "lost")

cnt = Counter(state.values())
unique_codes = [c for c, s in state.items() if s == "unique"]
multi_codes = [c for c, s in state.items() if s == "multi"]
lost_codes = [c for c, s in state.items() if s == "lost"]

unique_correct = sum(1 for c in unique_codes if c in name2codes[qname[c]])

e1 = {
    "queries": len(qname),
    "unique": len(unique_codes),
    "unique_pct": round(100 * len(unique_codes) / len(qname), 4),
    "unique_original_code": unique_correct,
    "unique_original_code_pct": round(100 * unique_correct / len(unique_codes), 4),
    "multi": len(multi_codes),
    "multi_pct": round(100 * len(multi_codes) / len(qname), 4),
    "lost": len(lost_codes),
    "lost_pct": round(100 * len(lost_codes) / len(qname), 4),
}

# ---------- E3 multi：组内同名，模糊无信号 ----------
sizes = [len(name2codes[qname[c]]) for c in multi_codes]
avg_group = sum(sizes) / len(sizes)
# 若在组内任选一个，期望准确率 = 平均 1/k
expected = sum(1 for k in sizes) / len(sizes)  # placeholder replaced below
exp_acc = sum(1 / k for k in sizes) / len(sizes)

# 实测：extractOne 在同一名称组内返回哪个（rapidfuzz 对全等分数取先出现者）
multi_hit = 0
for code in multi_codes:
    nm = qname[code]
    hits = name2codes[nm]
    # 组内所有候选得分相同（名称全等），返回哪一个取决于实现顺序
    multi_hit += 1 if hits[0] == code else 0
multi_actual = multi_hit / len(multi_codes)

e3 = {
    "multi_names": len(multi_codes),
    "avg_group_size": round(avg_group, 4),
    "group_size_dist": dict(sorted(Counter(sizes).items())),
    "all_candidates_score": 1.0,
    "expected_accuracy_if_pick_one": round(exp_acc, 4),
    "actual_accuracy_extractone": round(multi_actual, 4),
    "note": "组内候选名称完全相同，任何字符串相似度都给出同一分数，模糊无法区分",
}

# ---------- E2 lost：模糊 top-1 与 top-10 ----------
lost_rows = []
for code in lost_codes:
    qn = qname[code]
    top = process.extract(qn, uniq_names, scorer=fuzz.ratio, limit=10)
    # top: [(name, score, index), ...]
    t1_name, t1_score, _ = top[0]
    t1_hit = code in name2codes[t1_name]
    # 原代码是否还在 28.0 现用集合
    alive = code in cname
    # 原代码在 28.0 的名称（若在），与查询名的相似度 = 真答案的得分
    true_score = fuzz.ratio(qn, cname[code]) if alive else None
    # recall@10；同时取前 5 项计算 recall@5
    hit10 = any(code in name2codes[nm] for nm, _, _ in top)
    hit5 = any(code in name2codes[nm] for nm, _, _ in top[:5])
    # 10 个候选名称覆盖的代码数（人工复核单元）
    codes10 = sum(len(name2codes[nm]) for nm, _, _ in top)
    lost_rows.append(
        dict(code=code, name=qn, top1=t1_name, score=round(t1_score, 2),
             top1_hit=bool(t1_hit), alive=bool(alive),
             true_score=None if true_score is None else round(true_score, 2),
             hit10=bool(hit10), hit5=bool(hit5), codes10=codes10)
    )

scores = [r["score"] for r in lost_rows]
alive_rows = [r for r in lost_rows if r["alive"]]
dead_rows = [r for r in lost_rows if not r["alive"]]

thr = {}
for t in [60, 70, 75, 80, 85, 90, 95, 99]:
    sel = [r for r in lost_rows if r["score"] >= t]
    hit = sum(1 for r in sel if r["top1_hit"])
    thr[str(t)] = {
        "resolved": len(sel),
        "resolved_pct_of_lost": round(100 * len(sel) / len(lost_rows), 2),
        "resolved_pct_of_query": round(100 * len(sel) / len(qname), 2),
        "correct": hit,
        "precision": round(100 * hit / len(sel), 2) if sel else None,
        "falsely_resolved": len(sel) - hit,
    }

# 真答案得分分布（原代码仍在 28.0 的 lost 条目）
true_scores = [r["true_score"] for r in alive_rows if r["true_score"] is not None]
ts_sorted = sorted(true_scores)
def pct(v, p):
    if not ts_sorted:
        return None
    k = (len(ts_sorted) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(ts_sorted) - 1)
    return round(ts_sorted[lo] + (ts_sorted[hi] - ts_sorted[lo]) * (k - lo), 2)

# top-1 得分 >= 真答案得分的比例（即模糊是否把真答案排在第一）
rank_ok = sum(1 for r in alive_rows if r["score"] >= (r["true_score"] or 0))
# 真答案落在 top-10 的比例
recall10 = sum(1 for r in lost_rows if r["hit10"])
recall5 = sum(1 for r in lost_rows if r["hit5"])

e2 = {
    "lost": len(lost_rows),
    "original_code_alive_in_28_0": len(alive_rows),
    "original_code_absent": len(dead_rows),
    "top1_accuracy": round(100 * sum(1 for r in lost_rows if r["top1_hit"]) / len(lost_rows), 2),
    "recall_at_10_to_original_code": round(100 * recall10 / len(lost_rows), 2),
    "recall_at_5_to_original_code": round(100 * recall5 / len(lost_rows), 2),
    "median_top1_score": round(sorted(scores)[len(scores) // 2], 2),
    "true_score_distribution": {
        "n": len(true_scores),
        "min": min(true_scores) if true_scores else None,
        "p10": pct(0, 10), "p25": pct(0, 25), "median": pct(0, 50),
        "p75": pct(0, 75), "p90": pct(0, 90),
        "max": max(true_scores) if true_scores else None,
    },
    "top1_score_ge_true_score_pct": round(100 * rank_ok / len(alive_rows), 2) if alive_rows else None,
    "thresholds": thr,
    "human_units_at_top10": {
        "total_candidate_codes": sum(r["codes10"] for r in lost_rows),
        "avg_per_lost": round(sum(r["codes10"] for r in lost_rows) / len(lost_rows), 2),
    },
}

# ---------- E4 合成：模糊替代全流程 ----------
# 在阈值 t 下：unique(精确) + multi(模糊任选) + lost(模糊 top-1)
e4 = {}
for t in [80, 90]:
    sel = [r for r in lost_rows if r["score"] >= t]
    correct = unique_correct + multi_hit + sum(1 for r in sel if r["top1_hit"])
    resolved = len(unique_codes) + len(multi_codes) + len(sel)
    e4[str(t)] = {
        "resolved": resolved,
        "resolved_pct": round(100 * resolved / len(qname), 2),
        "correct": correct,
        "accuracy": round(100 * correct / resolved, 2),
        "wrong": resolved - correct,
    }

out = {
    "scorer": "rapidfuzz.fuzz.ratio（归一化 Indel 相似度，0–100）",
    "normalization": "fold（零宽→空格、折叠连续空白、去首尾），与 norm_diff 一致",
    "query": "27.1 主链现用 LLT",
    "candidate": "28.0 主链现用 LLT",
    "E1_exact": e1,
    "E2_fuzzy_on_lost": e2,
    "E3_fuzzy_on_multi": e3,
    "E4_fuzzy_only_pipeline": e4,
    "samples": lost_rows[:30],
}
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: out[k] for k in ["E1_exact", "E4_fuzzy_only_pipeline"]}, ensure_ascii=False, indent=1))
print("\nE2 keys:", json.dumps({k: e2[k] for k in e2 if k not in ("thresholds",)}, ensure_ascii=False, indent=1)[:900])
print("\nthresholds:")
for k, v in thr.items():
    print(f"  {k}: resolved {v['resolved']} ({v['resolved_pct_of_lost']}% of lost) "
          f"precision {v['precision']}% wrong {v['falsely_resolved']}")
