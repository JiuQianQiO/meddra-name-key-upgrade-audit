# NCIt Thesaurus FLAT Data Dictionary

This document describes the tab-delimited `Thesaurus.txt` fields used in the NCIt analyses for releases 22.09d through 26.09d. Each `Thesaurus_<version>.FLAT.zip` archive contains one `Thesaurus.txt` file.

## Column layout

The table gives the zero-based positions used by the analysis scripts, with one-based positions in parentheses.

| Zero-based | One-based | Field | Use in this study |
|---:|---:|---|---|
| 0 | 1 | `code` | NCIt Concept ID used as the concept-level key |
| 1 | 2 | `IRI` | Not used |
| 2 | 3 | `parents` | Not used; NCIt is multi-parent and is not used for Expand |
| 3 | 4 | `synonyms` | Pipe-delimited names; first item is the preferred name, and all items form the synonym layer |
| 4 | 5 | `definition` | Not used |
| 5 | 6 | `display_name` | Present for concepts with a display label; not used |
| 6 | 7 | `concept_status` | Empty for current concepts; non-empty values mark non-current concepts |
| 7 | 8 | `semantic_type` | Not used |
| 8 | 9 | `subsets` | Present after 22.09d; absent in 22.09d |

## Analysis conventions

- Release 22.09d has eight columns (0-7); later releases in the study have nine columns (0-8).
- Non-empty `concept_status` values may contain one or more pipe-delimited labels, including `Retired_Concept`, `Obsolete_Concept`, `Header_Concept`, `Provisional_Concept`, and `Concept_Pending_Approval`.
- The full-table count includes all rows with a valid `concept_status` field. The current-concept count restricts to rows where `concept_status` is empty.
- Preferred-name comparisons use the first item of `synonyms` by exact matching of raw strings, without lowercase normalization or whitespace collapsing.
- Synonym-layer comparisons use all pipe-delimited items in `synonyms`, including the preferred name, also by exact matching of raw strings.
- The NCIt release archives are not redistributed in this package. Release names and SHA-256 checksums are listed in `aggregate_results/ncit_sha256.json`.
