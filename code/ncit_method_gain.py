# -*- coding: utf-8 -*-
"""
NCIt 方法收益实验：直接名称匹配 vs Resolve + Collide 处置

目的不是统计 NCIt 的内容，而是量出本文算子对"名称变更后还能否按名称找回原概念"
提供了多少帮助。

基线 A：只用首选名（preferred name）做精确匹配，等价于"直接按名称匹配"。
方法 B：把旧版每个概念的全部名称（首选名 + 同义词）放回新版全部名称域（Resolve），
        得到唯一 / 多候选 / 无匹配三态；对多候选再按 Collide 的"首选名优先"规则处置。

输出：ncit_method_gain.json
"""
import zipfile, io, json, os, collections

BASE = os.environ.get("NCIT_DATA_DIR", r"D:/MedDRAData/NCIt 九版")
PAIRS = [("25.09e", "26.03e"), ("26.03e", "26.09d")]
OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "aggregate_results",
    "ncit_method_gain.json",
)


def load(ver):
    """返回 code -> (preferred, [all names])，仅现用概念。"""
    path = os.path.join(BASE, f"Thesaurus_{ver}.FLAT.zip")
    rec = {}
    with zipfile.ZipFile(path) as z:
        with z.open("Thesaurus.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8", errors="replace"):
                p = line.rstrip("\n").split("\t")
                if len(p) < 8:
                    continue
                if p[6] != "":          # 只取现用概念
                    continue
                names = [s for s in (p[3].split("|") if p[3] else []) if s.strip()]
                if not names:
                    continue
                rec[p[0]] = (names[0], names)
    return rec


def index(rec, preferred_only=False):
    idx = collections.defaultdict(set)
    for code, (pref, names) in rec.items():
        for s in ([pref] if preferred_only else names):
            idx[s].add(code)
    return idx


def resolve(old, idx, use_all_names):
    """每条旧名称查询：返回 (unique, multi, lost, hit_original, multi_has_original)。"""
    u = m = l = hit = m_orig = 0
    for code, (pref, names) in old.items():
        qs = names if use_all_names else [pref]
        cand = set()
        for q in qs:
            cand |= idx.get(q, set())
        if not cand:
            l += 1
        elif len(cand) == 1:
            u += 1
            if code in cand:
                hit += 1
        else:
            m += 1
            if code in cand:
                m_orig += 1
    return dict(unique=u, multi=m, lost=l, hit_original=hit,
                multi_has_original=m_orig, n=len(old))


def auto_resolve_multi(old, all_idx, pref_idx):
    """多候选里，查询名本身是新版某概念的首选名且唯一指向时，可自动唯一化。"""
    total = auto = 0
    for code, (pref, names) in old.items():
        cand = set()
        for q in names:
            cand |= all_idx.get(q, set())
        if len(cand) < 2:
            continue
        total += 1
        # 首选名优先：所有查询名中，能由"该名是新版唯一首选名"确定的候选
        forced = set()
        for q in names:
            p = pref_idx.get(q, set())
            if len(p) == 1:
                forced |= p
        if len(forced) == 1:
            auto += 1
    return total, auto


def main():
    out = []
    for a, b in PAIRS:
        old, new = load(a), load(b)
        common = set(old) & set(new)
        old = {c: old[c] for c in common}
        pref_idx = index(new, preferred_only=True)
        all_idx = index(new, preferred_only=False)

        A = resolve(old, pref_idx, use_all_names=False)
        B = resolve(old, all_idx, use_all_names=True)
        m_total, m_auto = auto_resolve_multi(old, all_idx, pref_idx)

        # 基线失败：A 中 multi + lost；方法 B 处置后剩余失败：B 的 lost + 未能自动化的 multi
        fail_A = A["multi"] + A["lost"]
        residual_B = B["lost"] + (m_total - m_auto)
        gap = fail_A - residual_B

        out.append(dict(
            pair=f"{a}->{b}", n_common=len(old),
            baseline=A, method=B,
            auto=dict(multi_total=m_total, multi_auto=m_auto,
                      auto_pct=round(100 * m_auto / m_total, 2) if m_total else None),
            fail=dict(baseline_fail=fail_A,
                      baseline_fail_pct=round(100 * fail_A / len(old), 2),
                      residual_fail=residual_B,
                      residual_fail_pct=round(100 * residual_B / len(old), 2),
                      gap_pp=round(100 * gap / len(old), 2)),
            rates=dict(
                A_unique=round(100 * A["unique"] / len(old), 2),
                A_hit=round(100 * A["hit_original"] / len(old), 2),
                B_unique=round(100 * B["unique"] / len(old), 2),
                B_hit=round(100 * B["hit_original"] / len(old), 2),
                B_multi=round(100 * B["multi"] / len(old), 2),
                B_lost=round(100 * B["lost"] / len(old), 2),
            ),
        ))
        print(json.dumps(out[-1], ensure_ascii=False, indent=1))

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved", OUT)


if __name__ == "__main__":
    main()
