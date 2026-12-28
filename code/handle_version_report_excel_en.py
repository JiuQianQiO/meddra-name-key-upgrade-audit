# handle_version_report_excel_en.py
# =============================================================================
# MedDRA Version Report (English) 解析脚本
#
# 用途
# ----
# 把英文版 MedDRA Version Report Excel 统一为结构化长表，供数据分析、
# 宽表 diff、AI 训练样本（正负样本对）构建等场景使用。
#
# 输入
# ----
# INPUT_FILES 中列出的一个或多个 version_report_*.xlsx。
# 每个文件包含多个 sheet，官方分类给出该版本相对于上一版本的变更。
#
# 输出
# ----
# 1) version_report_all.long.xlsx
#      - sheet "data"    : 统一长表，每行一条官方变更记录
#      - sheet "README"  : 字段说明、枚举、detail 字典、样例（人读 / AI 读均可）
# 2) data_dictionary_version_report.en.json
#      - 机器可读的数据字典，含列定义、枚举、detail 字段字典、样例
# 3) README_version_report.en.md
#      - 人类可读的说明文档
#
# 长表列（OUT_COLS）
# ------------------
# old_code    : string  变更前 MedDRA 代码，空串表示无旧值
# old_name    : string  变更前术语名，空串表示无旧值
# old_version : string  旧版本号，可能为空（见"版本号"）
# new_code    : string  变更后 MedDRA 代码，空串表示无新值
# new_name    : string  变更后术语名，空串表示无新值
# new_version : string  新版本号，可能为空
# change_type : string  变更类型枚举，见"change_type 枚举"
# source      : string  来源 sheet 名（规范名，不是原始名）
# detail      : string  JSON 字符串，保存原始行除主键外的列
# file        : string  来源文件名（入口脚本追加）
#
# change_type 枚举
# ----------------
# stable      无实质变化
# rename      术语改名
# promote     层级升级
# demote      层级降级
# move_pt     LLT 迁移到不同 PT
# soc_change  主 SOC 变更
# obsolete    现行状态变为非现行
# new         新增术语
# merge       合并
# split       拆分
# smq_change  SMQ 成员变更（子类型在 detail["Change Type"]）
#
# 版本号
# ------
# - 优先从 Summary sheet 解析。
# - 若解析不到，从文件名推断（如 version_report_26_1_English.xlsx -> 26.0 / 26.1）。
#
# 正负样本对使用建议
# ------------------
# - 正样本：change_type != "stable"
# - 弱负样本：change_type == "stable"
# - 真实负样本：从完整 MedDRA 词表按版本 + 层级 + SOC 分层采样
# - 去重键：(old_code, new_code, change_type, source)
#
# 注意事项
# --------
# - 一行 = 一条官方变更记录，不是唯一术语。
# - 同一术语可能出现在多行。
# - 空 sheet 不产出任何行。
# - detail 是 JSON 字符串，不是嵌套对象。
# =============================================================================

import re
import json
from pathlib import Path
from datetime import datetime
import pandas as pd

OUT_COLS = [
    "old_code", "old_name", "old_version",
    "new_code", "new_name", "new_version",
    "change_type", "source", "detail",
    "file",
]

# ============================================================
# 【唯一需要改的地方】要处理的固定文件列表
# ============================================================
INPUT_FILES = [
    "version_report_26_1_English.xlsx",
    # "version_report_27_0_English.xlsx",
    # "version_report_28_1_English.xlsx",
    # "version_report_29_0_English.xlsx",
]

# ---------- 英文 sheet 名（规范名） ----------
SUMMARY_NAMES = {"summary", "overview", "report summary"}

SHEET_NEW_LLT   = "New LLTs including New PTs"
SHEET_NEW_PT    = "New PTs"
SHEET_PROMOTE   = "Promotions"
SHEET_DEMOTE    = "Demotions"
SHEET_MOVE_PT   = "LLTs under different PTs"
SHEET_LLT_SOC   = "LLT Primary SOC Chg"
SHEET_PT_SOC    = "PT Primary SOC Changes"
SHEET_RENAME    = "MedDRA Term Name Changes"
SHEET_OBSOLETE  = "Currency Changes"
SHEET_COMPLEX   = "Complex Changes"
SHEET_PT_SMQ    = "PT Changes in SMQs"
SHEET_LLT_SMQ   = "LLT Changes in SMQs"
SHEET_CODE_SWAP = "MedDRA Code Swaps"
SHEET_SMQ       = "SMQ Changes"

SHEET_ALIASES = {
    "new llt including new pt": SHEET_NEW_LLT,
    "new llts including new pt": SHEET_NEW_LLT,
    "new llt and new pt": SHEET_NEW_LLT,
    "new pt": SHEET_NEW_PT,
    "promotion": SHEET_PROMOTE,
    "demotion": SHEET_DEMOTE,
    "llt under different pt": SHEET_MOVE_PT,
    "llts under different pt": SHEET_MOVE_PT,
    "llt primary soc change": SHEET_LLT_SOC,
    "llt primary soc changes": SHEET_LLT_SOC,
    "pt primary soc change": SHEET_PT_SOC,
    "meddra term name change": SHEET_RENAME,
    "meddra term name changes": SHEET_RENAME,
    "currency change": SHEET_OBSOLETE,
    "currency changes": SHEET_OBSOLETE,
    "complex change": SHEET_COMPLEX,
    "complex changes": SHEET_COMPLEX,
    "pt changes in smq": SHEET_PT_SMQ,
    "llt changes in smq": SHEET_LLT_SMQ,
    "meddra code swap": SHEET_CODE_SWAP,
    "meddra code swaps": SHEET_CODE_SWAP,
    "smq change": SHEET_SMQ,
    "smq changes": SHEET_SMQ,
}


# ---------- 工具函数 ----------
def s(v):
    if v is None:
        return ""
    v = str(v).strip()
    if v.lower() in ("nan", "none"):
        return ""
    return v


def g(row, idx):
    try:
        return s(row.iloc[idx])
    except Exception:
        return ""


def detail_json(row, cols, start=0, exclude=()):
    """
    把原始行除主键外的列打包为 JSON 字符串。
    - start:   从第几列开始收集（默认 0）
    - exclude: 需要排除的列索引集合
    """
    d = {}
    for i, c in enumerate(cols):
        if i < start or i in exclude:
            continue
        v = g(row, i)
        if v:
            d[str(c)] = v
    return json.dumps(d, ensure_ascii=False)


def make_row(old_code="", old_name="", old_version="",
             new_code="", new_name="", new_version="",
             change_type="", source="", detail=""):
    return {
        "old_code": old_code, "old_name": old_name, "old_version": old_version,
        "new_code": new_code, "new_name": new_name, "new_version": new_version,
        "change_type": change_type, "source": source, "detail": detail,
    }


def normalize_sheet_name(name):
    n = s(name).strip().lower()
    if n in SUMMARY_NAMES:
        return "summary"
    if n in SHEET_ALIASES:
        return SHEET_ALIASES[n]

    canonicals = [
        SHEET_NEW_LLT, SHEET_NEW_PT, SHEET_PROMOTE, SHEET_DEMOTE,
        SHEET_MOVE_PT, SHEET_LLT_SOC, SHEET_PT_SOC, SHEET_RENAME,
        SHEET_OBSOLETE, SHEET_COMPLEX, SHEET_PT_SMQ, SHEET_LLT_SMQ,
        SHEET_CODE_SWAP, SHEET_SMQ,
    ]
    for c in canonicals:
        if n == c.lower():
            return c

    if "new llt" in n and "new pt" in n:
        return SHEET_NEW_LLT
    if n.startswith("new pt"):
        return SHEET_NEW_PT
    if "promotion" in n:
        return SHEET_PROMOTE
    if "demotion" in n:
        return SHEET_DEMOTE
    if "different pt" in n:
        return SHEET_MOVE_PT
    if "llt" in n and "soc" in n:
        return SHEET_LLT_SOC
    if "pt" in n and "soc" in n:
        return SHEET_PT_SOC
    if "term name change" in n or "name change" in n:
        return SHEET_RENAME
    if "currency" in n:
        return SHEET_OBSOLETE
    if "complex" in n:
        return SHEET_COMPLEX
    if "pt" in n and "smq" in n:
        return SHEET_PT_SMQ
    if "llt" in n and "smq" in n:
        return SHEET_LLT_SMQ
    if "code swap" in n:
        return SHEET_CODE_SWAP
    if "smq change" in n:
        return SHEET_SMQ
    return None


def parse_versions(summary_df):
    start_version, end_version = "", ""
    patterns_start = [
        r"(?:start|starting|begin(?:ning)?)\s*version\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)",
        r"version\s*(?:from|start)\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)",
    ]
    patterns_end = [
        r"(?:end|ending|stop)\s*version\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)",
        r"version\s*(?:to|end)\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)",
    ]
    for v in summary_df.values.ravel():
        v = s(v)
        if not v:
            continue
        for p in patterns_start:
            m = re.search(p, v, re.I)
            if m:
                start_version = m.group(1)
        for p in patterns_end:
            m = re.search(p, v, re.I)
            if m:
                end_version = m.group(1)
    return start_version, end_version


def infer_versions_from_filename(path):
    """
    从文件名推断版本号。
    支持：
      version_report_26_1_English.xlsx   -> ("26.0", "26.1")
      version_report_28_1_Chinese.xlsx   -> ("28.0", "28.1")
    规则：
      文件名中的 <major>_<minor> 视为 end_version；
      old_version 为同 major 的上一个小版本（minor-1），
      若 minor == 0，则 old_version = (major-1).1
    """
    name = Path(path).stem
    m = re.search(r"version_report_(\d+)_(\d+)_", name)
    if not m:
        return "", ""
    try:
        major = int(m.group(1))
        minor = int(m.group(2))
    except ValueError:
        return "", ""

    end_version = f"{major}.{minor}"
    if minor > 0:
        start_version = f"{major}.{minor - 1}"
    else:
        # 例如 27.0 的旧版本是 26.1
        start_version = f"{major - 1}.1"
    return start_version, end_version


# ---------- 各 sheet 解析函数 ----------

def parse_new(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        name = g(r, 1)
        if not code and not name:
            continue
        rows.append(make_row(
            old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="new", source=source,
            detail=detail_json(r, cols, start=2)
        ))
    return rows


def parse_promote(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        name = g(r, 1)
        if not code and not name:
            continue
        rows.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="promote", source=source,
            detail=detail_json(r, cols, start=2)
        ))
    return rows


def parse_demote(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        name = g(r, 1)
        if not code and not name:
            continue
        rows.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="demote", source=source,
            detail=detail_json(r, cols, start=2)
        ))
    return rows


def parse_move_pt(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        name = g(r, 1)
        if not code and not name:
            continue
        rows.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="move_pt", source=source,
            detail=detail_json(r, cols, start=2)
        ))
    return rows


def parse_soc_change(df, sv, ev, source, code_idx, name_idx):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, code_idx)
        name = g(r, name_idx)
        if not code and not name:
            continue
        rows.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="soc_change", source=source,
            # 保留 Change Type（第 0 列），排除已经作为主列的 code/name
            detail=detail_json(r, cols, start=0, exclude=(code_idx, name_idx))
        ))
    return rows


def parse_rename(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        old_name = g(r, 1)
        new_name = g(r, 2)
        if not code and not old_name and not new_name:
            continue
        rows.append(make_row(
            old_code=code, old_name=old_name, old_version=sv,
            new_code=code, new_name=new_name, new_version=ev,
            change_type="rename", source=source,
            detail=detail_json(r, cols, start=3)
        ))
    return rows


def parse_obsolete(df, sv, ev, source):
    """
    Currency Changes：
      - 统一使用原始列名作为 detail 键（如 "26.0 Currency"、"26.1 Currency"）
      - 判断规则：new 侧不是 Current 即视为 obsolete
    """
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        code = g(r, 0)
        name = g(r, 1)
        old_status = g(r, 2)
        new_status = g(r, 3)
        if not code and not name:
            continue

        new_low = new_status.lower()
        if "current" in new_low and "non" not in new_low:
            ct = "stable"
        else:
            ct = "obsolete"

        detail_dict = {}
        if len(cols) >= 3 and old_status:
            detail_dict[str(cols[2])] = old_status
        if len(cols) >= 4 and new_status:
            detail_dict[str(cols[3])] = new_status

        rows.append(make_row(
            old_code=code, old_name=name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type=ct, source=source,
            detail=json.dumps(detail_dict, ensure_ascii=False)
        ))
    return rows


def parse_complex(df, sv, ev, source):
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        sub_type = g(r, 0)
        term = g(r, 2)
        if not sub_type and not term:
            continue

        st = sub_type.strip().lower()
        if "merge" in st:
            change_type = "merge"
        elif "split" in st:
            change_type = "split"
        elif "new" in st or "add" in st:
            change_type = "new"
        else:
            change_type = "merge"

        rows.append(make_row(
            old_name="" if change_type == "new" else term,
            new_name=term,
            old_version=sv, new_version=ev,
            change_type=change_type, source=source,
            detail=detail_json(r, cols, start=1)
        ))
    return rows


def parse_smq(df, sv, ev, source):
    """
    PT Changes in SMQs / LLT Changes in SMQs。
    - 统一为 change_type="smq_change"
    - 子类型保留在 detail["Change Type"]
    - "Added" 类子类型（New PT Added / Existing PT Added 等）：old 侧置空
    """
    rows = []
    cols = list(df.columns)
    for _, r in df.iterrows():
        change_sub = g(r, 0)
        code = g(r, 1)
        name = g(r, 2)
        if not code and not name:
            continue

        sub_low = change_sub.lower()
        is_added = "added" in sub_low
        old_code = "" if is_added else code
        old_name = "" if is_added else name

        rows.append(make_row(
            old_code=old_code, old_name=old_name, old_version=sv,
            new_code=code, new_name=name, new_version=ev,
            change_type="smq_change", source=source,
            detail=detail_json(r, cols, start=0, exclude=(1, 2))
        ))
    return rows


# ---------- 主入口 ----------

def parse_version_report(path):
    path = Path(path)
    xls = pd.ExcelFile(path)

    # 1) 版本号：优先从 Summary 解析，其次从文件名推断
    start_version, end_version = "", ""
    for sheet_name in xls.sheet_names:
        if normalize_sheet_name(sheet_name) == "summary":
            summary = pd.read_excel(
                xls, sheet_name=sheet_name, header=None,
                dtype=str, keep_default_na=False
            )
            start_version, end_version = parse_versions(summary)
            break

    if not start_version or not end_version:
        sv2, ev2 = infer_versions_from_filename(path)
        start_version = start_version or sv2
        end_version = end_version or ev2

    all_rows = []

    # 2) 逐 sheet 解析
    for sheet_name in xls.sheet_names:
        canonical = normalize_sheet_name(sheet_name)
        if canonical is None or canonical == "summary":
            continue

        df = pd.read_excel(
            xls, sheet_name=sheet_name,
            dtype=str, keep_default_na=False
        )
        if df.empty:
            continue

        df = df[~df.apply(lambda r: all(s(x) == "" for x in r), axis=1)]
        if df.empty:
            continue

        if canonical in (SHEET_NEW_LLT, SHEET_NEW_PT):
            all_rows += parse_new(df, start_version, end_version, canonical)
        elif canonical == SHEET_PROMOTE:
            all_rows += parse_promote(df, start_version, end_version, canonical)
        elif canonical == SHEET_DEMOTE:
            all_rows += parse_demote(df, start_version, end_version, canonical)
        elif canonical == SHEET_MOVE_PT:
            all_rows += parse_move_pt(df, start_version, end_version, canonical)
        elif canonical == SHEET_LLT_SOC:
            all_rows += parse_soc_change(
                df, start_version, end_version, canonical,
                code_idx=1, name_idx=2
            )
        elif canonical == SHEET_PT_SOC:
            all_rows += parse_soc_change(
                df, start_version, end_version, canonical,
                code_idx=1, name_idx=2
            )
        elif canonical == SHEET_RENAME:
            all_rows += parse_rename(df, start_version, end_version, canonical)
        elif canonical == SHEET_OBSOLETE:
            all_rows += parse_obsolete(df, start_version, end_version, canonical)
        elif canonical == SHEET_COMPLEX:
            all_rows += parse_complex(df, start_version, end_version, canonical)
        elif canonical in (SHEET_PT_SMQ, SHEET_LLT_SMQ):
            all_rows += parse_smq(df, start_version, end_version, canonical)
        elif canonical in (SHEET_CODE_SWAP, SHEET_SMQ):
            continue

    # 输出时先不带 file 列（file 在入口填）
    cols_without_file = [c for c in OUT_COLS if c != "file"]
    return pd.DataFrame(all_rows, columns=cols_without_file)


def resolve_input_files(script_dir, input_files):
    found = []
    missing = []
    for item in input_files:
        p = Path(item)
        if not p.is_absolute():
            p = script_dir / p
        if p.exists():
            found.append(p)
        else:
            missing.append(p)
    return found, missing


# ---------- Detail Schema 构建 ----------

def build_detail_schema():
    return {
        "type": "json_string",
        "parse_example": "import json; d = json.loads(row['detail'])",
        "keys": "原始 Excel 列名（含版本前缀，如 '26.0 PT'、'26.1 Primary SOC'）",
        "values": "always strings; empty cells are omitted",
        "varies_by_source": True,

        "version_prefix_convention": {
            "pattern": "<old_version> X 表示旧版本的 X；<new_version> X 表示新版本的 X",
            "rule": "前缀数字来自 Summary sheet 或文件名，例如 26.0 / 26.1、28.1 / 29.0",
            "example": "当 old_version=28.1、new_version=29.0 时，'29.0 PT' 对应 new_version 的 PT",
            "applies_to": [
                "PT", "PT Code", "SOC", "SOC Code", "Primary SOC",
                "Primary SOC Code", "Primary SOC?", "HLT", "HLGT",
                "Term", "Term Level", "Currency", "SMQ", "SMQ Code",
                "Status", "Scope", "Category", "Weight"
            ],
        },

        "key_naming_convention": {
            "default": "原始 Excel 列名（含版本前缀，如 '26.0 PT'、'26.1 Primary SOC'）",
            "note": "所有 source 统一遵循此约定，包含 Currency Changes（键为 '26.0 Currency'、'26.1 Currency'）",
        },

        "parse_rules": {
            "smq_change_added": "若 detail['Change Type'] 含 'Added'（如 'New PT Added'、'Existing PT Added'），主表 old_code / old_name 为空，表示纯新增"
        },

        "detail_field_dictionary": {
            # 通用
            "LLT Code": "LLT 的 MedDRA 代码（8 位数字字符串）",
            "LLT": "LLT 术语名",
            "PT Code": "PT 的 MedDRA 代码",
            "PT": "PT 术语名",
            "HLT": "HLT 术语名",
            "HLGT": "HLGT 术语名",
            "Primary SOC": "主 SOC 术语名",
            "Primary SOC Code": "主 SOC 代码",
            "Primary SOC?": "是否为主 SOC（Yes / No）",
            # Promotions / Demotions
            "Promoted LLT Code": "被升级的 LLT 代码",
            "Promoted LLT": "被升级的 LLT 术语名",
            "Demoted PT Code": "被降级的 PT 代码",
            "Demoted PT": "被降级的 PT 术语名",
            # SMQ 通用
            "Change Type": "官方变更子类型（如 Primary SOC Change / Merge / Demoted / New PT Added 等）",
            "Term Code": "SMQ 变更涉及的术语代码（PT 或 LLT，取决于 source）",
            "Term": "SMQ 变更涉及的术语名",
            "SMQ Code": "SMQ 代码（9 位，2000xxxxx）",
            "SMQ": "SMQ 名称（含 (SMQ) 后缀）",
            "Term Level": "术语在 SMQ 中的层级（PT 或 LLT）",
            "Status": "SMQ 成员状态（Active / Inactive）",
            "Scope": "SMQ 范围（Narrow 狭义 / Broad 广义）",
            "Category": "SMQ 算法类别（A–H；A=狭义相关，B–H=广义或特定条件）",
            "Weight": "SMQ 权重（0–3 的字符串数字）",
            "Currency": "现行状态（Current / Non-Current）",
            # Complex
            "Level": "复杂变更涉及的层级（如 HLT）",
            "Changed Term": "复杂变更涉及的术语名",
            "Impacted SOC": "复杂变更影响的 SOC",
            "Notes": "官方注释，说明合并/拆分涉及的子术语",
            # Rename
            "MedDRA Code": "被改名术语的代码",
        },

        "key_semantics_by_source": {
            "New LLTs including New PTs": {
                "LLT Code": "新增 LLT 的代码，等于主列 new_code",
                "LLT": "新增 LLT 的名称，等于主列 new_name",
                "<ver> PT": "该 LLT 在该版本中归属的 PT",
                "<ver> HLT": "该 LLT 在该版本中归属的 HLT",
                "<ver> HLGT": "该 LLT 在该版本中归属的 HLGT",
                "<ver> Primary SOC": "该 LLT 在该版本中的主 SOC",
            },
            "New PTs": {
                "PT Code": "新增 PT 的代码，等于主列 new_code",
                "PT": "新增 PT 的名称，等于主列 new_name",
                "<ver> HLT": "该 PT 在该版本中归属的 HLT",
                "<ver> HLGT": "该 PT 在该版本中归属的 HLGT",
                "<ver> Primary SOC": "该 PT 在该版本中的主 SOC",
            },
            "Promotions": {
                "Promoted LLT Code": "被升级的 LLT 代码，等于主列 old_code = new_code",
                "Promoted LLT": "被升级的 LLT 名称，等于主列 old_name = new_name",
                "<old_ver> PT Code": "升级前该 LLT 所属 PT 代码",
                "<old_ver> PT": "升级前该 LLT 所属 PT 名称",
                "<new_ver> Primary SOC Code": "升级后该 LLT 所属 PT 的主 SOC 代码",
                "<new_ver> Primary SOC": "升级后该 LLT 所属 PT 的主 SOC 名称",
            },
            "Demotions": {
                "Demoted PT Code": "被降级的 PT 代码，等于主列 old_code = new_code",
                "Demoted PT": "被降级的 PT 名称，等于主列 old_name = new_name",
                "<new_ver> PT Code": "降级后该术语归属的新 PT 代码",
                "<new_ver> PT": "降级后该术语归属的新 PT 名称",
            },
            "LLTs under different PTs": {
                "LLT Code": "迁移的 LLT 代码，等于主列 old_code = new_code",
                "LLT": "迁移的 LLT 名称",
                "<old_ver> PT Code": "迁移前所属 PT 代码",
                "<old_ver> PT": "迁移前所属 PT 名称",
                "<new_ver> PT Code": "迁移后所属 PT 代码",
                "<new_ver> PT": "迁移后所属 PT 名称",
                "<new_ver> Currency": "迁移后 LLT 的现行状态",
            },
            "LLT Primary SOC Chg": {
                "Change Type": "官方子类型（Primary SOC Change / Link Removed / New Link Added）",
                "LLT Code": "LLT 代码，等于主列 old_code = new_code",
                "LLT": "LLT 名称",
                "<old_ver> PT Code": "旧版本所属 PT 代码",
                "<old_ver> PT": "旧版本所属 PT 名称",
                "<old_ver> SOC Code": "旧版本主 SOC 代码",
                "<old_ver> SOC": "旧版本主 SOC 名称",
                "<old_ver> Primary SOC?": "旧版本是否为主 SOC",
                "<new_ver> PT Code": "新版本所属 PT 代码",
                "<new_ver> PT": "新版本所属 PT 名称",
                "<new_ver> SOC Code": "新版本主 SOC 代码",
                "<new_ver> SOC": "新版本主 SOC 名称",
                "<new_ver> Primary SOC?": "新版本是否为主 SOC",
            },
            "PT Primary SOC Changes": {
                "Change Type": "官方子类型（Primary SOC Change / Link Removed / New Link Added）",
                "PT Code": "PT 代码，等于主列 old_code = new_code",
                "PT": "PT 名称",
                "<old_ver> SOC Code": "旧版本 SOC 代码",
                "<old_ver> SOC": "旧版本 SOC 名称",
                "<old_ver> Primary SOC?": "旧版本是否为主 SOC",
                "<new_ver> SOC Code": "新版本 SOC 代码",
                "<new_ver> SOC": "新版本 SOC 名称",
                "<new_ver> Primary SOC?": "新版本是否为主 SOC",
            },
            "MedDRA Term Name Changes": {
                "MedDRA Code": "被改名术语的代码，等于主列 old_code = new_code",
                "<old_ver> Term": "旧版本术语名，等于主列 old_name",
                "<new_ver> Term": "新版本术语名，等于主列 new_name",
                "<new_ver> Level": "术语层级（LLT / PT / HLT / HLGT / SOC）",
            },
            "Currency Changes": {
                "<old_ver> Currency": "旧版本现行状态（Current / Non-Current）",
                "<new_ver> Currency": "新版本现行状态",
            },
            "Complex Changes": {
                "Change Type": "官方子类型（Merge / New / Split）",
                "Level": "变更涉及的层级（如 HLT）",
                "Changed Term": "变更涉及的术语名，等于主列 new_name",
                "Impacted SOC": "受影响的 SOC",
                "Notes": "官方注释，说明合并/拆分涉及的子术语",
            },
            "PT Changes in SMQs": {
                "Change Type": "SMQ 子类型（Promoted / Demoted / Status Change / Scope Change / PT Change / New PT Added / Existing PT Added）",
                "Term Code": "PT 代码，等于主列 old_code = new_code（'Added' 类除外）",
                "Term": "PT 名称",
                "<old_ver> SMQ Code": "旧版本 SMQ 代码",
                "<old_ver> SMQ": "旧版本 SMQ 名称",
                "<new_ver> SMQ Code": "新版本 SMQ 代码",
                "<new_ver> SMQ": "新版本 SMQ 名称",
                "<old_ver> Term Level": "旧版本术语在 SMQ 中的层级",
                "<new_ver> Term Level": "新版本术语在 SMQ 中的层级",
                "<old_ver> Status": "旧版本 SMQ 成员状态",
                "<new_ver> Status": "新版本 SMQ 成员状态",
                "<old_ver> Scope": "旧版本 SMQ 范围",
                "<new_ver> Scope": "新版本 SMQ 范围",
                "<old_ver> Category": "旧版本 SMQ 算法类别",
                "<new_ver> Category": "新版本 SMQ 算法类别",
                "<old_ver> Weight": "旧版本 SMQ 权重",
                "<new_ver> Weight": "新版本 SMQ 权重",
            },
            "LLT Changes in SMQs": {
                "Change Type": "SMQ 子类型（同 PT Changes in SMQs）",
                "Term Code": "LLT 代码，等于主列 old_code = new_code（'Added' 类除外）",
                "Term": "LLT 名称",
                "<old_ver> PT Code": "旧版本所属 PT 代码",
                "<old_ver> PT": "旧版本所属 PT 名称",
                "<new_ver> PT Code": "新版本所属 PT 代码",
                "<new_ver> PT": "新版本所属 PT 名称",
                "<old_ver> SMQ Code / SMQ / Term Level / Status / Scope / Category / Weight": "旧版本 SMQ 属性",
                "<new_ver> SMQ Code / SMQ / Term Level / Status / Scope / Category / Weight": "新版本 SMQ 属性",
            },
        },

        "mapping_to_main_columns": {
            "rule": "detail 中的主键（LLT Code / PT Code / MedDRA Code / Term Code）通常与主列 old_code 和 new_code 相同；带版本前缀的字段对应 old_version / new_version",
            "table": [
                {"source": "New LLTs including New PTs", "detail_key": "LLT Code", "maps_to": "new_code"},
                {"source": "New PTs", "detail_key": "PT Code", "maps_to": "new_code"},
                {"source": "Promotions", "detail_key": "Promoted LLT Code", "maps_to": "old_code = new_code"},
                {"source": "Demotions", "detail_key": "Demoted PT Code", "maps_to": "old_code = new_code"},
                {"source": "LLTs under different PTs", "detail_key": "LLT Code", "maps_to": "old_code = new_code"},
                {"source": "LLT Primary SOC Chg", "detail_key": "LLT Code", "maps_to": "old_code = new_code"},
                {"source": "PT Primary SOC Changes", "detail_key": "PT Code", "maps_to": "old_code = new_code"},
                {"source": "MedDRA Term Name Changes", "detail_key": "MedDRA Code", "maps_to": "old_code = new_code"},
                {"source": "Currency Changes", "detail_key": "(无主键，仅状态)", "maps_to": "old_code = new_code"},
                {"source": "Complex Changes", "detail_key": "(无 code，仅有术语名)", "maps_to": "new_name"},
                {"source": "PT Changes in SMQs", "detail_key": "Term Code", "maps_to": "old_code = new_code（'Added' 类除外）"},
                {"source": "LLT Changes in SMQs", "detail_key": "Term Code", "maps_to": "old_code = new_code（'Added' 类除外）"},
            ],
        },

        "examples": [
            {
                "source": "New LLTs including New PTs",
                "change_type": "new",
                "detail": {
                    "LLT Code": "10089056",
                    "LLT": "Abdominal adhesiolysis",
                    "26.1 PT": "Abdominal adhesiolysis",
                    "26.1 HLT": "Gastrointestinal therapeutic procedures NEC",
                    "26.1 HLGT": "Gastrointestinal therapeutic procedures",
                    "26.1 Primary SOC": "Surgical and medical procedures",
                },
                "interpretation": "新增 LLT 10089056，其 PT/HLT/HLGT/主 SOC 均为该版本归属",
            },
            {
                "source": "Promotions",
                "change_type": "promote",
                "detail": {
                    "Promoted LLT Code": "10083913",
                    "Promoted LLT": "Acquired ATTR amyloidosis",
                    "26.0 PT Code": "10002025",
                    "26.0 PT": "Amyloidosis senile",
                    "26.1 Primary SOC Code": "10021428",
                    "26.1 Primary SOC": "Immune system disorders",
                },
                "interpretation": "LLT 10083913 从旧 PT 10002025 升级，升级后主 SOC 变为 Immune system disorders",
            },
            {
                "source": "Demotions",
                "change_type": "demote",
                "detail": {
                    "Demoted PT Code": "10001630",
                    "Demoted PT": "Alcoholic pseudo Cushing's syndrome",
                    "26.1 PT Code": "10089679",
                    "26.1 PT": "Pseudo Cushing's syndrome",
                },
                "interpretation": "PT 10001630 降级，新归属 PT 为 10089679",
            },
            {
                "source": "LLTs under different PTs",
                "change_type": "move_pt",
                "detail": {
                    "LLT Code": "10001630",
                    "LLT": "Alcoholic pseudo Cushing's syndrome",
                    "26.0 PT Code": "10001630",
                    "26.0 PT": "Alcoholic pseudo Cushing's syndrome",
                    "26.1 PT Code": "10089679",
                    "26.1 PT": "Pseudo Cushing's syndrome",
                    "26.1 Currency": "Current",
                },
                "interpretation": "LLT 10001630 从旧 PT 迁移到新 PT 10089679，LLT 代码不变",
            },
            {
                "source": "LLT Primary SOC Chg",
                "change_type": "soc_change",
                "detail": {
                    "Change Type": "Primary SOC Change",
                    "26.0 PT Code": "10079105",
                    "26.0 PT": "Assisted suicide",
                    "26.0 SOC Code": "10037175",
                    "26.0 SOC": "Psychiatric disorders",
                    "26.0 Primary SOC?": "Yes",
                    "26.1 PT Code": "10079105",
                    "26.1 PT": "Assisted suicide",
                    "26.1 SOC Code": "10042613",
                    "26.1 SOC": "Surgical and medical procedures",
                    "26.1 Primary SOC?": "Yes",
                },
                "interpretation": "LLT 10080769 的主 SOC 从 Psychiatric disorders 变到 Surgical and medical procedures",
            },
            {
                "source": "PT Primary SOC Changes",
                "change_type": "soc_change",
                "detail": {
                    "Change Type": "Primary SOC Change",
                    "26.0 SOC Code": "10037175",
                    "26.0 SOC": "Psychiatric disorders",
                    "26.0 Primary SOC?": "Yes",
                    "26.1 SOC Code": "10042613",
                    "26.1 SOC": "Surgical and medical procedures",
                    "26.1 Primary SOC?": "Yes",
                },
                "interpretation": "PT 10079105 的主 SOC 从 Psychiatric disorders 变到 Surgical and medical procedures",
            },
            {
                "source": "MedDRA Term Name Changes",
                "change_type": "rename",
                "detail": {
                    "26.0 Term": "Cervical cap",
                    "26.1 Term": "Cervical cap placement",
                    "26.1 Level": "LLT",
                },
                "interpretation": "LLT 10082357 从 Cervical cap 改名为 Cervical cap placement",
            },
            {
                "source": "Currency Changes",
                "change_type": "obsolete",
                "detail": {
                    "26.0 Currency": "Current",
                    "26.1 Currency": "Non-Current",
                },
                "interpretation": "LLT 10088884 从现行变为非现行",
            },
            {
                "source": "PT Changes in SMQs",
                "change_type": "smq_change",
                "detail": {
                    "Change Type": "Demoted",
                    "26.0 SMQ Code": "20000236",
                    "26.0 SMQ": "Immune-mediated/autoimmune disorders (SMQ)",
                    "26.0 Term Level": "PT",
                    "26.1 Term Level": "LLT",
                    "26.0 Status": "Active",
                    "26.1 Status": "Active",
                    "26.0 Scope": "Narrow",
                    "26.1 Scope": "Narrow",
                    "26.0 Category": "A",
                    "26.1 Category": "A",
                    "26.0 Weight": "0",
                    "26.1 Weight": "0",
                },
                "interpretation": "PT 10002025 在 SMQ 20000236 中从 PT 层级降为 LLT 层级，范围和类别不变",
            },
            {
                "source": "LLT Changes in SMQs",
                "change_type": "smq_change",
                "detail": {
                    "Change Type": "PT Change",
                    "26.0 SMQ Code": "20000047",
                    "26.0 SMQ": "Myocardial infarction (SMQ)",
                    "26.0 PT Code": "10005474",
                    "26.0 PT": "Blood creatine phosphokinase MB increased",
                    "26.1 PT Code": "10011339",
                    "26.1 PT": "Creatine kinase MB increased",
                    "26.0 Term Level": "LLT",
                    "26.1 Term Level": "LLT",
                    "26.0 Status": "",
                    "26.1 Status": "Active",
                    "26.0 Scope": "",
                    "26.1 Scope": "Narrow",
                    "26.0 Category": "",
                    "26.1 Category": "A",
                    "26.0 Weight": "",
                    "26.1 Weight": "0",
                },
                "interpretation": "LLT 10009224 在 SMQ 20000047 中从旧 PT 换到新 PT，其余 SMQ 属性不变",
            },
        ],
    }


# ---------- Data Dictionary / README 构建 ----------

def build_data_dictionary(files):
    """构建机器可读的数据字典（dict）。"""
    return {
        "table_name": "version_report_all.long",
        "schema_version": "1.1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_files": [
            {"file_name": p.name, "absolute_path": str(p)}
            for p in files
        ],
        "row_semantics": (
            "一行 = 一条官方变更记录（Version Report 中一行）。"
            "同一术语可能出现在多行（如同时 soc_change 与 smq_change）。"
            "不是唯一术语表。"
        ),
        "columns": [
            {
                "name": "old_code",
                "dtype": "string",
                "nullable": True,
                "description": "变更前 MedDRA 代码。空字符串表示无旧值（如新增）。",
                "example": "10089056",
            },
            {
                "name": "old_name",
                "dtype": "string",
                "nullable": True,
                "description": "变更前术语名。空字符串表示无旧值。",
                "example": "Abdominal adhesiolysis",
            },
            {
                "name": "old_version",
                "dtype": "string",
                "nullable": True,
                "description": (
                    "旧版本号。从 Summary sheet 解析；若解析不到则从文件名推断，"
                    "例如 version_report_26_1_English.xlsx -> 26.0 / 26.1。"
                ),
                "example": "26.0",
            },
            {
                "name": "new_code",
                "dtype": "string",
                "nullable": True,
                "description": "变更后 MedDRA 代码。空字符串表示无新值（如废弃）。",
                "example": "10089056",
            },
            {
                "name": "new_name",
                "dtype": "string",
                "nullable": True,
                "description": "变更后术语名。空字符串表示无新值。",
                "example": "Abdominal adhesiolysis",
            },
            {
                "name": "new_version",
                "dtype": "string",
                "nullable": True,
                "description": "新版本号。规则同 old_version。",
                "example": "26.1",
            },
            {
                "name": "change_type",
                "dtype": "string",
                "nullable": False,
                "enum": [
                    "stable", "rename", "promote", "demote", "move_pt",
                    "soc_change", "obsolete", "new", "merge", "split",
                    "smq_change",
                ],
                "description": "变更类型枚举。详见 change_type_enum。",
                "example": "new",
            },
            {
                "name": "source",
                "dtype": "string",
                "nullable": False,
                "description": (
                    "来源 sheet 的规范英文名（不是原始 sheet 名）。"
                    "用于区分同一 code 出现在多个官方分类下的情况。"
                ),
                "example": "New LLTs including New PTs",
            },
            {
                "name": "detail",
                "dtype": "json_string",
                "nullable": True,
                "description": (
                    "JSON 字符串，保存原始行除主键外的列。"
                    "键名 = 原始 Excel 列名（含版本前缀）。"
                    "读取方式：import json; d = json.loads(row['detail'])"
                ),
                "example": "{\"26.1 PT\":\"Abdominal adhesiolysis\",...}",
            },
            {
                "name": "file",
                "dtype": "string",
                "nullable": False,
                "description": "来源文件名（入口脚本追加，用于多文件合并后溯源）。",
                "example": "version_report_26_1_English.xlsx",
            },
        ],
        "change_type_enum": [
            {
                "value": "stable",
                "meaning": "无实质变化。当前数据主要来自 Currency Changes 中非现行->现行的反向情况。",
                "is_real_change": False,
                "typical_source": ["Currency Changes"],
                "suggested_label": "negative",
            },
            {
                "value": "rename",
                "meaning": "术语改名，同一 MedDRA 代码，名称变化。",
                "is_real_change": True,
                "typical_source": ["MedDRA Term Name Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "promote",
                "meaning": "层级升级，如 LLT -> PT。",
                "is_real_change": True,
                "typical_source": ["Promotions"],
                "suggested_label": "positive",
            },
            {
                "value": "demote",
                "meaning": "层级降级，如 PT -> LLT。",
                "is_real_change": True,
                "typical_source": ["Demotions"],
                "suggested_label": "positive",
            },
            {
                "value": "move_pt",
                "meaning": "LLT 迁移到不同 PT，LLT 代码不变。",
                "is_real_change": True,
                "typical_source": ["LLTs under different PTs"],
                "suggested_label": "positive",
            },
            {
                "value": "soc_change",
                "meaning": "主 SOC（Primary SOC）变更。",
                "is_real_change": True,
                "typical_source": ["LLT Primary SOC Chg", "PT Primary SOC Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "obsolete",
                "meaning": "现行状态变为非现行（Currency: Current -> Non-Current）。",
                "is_real_change": True,
                "typical_source": ["Currency Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "new",
                "meaning": "新增术语（新增 LLT、新增 PT、Complex New）。",
                "is_real_change": True,
                "typical_source": ["New LLTs including New PTs", "New PTs", "Complex Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "merge",
                "meaning": "合并（Complex Changes 中的 Merge）。",
                "is_real_change": True,
                "typical_source": ["Complex Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "split",
                "meaning": "拆分（Complex Changes 中的 Split）。",
                "is_real_change": True,
                "typical_source": ["Complex Changes"],
                "suggested_label": "positive",
            },
            {
                "value": "smq_change",
                "meaning": (
                    "SMQ 成员变更。子类型（Promoted/Demoted/Status Change/"
                    "Scope Change/PT Change/New PT Added/Existing PT Added 等）"
                    "保留在 detail['Change Type']。"
                ),
                "is_real_change": True,
                "typical_source": ["PT Changes in SMQs", "LLT Changes in SMQs"],
                "subtypes_in_detail": [
                    "Promoted", "Demoted", "Status Change", "Scope Change",
                    "PT Change", "Existing PT Added", "Existing LLT Added",
                    "New PT Added", "New LLT Added",
                ],
                "suggested_label": "positive",
            },
        ],
        "detail_schema": build_detail_schema(),
        "version_resolution": {
            "source": "Summary sheet start/end version fields",
            "fallback": "从文件名推断，例如 version_report_26_1_English.xlsx -> 26.0 / 26.1",
            "example": "version_report_26_1_English.xlsx -> old_version=26.0, new_version=26.1",
        },
        "usage_for_sample_pairs": {
            "positive_samples": (
                "All rows with change_type != 'stable' are natural positive samples. "
                "Group by (old_code, new_code, change_type, source) to dedupe."
            ),
            "negative_samples": (
                "Rows with change_type == 'stable' are weak negative samples. "
                "True negatives (unchanged terms) must be sampled from the full MedDRA "
                "vocabulary by version + level (LLT/PT) + SOC, excluding codes that appear "
                "in this long table."
            ),
            "binary_classification": "label = 1 if change_type != 'stable' else 0",
            "multi_class_classification": "label = change_type (11 classes)",
            "grouping_columns": ["old_code", "new_code", "change_type", "source"],
            "stratification_columns": ["change_type", "source", "old_version", "new_version"],
        },
        "caveats": [
            "一行 = 一条官方变更记录，不是唯一术语。",
            "同一术语可能出现在多行。",
            "old_version / new_version 优先取 Summary，其次从文件名推断，仍可能为空。",
            "detail 是 JSON 字符串，不是嵌套对象。",
            "空 sheet 不产出任何行。",
            "source 记录规范英文 sheet 名，不是原始 sheet 名。",
            "SMQ 子类型统一为 change_type='smq_change'，子类型在 detail['Change Type']。",
            "'Added' 类 SMQ 子类型（New PT Added / Existing PT Added）的 old_code / old_name 为空。",
        ],
    }


def build_readme_md(files, data_dict):
    """构建 README_version_report.en.md 文本。"""
    lines = []
    lines.append("# MedDRA Version Report Long Table — README")
    lines.append("")
    lines.append(f"生成时间：{data_dict['generated_at']}")
    lines.append("")
    lines.append("## 来源文件")
    lines.append("")
    for item in data_dict["source_files"]:
        lines.append(f"- `{item['file_name']}`")
        lines.append(f"  - 路径：`{item['absolute_path']}`")
    lines.append("")

    lines.append("## 长表列定义")
    lines.append("")
    lines.append("| 列名 | 类型 | 可空 | 说明 | 示例 |")
    lines.append("|---|---|---|---|---|")
    for c in data_dict["columns"]:
        lines.append(
            f"| {c['name']} | {c['dtype']} | "
            f"{'是' if c.get('nullable') else '否'} | "
            f"{c['description']} | `{c.get('example','')}` |"
        )
    lines.append("")

    lines.append("## change_type 枚举")
    lines.append("")
    lines.append("| 值 | 含义 | 真实变更 | 典型来源 | 建议标签 |")
    lines.append("|---|---|---|---|---|")
    for e in data_dict["change_type_enum"]:
        lines.append(
            f"| `{e['value']}` | {e['meaning']} | "
            f"{'是' if e['is_real_change'] else '否'} | "
            f"{', '.join(e['typical_source'])} | "
            f"{e.get('suggested_label','')} |"
        )
    lines.append("")

    ds = data_dict["detail_schema"]

    lines.append("## detail 结构")
    lines.append("")
    lines.append(f"- 类型：`{ds['type']}`")
    lines.append(f"- 解析示例：`{ds['parse_example']}`")
    lines.append(f"- 键：{ds['keys']}")
    lines.append(f"- 值：{ds['values']}")
    lines.append(f"- 是否随 source 变化：{ds['varies_by_source']}")
    lines.append("")

    vpc = ds.get("version_prefix_convention", {})
    lines.append("## detail 版本前缀约定")
    lines.append("")
    lines.append(f"- 规则：{vpc.get('rule','')}")
    lines.append(f"- 示例：{vpc.get('example','')}")
    lines.append("")

    lines.append("## detail 键命名约定")
    lines.append("")
    knc = ds.get("key_naming_convention", {})
    lines.append(f"- 默认：{knc.get('default','')}")
    lines.append(f"- 备注：{knc.get('note','')}")
    lines.append("")

    lines.append("## detail 字段字典")
    lines.append("")
    lines.append("| 键 | 含义 |")
    lines.append("|---|---|")
    for k, v in ds.get("detail_field_dictionary", {}).items():
        lines.append(f"| `{k}` | {v} |")
    lines.append("")

    lines.append("## detail 键与主列对应关系")
    lines.append("")
    mtc = ds.get("mapping_to_main_columns", {})
    lines.append(f"- 规则：{mtc.get('rule','')}")
    lines.append("")
    lines.append("| source | detail 主键 | 对应主列 |")
    lines.append("|---|---|---|")
    for item in mtc.get("table", []):
        lines.append(f"| {item['source']} | `{item['detail_key']}` | {item['maps_to']} |")
    lines.append("")

    lines.append("## detail 样例")
    lines.append("")
    for ex in ds.get("examples", []):
        lines.append(f"### source = `{ex['source']}`, change_type = `{ex['change_type']}`")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(ex["detail"], ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")
        lines.append(f"> 解读：{ex['interpretation']}")
        lines.append("")

    lines.append("## 版本号")
    lines.append("")
    lines.append(f"- 来源：{data_dict['version_resolution']['source']}")
    lines.append(f"- 兜底：{data_dict['version_resolution']['fallback']}")
    lines.append(f"- 示例：{data_dict['version_resolution']['example']}")
    lines.append("")

    lines.append("## 正负样本对使用建议")
    lines.append("")
    for k, v in data_dict["usage_for_sample_pairs"].items():
        lines.append(f"- **{k}**：{v}")
    lines.append("")

    lines.append("## 注意事项")
    lines.append("")
    for c in data_dict["caveats"]:
        lines.append(f"- {c}")
    lines.append("")
    return "\n".join(lines)


def build_readme_rows(data_dict):
    """构建写入 Excel README sheet 的行列表。"""
    rows = [["MedDRA Version Report Long Table — 字段说明"]]
    rows.append([f"生成时间：{data_dict['generated_at']}"])
    rows.append([])

    rows.append(["## 来源文件"])
    for item in data_dict["source_files"]:
        rows.append([item["file_name"], item["absolute_path"]])
    rows.append([])

    rows.append(["## 列定义"])
    rows.append(["列名", "类型", "可空", "说明", "示例"])
    for c in data_dict["columns"]:
        rows.append([
            c["name"], c["dtype"],
            "是" if c.get("nullable") else "否",
            c["description"], c.get("example", "")
        ])
    rows.append([])

    rows.append(["## change_type 枚举"])
    rows.append(["值", "含义", "真实变更", "典型来源", "建议标签"])
    for e in data_dict["change_type_enum"]:
        rows.append([
            e["value"], e["meaning"],
            "是" if e["is_real_change"] else "否",
            "; ".join(e["typical_source"]),
            e.get("suggested_label", "")
        ])
    rows.append([])

    ds = data_dict["detail_schema"]

    rows.append(["## detail 结构"])
    rows.append(["类型", ds["type"]])
    rows.append(["解析示例", ds["parse_example"]])
    rows.append(["键", ds["keys"]])
    rows.append(["值", ds["values"]])
    rows.append(["是否随 source 变化", str(ds["varies_by_source"])])
    rows.append([])

    rows.append(["## detail 版本前缀约定"])
    vpc = ds.get("version_prefix_convention", {})
    rows.append(["规则", vpc.get("rule", "")])
    rows.append(["示例", vpc.get("example", "")])
    rows.append([])

    rows.append(["## detail 键命名约定"])
    knc = ds.get("key_naming_convention", {})
    rows.append(["默认", knc.get("default", "")])
    rows.append(["备注", knc.get("note", "")])
    rows.append([])

    rows.append(["## detail 字段字典"])
    rows.append(["键", "含义"])
    for k, v in ds.get("detail_field_dictionary", {}).items():
        rows.append([k, v])
    rows.append([])

    rows.append(["## detail 键与主列对应关系"])
    mtc = ds.get("mapping_to_main_columns", {})
    rows.append(["规则", mtc.get("rule", "")])
    rows.append(["source", "detail 主键", "对应主列"])
    for item in mtc.get("table", []):
        rows.append([item["source"], item["detail_key"], item["maps_to"]])
    rows.append([])

    rows.append(["## detail 样例"])
    for ex in ds.get("examples", []):
        rows.append([f"source = {ex['source']}",
                     f"change_type = {ex['change_type']}"])
        rows.append(["detail", json.dumps(ex["detail"], ensure_ascii=False)])
        rows.append(["解读", ex["interpretation"]])
        rows.append([])

    rows.append(["## 版本号"])
    rows.append(["来源", data_dict["version_resolution"]["source"]])
    rows.append(["兜底", data_dict["version_resolution"]["fallback"]])
    rows.append(["示例", data_dict["version_resolution"]["example"]])
    rows.append([])

    rows.append(["## 正负样本对使用建议"])
    for k, v in data_dict["usage_for_sample_pairs"].items():
        rows.append([k, v])
    rows.append([])

    rows.append(["## 注意事项"])
    for c in data_dict["caveats"]:
        rows.append([c])
    return rows


# ---------- 主流程 ----------

if __name__ == "__main__":
    script_dir = Path(__file__).resolve().parent

    print(f"脚本所在目录：{script_dir}")
    print(f"待处理文件数：{len(INPUT_FILES)}")

    found, missing = resolve_input_files(script_dir, INPUT_FILES)

    if missing:
        print("\n以下文件未找到：")
        for p in missing:
            print("  ", p)

    if not found:
        raise SystemExit(
            "没有任何可处理的文件。请检查 INPUT_FILES 列表。\n"
            f"当前脚本所在目录：{script_dir}"
        )

    print(f"\n开始处理 {len(found)} 个文件：")
    for p in found:
        print("  ", p)

    all_dfs = []
    for p in found:
        print(f"\n处理：{p}")
        try:
            df_one = parse_version_report(p)
            df_one["file"] = p.name
            all_dfs.append(df_one)
            print(f"  完成，共 {len(df_one)} 行")
        except Exception as e:
            print(f"  处理失败：{e}")

    if not all_dfs:
        raise SystemExit("所有文件都处理失败，未生成输出。")

    out = pd.concat(all_dfs, ignore_index=True)
    out = out[OUT_COLS]

    # 构建文档
    data_dict = build_data_dictionary(found)
    readme_md = build_readme_md(found, data_dict)
    readme_rows = build_readme_rows(data_dict)
    readme_df = pd.DataFrame(readme_rows)

    # 输出到脚本所在目录
    out_path = script_dir / "version_report_all.long.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        out.to_excel(writer, sheet_name="data", index=False)
        readme_df.to_excel(writer, sheet_name="README", index=False, header=False)

    # data_dictionary_version_report.en.json
    json_path = script_dir / "data_dictionary_version_report.en.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data_dict, f, ensure_ascii=False, indent=2)

    # README_version_report.en.md
    md_path = script_dir / "README_version_report.en.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(readme_md)

    print(f"\n全部完成")
    print(f"  长表：{out_path}（sheet: data, README），共 {len(out)} 行")
    print(f"  数据字典：{json_path}")
    print(f"  说明文档：{md_path}")
