# C1: dependency checks across all 25 outer folds (v2 and SB-1)

- **Date:** 2026-12-04.
- **Inputs and method:**
  - The frozen code was not modified. Saved results were read only.
  - No model was fitted on real data.
- **Provenance status:** **reconstructed**. Patient sets come from re-running the deterministic fold generators of the frozen code. Operation reads are declared from code reading, not observed at run time.
- **Pseudonyms:** P### / S##. Same mapping as the r0/f0 ledger; the mapping itself is not exported.

**Files**

| File | Content |
|---|---|
| `c1_lineage.py` | parameterised builder `build_v2(r, f)`, `build_sb1(r, f)`; new checks (`label_paths`, `modality_reach`, `check_isolation`, `conditional_C`) |
| `run_all_folds.py` | regression test against r0/f0, all-fold checks, saved-artifact corroboration, SB-1 shared-lineage verification |
| `dependency_summary_all_folds.csv` | one row per (pipeline, repeat, fold, teacher arm): 275 rows (v2 125, SB-1 150) |
| `all_folds_checks.json` | per-fold details, totals, regression result, SB-1 lineage evidence, code SHA-256 |
| `verify_b2w_independent.py` → `b2w_independent_check.json` | B2w donors computed without the ledger (see `interpretation_review.md` §3) |

**Preserved originals.** `dependency_ledger_r0_f0.{json,md}`, `build_ledger_r0_f0.py`, `synthetic_dependency_checks.py` and `verification_results.json` are unchanged; their file times are from the previous step.

---

## 1. Regression and consistency gates (all passed)

| Gate | Result |
|---|---|
| `build_v2(0, 0)` reproduces the r0/f0 ledger | 272 = 272 ops; 4,260 = 4,260 targets; check A equal; check B counts equal for every arm; check C counts and pathway categories equal for every arm |
| B2w count, ledger vs independent re-derivation (production lines executed, no ledger) | equal in **all 25 folds**; r0/f0 560/852 in both |
| Path-based label search vs influence propagation (two separately written algorithms) | **0 mismatches** over all targets of all 50 fold builds, in the `broad` and `fixed_partitions` views (see §4 for why the third view cannot be compared) |
| Saved outer-test set = generator output | 25/25 folds (v2), 25/25 (SB-1) |
| Saved fold predictions = OOF arrays at those indices | 25/25 (v2, 7 arms × 3 seeds); 25/25 (SB-1, all arms × K × seeds) |
| Saved split3 kind = generator kind ("site", never the fallback) | 25 folds × 4 keys × 3 teacher families (v2) |
| Saved B2w cross-fit AUROC = B2 cross-fit AUROC (a within-class permutation must leave it unchanged) | 25 × 4 |

---

## 2. Totals per pipeline and teacher arm

**Unit:** *target instance* = (recipient patient, partition key) within one outer fold. Each outer-train patient is the recipient of 3 instances per arm and fold: key 9 (outer-train), plus the 2 inner-train partitions that contain it. For SB-1 arm C there is one teacher per tile draw, so a C instance is (patient, key, draw).

The same patient appears in many folds: it is in outer-train in 4 of 5 folds per repeat. Fold sums therefore count instances, not patients. There are 255–297 unique recipients per fold. Denominators are given as instances.

| Pipeline | Arm | Target instances (25 folds) | B: recipient patient in generator fit | B: recipient site in generator fit | C broad: recipient label in ancestry | C, partitions fixed | C, partitions + selection fixed | Modalities reaching the target |
|---|---|---|---|---|---|---|---|---|
| v2 | B2 | 21,000 | 0 | 0 | 21,000 | 21,000 | **0** | R |
| v2 | A6 | 21,000 | 0 | 0 | 21,000 | 21,000 | **0** | W |
| v2 | A5 | 21,000 | 0 | 0 | 21,000 | 21,000 | **0** | W |
| v2 | B2w | 21,000 | **13,756 (65.5%)** | **13,756** | 21,000 | 21,000 | 21,000 ¹ | R |
| v2 | A4 | 21,000 | — (no fitted generator) | — | 21,000 | 21,000 | 21,000 (own label) | labels only |
| SB-1 | B2 | 21,000 | 0 | 0 | 21,000 | 21,000 | 0 | R |
| SB-1 | B2w | 21,000 | 13,756 (65.5%) | 13,756 | 21,000 | 21,000 | 21,000 ¹ | R |
| SB-1 | A7 (dense teacher) | 21,000 | 0 | 0 | 21,000 | 21,000 | 0 | W |
| SB-1 | C, K = 8 / 16 / 32 (each) | 63,000 | 0 | 0 | 63,000 | 63,000 | 0 | W |

**Note on SB-1 arm C at K = 64.** At K = 64, SB-1 arm C *is* the dense teacher A7 (`sb_01_run.py` L66–67). It has no separate lineage and no separate rows.

¹ **The B2w count in the fixed-partitions-and-selection view is a coarse upper bound.**
- The B2w permutation is one pooled operation over the whole partition. At graph level it therefore links every recipient to every B2 block fit.
- **Donor-level count.** The exact donor-level count of instances whose generating fit contains the recipient is the check-B count, 13,756 / 21,000.
- **What remains without that over-approximation.** The remaining pathway is the class pool (`target_construct`).
- **Synthetic confirmation.** Synthetic round 3 confirms this. With a per-block declaration of the permutation, this view flags only `target_construct`.

**Pathways in the broad view** (identical in every fold):
- **B2, A6, A5, A7, C:** membership, teacher_assignment, select, and model_fit. model_fit is reached only through select.
- **B2w:** the same, plus target_construct.
- **A4:** membership, own_label_direct.

**Inner-validation isolation.** This tests the v1 protocol line: no inner-validation label or RNA enters teacher fitting or selection for that split. Scope: the ancestry of all key-j teacher targets, plus the student inner fits for split j.
- **In-run origin:** passes in all 25 folds × 3 splits, in both pipelines.
- **Upstream origin:** 0–2 inner-validation patients per fold were among the 10-patient QC-threshold audit that fixed the tissue threshold upstream. In total there are 40 (fold, patient) occurrences over the 25 v2 folds. The same patients appear in SB-1. This is listed as an exception in the CSV. It is not an in-run violation.

---

## 3. Fold-level summary (v2; SB-1 B2w values are identical)

| r | f | outer-test n / sites | outer-train n | target instances per arm | B2w: recipient in generator fit (ledger) | independent count | fixed points | same-site donors | inner-val patients in QC audit | v2 R* (3 seeds) | SB-1 R* (all K, seeds) | C at grid edge (B2 / A6) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | 66 / 6 | 284 | 852 | 560 (65.7%) | 560 | 7 | 113 | 2 | A6 | A2/C | no / no |
| 0 | 1 | 86 / 9 | 264 | 792 | 525 (66.3%) | 525 | 9 | 107 | 2 | A2 | A2/C | no / yes |
| 0 | 2 | 61 / 7 | 289 | 867 | 571 (65.9%) | 571 | 5 | 121 | 2 | A2, A5 | A2/C | no / no |
| 0 | 3 | 84 / 4 | 266 | 798 | 521 (65.3%) | 521 | 7 | 64 | 0 | A2 | A2/C | no / no |
| 0 | 4 | 53 / 7 | 297 | 891 | 591 (66.3%) | 591 | 8 | 104 | 2 | A2 | A2 | no / yes |
| 1 | 0 | 65 / 9 | 285 | 855 | 568 (66.4%) | 568 | 8 | 112 | 2 | A2, A3 | A2/C | no / no |
| 1 | 1 | 65 / 8 | 285 | 855 | 532 (62.2%) | 532 | 21 | 110 | 1 | A2 | A2/C | no / no |
| 1 | 2 | 83 / 10 | 267 | 801 | 531 (66.3%) | 531 | 10 | 94 | 2 | A2, A3 | A2 | no / no |
| 1 | 3 | 65 / 4 | 285 | 855 | 550 (64.3%) | 550 | 11 | 107 | 2 | A5, A6 | A2/C | no / no |
| 1 | 4 | 72 / 2 | 278 | 834 | 551 (66.1%) | 551 | 9 | 65 | 1 | A2 | A2 | no / no |
| 2 | 0 | 58 / 4 | 292 | 876 | 573 (65.4%) | 573 | 1 | 116 | 2 | A2 | A2 | no / yes |
| 2 | 1 | 54 / 8 | 296 | 888 | 600 (67.6%) | 600 | 7 | 116 | 2 | A2 | A2 | no / no |
| 2 | 2 | 55 / 7 | 295 | 885 | 593 (67.0%) | 593 | 7 | 113 | 1 | A6 | A2/C | yes / no |
| 2 | 3 | 88 / 7 | 262 | 786 | 521 (66.3%) | 521 | 10 | 106 | 2 | A5 | A2/C | no / yes |
| 2 | 4 | 95 / 7 | 255 | 765 | 492 (64.3%) | 492 | 8 | 62 | 1 | A2 | A2 | no / no |
| 3 | 0 | 64 / 11 | 286 | 858 | 559 (65.2%) | 559 | 4 | 118 | 2 | A2 | A2/C | no / no |
| 3 | 1 | 63 / 6 | 287 | 861 | 580 (67.4%) | 580 | 7 | 104 | 2 | A2, A3 | A2 | no / yes |
| 3 | 2 | 69 / 3 | 281 | 843 | 565 (67.0%) | 565 | 8 | 98 | 2 | A2, A3 | A2/C | no / yes |
| 3 | 3 | 71 / 10 | 279 | 837 | 536 (64.0%) | 536 | 6 | 120 | 1 | A2 | A2 | no / no |
| 3 | 4 | 83 / 3 | 267 | 801 | 518 (64.7%) | 518 | 13 | 75 | 1 | A2 | A2/C | no / no |
| 4 | 0 | 61 / 8 | 289 | 867 | 544 (62.7%) | 544 | 13 | 130 | 2 | A2 | A2/C | no / no |
| 4 | 1 | 87 / 4 | 263 | 789 | 533 (67.6%) | 533 | 11 | 64 | 1 | A2 | A2 | no / no |
| 4 | 2 | 70 / 9 | 280 | 840 | 567 (67.5%) | 567 | 5 | 120 | 2 | A5, A6 | A2/C | no / yes |
| 4 | 3 | 63 / 8 | 287 | 861 | 557 (64.7%) | 557 | 10 | 123 | 1 | A2 | A2 | no / yes |
| 4 | 4 | 69 / 4 | 281 | 843 | 518 (61.4%) | 518 | 7 | 115 | 2 | A2 | A2/C | no / no |

**Column notes**
- **v2 R\*:** the set of R\* choices over seeds 0–2.
- **SB-1 R\*:** the set of R\* choices over all (K, seed) pairs.
- **Grid edge:** whether the selected C equals the smallest or largest value in GRID_T for at least one partition key. All values are saved.
- **Across folds:**
  - B2w fit inclusion ranges from 61.4% to 67.6% per fold, and 56.4–75.3% per (fold, key).
  - Overall: 13,756 / 21,000 = 65.5%.
  - By key: key 9, 4,583 / 7,000; inner keys, 9,173 / 14,000.
- **Fixed points (π(i) = i):** 212 / 21,000 (1.0%). In these instances the B2w target *is* the recipient's own B2 logit.

---

## 4. SB-1: what is shared with v2 and what was reconstructed separately

Shared lineage was **not** inferred from matching hyperparameters. It was established from code identity first. Saved values are then reported as corroboration, with any mismatch listed as an exception. There were none.

| Element | Evidence of shared lineage | Saved-value corroboration (25 folds × 4 keys) |
|---|---|---|
| Outer folds | identical source text (`cv_01_run.py` L89–92 = `sb_01_run.py` L119–122); same `site_folds` object | saved outer-test set = generator output in both runs |
| Inner folds | identical text (L26–27 = L32–33) | — (not saved) |
| RNA teacher B2 | `sb_core.teacher_xfit is cv_core.teacher_xfit is rgw_core.teacher_xfit`; identical call text; same k = 1000r + 10f + key | saved C and cross-fit AUROC equal to v2 for **all 100** fold-keys |
| B2w permutation | identical lines (cv_core L130–132 = sb_01_run L40–42); donor maps equal in all 100 fold-keys when both are executed | — |
| Dense teacher A7 vs v2 A5 | same function object (`self_teacher_xfit`); same input expression `Tg[idx].float(), y[idx], tss[idx]`; seed expression equal by substitution; tile file loaded by identical lines | saved epoch and cross-fit AUROC equal to v2 A5 for all 100 fold-keys |
| **Reconstructed separately** | K-bags (`sb_core.subset_index`, hash draw = seed); self-teacher C per (K < 64, draw, key) on K-bags; K-bag normalisation; students per (K, seed); R\* over {A2, C} | self-teacher epoch saved per (K, draw, key); not compared with v2 (no v2 counterpart) |

**Caveat on shared lineage.**
- Equal code and arguments give equal lineage: the same patients, labels, seeds and rules. Equal values follow only for deterministic execution on identical inputs.
- The RNA teacher (CPU lbfgs) is deterministic.
- The ABMIL teachers run on GPU. Their saved diagnostics agree, but bitwise identity of the soft targets is not established.
- SB-1 has no preflight and no recorded input hashes.

---

## 5. Evidence status per CSV column group

| Column group | Status |
|---|---|
| `outer_test_n`, `outer_test_sites`, `outer_train_n` | reconstructed; corroborated by the saved outer-test set (25/25) |
| `B_*`, `C_*`, `inner_val_isolation_*`, `target_modality_reach` | reconstructed (code-derived graph). B2w B counts are also independently re-derived from the production lines. |
| `evidence_teacher_selection` | saved (the selected C or epoch, the split kind, the edge flag and the cross-fit AUROC). The score tables per grid value were not saved. |
| `evidence_soft_targets` | **unknown values**. No teacher logits were saved. A4 is a code-derived constant. |
| `evidence_outer_predictions` | saved, and equal to the OOF arrays |
| `exceptions` | upstream QC-audit overlap (264 rows); otherwise empty |

**What "0" means in this table.** A zero count means that **the reconstructed graph contains no such path**. It is not proof that the dependency was absent at run time; see `interpretation_review.md` §5.
