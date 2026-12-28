# Expert Review and Adjudication Manual

This document reproduces the general rules used for the anonymized expert review reported in Supplementary Materials S1-S5. It contains no record-level terminology items, expert identities, or case-level judgments.

## Review setup

- Two independent pharmacovigilance/MedDRA terminology experts reviewed identical blinded copies.
- Reviewers did not see automated rule classifications, the other reviewer's judgments, or reviewer identities.
- A third independent pharmacovigilance terminology expert adjudicated disagreements using the same rules.
- Reviewers recorded Yes, No, or Uncertain and wrote a brief reason for No and Uncertain. When a collision group was reviewed at group level, one judgment applied to the entire group.

## Name-change review

The sample contained 200 records from the 27.1 to 28.0 transition.

- Unit of review: one LLT with paired Chinese names from the two releases; the English name was unchanged.
- Yes (substantive rename): any change in wording, word order, character form, or translation expression, even if only one substantive change occurred.
- No (formatting or encoding normalization only): differences limited to spaces, full-width/half-width forms, punctuation form, or invisible characters.
- Uncertain: pharmacovigilance or medical terminology knowledge is needed, or more than one reading is possible.
- Mixed case: if any substantive change is present, record Yes and describe the formatting changes in the note.

## Name-key collision review

The sample contained 100 name-key collision groups from MedDRA 29.1.

- Review sheet: group number, all Chinese and English names, member count, and PT name. LLT codes, similarity strata, definitions, and external sources were hidden.
- Unit of review: the English names within a group. Chinese names formed the collision group after whitespace folding and Unicode lowercase normalization; they were not the object of judgment and could differ in case or whitespace.
- Yes: all pairwise English names refer to the same clinical concept, including synonyms, spelling variants, abbreviations, word-order changes, morphological variants, or British/American spelling.
- No: at least one pair refers to different clinical concepts, such as different symptoms, anatomical sites, or disease entities.
- Uncertain: no difference is confirmed, but at least one pair cannot be determined from the available information.
- Mixed groups: judge all pairs first and combine by conjunction. Any pair different means No; if no difference is confirmed but at least one pair is Uncertain, record Uncertain; if all pairs are synonymous, record Yes.
- A shared PT parent or an identical Chinese name is not a reason to judge English names as the same clinical concept. The PT name was contextual information only. All 100 groups belonged to one PT and came from version 29.1.
- Pairwise review criteria: consider whether substituting one English name for the other changes the clinical meaning in a record; whether one definition without "or" covers both names; and whether the difference is limited to spelling, abbreviation, word order, or morphology rather than a different clinical entity. A narrower subtype counts as a different concept when its clinical scope differs. Uncertain remains available when the names alone are insufficient.

## Data handling

- Uncertain values were retained in the review data rather than forced into Yes or No.
- The 100 collision groups were judged at the group level; repeated member rows were not counted as independent judgments.
- Agreement before adjudication and the final adjudicated distribution are summarized in Supplementary Materials S2-S5. Record-level forms are not distributed because they contain restricted terminology.
