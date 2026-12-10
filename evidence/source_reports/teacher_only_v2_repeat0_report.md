# C1 teacher-only v2: repeat 0 (outer folds 0–4): report

- **Date:** 2026-12-06.
- **Protocol:** `EXTENSION_PROTOCOL_v2.1.md`, extending the unchanged `../teacher_only_pilot_v2/PILOT_PROTOCOL_v2.md`. It was frozen in `freeze.json` before fitting, and the freeze was verified at run start.
- **Scope:** this is an **extension within the same 350-patient development cohort**, not independent external validation.
- **Fold 0** was reused from v1 (reference) and v2 (LOSO) after compatibility checks. Folds 1–4 were fitted here.
- **Unchanged from v2:** arms, C grid (not expanded), tie rule, preprocessing, features, historical partitions and blocks, LOSO rule, and the reference procedure.
- **Earlier artifacts:** all v1, v2 and Track A artifacts are unchanged.

## 1. Completed, failed and timed-out units (planned denominators)

| Fold | Source | Preflight | Reference units (T1) | V2 units | Logistic fits obs. / planned | Preprocessing fits obs. / planned | Wall (cap) |
|---|---|---|---|---|---|---|---|
| 0 | reused (v1 + v2), checks pass | pass (v2) | 8 / 8, gates pass | 8 / 8 | (v1 T1 360, v2 4,884) | (24, 348) | — |
| 1 | this run | pass | 8 / 8, gates pass | 8 / 8 | 4,704 / 4,704 | 336 / 336 | 63.6 s (1,800 s) |
| 2 | this run | pass | 8 / 8, gates pass | 8 / 8 | 5,064 / 5,064 | 360 / 360 | 75.0 s (1,800 s) |
| 3 | this run | pass | 8 / 8, gates pass | 8 / 8 | 5,604 / 5,604 | 396 / 396 | 80.2 s (1,800 s) |
| 4 | this run | pass | 8 / 8, gates pass | 8 / 8 | 5,064 / 5,064 | 360 / 360 | 75.8 s (1,800 s) |
| **Folds 1–4** | | 4 / 4 | **32 / 32** | **32 / 32** | **20,436 / 20,436** | **1,452 / 1,452** | **294.7 s** (7,200 s) |

- **Failures:** **0** failed, **0** infeasible, **0** timed-out units. With fold 0, **80 / 80** units are available.
- **Convergence:** 0 non-converged fits.
- **Disk:** 267 MB in total, 64–76 MB per new fold (caps 1,000 / 200 MB).
- **Threads:** one numerical thread (OpenBLAS / OpenMP at 1).
- **Scope:** no other repeats, no students, no GPU, no sealed set.

## 2. Structural checks

| Check | Result |
|---|---|
| Freeze: protocol, config, code, plan, v1 and v2 freezes, 5 frozen modules, 9 inputs, 34 fold-0 files | all match |
| Fold-0 reuse: 32 unit hashes = their `run_meta`; v1 reference passed; v2 freeze verified; 24 / 24 v2 final refits matched v1 | pass |
| Preflight, folds 1–4: recipient block vs A and vs outer test (patient- and site-disjoint) in 48 / 48 (fold, key, block) cases; A and every LOSO training subset two-class, with n ≥ 50; every T1 block-model fit set two-class; teacher blocks site-grouped; outer test = saved; planned counts = frozen plan | pass |
| Single-class held-out sites (kept; pooled criterion) | 204 of 630 LOSO folds per arm in folds 1–4 (fold 0: 60 / 162) |
| B2 preprocessing support: minimum genes passing the CPM filter | 14,830 (≥ 2,048 required) |
| **Reference reconstruction**, folds 1–4: C equal to saved in 32 / 32 units; \|ΔAUROC\| vs saved = **0.0** in 32 / 32 (tolerance 1e-6); kind and edge equal; rebuilt logits = returned logits | pass |
| **Final refit at C_j on A vs reference block model at the same C** | max \|Δ logit\| = **0.0** in all 120 blocks |
| Exclusion asserted inside every LOSO fold and final fit (held-out site absent from training; no recipient-block row) | pass |
| Code identity: on synthetic data the extension code reproduced v1/v2 fold-0 targets bit for bit (8 / 8 units) | pass |

- **What reference agreement means.** Reference agreement is **corroboration**, at the level of saved decisions (C, AUROC, kind, edge). The historical logits were not saved, so all references are **reconstructed**, not recovered.
- **Unchanged blocks.** Because the final refit matches exactly, a block whose C_j equals the reference C has **identical** targets. All differences come from the selection step.

## 3. C selection (per block; 60 blocks per arm = 5 folds × 4 partitions × 3 blocks)

| Fold | Arm | Blocks with C changed / 12 | Upper-edge selections (C = 10) | Lower-edge | Median \|grid steps\| | Median (max) v2 margin over the reference C | Median v2 best − runner-up | Median reference best − runner-up |
|---|---|---|---|---|---|---|---|---|
| 0 | B2 | 8 | 3 | 0 | 1.5 | 0.003 (0.036) | 0.0013 | 0.0003 |
| 1 | B2 | 7 | 0 | 0 | 1.0 | 0.002 (0.033) | 0.0033 | 0.0017 |
| 2 | B2 | 9 | 1 | 0 | 2.0 | 0.006 (0.013) | 0.0010 | 0.0013 |
| 3 | B2 | 7 | 2 | 0 | 1.0 | 0.002 (0.015) | 0.0012 | 0.0004 |
| 4 | B2 | 10 | 1 | 0 | 2.0 | 0.003 (0.012) | 0.0004 | 0.0019 |
| 0 | A6 | 11 | 0 | 0 | 1.5 | 0.012 (0.056) | 0.0022 | 0.0018 |
| 1 | A6 | 10 | 2 | 0 | 2.5 | 0.005 (0.051) | 0.0014 | 0.0010 |
| 2 | A6 | 12 | 1 | 0 | 2.0 | 0.009 (0.034) | 0.0023 | 0.0020 |
| 3 | A6 | 9 | 2 | 0 | 1.0 | 0.009 (0.098) | 0.0015 | 0.0010 |
| 4 | A6 | 10 | 1 | 0 | 2.5 | 0.010 (0.047) | 0.0006 | 0.0030 |
| **Repeat 0** | **B2** | **41 / 60** | **7** | 0 | | changed blocks: median 0.0065 (15 of 41 < 0.005) | 26 / 60 blocks < 0.001 | |
| **Repeat 0** | **A6** | **52 / 60** | **6** | 0 | | changed blocks: median 0.0115 (16 of 52 < 0.005) | 23 / 60 blocks < 0.001 | |

**Margin definitions** (both on v2's own LOSO table):
- **v2 margin over the reference C:** the selected pooled LOSO AUROC minus the LOSO AUROC at the reference C.
- **Runner-up margin:** the selected AUROC minus the best AUROC at any other C.

**Observations:**
- **Grid steps** range from −7 to +9 (B2: −7 to +8; A6: −7 to +9). Full per-block rows are in `outputs/repeat0_selection.csv`.
- **Edge selections** (diagnostic; the grid was **not** expanded). All 13 / 120 were at the **upper** edge, C = 10:
  - B2: fold 0 (k0 b1, k1 b0, k2 b0), fold 2 (k2 b2), fold 3 (k2 b0, k2 b2), fold 4 (k0 b1);
  - A6: fold 1 (k1 b0, k1 b2), fold 2 (k2 b0), fold 3 (k0 b1, k2 b2), fold 4 (k1 b1).
  - At the reference level, A6 fold 1 / key 1 and fold 4 / key 2 carry the saved edge flag, which was reproduced. No B2 reference is at an edge.
- **Flat selection tables** recur in every fold. In about 40% of blocks the selected C beats the runner-up by less than 0.001 in pooled AUROC, and about a third of the C changes come from margins below 0.005.
  - This is an observation about the stability of selection under this design. No test is applied.

## 4. Target differences: v2 vs reconstructed reference (per fold × partition × arm; target instances)

**Student-facing transform** (frozen `cv_core.train_student`):
- soft = σ(float32(t)/T), with **T ∈ {2, 4}** from the predefined KD axis (α, T) ∈ {(0.25, 2), (0.5, 2), (0.75, 2), (0.5, 4)};
- no clipping or normalisation.

T = 1 is shown for continuity. Ranks are unchanged by the transform, so Spearman ρ and Kendall τ apply at every T.

| Fold | Key | Arm | n | Changed | med \|Δp\| T=1 | med \|Δsoft\| T=2 | p90 \|Δsoft\| T=2 | med \|Δsoft\| T=4 | p90 \|Δsoft\| T=4 | ρ | τ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | B2 | 193 | 57 | 0.000 | 0.000 | 0.240 | 0.000 | 0.235 | 0.931 | 0.828 |
| 0 | 1 | B2 | 202 | 141 | 0.165 | 0.168 | 0.317 | 0.091 | 0.292 | 0.897 | 0.730 |
| 0 | 2 | B2 | 173 | 173 | 0.118 | 0.126 | 0.277 | 0.082 | 0.247 | 0.920 | 0.763 |
| 0 | 9 | B2 | 284 | 211 | 0.037 | 0.025 | 0.069 | 0.013 | 0.045 | 0.980 | 0.878 |
| 1 | 0 | B2 | 185 | 53 | 0.000 | 0.000 | 0.041 | 0.000 | 0.021 | 0.991 | 0.938 |
| 1 | 1 | B2 | 147 | 85 | 0.031 | 0.045 | 0.301 | 0.023 | 0.217 | 0.942 | 0.806 |
| 1 | 2 | B2 | 196 | 78 | 0.000 | 0.000 | 0.066 | 0.000 | 0.036 | 0.985 | 0.910 |
| 1 | 9 | B2 | 264 | 264 | 0.055 | 0.036 | 0.070 | 0.019 | 0.043 | 0.989 | 0.913 |
| 2 | 0 | B2 | 202 | 202 | 0.101 | 0.110 | 0.171 | 0.080 | 0.142 | 0.947 | 0.804 |
| 2 | 1 | B2 | 175 | 118 | 0.042 | 0.028 | 0.095 | 0.014 | 0.061 | 0.981 | 0.887 |
| 2 | 2 | B2 | 201 | 148 | 0.067 | 0.061 | 0.285 | 0.034 | 0.258 | 0.895 | 0.725 |
| 2 | 9 | B2 | 289 | 181 | 0.056 | 0.032 | 0.131 | 0.016 | 0.082 | 0.967 | 0.842 |
| 3 | 0 | B2 | 176 | 56 | 0.000 | 0.000 | 0.044 | 0.000 | 0.023 | 0.987 | 0.928 |
| 3 | 1 | B2 | 179 | 60 | 0.000 | 0.000 | 0.102 | 0.000 | 0.052 | 0.962 | 0.861 |
| 3 | 2 | B2 | 177 | 177 | 0.106 | 0.146 | 0.300 | 0.081 | 0.284 | 0.889 | 0.719 |
| 3 | 9 | B2 | 266 | 180 | 0.057 | 0.041 | 0.189 | 0.023 | 0.125 | 0.931 | 0.779 |
| 4 | 0 | B2 | 197 | 197 | 0.121 | 0.158 | 0.250 | 0.125 | 0.247 | 0.977 | 0.867 |
| 4 | 1 | B2 | 194 | 194 | 0.064 | 0.065 | 0.188 | 0.040 | 0.160 | 0.950 | 0.802 |
| 4 | 2 | B2 | 203 | 203 | 0.134 | 0.088 | 0.230 | 0.050 | 0.144 | 0.856 | 0.661 |
| 4 | 9 | B2 | 297 | 114 | 0.000 | 0.000 | 0.051 | 0.000 | 0.028 | 0.992 | 0.936 |
| 0 | 0 | A6 | 193 | 193 | 0.063 | 0.054 | 0.109 | 0.029 | 0.077 | 0.949 | 0.814 |
| 0 | 1 | A6 | 202 | 202 | 0.129 | 0.086 | 0.202 | 0.048 | 0.112 | 0.887 | 0.708 |
| 0 | 2 | A6 | 173 | 173 | 0.081 | 0.066 | 0.169 | 0.043 | 0.104 | 0.916 | 0.764 |
| 0 | 9 | A6 | 284 | 211 | 0.104 | 0.066 | 0.275 | 0.034 | 0.251 | 0.815 | 0.638 |
| 1 | 0 | A6 | 185 | 185 | 0.124 | 0.104 | 0.257 | 0.078 | 0.168 | 0.848 | 0.661 |
| 1 | 1 | A6 | 147 | 62 | 0.000 | 0.000 | 0.038 | 0.000 | 0.043 | 0.998 | 0.972 |
| 1 | 2 | A6 | 196 | 196 | 0.064 | 0.112 | 0.239 | 0.102 | 0.208 | 0.958 | 0.821 |
| 1 | 9 | A6 | 264 | 264 | 0.082 | 0.102 | 0.247 | 0.082 | 0.243 | 0.910 | 0.736 |
| 2 | 0 | A6 | 202 | 202 | 0.167 | 0.101 | 0.409 | 0.051 | 0.395 | 0.786 | 0.615 |
| 2 | 1 | A6 | 175 | 175 | 0.054 | 0.027 | 0.079 | 0.014 | 0.042 | 0.921 | 0.766 |
| 2 | 2 | A6 | 201 | 201 | 0.117 | 0.163 | 0.307 | 0.113 | 0.281 | 0.929 | 0.768 |
| 2 | 9 | A6 | 289 | 289 | 0.101 | 0.077 | 0.169 | 0.045 | 0.103 | 0.882 | 0.718 |
| 3 | 0 | A6 | 176 | 176 | 0.128 | 0.118 | 0.331 | 0.070 | 0.320 | 0.846 | 0.654 |
| 3 | 1 | A6 | 179 | 115 | 0.026 | 0.013 | 0.075 | 0.007 | 0.040 | 0.957 | 0.834 |
| 3 | 2 | A6 | 177 | 124 | 0.061 | 0.031 | 0.411 | 0.016 | 0.399 | 0.827 | 0.695 |
| 3 | 9 | A6 | 266 | 180 | 0.083 | 0.052 | 0.178 | 0.026 | 0.113 | 0.909 | 0.746 |
| 4 | 0 | A6 | 197 | 136 | 0.036 | 0.018 | 0.413 | 0.009 | 0.375 | 0.890 | 0.741 |
| 4 | 1 | A6 | 194 | 194 | 0.377 | 0.358 | 0.447 | 0.237 | 0.428 | 0.793 | 0.602 |
| 4 | 2 | A6 | 203 | 203 | 0.036 | 0.058 | 0.327 | 0.065 | 0.316 | 0.888 | 0.735 |
| 4 | 9 | A6 | 297 | 215 | 0.082 | 0.062 | 0.210 | 0.032 | 0.173 | 0.881 | 0.700 |

Logit summaries, maxima, signed means, counts above 0.01 / 0.05, logit SDs and descriptive AUROCs are in `outputs/repeat0_targets.csv` and `repeat0_metrics.json`.

### 4.1 Ordinary per-instance summaries (repeat 0; 20 fold × partition rows per arm; 4,200 instances per arm)

| Arm | Instances changed | Median over rows of median \|Δp\| T=1 (range) | … \|Δsoft\| T=2 (range) | … \|Δsoft\| T=4 (range) | Instances with \|Δsoft\| > 0.05, T=2 / T=4 | Spearman ρ, median (range) |
|---|---|---|---|---|---|---|
| B2 | 2,892 / 4,200 | 0.055 (0–0.165) | 0.039 (0–0.168) | 0.021 (0–0.125) | 1,827 / 1,292 | 0.956 (0.856–0.992) |
| A6 | 3,696 / 4,200 | 0.082 (0–0.377) | 0.066 (0–0.358) | 0.044 (0–0.237) | 2,394 / 1,879 | 0.889 (0.786–0.998) |

**How the student transform changes the picture:**
- **Shrinkage at higher T.** The temperatures shrink the probability-scale differences, more at T = 4 than at T = 2, but do not remove them.
  - Where the reference logits are large (high-C blocks), the student-facing differences can exceed the T = 1 differences, because σ(t) saturates at T = 1.
- **Gradient shift.** The derived soft-term gradient shift α·T·|Δsoft| (median over rows of per-row medians) is:

  | Arm | (0.25, 2) | (0.5, 2) | (0.75, 2) | (0.5, 4) |
  |---|---|---|---|---|
  | B2 | 0.019 | 0.039 | 0.058 | 0.042 |
  | A6 | 0.033 | 0.066 | 0.099 | 0.088 |

  These are all the predefined configurations; none was selected. The historically selected per-seed configurations are in `cv_fold_outputs.json` (`hp`) and were not used here.
- **Descriptive AUROC of the target vectors.** v2 is lower than the reference in 18 / 20 B2 rows and 19 / 20 A6 rows: B2 −0.036 to +0.003, A6 −0.069 to +0.006.
  - Blocks fitted at different C are pooled, so this mixes scale and design effects. It is not a student metric.

### 4.2 Per-patient maximum changes (separate unit)

- **350 unique patients** carry targets in repeat 0. Each has **12** instances: 4 folds in which it is outer-train × 3 partition keys.
- The maximum is taken over all 12, so it grows with the number of instances. It is **not comparable** to the fold-0-only per-patient maxima (3 instances).

| Arm | Transform | Patients with any change | max > 0.05 | Median of per-patient max | p90 | Max |
|---|---|---|---|---|---|---|
| B2 | p, T = 1 | 350 | 350 | 0.247 | 0.378 | 0.618 |
| B2 | soft, T = 2 | 350 | 349 | 0.260 | 0.338 | 0.437 |
| B2 | soft, T = 4 | 350 | 340 | 0.224 | 0.307 | 0.389 |
| A6 | p, T = 1 | 350 | 350 | 0.384 | 0.503 | 0.772 |
| A6 | soft, T = 2 | 350 | 350 | 0.364 | 0.456 | 0.599 |
| A6 | soft, T = 4 | 350 | 350 | 0.307 | 0.427 | 0.473 |

## 5. B2w structural comparison (reference B2 logits; no fitting)

| Fold | Instances | W0 historical: recipient in donor fit (= site in fit) | W0 self / same-site | W1 within-block: in fit | W1 self / same-site | W1d derangement: in fit | W1d self / same-site |
|---|---|---|---|---|---|---|---|
| 0 | 852 | 560 | 7 / 113 | 0 | 21 / 310 | 0 | 0 / 300 |
| 1 | 792 | 525 | 9 / 107 | 0 | 21 / 287 | 0 | 0 / 308 |
| 2 | 867 | 571 | 5 / 121 | 0 | 29 / 325 | 0 | 0 / 331 |
| 3 | 798 | 521 | 7 / 64 | 0 | 33 / 214 | 0 | 0 / 204 |
| 4 | 891 | 591 | 8 / 104 | 0 | 34 / 313 | 0 | 0 / 315 |
| **Repeat 0** | **4,200** | **2,768 (65.9%)** | 36 / 509 | **0** | 138 / 1,449 | **0** | 0 / 1,458 |

**Agreement with earlier counts.** The totals equal the turn-3 index-only counts for repeat 0 (2,768 / 509 / 36; W1 1,449 / 138), now confirmed on fitted reference partitions and the reference logits.

**Unique patients** (of 350):

| Variant | ≥ 1 instance in the donor's fit | ≥ 1 same-site donor | ≥ 1 self-donor |
|---|---|---|---|
| W0 | **350** | 210 | 33 |
| W1 | 0 | 296 | 115 |
| W1d | 0 | 304 | 0 |

**Invariants:**
- AUROC(variant) = AUROC(reference) to **0.0** in all 20 (fold, partition) rows × 3 variants (expected invariant).
- W0 AUROC equals the saved historical `rna_w_xfit_auroc` to 0.0 in 20 / 20.
- Class is preserved in 100% of instances.

**Dependency removal vs numerical change** (kept separate):
- **Dependency removal.** Within-block donors remove recipient (and site) inclusion in the donor's generating fit: 2,768 → 0 instances, and 350 → 0 patients. They do this at the cost of about 2.8× more same-site donors, and W1 also adds self-donors.
- **Numerical change.** Paired differences W1 − W0 are, per row, the same size as W0 − reference:

  | Comparison | median \|Δp\| T=1 | T=2 | T=4 |
  |---|---|---|---|
  | W1 − W0 | 0.14–0.29 | 0.08–0.28 | 0.04–0.22 |
  | W0 − reference | 0.15–0.26 | 0.08–0.27 | 0.04–0.23 |

  These differences reflect **changed donor assignments** (a fresh within-class draw). They are **not** attributable to teacher-fit inclusion.
- **Labels.** No variant makes B2w independent of recipient labels: donors are always drawn from the recipient's class.

## 6. Limitations (retained)

1. **Selection exclusion and inner validation design change together.** The comparison also changes the training sizes and the selection set (A vs P). Target differences are **not** attributable to own-label exclusion alone, and this design has no arm that isolates it.
2. **Exclusion guarantees are conditional on the fixed historical partitions** (outer folds, inner partitions, teacher blocks), which were built by label-balanced site grouping.
3. **References are reconstructed, not recovered.** Matching saved C and AUROC in 40 / 40 units is corroboration of the historical selection decisions, not target-level identity.
4. **Upstream QC and development-set reuse.** The QC choices (10-patient tissue-threshold audit) and adaptive reuse of the development set across studies remain separate, unaddressed issues.
5. **Overlap.**
   - Folds, partitions and instances overlap. Each patient appears in 4 folds × 3 keys, and partitions within a fold share most patients.
   - Summaries are descriptive. There are no significance tests and no pooling of instances as independent observations.
6. **Same cohort.** This is the same development cohort, so it is not external validation.
7. **No student effect.** No student was trained, and target differences say nothing about student accuracy.

## 7. Assessment: do the fold-0 findings persist across repeat 0?

**Yes, descriptively, in all four new folds:**
- **Feasibility.** Recipient-block-excluded LOSO selection is feasible for every block of every fold (60 / 60 blocks per arm, 120 in total) without any fallback. Reference reconstruction matched the saved decisions exactly in every unit.
- **Selection sensitivity.** C changes in most blocks: B2 41 / 60, A6 52 / 60 (fold 0: 8 / 12 and 11 / 12).
  - Upper-edge selections at C = 10 occur in every fold except fold 1 for B2 (13 / 120 blocks in total; none at the lower edge).
  - Pooled selection tables are flat: many changes rest on AUROC margins below 0.005.
- **Target magnitude.** Targets change by a similar order of magnitude in every fold, and A6 changes more than B2. At the student-facing temperatures, the median per-row |Δsoft| is about 0.04 (B2) and 0.07 (A6) at T = 2, and smaller at T = 4.
  - Rank agreement remains moderately high: median ρ 0.96 (B2), 0.89 (A6).
  - Blocks where C did not change have identical targets.
- **B2w.** The fit-inclusion structure is reproduced in every fold (about 66% of instances, all 350 patients). The within-block alternatives remove it in every fold, with more same-site donors.

**What this does not establish:**
- These findings describe how the **teacher targets** depend on the selection procedure.
- They do **not** establish any change in student accuracy.
- They do **not** establish the causal effect of removing own-label influence alone. That effect is confounded with the change in validation design in every fold.

The extension stops here. No repeats beyond repeat 0 were run.

## 8. Artifacts

| Path | Content |
|---|---|
| `EXTENSION_PROTOCOL_v2.1.md`, `ext_config.json`, `ext_run.py`, `plan_counts.json`, `freeze.json` | frozen extension |
| `outputs/fold{1..4}/units/T1_k{key}_{arm}.{npz,json}` | reference targets, per-C cross-fit scores, all coefficients, preprocessing states, selection tables, gates, lineage |
| `outputs/fold{1..4}/units/V2_k{key}_{arm}.{npz,json}` | v2 targets, C_j, LOSO score tables, held-out site per row, LOSO coefficients (float32), preprocessing states, final model, fit-set hashes, final-vs-reference check |
| `outputs/fold{1..4}/preflight.json`, `partitions.npz`, `call_log.jsonl`, `worker_status.json`, `console.txt` | per-fold provenance |
| `outputs/repeat0_metrics.json` | all metrics, unit status, per-patient summaries, B2w structure, fold-0 reuse checks |
| `outputs/repeat0_selection.csv` (120 rows), `repeat0_targets.csv` (40), `repeat0_b2w.csv` (60), `repeat0_unit_status.csv` (80) | tables |
| `outputs/run_meta.json` | versions, threads, freeze verification, per-fold wall time and bytes, output hashes |

Exports use cohort positions and site pseudonyms only.
