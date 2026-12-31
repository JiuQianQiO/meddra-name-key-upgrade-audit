# Independent Verification Suite

These scripts independently recompute count-level manuscript results from local MedDRA wide-table snapshots and Chinese long version reports. The licensed inputs are not included.

## Required inputs

Place the following files in one directory:

- `MEDDRA_DATA_25_1.csv` through `MEDDRA_DATA_29_1.csv` (nine snapshots)
- `version_report_26.0.long.cn.xlsx` through `version_report_29.1.long.cn.xlsx` (eight reports)

Set `MEDDRA_DATA_DIR` to that directory, or pass `--data-dir`. Outputs default to this script directory and can be redirected with `--output-dir` or `MEDDRA_AUDIT_OUTPUT_DIR`.

## Run

```bash
python audit_repro/run_all.py --data-dir /path/to/meddra_files
```

`run_all.py` runs the 20 scripts in dependency order, stores per-script logs under `logs/`, writes count-level JSON/Markdown outputs to the selected output directory, and verifies key manuscript totals and primary-key checks. Where an archived aggregate exists under `../aggregate_results/`, the recomputed output is also compared with it.

## Manuscript mapping

- **Table 1 (Resolve and identity recovery):** `_audit_resolve2.py`, `_audit_resolve_meddra_all.py`, `_audit_missing.py`, `_audit_trans.py`, `_audit_47a.py`, `_audit_47b.py`, `_audit_47c.py`.
- **Table 2 (official coverage and Expand):** `_audit_table2_expand.py`, `_audit_expand.py`, `_audit_expand_unfollowed.py`, and `_audit_coverage_by_category.py` (coverage by difference category, Table 2 × Table 3; compared with `../aggregate_results/coverage_by_category.json`).
- **Table 3 (Differ composition):** `_audit_table3_typology.py`; aggregate counts are also in `../aggregate_results/differ_8pairs_recomputed.json`.
- **Section 4.5 alert strategies:** `_audit_alert_strategies.py`, `_audit_alert_reconciliation.py`.
- **Collision groups and similarity strata (S4.0–S4.1):** `_audit_collision_9versions.py` (nine-release group counts; compared with `../aggregate_results/collision_9versions.json`) and `_audit_collision_similarity.py` (29.1 similarity strata).
- **PT migration breakdown:** `_audit_pt.py`, `_audit_pt_breakdown.py`.
- **Primary-key consistency (all nine snapshots):** `_primary_key_check.py`; the generated `_primary_key_check.json` is also stored as `../aggregate_results/primary_key_check.json`.

`_primary_key_check.py` verifies that primary-path LLT codes are unique in each release and that duplicate records in the full table have consistent field values. `_audit_expand.py` applies the three target-state checks used in the manuscript: target code exists and is current, target PT parent matches the renamed PT, and target LLT name follows the new PT name. `_audit_alert_strategies.py` distinguishes alert records (27,169 in strategy C) from mixed review units (17,075 = 9,221 record-level units + 7,854 name groups).

## Aggregate-only helpers

These do not require MedDRA snapshots and read from `../aggregate_results/`:

- `_ncit_resolve_table.py` renders the NCIt preferred-name layer table from `ncit_name_layer.json`.
- `_fuzzy_threshold_table.py` renders the threshold table from `fuzzy_thresholds.json`.

Raw MedDRA snapshots, record-level terminology tables, expert adjudication sheets, and NCIt archives are not redistributed.
