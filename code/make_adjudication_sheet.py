# -*- coding: utf-8 -*-
"""生成人工锚点待仲裁表：只列两人分歧、共同不确定、备注与判定矛盾项。"""
import os
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

BASE = Path(os.environ.get(
    "P3_BLIND_AUDIT_DIR",
    Path(__file__).resolve().parent.parent / "private_manual_audit",
))
OUT = Path(os.environ.get("P3_ADJUDICATION_OUT", BASE / "manual_audit_adjudication.xlsx"))

FMT = {"仅空格增删/位置", "仅全角半角", "仅标点形式", "仅不可见字符"}


def read_drift(p):
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["Sheet1"]
    d = {}
    for i in range(2, ws.max_row + 1):
        c = str(ws.cell(row=i, column=2).value)
        d[c] = {
            "old": ws.cell(row=i, column=3).value,
            "new": ws.cell(row=i, column=4).value,
            "judge": ws.cell(row=i, column=9).value,
            "note": ws.cell(row=i, column=10).value,
        }
    wb.close()
    return d


def read_coll(p):
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["组级判定"]
    d = {}
    for i in range(2, ws.max_row + 1):
        g = int(ws.cell(row=i, column=1).value)
        d[g] = {
            "name_cn": ws.cell(row=i, column=2).value,
            "en": ws.cell(row=i, column=4).value,
            "judge": ws.cell(row=i, column=6).value,
            "note": ws.cell(row=i, column=7).value,
        }
    wb.close()
    return d


def build_rows():
    A = read_drift(BASE / "w_manual_audit_drift_200_blind.xlsx")
    B = read_drift(BASE / "z_manual_audit_drift_200_blind - 副本（已填写）.xlsx")
    CA = read_coll(BASE / "w_manual_audit_collision_100_group_level.xlsx")
    CB = read_coll(BASE / "z_manual_audit_collision_100_group_level - 副本（已填写）.xlsx")

    rows = []
    # 1) drift disagreements (also covers A's note mismatch)
    for c in A:
        if A[c]["judge"] != B[c]["judge"]:
            rows.append({
                "type": "判定分歧（A 是 / B 否）",
                "table": "漂移",
                "key": c,
                "item": f'{A[c]["old"]} → {A[c]["new"]}',
                "ja": A[c]["judge"], "na": A[c]["note"],
                "jb": B[c]["judge"], "nb": B[c]["note"],
                "expert": "PV 编码 / 术语维护",
            })
    # 2) B note mismatch (both 是, B note uncertain)
    for c in A:
        if A[c]["judge"] == "是" and B[c]["judge"] == "是" and str(B[c]["note"]).startswith("不确定"):
            rows.append({
                "type": "备注不一致（均判是，B 备注标不确定）",
                "table": "漂移",
                "key": c,
                "item": f'{A[c]["old"]} → {A[c]["new"]}',
                "ja": A[c]["judge"], "na": A[c]["note"],
                "jb": B[c]["judge"], "nb": B[c]["note"],
                "expert": "PV 编码 / 术语维护",
            })
    # 3) collision disagreements + agreed uncertainty
    for g in CA:
        ja, jb = CA[g]["judge"], CB[g]["judge"]
        if ja != jb or ja == "不确定" or jb == "不确定":
            if ja != jb:
                typ = f"判定分歧（A {ja} / B {jb}）"
            else:
                typ = "共同不确定"
            expert = "PV 术语 / 临床"
            if g == 33:
                expert = "神经科 / PV 术语"
            elif g == 59:
                expert = "肿瘤科 / 病理"
            elif g == 83:
                expert = "PV 术语 / 临床"
            rows.append({
                "type": typ,
                "table": "撞名",
                "key": g,
                "item": f'{CA[g]["name_cn"]} | {CA[g]["en"]}',
                "ja": ja, "na": CA[g]["note"],
                "jb": jb, "nb": CB[g]["note"],
                "expert": expert,
            })
    return rows


INSTR = [
    ("人工锚点 · 待独立仲裁表", "h"),
    ("", None),
    ("用途：只列两人判定不一致、共同不确定、备注与判定矛盾的条目。其余 291 条两人一致，不需要仲裁。", None),
    ("仲裁者要求：PV / 医学术语专业人员，独立于作者，未参与本研究，未看过 Expert A/B 的身份。", None),
    ("", None),
    ("怎么填", "b"),
    ("1. 逐条读 item、A/B 的判定与备注，按 codebook 的同一问题作答，填入 arbiter_judge。", None),
    ("2. arbiter_note 写判断依据；维持原判也要写理由；改判要写明改为哪一类。", None),
    ("3. 漂移条目的问题是“是否实质改名”：改字/词/译法→是；只改空格/全角/标点→否。", None),
    ("4. 撞名条目的问题是“组内英文名是否同一临床概念”：任一对不同→否；全同→是；无确认不同但有不确定→不确定。", None),
    ("5. 撞名同组只判一次（本表已按组去重）；不要按成员行重复。", None),
    ("6. “备注不一致”三条两人都判“是”，仲裁者只需确认判定并说明备注应归哪一类。", None),
    ("", None),
    ("注意", "b"),
    ("- 不要改 A/B 的判定与备注；只填 arbiter_judge、arbiter_note、arbiter_id、date。", None),
    ("- 第 33 组建议神经科背景；第 59 组建议肿瘤/病理背景；其余 PV 术语背景即可。", None),
    ("- 仲裁者信息只填编号/背景/年限，不填姓名；本表不随稿外发。", None),
]


def main():
    rows = build_rows()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "待仲裁"
    headers = ["item_id", "type", "table", "key", "item",
               "expert_a_judge", "expert_a_note", "expert_b_judge", "expert_b_note",
               "arbiter_judge", "arbiter_note", "required_expertise", "arbiter_id", "date"]
    ws.append(headers)
    for i, r in enumerate(rows, start=1):
        ws.append([i, r["type"], r["table"], r["key"], r["item"],
                   r["ja"], r["na"], r["jb"], r["nb"], None, None, r["expert"], None, None])

    fill = PatternFill("solid", fgColor="D9E2F3")
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True)
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    widths = {"A": 8, "B": 30, "C": 8, "D": 8, "E": 52, "F": 12, "G": 32,
              "H": 12, "I": 40, "J": 12, "K": 40, "L": 18, "M": 10, "N": 12}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for idx in [4, 6, 8, 10]:
            row[idx].alignment = Alignment(wrap_text=True, vertical="top")

    dv = DataValidation(type="list", formula1='"是,否,不确定"', allow_blank=False,
                        showErrorMessage=True, errorTitle="取值无效",
                        error="请填 是 / 否 / 不确定")
    ws.add_data_validation(dv)
    dv.add(f"J2:J{ws.max_row}")

    # instructions
    wi = wb.create_sheet("填写说明", 0)
    wi.column_dimensions["A"].width = 110
    for i, (text, kind) in enumerate(INSTR, start=1):
        cell = wi.cell(row=i, column=1, value=text)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if kind == "h":
            cell.font = Font(bold=True, size=13)
        elif kind == "b":
            cell.font = Font(bold=True)

    # meta
    wm = wb.create_sheet("复核信息", 1)
    wm.column_dimensions["A"].width = 26
    wm.column_dimensions["B"].width = 50
    meta = [
        ("表格版本（build）", "adjudication-v1.0-2026-11-20"),
        ("仲裁者编号（可匿名）", ""),
        ("专业背景", ""),
        ("PV / 术语工作年限", ""),
        ("是否独立于作者", "是 / 否"),
        ("仲裁日期", ""),
        ("是否使用外部资料", "否 / 是（请注明）"),
        ("备注", ""),
    ]
    wm.cell(row=1, column=1, value="复核信息").font = Font(bold=True, size=13)
    for i, (k, v) in enumerate(meta, start=3):
        wm.cell(row=i, column=1, value=k).font = Font(bold=True)
        wm.cell(row=i, column=2, value=v)

    wb.active = 2
    wb.save(OUT)
    print("saved", OUT, "items", len(rows))
    for r in rows:
        print(r["type"], "|", r["table"], r["key"], "|", r["item"][:60])


if __name__ == "__main__":
    main()
