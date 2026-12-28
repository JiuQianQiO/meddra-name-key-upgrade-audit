# Aggregate Results

All files in this directory contain count-level or version-level summaries only. They contain no record-level MedDRA names, codes, or expert notes.

- `collision_9versions.json` — collision groups, participating terms, and percentages across nine MedDRA releases.
- `differ_8pairs_recomputed.json` — current code-level name-difference counts and Table 3 typology across eight adjacent upgrades (total 11,356; whitespace 7,850; single-character-position 1,280; other 2,226).
- `e4_breakdown_authoritative.json` — Resolve three-state counts and whitespace-sensitivity breakdown.
- `e4_identity_check.json` — original-code identity checks and full-query recovery counts.
- `fuzzy_failure_analysis.json` — aggregate failure counts for the approximate-matching baseline.
- `fuzzy_thresholds.json` — count-level threshold results for the 9,279 exact unmatched queries; no names or codes are included.
- `manual_audit_consistency.json` — expert agreement, kappa, and AC1 summaries.
- `ncit_sha256.json` — SHA-256 checksums for the nine NCIt FLAT packages used in the study.
- `ncit_method_gain.json`, `ncit_name_layer.json`, `ncit_synonym_layer.json` — NCIt layer-level and version-level aggregate results.
- `official_rename_expanded_all.json` — per-upgrade official LLT coverage and constrained expansion counts.
- `performance_profile.json` — runtime and memory profile summaries.
- `primary_key_check.json` — per-release LLT code uniqueness and duplicate-field consistency counts for the primary-path and full tables.
- `supp_norm_matrix.json` — normalization-sensitivity counts across upgrade pairs.
- `supp_pair_typology.json` — character-level typology counts for name differences.
- `supp_pt_collision.json` — PT-level collision summary.
- `three_arm_comparison.json` — aggregate comparison of the three alert strategies, distinguishing alert records from potential review units (strategy C: 27,169 alert records; 17,075 review units = 9,221 record-level units + 7,854 name groups).
- `coverage_by_category.json` — count-level cross-tabulation of official direct coverage, rule-validated expansion, and uncovered events by difference type (whitespace / single-character-position / other) for each of the eight upgrades; reproduces 8,098/11,356, 11,248/11,356, and the 7,850 / 1,280 / 2,226 composition.
