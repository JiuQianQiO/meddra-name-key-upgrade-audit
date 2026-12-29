# MedDRA Name-Key Upgrade Continuity Audit: Public Code and Aggregate Results

This package accompanies the manuscript *Name-key upgrade continuity: a hierarchy-aware pre-upgrade audit evaluated in MedDRA and partially validated in NCIt*.

It contains analysis code, an independent verification suite, synthetic demonstration data, and aggregate count-level results. It contains **no raw MedDRA release snapshots, no restricted term-level tables, and no expert adjudication records**.

## Contents

- `code/` — analysis scripts for MedDRA version-report processing, Differ/Collide/Resolve/Expand audits, NCIt validation, expert-review aggregation, and synthetic-data generation.
- `audit_repro/` — a standalone verification suite that independently recomputes key counts and primary-key consistency from local MedDRA wide-table snapshots.
- `data_simulated/` — deterministic synthetic demonstration files marked `synthetic=TRUE`; they are not real MedDRA data and must not be cited as study results.
- `aggregate_results/` — count-level JSON outputs supporting manuscript results, including NCIt release checksums and the English-name-layer Resolve sensitivity table (`resolve_en_sensitivity.json`, Supplementary Material S7). No record-level MedDRA names or codes are included.
- `ADJUDICATION_MANUAL.md` — general expert-review and adjudication rules, without record-level terminology items or expert identities.
- `NCIT_DATA_DICTIONARY.md` — field layout and analysis conventions for the NCIt `Thesaurus.txt` releases.
- `DATA_AND_SCOPE.md` — data-access, licensing, and redistribution boundaries.
- `LICENSE` — MIT license for source code in `code/` and `audit_repro/`.
- `DATA_LICENSE.md` — CC BY 4.0 license for documentation, aggregate results, and synthetic data, subject to the exclusions in `DATA_AND_SCOPE.md`.
- `requirements.txt` — Python package versions used for this release.
- `MANIFEST.sha256` — SHA-256 checksums for all files except the manifest itself.

## Quick start

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Run the synthetic demonstration:

```bash
python code/make_simulated_data.py
```

This regenerates the four `SIMULATED_*` files under `data_simulated/` and does not require MedDRA access.

The real-data verification suite requires MedDRA wide-table snapshots (`MEDDRA_DATA_25_1.csv` through `MEDDRA_DATA_29_1.csv`) and the eight `version_report_*.long.cn.xlsx` files obtained from an MSSO subscription or release reports. Set `MEDDRA_DATA_DIR` to the directory containing those files, or pass `--data-dir`:

```bash
python audit_repro/run_all.py --data-dir /path/to/meddra_files
```

Outputs are written beside `audit_repro/` by default; use `--output-dir` or `MEDDRA_AUDIT_OUTPUT_DIR` to redirect them. Individual `code/` analysis scripts may retain local-path defaults and can be configured with `MEDDRA_DATA_DIR` where supported.

NCIt release checksums and field definitions are provided in `aggregate_results/ncit_sha256.json` and `NCIT_DATA_DICTIONARY.md`. For NCIt and fuzzy-threshold aggregate tables, no licensed MedDRA files are needed:

```bash
python audit_repro/_ncit_resolve_table.py
python audit_repro/_fuzzy_threshold_table.py
```

## License

Source code is released under the MIT License (see `LICENSE`). Documentation, count-level aggregate results, and synthetic data are released under CC BY 4.0 (see `DATA_LICENSE.md`). MedDRA snapshots and other restricted materials are excluded and remain subject to `DATA_AND_SCOPE.md`.
