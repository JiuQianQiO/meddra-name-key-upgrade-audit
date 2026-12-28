# -*- coding: utf-8 -*-
"""按原表的分层配额与分类规则，用固定种子重抽人工复核样本。

背景：原表于 2026-11-18 由 openpyxl 生成，生成脚本与随机种子未保存。
本脚本生成当前论文主分析使用的固定种子样本；旧的无种子样本仅作历史归档。

分层与配额（与原表一致）：
  漂移 27.1→28.0：space 163 / onechar 17 / other 20，共 200 条
  撞名 29.1：V 51 / M 45 / D 4，共 100 组

分类规则（已用原表 200 条反推验证，200/200 吻合）：
  漂移：删除全部空白后相同为 space；长度相同且仅差 1 字符为 onechar；其余为 other
  撞名：组内英文名两两相似度取最小值 lo 与最大值 hi；
        lo >= 0.80 为 V，hi < 0.35 为 D，其余为 M

输出目录：outputs/resample/（可用 MEDDRA_MANUAL_SAMPLE_OUTPUT 覆盖）
"""

import json
import os
import random
import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

SEED = 20261205
ROOT = Path(os.environ.get("MEDDRA_DATA_DIR", r"D:/MedDRAData"))
BASE = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get(
    "MEDDRA_MANUAL_SAMPLE_OUTPUT",
    BASE / "outputs" / "resample",
))
LEGACY = BASE / "paper" / "archive" / "2026-12-05_pre_random_main_sample" / "legacy_data"
ORIG_DRIFT = LEGACY / "manual_audit_drift_200.xlsx"
ORIG_COLL = LEGACY / "manual_audit_collision_100.xlsx"

DRIFT_QUOTA = {"space": 163, "onechar": 17, "other": 20}
COLL_QUOTA = {"V": 51, "M": 45, "D": 4}

INVIS = ["\u200b", "\ufeff", "\u00a0"]
COLS = ["LLT_CODE", "LLT_NAME", "LLT_NAME_EN", "PT_CODE", "PT_NAME",
        "LLT_CURRENCY", "PRIMARY_SOC_FG"]


def fold(s):
    """替换不可见字符，折叠空白，去首尾，转小写。"""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def delete_ws(s):
    """删除全部空白。"""
    s = str(s)
    for ch in INVIS:
        s = s.replace(ch, " ")
    return re.sub(r"\s+", "", s)


def cls_delete(a, b):
    if delete_ws(a) == delete_ws(b):
        return "space"
    if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1:
        return "onechar"
    return "other"


def en_key(s):
    """只保留小写字母，用于字符级相似度。"""
    return re.sub(r"[^a-z]", "", str(s).lower())


def sim(a, b):
    a, b = en_key(a), en_key(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def load(v, currency=None):
    d = pd.read_csv(ROOT / f"MEDDRA_DATA_{v}.csv", usecols=COLS,
                    dtype=str, encoding="utf-8-sig")
    d = d[d.PRIMARY_SOC_FG == "Y"].drop_duplicates("LLT_CODE")
    if currency:
        d = d[d.LLT_CURRENCY == currency]
    return d


def sample_drift():
    a = load("27_1", "Y")
    b = load("28_0")
    m = a.merge(b, on="LLT_CODE", suffixes=("_27", "_28"))
    ch = m[m.LLT_NAME_27 != m.LLT_NAME_28].copy()
    ch["cls"] = [cls_delete(x, y) for x, y in zip(ch.LLT_NAME_27, ch.LLT_NAME_28)]

    rng = random.Random(SEED)
    parts = []
    for k, q in DRIFT_QUOTA.items():
        sub = ch[ch.cls == k].reset_index(drop=True)
        if len(sub) < q:
            raise ValueError(f"{k} 层只有 {len(sub)} 条，不足配额 {q}")
        idx = rng.sample(range(len(sub)), q)
        parts.append(sub.iloc[idx])

    out = pd.concat(parts, ignore_index=True)
    out = out.sample(frac=1, random_state=SEED).reset_index(drop=True)
    out = pd.DataFrame({
        "pair": "27.1->28.0",
        "llt_code": out.LLT_CODE,
        "old_cn": out.LLT_NAME_27,
        "new_cn": out.LLT_NAME_28,
        "old_en": out.LLT_NAME_EN_27,
        "new_en": out.LLT_NAME_EN_28,
        "pt_code": out.PT_CODE_27,
        "pt": out.PT_NAME_27,
        "class_space_onechar_other": out.cls,
        "judge_is_rename": None,
        "judge_note": None,
    })
    return out, len(ch), ch.cls.value_counts().to_dict()


def sample_collision():
    d = load("29_1", "Y")
    d["kn"] = d.LLT_NAME.map(fold)

    groups = []
    for name, sub in d.groupby("kn"):
        if len(sub) < 2:
            continue
        ens = list(dict.fromkeys(sub.LLT_NAME_EN.astype(str)))
        pairs = [(x, y, sim(x, y)) for i, x in enumerate(ens) for y in ens[i + 1:]]
        if not pairs:
            continue
        lo = min(s for _, _, s in pairs)
        hi = max(s for _, _, s in pairs)
        kind = "V" if lo >= 0.80 else ("D" if hi < 0.35 else "M")
        groups.append({"kn": name, "kind": kind, "n": len(sub)})
    g = pd.DataFrame(groups)

    rng = random.Random(SEED)
    parts = []
    for k, q in COLL_QUOTA.items():
        sub = g[g.kind == k].reset_index(drop=True)
        if len(sub) < q:
            raise ValueError(f"{k} 层只有 {len(sub)} 组，不足配额 {q}")
        idx = rng.sample(range(len(sub)), q)
        parts.append(sub.iloc[idx])

    picked = pd.concat(parts, ignore_index=True)
    picked = picked.sample(frac=1, random_state=SEED).reset_index(drop=True)

    rows = []
    for gid, r in picked.iterrows():
        sub = d[d.kn == r.kn].sort_values("LLT_CODE")
        for _, x in sub.iterrows():
            rows.append({
                "group_id": gid + 1,
                "llt_code": x.LLT_CODE,
                "name_cn": x.LLT_NAME,
                "name_en": x.LLT_NAME_EN,
                "pt_name": x.PT_NAME,
                "pt_code": x.PT_CODE,
                "judge_same_concept": None,
                "judge_note": None,
            })
    out = pd.DataFrame(rows)
    return out, len(g), g.kind.value_counts().to_dict()


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    drift, drift_total, drift_dist = sample_drift()
    coll, coll_total, coll_dist = sample_collision()

    f_drift = OUT / f"drift_200_resampled_s{SEED}.xlsx"
    f_coll = OUT / f"collision_100_resampled_s{SEED}.xlsx"
    drift.to_excel(f_drift, index=False)
    coll.to_excel(f_coll, index=False)

    # 与原始样本的重合率
    od = pd.read_excel(ORIG_DRIFT, dtype={"llt_code": str})
    oc = pd.read_excel(ORIG_COLL, dtype={"llt_code": str})
    drift_overlap = len(set(drift.llt_code) & set(od.llt_code))
    drift_expect = round(200 * 200 / drift_total, 2)

    og = oc.groupby("group_id").llt_code.apply(frozenset)
    ng = coll.groupby("group_id").llt_code.apply(frozenset)
    coll_overlap = len(set(og) & set(ng))
    coll_expect = round(100 * 100 / coll_total, 2)

    summary = {
        "seed": SEED,
        "drift": {
            "total_changed": drift_total,
            "population_by_class": drift_dist,
            "quota": DRIFT_QUOTA,
            "rows": len(drift),
            "overlap_with_original": drift_overlap,
            "expected_overlap_if_uniform": drift_expect,
        },
        "collision": {
            "total_groups": coll_total,
            "population_by_kind": coll_dist,
            "quota": COLL_QUOTA,
            "groups": int(coll.group_id.nunique()),
            "rows": len(coll),
            "overlap_with_original_groups": coll_overlap,
            "expected_overlap_if_uniform": coll_expect,
        },
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    readme = f"""# 重抽样本说明（种子 {SEED}）

旧表 `manual_audit_drift_200.xlsx` 与 `manual_audit_collision_100.xlsx` 于 2026-11-18 生成，
生成脚本与随机种子未保存，现仅作历史归档。本目录是固定种子 `{SEED}` 生成的当前论文主分析样本。

## 文件

| 文件 | 内容 |
|---|---|
| `drift_200_resampled_s{SEED}.xlsx` | 漂移 200 条，列与原表一致，judge 两列留空 |
| `collision_100_resampled_s{SEED}.xlsx` | 撞名 100 组，列与原表一致，judge 两列留空 |
| `summary.json` | 种子、总体、配额、与历史样本重合数 |

## 口径

- 漂移：27.1 现行主链与 28.0 同 code 比中文名，原始字符串不同即计入，共 {drift_total:,} 条。
  删除全部空白后相同为 space，长度相同且仅差 1 字符为 onechar，其余为 other。
  总体分布 {drift_dist}，配额 {DRIFT_QUOTA}。
- 撞名：29.1 现行主链按中文名折叠空白加小写归一分组，共 {coll_total:,} 组。
  组内英文名两两相似度取最小值 lo 与最大值 hi，lo >= 0.80 为 V，hi < 0.35 为 D，其余为 M。
  总体分布 {coll_dist}，配额 {COLL_QUOTA}。

## 与历史样本的重合（仅用于核验抽样等价性）

- 漂移：重合 {drift_overlap} 条，均匀随机期望 {drift_expect} 条。
- 撞名：重合 {coll_overlap} 组，均匀随机期望 {coll_expect} 组。

重合数接近期望，说明历史样本与均匀随机抽样等价；显著高于期望，说明历史抽样存在未知的排序或筛选规则。

## 复现

```bash
"/d/Program Files/Python313/python.exe" code/sample_manual_audit.py
```
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")

    print("种子:", SEED)
    print(f"漂移: 总体 {drift_total:,} | {drift_dist} | 配额 {DRIFT_QUOTA} | 输出 {len(drift)} 行")
    print(f"  与原始重合 {drift_overlap} 条，均匀期望 {drift_expect}")
    print(f"撞名: 总体 {coll_total:,} 组 | {coll_dist} | 配额 {COLL_QUOTA} | 输出 {len(coll)} 行 / {coll.group_id.nunique()} 组")
    print(f"  与原始重合 {coll_overlap} 组，均匀期望 {coll_expect}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
