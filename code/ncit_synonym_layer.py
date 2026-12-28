#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NCIt 同义词层的名称多码复算（正文 §4.8）

口径（与正文一致，逐项可核）：
  1. 概念域：concept_status 字段为空的概念（即现用概念）。26.09d 为 204,523 个。
     带 Retired_Concept / Obsolete_Concept / Header_Concept / Provisional_Concept
     标记的不计入。
  2. 名称域：synonyms 字段的全部取值（含首个 = 首选名），按 "|" 分隔。
     不排除首选名——这正是与"首选名层"的差别所在。
  3. 分组：按原始字符串精确比较，不做小写归一、不做空白折叠。
     （若加小写归一，26.09d 会得到 24,787 组 / 41,145 概念，与正文 19.13% 不符。）
  4. 多码：同一字符串对应 >= 2 个现用概念即为一组。

输入：D:/MedDRAData/NCIt 九版/Thesaurus_<ver>.FLAT.zip（内含 Thesaurus.txt，tab 分隔 9 列）
输出：aggregate_results/ncit_synonym_layer.json

列序（0-based）：
  0 code | 1 IRI | 2 parents | 3 synonyms | 4 definition |
  5 display_name | 6 concept_status | 7 semantic_type | 8 subsets（22.09d 无此列）
"""
import zipfile, io, json, re, collections, os, sys

BASE = os.environ.get("NCIT_DATA_DIR", r"D:/MedDRAData/NCIt 九版")
VERSIONS = ["22.09d", "23.03d", "23.09d", "24.03d", "24.09e",
            "25.03e", "25.09e", "26.03e", "26.09d"]
OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "aggregate_results",
    "ncit_synonym_layer.json",
)


def load(ver):
    """返回 (现用概念列表, 全部概念数, 状态分布)"""
    path = os.path.join(BASE, f"Thesaurus_{ver}.FLAT.zip")
    active, total, status = [], 0, collections.Counter()
    with zipfile.ZipFile(path) as z:
        with z.open("Thesaurus.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8", errors="replace"):
                p = line.rstrip("\n").split("\t")
                if len(p) < 8:      # 22.09d 为 8 列（无 subsets），0-7 列位置不变
                    continue
                total += 1
                st = p[6]
                status[st or "(active)"] += 1
                if st == "":                       # 现用概念
                    active.append((p[0], p[3], p[7], p[8] if len(p) > 8 else ""))
    return active, total, status


def collide(active):
    """同义词层分组。返回 groups{name:set(code)}、涉及概念集合。"""
    idx = collections.defaultdict(set)
    for code, syns, _, _ in active:
        for s in (syns.split("|") if syns else []):
            if s.strip():
                idx[s].add(code)
    groups = {k: v for k, v in idx.items() if len(v) >= 2}
    terms = set()
    for v in groups.values():
        terms |= v
    return groups, terms


def decompose(active, groups):
    """组的性质分解：按 semantic_type、按 subsets、按组规模。"""
    code2sem = {c: s for c, _, s, _ in active}
    code2sub = {c: su for c, _, _, su in active}
    by_sem, by_sub = collections.Counter(), collections.Counter()
    for name, codes in groups.items():
        sem = collections.Counter(code2sem.get(c, "") for c in codes).most_common(1)
        by_sem[sem[0][0] if sem else ""] += 1
        subs = set()
        for c in codes:
            subs |= set((code2sub.get(c) or "").split("|"))
        subs.discard("")
        by_sub[next(iter(sorted(subs))) if len(subs) == 1 else "(跨子集)"] += 1
    size = collections.Counter(len(v) for v in groups.values())
    top = sorted(groups.items(), key=lambda kv: -len(kv[1]))[:12]
    return by_sem, by_sub, size, top


def main():
    per, pooled = [], {}
    for v in VERSIONS:
        active, total, status = load(v)
        groups, terms = collide(active)
        pct = len(terms) / len(active) * 100
        per.append({"version": v, "total_concepts": total,
                    "active_concepts": len(active),
                    "groups": len(groups), "concepts_in_groups": len(terms),
                    "pct": round(pct, 4),
                    "max_group_codes": max(len(x) for x in groups.values())})
        pooled[v] = (active, groups, terms)
        print(f"{v}: 现用 {len(active):,} 组 {len(groups):,} 概念 {len(terms):,} = {pct:.2f}%", flush=True)

    active, groups, terms = pooled["26.09d"]
    by_sem, by_sub, size, top = decompose(active, groups)
    doc = {
        "definition": {
            "concept_domain": "concept_status 为空（现用概念）",
            "name_domain": "synonyms 字段全部取值（含首选名），按 | 分隔",
            "normalization": "无（原始字符串精确比较）",
            "group_rule": "同一字符串对应 >=2 个现用概念",
            "source": "Thesaurus_<ver>.FLAT.zip / Thesaurus.txt（tab 分隔 9 列，第 3 列为 synonyms）",
        },
        "per_version": per,
        "detail_26.09d": {
            "active_concepts": len(active),
            "groups": len(groups),
            "concepts_in_groups": len(terms),
            "pct": round(len(terms) / len(active) * 100, 4),
            "by_semantic_type_top10": by_sem.most_common(10),
            "by_subset_top10": by_sub.most_common(10),
            "group_size_distribution": dict(sorted(size.items())[:10]),
            "largest_groups": [
                {"synonym": k, "n_codes": len(v), "example_codes": sorted(v)[:3]}
                for k, v in top
            ],
        },
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("\n写出", OUT)
    for row in doc["detail_26.09d"]["largest_groups"][:6]:
        print(f"  {row['n_codes']:>4} 个代码 ← {row['synonym'][:60]}")


if __name__ == "__main__":
    main()
