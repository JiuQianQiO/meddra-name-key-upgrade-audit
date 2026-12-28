# -*- coding: utf-8 -*-
"""Render the NCIt preferred-name layer per-pair Resolve table.

This is generated from the already recomputed ncit_name_layer.json, so it does
not touch the licensed MedDRA files or reclassify the NCIt source data.
"""
import json
from pathlib import Path

from _paths import OUT_DIR

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "aggregate_results" / "ncit_name_layer.json"
OUT = OUT_DIR / "_ncit_resolve_table.json"
MD = OUT_DIR / "_ncit_resolve_table.md"


def main():
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    headers = [
        "pair",
        "old_active",
        "renamed",
        "rename_pct",
        "unique",
        "multi",
        "lost",
        "unique_pct",
        "multi_pct",
        "lost_pct",
    ]
    body = []
    markdown = [
        "# NCIt preferred-name layer, eight-version-pair Resolve table",
        "",
        "单位是现行概念；候选域为下一版本现行概念；名称比较为原始字符串精确匹配。",
        "Expand 不适用，未列入。",
        "",
        "| 版本对 | 旧版现行概念 | 改名 | 改名率% | unique | multi | lost | unique% | multi% | lost% |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        item = {key: row[key] for key in headers}
        body.append(item)
        markdown.append(
            "| {pair} | {old_active:,} | {renamed:,} | {rename_pct:.2f} | "
            "{unique:,} | {multi:,} | {lost:,} | {unique_pct:.2f} | "
            "{multi_pct:.2f} | {lost_pct:.2f} |".format(**row)
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    MD.write_text("\n".join(markdown), encoding="utf-8")
    print(OUT)
    print(MD)


if __name__ == "__main__":
    main()
