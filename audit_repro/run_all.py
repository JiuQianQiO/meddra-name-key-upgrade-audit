#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the independent verification suite on local MedDRA wide-table snapshots."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent

ORDER = [
    "_primary_key_check.py",
    "_audit_resolve_meddra_all.py",
    "_audit_resolve2.py",
    "_audit_resolve_en.py",
    "_audit_table2_expand.py",
    "_audit_expand.py",
    "_audit_expand_unfollowed.py",
    "_audit_coverage_by_category.py",
    "_audit_table3_typology.py",
    "_audit_collision_similarity.py",
    "_audit_collision_9versions.py",
    "_audit_alert_strategies.py",
    "_audit_alert_reconciliation.py",
    "_audit_pt.py",
    "_audit_pt_breakdown.py",
    "_audit_missing.py",
    "_audit_trans.py",
    "_audit_47a.py",
    "_audit_47b.py",
    "_audit_47c.py",
]

SNAPSHOT_NAMES = [
    "MEDDRA_DATA_25_1.csv",
    "MEDDRA_DATA_26_0.csv",
    "MEDDRA_DATA_26_1.csv",
    "MEDDRA_DATA_27_0.csv",
    "MEDDRA_DATA_27_1.csv",
    "MEDDRA_DATA_28_0.csv",
    "MEDDRA_DATA_28_1.csv",
    "MEDDRA_DATA_29_0.csv",
    "MEDDRA_DATA_29_1.csv",
]

REPORT_NAMES = [
    "version_report_26.0.long.cn.xlsx",
    "version_report_26.1.long.cn.xlsx",
    "version_report_27.0.long.cn.xlsx",
    "version_report_27.1.long.cn.xlsx",
    "version_report_28.0.long.cn.xlsx",
    "version_report_28.1.long.cn.xlsx",
    "version_report_29.0.long.cn.xlsx",
    "version_report_29.1.long.cn.xlsx",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("MEDDRA_DATA_DIR", os.getcwd())),
        help="Directory containing the nine MEDDRA snapshots and eight long version reports.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(os.environ.get("MEDDRA_AUDIT_OUTPUT_DIR", HERE)),
        help="Directory for verification JSON/Markdown outputs and logs.",
    )
    return parser.parse_args()


def compare_with_aggregate(name: str, computed: object, key: str | None = None) -> list[str]:
    """Compare a recomputed payload with the archived aggregate result when it is present."""
    archived_path = HERE.parent / "aggregate_results" / name
    if not archived_path.exists():
        return []
    archived = json.loads(archived_path.read_text(encoding="utf-8"))
    if key is not None:
        archived = archived.get(key)
    if archived != computed:
        return [f"recomputed output differs from aggregate_results/{name}"]
    return []


def verify_outputs(output_dir: Path) -> list[str]:
    issues: list[str] = []

    primary = json.loads(
        (output_dir / "_primary_key_check.json").read_text(encoding="utf-8")
    )
    if len(primary) != 9:
        issues.append(f"unexpected primary-key release count: {len(primary)}")
    for version, row in primary.items():
        expected_zero = (
            "primary_dup_codes",
            "primary_dup_rows",
            "primary_field_conflict_groups",
            "all_field_conflict_groups",
        )
        bad = {key: row.get(key) for key in expected_zero if row.get(key) != 0}
        if bad:
            issues.append(f"primary-key check failed for {version}: {bad}")
    static_primary = HERE.parent / "aggregate_results" / "primary_key_check.json"
    if static_primary.exists():
        expected_primary = json.loads(static_primary.read_text(encoding="utf-8"))
        if primary != expected_primary:
            issues.append(
                "primary-key check output differs from aggregate_results/primary_key_check.json"
            )

    resolve = json.loads((output_dir / "_audit_resolve_meddra_all.json").read_text(encoding="utf-8"))
    pair_28 = next(row for row in resolve if row["pair"] == "27.1->28.0")
    if (pair_28["queries"], pair_28["unique"], pair_28["ambiguous"], pair_28["lost"]) != (
        79661,
        52434,
        17948,
        9279,
    ):
        issues.append(f"unexpected Resolve counts: {pair_28}")

    expand = json.loads((output_dir / "_audit_expand.json").read_text(encoding="utf-8"))["total"]
    expected_expand = {
        "differ_changed": 11356,
        "direct_covered": 8098,
        "covered_total": 11248,
        "expand_candidates": 3216,
        "target_validated_followed": 3150,
        "target_validation_failures": 66,
    }
    for key, expected in expected_expand.items():
        if expand.get(key) != expected:
            issues.append(f"Expand {key}={expand.get(key)} (expected {expected})")
    if expand.get("failure_categories") != {"name_unchanged": 42, "retired": 24}:
        issues.append(f"unexpected Expand failure categories: {expand.get('failure_categories')}")

    typology = json.loads(
        (output_dir / "_audit_table3_typology.json").read_text(encoding="utf-8")
    )["total"]
    if (typology["changed"], typology["space"], typology["onechar"], typology["other"]) != (
        11356,
        7850,
        1280,
        2226,
    ):
        issues.append(f"unexpected Table 3 typology counts: {typology}")

    alerts = json.loads(
        (output_dir / "_audit_alert_strategies.json").read_text(encoding="utf-8")
    )
    if (alerts["C_warn"], alerts["C_unit_item"], alerts["C_unit_group"]) != (27169, 9221, 7854):
        issues.append(f"unexpected alert-strategy counts: {alerts}")

    similarity = json.loads(
        (output_dir / "_audit_collision_similarity.json").read_text(encoding="utf-8")
    )
    if (similarity["groups"], similarity["terms"]) != (8837, 20190):
        issues.append(f"unexpected 29.1 collision-similarity counts: {similarity}")

    collision = json.loads(
        (output_dir / "_audit_collision_9versions.json").read_text(encoding="utf-8")
    )
    expected_29_1 = {"n": 82124, "groups": 8837, "coll": 20190, "pct": 24.58}
    if len(collision) != 9 or collision.get("29.1") != expected_29_1:
        issues.append(f"unexpected nine-release collision counts: {collision.get('29.1')}")
    issues.extend(compare_with_aggregate("collision_9versions.json", collision))

    coverage = json.loads(
        (output_dir / "_audit_coverage_by_category.json").read_text(encoding="utf-8")
    )["total_by_category"]
    expected_coverage = {
        "whitespace": (7850, 5722, 2128, 0),
        "single_char": (1280, 878, 328, 74),
        "other": (2226, 1498, 694, 34),
    }
    for category, (n, direct, pt_follow, uncovered) in expected_coverage.items():
        row = coverage.get(category, {})
        observed = (row.get("n"), row.get("direct"), row.get("pt_follow"), row.get("uncovered"))
        if observed != (n, direct, pt_follow, uncovered):
            issues.append(f"unexpected coverage by category for {category}: {row}")
    issues.extend(
        compare_with_aggregate("coverage_by_category.json", coverage, key="total_by_category")
    )

    return issues


def main() -> int:
    args = parse_args()
    data_dir = args.data_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()

    missing_inputs = [
        name for name in SNAPSHOT_NAMES + REPORT_NAMES if not (data_dir / name).exists()
    ]
    if missing_inputs:
        print(f"Missing required inputs in {data_dir}:", file=sys.stderr)
        for name in missing_inputs:
            print(f"  - {name}", file=sys.stderr)
        return 1

    missing_scripts = [name for name in ORDER if not (HERE / name).exists()]
    if missing_scripts:
        print(f"Missing verification scripts in {HERE}: {missing_scripts}", file=sys.stderr)
        return 1

    logs_dir = output_dir / "logs"
    output_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["MEDDRA_DATA_DIR"] = str(data_dir)
    env["MEDDRA_AUDIT_OUTPUT_DIR"] = str(output_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    passed = []
    for name in ORDER:
        script = HERE / name
        log_path = logs_dir / name.replace(".py", ".log")
        print(f"[run] {name} ...", flush=True)
        with log_path.open("w", encoding="utf-8") as log:
            result = subprocess.run(
                [sys.executable, str(script)],
                cwd=str(data_dir),
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if result.returncode != 0:
            print(f"FAILED: {name} (exit {result.returncode}); see {log_path}", file=sys.stderr)
            return result.returncode
        passed.append(name)
        print("   ok")

    issues = verify_outputs(output_dir)
    if issues:
        print("Verification output checks failed:", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    print(f"\nCompleted {len(passed)}/{len(ORDER)} scripts; expected aggregate counts verified.")
    for path in sorted(output_dir.glob("*.json")):
        if path.name.startswith("_audit_") or path.name == "_primary_key_check.json":
            print(f"  output: {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
