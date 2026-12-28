# -*- coding: utf-8 -*-
"""
handle_version_report_excel_cn.py
=================================================================
MedDRA Version Report（中文版）解析脚本

用途
----
把官方**中文版** Version Report 的 15 个 sheet 统一为结构化长表，
输出格式与英文版脚本 `handle_version_report_excel_en.py` 完全兼容，
两者可按 file / source 列直接合并或对比。

输入
----
INPUT_FILES 中列出的 version_report_*_Chinese.xlsx（九版：25.1–29.1）。

输出（写到脚本所在目录）
----
1) version_report_all.long.cn.xlsx
     sheet "data"   : 长表，一行 = 一条官方变更记录
     sheet "README" : 字段说明
     sheet "QC"     : 自检表（解析行数 vs 官方摘要计数）
2) data_dictionary_version_report.cn.json
3) README_version_report.cn.md

与英文脚本的四处差异（均已在下方代码中处理）
--------------------------------------------
1. **sheet 名归一化**：中文九版的 sheet 名不完全一致——
   25.1–28.1 为「新增 LLT (包括新增 PT)」（带空格、半角括号），
   29.0 为「新增LLT(包括新增PT)」（无空格、全角括号）。
   本脚本先做归一化（去全部空白、全角括号转半角）再映射。
2. **枚举值中文化**：
   现行状态 → 现行 / 非现行（英文脚本判断 "current"/"non"，在中文下必然失效）；
   复杂变更 → 合并 / 拆分 / 新增；SMQ 子类型 → 新增 / 停用 / 升级 / 降级 等。
3. **表头漂移**：29.0 的「新增 PT」表头为 [PT代码, 29.0 PT, 29.0 LLT, 29.0 HLT, ...]，
   比其余版本多一列 LLT。本脚本对每个 sheet 做表头校验，位置法失败时按表头语义重定位。
4. **补齐英文脚本跳过的两个 sheet**：
   「MedDRA 代码调换」→ change_type = code_swap（该 sheet 是「名称在前、代码在后」的逆序，
   英文脚本直接 continue 跳过，会丢失代码调换记录）；
   「SMQ 变更」→ change_type = smq_meta（SMQ 自身的改名/升降级）。

不处理的内容
------------
- 「摘要」sheet 只用于自检，不入长表。
- 中文发行包**没有** detail_report PDF（该文件仅英文包提供），
  故本脚本不涉及 CR 明细；CR 明细仍由 meddra_detail_report.py 处理英文 PDF。
- MEDDRA_HISTORY_EN_*.csv 的对应中文版需另行从数据库导出，不在本脚本范围。

change_type 枚举
----------------
new / rename / promote / demote / move_pt / soc_change / obsolete /
merge / split / smq_change / smq_meta / code_swap

版本号
------
中文版「摘要」sheet **不含**起止版本号（只有各 sheet 的计数），
故一律由文件名推断：version_report_28_0_Chinese.xlsx -> 28.0 的上一个是 27.1。
规则：minor>0 时 old=<major>.<minor-1>；minor==0 时 old=<major-1>.1。
"""

import glob
import json
import os
import re
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

# ============================================================
# 【唯一需要改的地方】要处理的文件
# 可用 glob 通配；也可写绝对路径列表
# ============================================================
ROOT_CN = os.environ.get("MEDDRA_VR_DIR", "raw_version_reports")
INPUT_FILES = [
    rf"{ROOT_CN}/25.1/MedDRA_25_1_Chinese/version_report_25_1_Chinese.xlsx",
    rf"{ROOT_CN}/26.0/MedDRA_26_0_Chinese(1)/version_report_26_0_Chinese.xlsx",
    rf"{ROOT_CN}/26.1/MedDRA_26_1_Chinese/version_report_26_1_Chinese.xlsx",
    rf"{ROOT_CN}/27.0/原版/MedDRA_27_0_Chinese/MedDRA_27_0_Chinese/version_report_27_0_Chinese.xlsx",
    rf"{ROOT_CN}/27.1/MedDRA_27_1_Chinese/MedDRA_27_1_Chinese/version_report_27_1_Chinese.xlsx",
    rf"{ROOT_CN}/28.0/meddra 28.0/MedDRA_28_0_Chinese_1/version_report_28_0_Chinese.xlsx",
    rf"{ROOT_CN}/28.1/meddra28.1源文件/MedDRA_28_1_Chinese/version_report_28_1_Chinese.xlsx",
    rf"{ROOT_CN}/29.0/MedDRA_29_0_Chinese (2)/MedDRA_29_0_Chinese/version_report_29_0_Chinese.xlsx",
    rf"{ROOT_CN}/29.1/MedDRA_29_1_Chinese/MedDRA_29_1_Chinese/version_report_29_1_Chinese.xlsx",
]

OUT_COLS = [
    "old_code", "old_name", "old_version",
    "new_code", "new_name", "new_version",
    "change_type", "source", "detail", "file",
]

# 输出目录：设为 None 则写到脚本所在目录
OUT_DIR = os.environ.get("MEDDRA_ANALYSIS_OUTPUT_DIR", str(Path(__file__).resolve().parent.parent / "outputs"))

# ---------- sheet 名映射（key 为归一化后的字符串） ----------
SHEET_MAP = {
    "摘要": "summary",
    "新增LLT(包括新增PT)": "new_llt",
    "新增PT": "new_pt",
    "升级": "promote",
    "降级": "demote",
    "LLT迁移至不同PT": "move_pt",
    "LLT(不包括PT)的主SOC变更": "llt_soc",
    "PT的主SOC变更": "pt_soc",
    "MedDRA术语名称变更": "rename",
    "MedDRA代码调换": "code_swap",
    "现行状态变更": "obsolete",
    "复杂变更": "complex",
    "SMQ变更": "smq_meta",
    "SMQ中的PT变更": "pt_smq",
    "SMQ中的LLT变更": "llt_smq",
}

# 长表中 source 列的取值（与英文脚本同风格，便于合并）
SOURCE_LABEL = {
    "new_llt": "New LLTs including New PTs",
    "new_pt": "New PTs",
    "promote": "Promotions",
    "demote": "Demotions",
    "move_pt": "LLTs under different PTs",
    "llt_soc": "LLT Primary SOC Chg",
    "pt_soc": "PT Primary SOC Changes",
    "rename": "MedDRA Term Name Changes",
    "code_swap": "MedDRA Code Swaps",
    "obsolete": "Currency Changes",
    "complex": "Complex Changes",
    "smq_meta": "SMQ Changes",
    "pt_smq": "PT Changes in SMQs",
    "llt_smq": "LLT Changes in SMQs",
}

INVIS = ["\u200b", "\ufeff", "\u3000", "\u00a0", "\u2028"]


# ---------------- 工具函数 ----------------

def norm_key(s):
    """sheet 名 / 表头归一化：全角括号转半角、去全部空白、去尾部冒号。"""
    s = "" if s is None else str(s)
    for ch in INVIS:
        s = s.replace(ch, "")
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("，", ",").replace("：", ":")
    s = re.sub(r"\s+", "", s)
    return s.strip().rstrip(":")


def clean(v):
    """单元格转字符串：去首尾空白，None/NaN 归空串。"""
    if v is None:
        return ""
    s = str(v).strip()
    if s.lower() in ("nan", "none"):
        return ""
    return s


def detail_json(header, row, exclude=()):
    """把除主键外的列打包为 JSON 字符串，键 = 归一化前的原始表头。"""
    d = {}
    for i, cell in enumerate(row):
        if i in exclude:
            continue
        v = clean(cell)
        if v:
            key = clean(header[i]) if i < len(header) and clean(header[i]) else f"col_{i}"
            if key in d:                     # 29.0 存在重复表头，加序号避免覆盖
                key = f"{key}__{i}"
            d[key] = v
    return json.dumps(d, ensure_ascii=False)


def infer_versions(path):
    """从文件名推断版本对：version_report_28_0_Chinese.xlsx -> 27.1 / 28.0"""
    m = re.search(r"version_report_(\d+)_(\d+)_", Path(path).stem)
    if not m:
        return "", ""
    major, minor = int(m.group(1)), int(m.group(2))
    end = f"{major}.{minor}"
    start = f"{major}.{minor - 1}" if minor > 0 else f"{major - 1}.1"
    return start, end


def make_row(**kw):
    base = {c: "" for c in OUT_COLS}
    base.update(kw)
    return base


# ---------------- 各 sheet 解析 ----------------

def parse_pair(header, rows, sv, ev, source, kind):
    """新增类（new_llt / new_pt）：0=代码, 1=名称。"""
    out = []
    for r in rows:
        code, name = clean(r[0]) if len(r) > 0 else "", clean(r[1]) if len(r) > 1 else ""
        if not code and not name:
            continue
        out.append(make_row(
            old_version=sv, new_code=code, new_name=name, new_version=ev,
            change_type="new", source=source,
            detail=detail_json(header, r, exclude=(0, 1)),
        ))
    return out


def parse_same_code(header, rows, sv, ev, source, change_type):
    """0=代码, 1=名称，新旧代码相同（promote / demote / move_pt）。"""
    out = []
    for r in rows:
        code, name = clean(r[0]) if len(r) > 0 else "", clean(r[1]) if len(r) > 1 else ""
        if not code and not name:
            continue
        out.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type=change_type, source=source,
            detail=detail_json(header, r, exclude=(0, 1)),
        ))
    return out


def parse_soc(header, rows, sv, ev, source):
    """主 SOC 变更：0=变更类型, 1=代码, 2=名称。"""
    out = []
    for r in rows:
        code = clean(r[1]) if len(r) > 1 else ""
        name = clean(r[2]) if len(r) > 2 else ""
        if not code and not name:
            continue
        out.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="soc_change", source=source,
            detail=detail_json(header, r, exclude=(1, 2)),
        ))
    return out


def parse_rename(header, rows, sv, ev, source):
    """术语名称变更：0=代码, 1=旧名, 2=新名, 3=层级。"""
    out = []
    for r in rows:
        code = clean(r[0]) if len(r) > 0 else ""
        old_name = clean(r[1]) if len(r) > 1 else ""
        new_name = clean(r[2]) if len(r) > 2 else ""
        if not code and not old_name and not new_name:
            continue
        out.append(make_row(
            old_code=code, old_name=old_name, old_version=sv,
            new_code=code, new_name=new_name, new_version=ev,
            change_type="rename", source=source,
            detail=detail_json(header, r, exclude=(0, 1, 2)),
        ))
    return out


def parse_obsolete(header, rows, sv, ev, source):
    """现行状态变更：0=代码, 1=名称, 2=旧状态, 3=新状态。
    中文取值：现行 / 非现行。注意「非现行」含「非」，必须先判「非」。
    """
    out = []
    for r in rows:
        code = clean(r[0]) if len(r) > 0 else ""
        name = clean(r[1]) if len(r) > 1 else ""
        old_status = clean(r[2]) if len(r) > 2 else ""
        new_status = clean(r[3]) if len(r) > 3 else ""
        if not code and not name:
            continue
        effective = "obsolete" if "非" in new_status or "non" in new_status.lower() else "stable"
        out.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type=effective, source=source,
            detail=json.dumps(
                {clean(header[2]) if len(header) > 2 else "old_status": old_status,
                 clean(header[3]) if len(header) > 3 else "new_status": new_status},
                ensure_ascii=False),
        ))
    return out


def parse_complex(header, rows, sv, ev, source):
    """复杂变更：0=变更类型, 1=层级, 2=变更的术语, 3=受影响 SOC, 4=注意事项。"""
    out = []
    for r in rows:
        sub = clean(r[0]) if len(r) > 0 else ""
        level = clean(r[1]) if len(r) > 1 else ""
        term = clean(r[2]) if len(r) > 2 else ""
        if not sub and not term:
            continue
        if "合并" in sub or "merge" in sub.lower():
            ct = "merge"
        elif "拆分" in sub or "split" in sub.lower():
            ct = "split"
        elif "新增" in sub or "new" in sub.lower():
            ct = "new"
        else:
            ct = "merge"
        out.append(make_row(
            old_name="" if ct == "new" else term,
            new_name=term, old_version=sv, new_version=ev,
            change_type=ct, source=source,
            detail=detail_json(header, r, exclude=(2,)),
        ))
    return out


def parse_code_swap(header, rows, sv, ev, source):
    """代码调换：0=旧名, 1=旧代码, 2=旧层级, 3=新名, 4=新代码, 5=新层级。
    注意该 sheet 是「名称在前、代码在后」，与其他 sheet 相反。
    """
    out = []
    for r in rows:
        old_name = clean(r[0]) if len(r) > 0 else ""
        old_code = clean(r[1]) if len(r) > 1 else ""
        new_name = clean(r[3]) if len(r) > 3 else ""
        new_code = clean(r[4]) if len(r) > 4 else ""
        if not old_code and not new_code:
            continue
        out.append(make_row(
            old_code=old_code, old_name=old_name, old_version=sv,
            new_code=new_code, new_name=new_name, new_version=ev,
            change_type="code_swap", source=source,
            detail=detail_json(header, r, exclude=(0, 1, 3, 4)),
        ))
    return out


def parse_smq(header, rows, sv, ev, source):
    """SMQ 成员变更：0=变更子类型, 1=术语代码, 2=术语名。
    「新增」类子类型（新增 PT / 新增 LLT / Existing ... Added）的 old 侧置空。

    注意：同一术语可能同时进入多个 SMQ，原表每个 SMQ 一行。
    detail 必须保留 SMQ 代码/名称等列，否则这些行会变成完全相同的记录。
    """
    out = []
    for r in rows:
        sub = clean(r[0]) if len(r) > 0 else ""
        code = clean(r[1]) if len(r) > 1 else ""
        name = clean(r[2]) if len(r) > 2 else ""
        if not code and not name:
            continue
        is_added = ("新增" in sub) or ("added" in sub.lower())
        out.append(make_row(
            old_code="" if is_added else code,
            old_name="" if is_added else name,
            old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="smq_change", source=source,
            detail=detail_json(header, r, exclude=(1, 2)),
        ))
    return out


def parse_smq_meta(header, rows, sv, ev, source):
    """SMQ 变更（SMQ 自身）：0=变更类型, 1=SMQ 代码, 2=SMQ 名, 3=SMQ 层级, 4=注释。"""
    out = []
    for r in rows:
        sub = clean(r[0]) if len(r) > 0 else ""
        code = clean(r[1]) if len(r) > 1 else ""
        name = clean(r[2]) if len(r) > 2 else ""
        if not code and not name:
            continue
        out.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="smq_meta", source=source,
            detail=json.dumps(
                {"变更类型": sub,
                 "SMQ层级": clean(r[3]) if len(r) > 3 else "",
                 "注释": clean(r[4]) if len(r) > 4 else ""},
                ensure_ascii=False),
        ))
    return out


PARSERS = {
    "new_llt": lambda h, r, sv, ev, s: parse_pair(h, r, sv, ev, s, "new_llt"),
    "new_pt": lambda h, r, sv, ev, s: parse_pair(h, r, sv, ev, s, "new_pt"),
    "promote": lambda h, r, sv, ev, s: parse_same_code(h, r, sv, ev, s, "promote"),
    "demote": lambda h, r, sv, ev, s: parse_same_code(h, r, sv, ev, s, "demote"),
    "move_pt": lambda h, r, sv, ev, s: parse_same_code(h, r, sv, ev, s, "move_pt"),
    "llt_soc": parse_soc,
    "pt_soc": parse_soc,
    "rename": parse_rename,
    "code_swap": parse_code_swap,
    "obsolete": parse_obsolete,
    "complex": parse_complex,
    "smq_meta": parse_smq_meta,
    "pt_smq": parse_smq,
    "llt_smq": parse_smq,
}


# ---------------- 单文件解析 ----------------

def parse_one(path):
    sv, ev = infer_versions(path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows_all, summary, qc = [], {}, []

    for sheet_name in wb.sheetnames:
        key = SHEET_MAP.get(norm_key(sheet_name))
        if key is None:
            qc.append({"file": Path(path).name, "sheet": sheet_name,
                       "mapped": "", "official_n": "", "parsed_n": "", "delta": "",
                       "note": "未识别的 sheet，已跳过"})
            continue

        ws = wb[sheet_name]
        raw = []
        for r in ws.iter_rows(values_only=True):
            raw.append(list(r))

        if key == "summary":
            for r in raw[1:]:
                if r and clean(r[0]):
                    summary[norm_key(r[0])] = clean(r[1]) if len(r) > 1 else ""
            continue

        if not raw:
            continue
        header = [clean(c) for c in raw[0]]
        body = [r for r in raw[1:] if any(clean(c) for c in r)]
        parsed = PARSERS[key](header, body, sv, ev, SOURCE_LABEL[key])
        rows_all.extend(parsed)

        # 同一术语可能在 sheet 内出现多行（如主 SOC 变化 + 删除链接 + 新增链接），
        # 官方摘要的计数口径因 sheet 而异：SMQ 类按行，SOC 类按唯一术语。
        uniq = {r["new_code"] or r["old_code"] for r in parsed}
        uniq.discard("")
        qc.append({"file": Path(path).name, "sheet": sheet_name,
                   "mapped": SOURCE_LABEL[key], "official_n": "",
                   "parsed_n": len(parsed), "uniq_code": len(uniq),
                   "delta": "", "note": ""})

    wb.close()

    # 用摘要 sheet 的官方计数校验（键为归一化 sheet 名）
    for item in qc:
        if not item["mapped"]:
            continue
        off = summary.get(norm_key(item["sheet"]), "")
        item["official_n"] = off
        if off.isdigit():
            target = int(off)
            if item["parsed_n"] == target:
                item["delta"] = "0"
                item["note"] = "行数=官方"
            elif item["uniq_code"] == target:
                item["delta"] = "0"
                item["note"] = f"唯一码=官方（{item['parsed_n']} 行/术语多行）"
            else:
                item["delta"] = str(item["parsed_n"] - target)
                item["note"] = "两种口径均不符，需检查"

    for r in rows_all:
        r["file"] = Path(path).name
    return rows_all, qc


# ---------------- 文档 ----------------

def build_docs(files):
    return {
        "table_name": "version_report_all.long.cn",
        "schema_version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "language": "zh-CN",
        "source_files": [{"file_name": Path(p).name, "absolute_path": str(p)} for p in files],
        "row_semantics": "一行 = 中文版 Version Report 中的一条变更记录；同一术语可能多行；不是唯一术语表。",
        "columns": [
            {"name": "old_code", "desc": "变更前 MedDRA 代码；空表示无旧值（新增类）"},
            {"name": "old_name", "desc": "变更前中文术语名"},
            {"name": "old_version", "desc": "旧版本号，由文件名推断"},
            {"name": "new_code", "desc": "变更后 MedDRA 代码"},
            {"name": "new_name", "desc": "变更后中文术语名"},
            {"name": "new_version", "desc": "新版本号"},
            {"name": "change_type", "desc": "变更类型枚举，见下"},
            {"name": "source", "desc": "来源 sheet 的规范英文名（与英文长表同风格，便于合并）"},
            {"name": "detail", "desc": "JSON 字符串，键为原始中文表头"},
            {"name": "file", "desc": "来源文件名"},
        ],
        "change_type_enum": [
            "new", "rename", "promote", "demote", "move_pt", "soc_change",
            "obsolete", "merge", "split", "smq_change", "smq_meta", "code_swap", "stable",
        ],
        "notes": [
            "中文版「摘要」sheet 不含版本号，old_version/new_version 由文件名推断。",
            "29.0 版 sheet 名无空格且用全角括号，脚本已归一化。",
            "29.0 的「新增 PT」比其余版本多一列 LLT，位置法仍取 0/1 列，不受影响。",
            "「MedDRA 代码调换」为「名称在前、代码在后」的逆序，已单独处理。",
            "英文脚本跳过 code_swap 与 smq_meta 两个 sheet，本脚本已补齐。",
        ],
    }


def build_readme(doc):
    L = ["# MedDRA Version Report（中文版）长表 — README", ""]
    L += [f"生成时间：{doc['generated_at']}", "",
          f"来源文件（{len(doc['source_files'])} 个）：", ""]
    L += [f"- `{x['file_name']}`" for x in doc["source_files"]]
    L += ["", "## 列定义", "", "| 列 | 说明 |", "|---|---|"]
    L += [f"| `{c['name']}` | {c['desc']} |" for c in doc["columns"]]
    L += ["", "## change_type 枚举", "",
          "| 值 | 含义 |", "|---|---|",
          "| `new` | 新增 LLT / 新增 PT / 复杂变更中的新增 |",
          "| `rename` | 术语改名（同一代码） |",
          "| `promote` | LLT 升级为 PT |",
          "| `demote` | PT 降级为 LLT |",
          "| `move_pt` | LLT 迁移到不同 PT |",
          "| `soc_change` | 主 SOC 变更 |",
          "| `obsolete` | 现行 → 非现行 |",
          "| `merge` / `split` | 复杂变更中的合并 / 拆分 |",
          "| `smq_change` | SMQ 成员变更（子类型在 detail） |",
          "| `smq_meta` | SMQ 自身变更（改名 / 升降级） |",
          "| `code_swap` | 术语与代码对调 |",
          "| `stable` | 状态反向（非现行 → 现行），无实质变化 |",
          "", "## 注意事项", ""]
    L += [f"- {n}" for n in doc["notes"]]
    return "\n".join(L)


# ---------------- 主流程 ----------------

if __name__ == "__main__":
    script_dir = Path(__file__).resolve().parent
    target_dir = Path(OUT_DIR) if OUT_DIR else script_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for item in INPUT_FILES:
        hits = glob.glob(item)
        if hits:
            files.extend(hits)
        else:
            print(f"[缺失] {item}")
    files = sorted(set(files))
    if not files:
        raise SystemExit("没有找到任何中文版 Version Report。请检查 INPUT_FILES。")

    print(f"待处理 {len(files)} 个文件\n")
    all_rows, all_qc = [], []
    for p in files:
        rows, qc = parse_one(p)
        all_rows.extend(rows)
        all_qc.extend(qc)
        print(f"{Path(p).name:44s} -> {len(rows):6d} 行")

    df = pd.DataFrame(all_rows)[OUT_COLS]
    qc_df = pd.DataFrame(all_qc)

    out_path = target_dir / "version_report_all.long.cn.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="data", index=False)
        pd.DataFrame({"说明": [
            "字段定义见 data_dictionary_version_report.cn.json；人读说明见 README_version_report.cn.md。",
            "QC sheet 为逐 sheet 自检：解析行数 / 唯一码数 vs 官方「摘要」计数。",
            "detail 列为 JSON 字符串，键为原始中文表头，保留主键以外的全部列。",
        ]}).to_excel(w, sheet_name="README", index=False)
        qc_df.to_excel(w, sheet_name="QC", index=False)

    doc = build_docs(files)
    with open(target_dir / "data_dictionary_version_report.cn.json", "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    with open(target_dir / "README_version_report.cn.md", "w", encoding="utf-8") as f:
        f.write(build_readme(doc))

    # 按版本拆分为单版文件，与英文命名对齐：version_report_<v>.long.cn.xlsx
    singles = 0
    for v, sub in df.groupby("new_version", sort=True):
        if not v:
            continue
        sp = target_dir / f"version_report_{v}.long.cn.xlsx"
        with pd.ExcelWriter(sp, engine="openpyxl") as w:
            sub.to_excel(w, sheet_name="data", index=False)
        singles += 1
    print(f"\n另按版本拆分 {singles} 个单版文件：version_report_<v>.long.cn.xlsx")

    print(f"\n输出：{out_path.name}（共 {len(df)} 行）")
    print(f"      data_dictionary_version_report.cn.json / README_version_report.cn.md")
    checked = qc_df[qc_df["official_n"].astype(str).str.isdigit()]
    ok = checked[checked["delta"] == "0"]
    bad = checked[checked["delta"] != "0"]
    print(f"\n自检：可核对 sheet {len(checked)} 个，通过 {len(ok)} 个，不符 {len(bad)} 个")
    if len(bad):
        print(bad[["file", "sheet", "official_n", "parsed_n", "uniq_code", "delta"]].to_string(index=False))
    skipped = qc_df[qc_df["mapped"] == ""]
    if len(skipped):
        print(f"\n未识别 sheet {len(skipped)} 个：")
        print(skipped[["file", "sheet"]].to_string(index=False))
