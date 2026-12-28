# -*- coding: utf-8 -*-
"""生成人工锚点复核的盲法副本（去掉规则分类列，附填写说明与复核信息表）。"""
import os
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

DATA = Path(os.environ.get(
    "P3_MANUAL_AUDIT_DIR",
    Path(__file__).resolve().parent.parent / "private_manual_audit",
))


def safe_save(wb, dst):
    try:
        wb.save(dst)
        print("saved", dst)
        return dst
    except PermissionError:
        alt = dst.with_name(dst.stem + "_v1.1" + dst.suffix)
        wb.save(alt)
        print("target locked, saved", alt)
        return alt


def style_header(ws, cols):
    fill = PatternFill("solid", fgColor="D9E2F3")
    for c in cols:
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True)
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def add_info_sheet(wb, lines):
    ws = wb.create_sheet("填写说明", 0)
    ws.column_dimensions["A"].width = 108
    for i, (text, kind) in enumerate(lines, start=1):
        cell = ws.cell(row=i, column=1, value=text)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if kind == "h":
            cell.font = Font(bold=True, size=13)
        elif kind == "b":
            cell.font = Font(bold=True)
    return ws


def add_meta_sheet(wb, build):
    ws = wb.create_sheet("复核信息", 1)
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 56
    rows = [
        ("表格版本（build）", build),
        ("标注者编号（可匿名）", ""),
        ("专业背景", ""),
        ("PV / 术语工作年限", ""),
        ("是否独立于作者", "是 / 否"),
        ("复核日期", ""),
        ("是否使用外部资料", "否 / 是（请注明）"),
        ("分歧处理方式", "单人判定 / 双人仲裁"),
        ("备注", ""),
    ]
    ws.cell(row=1, column=1, value="复核信息").font = Font(bold=True, size=13)
    for i, (k, v) in enumerate(rows, start=3):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v)


def add_validation(ws, col_letter, last_row):
    dv = DataValidation(
        type="list",
        formula1='"是,否,不确定"',
        allow_blank=False,
        showErrorMessage=True,
        errorTitle="取值无效",
        error="请填 是 / 否 / 不确定",
    )
    ws.add_data_validation(dv)
    dv.add(f"{col_letter}2:{col_letter}{last_row}")


def add_note_validation(ws, col_letter, last_row, options):
    """judge_note 下拉：可选常见理由，也允许直接输入（不弹错误框）。"""
    formula = '"' + ",".join(options) + '"'
    assert len(formula) <= 255, f"下拉列表超过 Excel 255 字符限制：{len(formula)}"
    dv = DataValidation(
        type="list",
        formula1=formula,
        allow_blank=True,
        showErrorMessage=False,
        showInputMessage=True,
        promptTitle="填写提示",
        prompt="优先从列表选择；需要举例或补充时可直接输入。",
    )
    ws.add_data_validation(dv)
    dv.add(f"{col_letter}2:{col_letter}{last_row}")


DRIFT_NOTE_OPTIONS = [
    "仅空格增删/位置",
    "仅全角半角",
    "仅标点形式",
    "仅不可见字符",
    "异体字/字形规范",
    "译文改写",
    "用词变化",
    "词序调整",
    "格式+实质混合",
    "不确定：需领域知识",
]

COLLISION_NOTE_OPTIONS = [
    "拼写变体",
    "英式/美式拼写",
    "缩写",
    "词序调整",
    "词形变化",
    "同义表述",
    "疑似不同概念",
    "不确定：需领域知识",
]


DRIFT_LINES = [
    ("人工锚点复核 · 漂移表（盲法副本）", "h"),
    ("", None),
    ("判定单位：一行 = 一个最低层级术语（LLT）在 27.1→28.0 的中文名前后对照；英文两版相同，只判中文名。", None),
    ("", None),
    ("judge_is_rename（必填：是 / 否 / 不确定）", "b"),
    ("是 = 实质改名：存在用词、词序、字形选择或翻译表述的变化，哪怕只有一处。", None),
    ("    例：手部感觉异常→手指皮肤异常感觉；食管粘膜剥离→食管黏膜剥离；急性肝瘀血→急性肝淤血；基尔→Kiel。", None),
    ("否 = 仅排版/编码规范化：只有空格、全角半角、标点形式、不可见字符的差异。", None),
    ("    例：卵巢生殖细胞畸胎瘤 III 期→…III期；QRS 波延长→QRS波延长；（未特指)→（未特指）。", None),
    ("不确定 = 需要 PV/医学术语知识才能判断，或两种读法都成立。", None),
    ("混合情形：只要有一处实质变化就判“是”，把格式变化写进 judge_note。", None),
    ("", None),
    ("judge_note（否 / 不确定必填；是 建议填）", "b"),
    ("可直接从下拉选择常见理由；需要举例或补充时直接输入，不会弹错误框。", None),
    ("一句话，20–40 字，写变化类型或判断依据，不评价翻译好坏。", None),
    ("例：仅删除空格；仅全角括号改半角；粘→黏，异体字规范；基尔→Kiel，翻译改写。", None),
    ("不确定时写清缺什么信息，例：需 PV 编码经验判断该缩写是否指同一概念。", None),
    ("", None),
    ("注意", "b"),
    ("1. 本表 200 条全部来自 27.1→28.0，一致率只支撑 28.0 事件的分档，不能外推到其余七对。", None),
    ("2. 三档样本量：space 163、onechar 17、other 20；按类报告时请写明 n。", None),
    ("3. 只填 judge 两列；不要改数据列、不要插入/删除行；不确定就填“不确定”，不要猜。", None),
    ("4. 填完请在“复核信息”表登记标注者信息。", None),
]

COLLISION_LINES = [
    ("人工锚点复核 · 撞名表（盲法副本）", "h"),
    ("", None),
    ("判定单位：一行 = 一个撞名组中的一个 LLT；同一 group_id 的所有行必须填同一结论。", None),
    ("请先读完整组（中文名、全部英文名、所属 PT），再判组，不要逐行独立判。", None),
    ("", None),
    ("judge_same_concept（必填：是 / 否 / 不确定）", "b"),
    ("是 = 同一临床概念：同义、拼写变体、缩写、词序调整、英式/美式拼写。", None),
    ("    例：Paraesthesia hand / Paresthesia hand；Muscle strain / Pulled muscle；TPN；IHSS。", None),
    ("否 = 不同概念：至少两个英文名指向不同症状、部位或疾病实体。", None),
    ("不确定 = 名称不足以判断，需要领域知识。", None),
    ("混合组：先逐对判，任一对不同→否；全部同→是；无确认不同但有不确定→不确定。", None),
    ("", None),
    ("judge_note（否 / 不确定必填；是 可选）", "b"),
    ("可直接从下拉选择常见理由；需要举例或补充时直接输入，不会弹错误框。", None),
    ("写组级理由；同组可只在第一行写，其余行写“同上”。", None),
    ("例：拼写变体（-aemia/-emia）；缩写 IHSS；词序调整；疑似不同概念，需专家确认。", None),
    ("", None),
    ("注意", "b"),
    ("1. 本表不判 PT 归属（100 组全部同 PT，问“是否属于一个 PT”恒为“是”，没有区分度）；要问的是英文名是否同一概念。", None),
    ("2. 本表 100 组全部来自 29.1，结论只适用于该版本。", None),
    ("3. 只填 judge 两列；不要改数据列、不要插入/删除行；不确定就填“不确定”，不要猜。", None),
    ("4. 填完请在“复核信息”表登记标注者信息。", None),
]


COLLISION_GROUP_LINES = [
    ("人工锚点复核 · 撞名表（组级判定）", "h"),
    ("", None),
    ("判定单位：一行 = 一个撞名组（group_id）。组内全部英文名已合并到 name_en_all，用“ / ”分隔。", None),
    ("同组只判一次，不再按成员行重复；分析时按 group_id 回联到 225 行明细。", None),
    ("", None),
    ("judge_same_concept（必填：是 / 否 / 不确定）", "b"),
    ("是 = 同一临床概念：同义、拼写变体、缩写、词序调整、英式/美式拼写。", None),
    ("    例：Paraesthesia hand / Paresthesia hand；Muscle strain / Pulled muscle；TPN；IHSS。", None),
    ("否 = 不同概念：至少两个英文名指向不同症状、部位或疾病实体。", None),
    ("不确定 = 名称不足以判断，需要领域知识。", None),
    ("混合组：先逐对判，任一对不同→否；全部同→是；无确认不同但有不确定→不确定。", None),
    ("", None),
    ("judge_note（否 / 不确定必填；是 可选）", "b"),
    ("可直接从下拉选择常见理由；需要举例或补充时直接输入，不会弹错误框。", None),
    ("例：拼写变体（-aemia/-emia）；缩写 IHSS；词序调整；疑似不同概念，需专家确认。", None),
    ("", None),
    ("注意", "b"),
    ("1. 本表不判 PT 归属（100 组全部同 PT，问“是否属于一个 PT”恒为“是”，没有区分度）；要问的是英文名是否同一概念。", None),
    ("2. 本表 100 组全部来自 29.1，结论只适用于该版本。", None),
    ("3. 只填 judge 两列；不要改数据列、不要插入/删除行；不确定就填“不确定”，不要猜。", None),
    ("4. 填完请在“复核信息”表登记标注者信息。", None),
]


def make_collision_group_level():
    """撞名表组级判定版：每组一行，避免 225 行重复填写，也不用合并单元格。"""
    src = DATA / "manual_audit_collision_100.xlsx"
    dst = DATA / "manual_audit_collision_100_group_level.xlsx"
    df = pd.read_excel(src)
    g = (
        df.sort_values(["group_id", "llt_code"])
        .groupby("group_id", as_index=False)
        .agg(
            name_cn=("name_cn", "first"),
            n_members=("llt_code", "size"),
            name_en_all=("name_en", lambda s: " / ".join(dict.fromkeys(s))),
            pt_name=("pt_name", "first"),
        )
    )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "组级判定"
    headers = ["group_id", "name_cn", "n_members", "name_en_all", "pt_name",
               "judge_same_concept", "judge_note"]
    ws.append(headers)
    for _, r in g.iterrows():
        ws.append([int(r["group_id"]), r["name_cn"], int(r["n_members"]),
                   r["name_en_all"], r["pt_name"], None, None])

    style_header(ws, range(1, len(headers) + 1))
    ws.freeze_panes = "A2"
    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 58
    ws.column_dimensions["E"].width = 26
    ws.column_dimensions["F"].width = 18
    ws.column_dimensions["G"].width = 42
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[3].alignment = Alignment(wrap_text=True, vertical="top")
        row[6].alignment = Alignment(wrap_text=True, vertical="top")

    add_validation(ws, "F", ws.max_row)
    add_note_validation(ws, "G", ws.max_row, COLLISION_NOTE_OPTIONS)
    add_info_sheet(wb, COLLISION_GROUP_LINES)
    add_meta_sheet(wb, "collision-group-v1.2-2026-11-20")
    wb.active = 2
    safe_save(wb, dst)
    print("groups", len(g), "rows", ws.max_row - 1)


def make_drift():
    src = DATA / "manual_audit_drift_200.xlsx"
    dst = DATA / "manual_audit_drift_200_blind.xlsx"
    wb = openpyxl.load_workbook(src)
    ws = wb["Sheet1"]
    # 删除规则分类列（第 9 列），保留 judge 两列
    ws.delete_cols(9, 1)
    # 删除后：A..H 数据，I=judge_is_rename，J=judge_note
    style_header(ws, [9, 10])
    ws.freeze_panes = "A2"
    ws.column_dimensions["C"].width = 34
    ws.column_dimensions["D"].width = 34
    ws.column_dimensions["E"].width = 34
    ws.column_dimensions["F"].width = 34
    ws.column_dimensions["H"].width = 30
    ws.column_dimensions["I"].width = 16
    ws.column_dimensions["J"].width = 42
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[9].alignment = Alignment(wrap_text=True, vertical="top")
    add_validation(ws, "I", ws.max_row)
    add_note_validation(ws, "J", ws.max_row, DRIFT_NOTE_OPTIONS)
    add_info_sheet(wb, DRIFT_LINES)
    add_meta_sheet(wb, "drift-blind-v1.1-2026-11-20")
    wb.active = 2
    safe_save(wb, dst)
    print("rows", ws.max_row - 1)


def make_collision():
    src = DATA / "manual_audit_collision_100.xlsx"
    dst = DATA / "manual_audit_collision_100_blind.xlsx"
    wb = openpyxl.load_workbook(src)
    ws = wb["Sheet1"]
    style_header(ws, [7, 8])
    ws.freeze_panes = "A2"
    ws.column_dimensions["C"].width = 30
    ws.column_dimensions["D"].width = 46
    ws.column_dimensions["E"].width = 28
    ws.column_dimensions["G"].width = 18
    ws.column_dimensions["H"].width = 42
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[7].alignment = Alignment(wrap_text=True, vertical="top")
    add_validation(ws, "G", ws.max_row)
    add_note_validation(ws, "H", ws.max_row, COLLISION_NOTE_OPTIONS)
    add_info_sheet(wb, COLLISION_LINES)
    add_meta_sheet(wb, "collision-blind-v1.1-2026-11-20")
    wb.active = 2
    safe_save(wb, dst)
    print("rows", ws.max_row - 1)


if __name__ == "__main__":
    make_drift()
    make_collision()
