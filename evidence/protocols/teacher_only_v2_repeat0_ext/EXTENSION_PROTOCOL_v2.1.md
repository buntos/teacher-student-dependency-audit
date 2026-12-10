# C1 teacher-only v2: repeat-0 extension, protocol v2.1 (frozen before any real-data fit)

- **Date:** 2026-12-06.
- **Authorisation:** user message of 2026-12-06 ("Continue C1 by completing repeat 0 under the existing teacher-only v2 design"). CPU teacher fitting is authorised for **outer folds 1–4 of repeat 0 only**.
- **Files:**
  - Executable: `ext_run.py`.
  - Configuration: `ext_config.json`.
  - Plan: `plan_counts.json`, computed from labels and sites only, with no features read and no fitting.
- **Freeze:** `freeze.json` holds the SHA-256 of:
  - this file, the config, the code and the plan;
  - the v2 protocol and the v1 and v2 freeze files;
  - the frozen modules and the inputs;
  - all 32 reused fold-0 unit files and their run metadata.
- **Parent protocol:** `../teacher_only_pilot_v2/PILOT_PROTOCOL_v2.md`. It and all v1, v2 and Track A artifacts are preserved unchanged and are read only.

## 1. What this extension is

- **Same cohort, not external validation.** It applies the frozen v2 design to the remaining four outer folds of repeat 0, within the **same 350-patient development cohort**. It is an extension, **not independent external validation**.
  - The folds overlap: each patient is in the outer-train set of 4 of the 5 folds.
  - Within a fold, partitions overlap.
- **Unchanged from v2:**
  - teacher arms B2 and A6;
  - C grid (GRID_T, 15 values; **not expanded**);
  - tie rule;
  - preprocessing (`rna_fit` / `zfit`) and feature definitions;
  - `logit_fit` settings;
  - historical outer partitions, inner partitions and teacher blocks (`site_folds` seeds 0 and 1000 + 10r + f; `split3` seed 3000 + k);
  - recipient-block-excluded LOSO selection with a pooled held-out AUROC criterion;
  - the final refit at C_j on A;
  - the reference reconstruction procedure (v1 T1).
- **No response to fold-0 results.** Nothing was changed in response to them. The 3 fold-0 B2 blocks that selected C = 10 (the upper edge) are a diagnostic; edge selections are recorded for every block, and the grid is not extended.
- **Procedure identity.** On synthetic data, the extension code reproduces the v1 T1 and v2 V2 fold-0 targets **bit for bit**: `t`, `oof_by_C` and C_j are identical in 8 / 8 units.

## 2. Per-fold procedure (folds 1, 2, 3, 4; each in its own worker process)

1. **Preflight (no fitting).** Any failure → the fold is recorded as infeasible (return code 6, zero fits), and the extension continues with the other folds. The checks are:
   - **Exclusion:** for every (key, block), the recipient block vs A, and both vs the outer-test set.
   - **Classes:**
     - A has both classes;
     - every LOSO training subset has both classes and n ≥ 20;
     - every T1 block-model fit set has both classes.
   - **Preprocessing support:** ≥ 2,048 genes pass the CPM filter in every training subset (label-free).
   - **Splits:** teacher blocks are site-grouped (kind "site").
   - **Outer-test set:** regenerated = saved historical.
   - **Fit counts:** the planned counts recomputed in the run equal `plan_counts.json`.
   - **Single-class held-out sites are kept**, since the criterion is pooled AUROC over A.
   - **No fallback:** sites are never omitted, there is no patient-level split, and no other fallback is used. An infeasible unit stays in the planned denominator.
2. **T1, reference reconstruction.** The frozen `teacher_xfit` and `lin_wsi_teacher_xfit` are called unchanged, with each fit recorded. The v1 gates apply:
   - split kind "site";
   - the C rebuilt from the recorded per-C table equals the returned C;
   - logits rebuilt from recorded coefficients equal the returned logits (atol 1e-8);
   - against the saved `cv_fold_outputs.json`: **C exactly equal**, cross-fit AUROC within **1e-6**, kind and edge equal.

   Any gate failure → stop that fold (return code 4). The fold's V2 is not run, and nothing from it is interpreted.
3. **V2, LOSO selection** (v2 §3, unchanged). The final model at C_j on A is checked against the T1 block-model scores at the same C (atol 1e-6). On failure → stop that fold (return code 7).
4. **Incremental saving.** Each unit is saved as it completes.

**Fold 0 is reused, not refitted.** The v1 T1 and v2 V2 units are used after these checks:
- file hashes equal their `run_meta` output hashes;
- the v1 reference passed;
- the v2 freeze was verified;
- all 24 v2 final refits matched v1.

## 3. Planned denominators (exact, from `plan_counts.json`)

| Fold | n outer-train | Σ sites over (key, block) | Logistic fits (T1 + LOSO + final) | Preprocessing fits | Single-class held-out sites (of LOSO folds per arm) |
|---|---|---|---|---|---|
| 1 | 264 | 144 | 360 + 4,320 + 24 = **4,704** | 24 + 288 + 24 = **336** | 48 / 144 |
| 2 | 289 | 156 | 360 + 4,680 + 24 = **5,064** | 24 + 312 + 24 = **360** | 54 / 156 |
| 3 | 266 | 174 | 360 + 5,220 + 24 = **5,604** | 24 + 348 + 24 = **396** | 54 / 174 |
| 4 | 297 | 156 | 360 + 4,680 + 24 = **5,064** | 24 + 312 + 24 = **360** | 48 / 156 |
| **Total** | | | **20,436** | **1,452** | |

- **Units:** 4 folds × (8 T1 + 8 V2) = **64 new units**. Fold 0 adds 16 reused units.
- **Feasibility:** all 48 (fold, key, block) cases are structurally feasible according to the plan.
- **Synthetic check:** observed counts equalled each fold's recomputed plan in all 5 folds.

## 4. Student-facing transformation (from frozen `cv_core.train_student`, L74–83, and `KD_AXIS`, L27)

- **Soft target:** `soft = sigmoid(float32(t) / T)`. There is **no clipping, normalisation or other transformation** of the teacher logits.
- **Predefined KD configurations** (shared by all distillation arms): (α, T) ∈ {(0.25, 2), (0.5, 2), (0.75, 2), (0.5, 4)}.
  - So **T ∈ {2, 4}**. Both are reported; neither is selected based on the observed differences.
- **Loss:** (1 − α)·BCE(z, y) + α·T²·BCE(z/T, soft), where z is the student logit.
  - The soft term's gradient with respect to z is α·T·(σ(z/T) − soft).
  - So a change Δsoft shifts that gradient by α·T·Δsoft, independent of z. This is reported as a derived quantity for each predefined (α, T).
- **Which teacher partitions are student-facing:**
  - teacher targets for keys 0–2 train the inner-fold students used for student hyperparameter selection;
  - key 9 trains the final outer-fold student.
- **Continuity:** T = 1 (plain probability) is also reported.

**No student is trained.** Target differences are not interpreted as student-performance differences.

## 5. B2w structural comparison (no fitting)

- **Inputs:** each fold's reconstructed reference B2 logits.
- **Permutations:**
  - W0: production lines `cv_core.py` L130–132, `RandomState(600000 + k)`;
  - W1 / W1d: `verify_b2w_independent.within_block`, `RandomState(610000 + k)`.
- **Reported:**
  - recipient and site inclusion in the donor's generating fit;
  - self-donors and same-site donors;
  - class preservation;
  - AUROC invariance, both against the reference (≤ 1e-12) and for W0 against the saved `rna_w_xfit_auroc` (≤ 1e-6);
  - paired target differences at T = 1, 2, 4.
- **Interpretation:** dependency removal (fit inclusion → 0) is reported separately from numerical differences, which are caused by changing donor assignments. Differences are not attributed to teacher-fit inclusion.

## 6. Metrics and summaries

**Per (fold, key, arm, block):**
- C reference and C_j, grid steps, edge flags with side;
- selection-score margins:
  - v2 best minus v2 AUROC at the reference C;
  - v2 best minus runner-up;
  - reference best minus runner-up;
- n(A), number of LOSO folds, and the final-refit check.

**Per (fold, key, arm), target instances:**
- |Δ logit|;
- |Δp| at T = 1;
- |Δsoft| at T = 2 and 4 (median, p90, max, mean, signed mean, counts > 0.01 and > 0.05);
- gradient shift α·T·|Δsoft| for each predefined (α, T);
- Spearman ρ and Kendall τ, which are unchanged by the monotone student transformation;
- descriptive logit SD and AUROC.

**Per unique patient:** the maximum |Δ| over all of that patient's instances in repeat 0 (up to 4 folds × 3 keys), at T = 1, 2, 4. Reported separately from the per-instance summaries.

**Status table:** completed, failed, infeasible and timed-out units against planned denominators.

**Descriptive only.**
- No significance tests.
- Folds, partitions and instances overlap and are not independent observations.

## 7. Resources and limits

- **Device and threads:** CPU only, one numerical thread. Thread variables are set before numpy loads, and `threadpoolctl` is recorded.
- **Time limits:**
  - a 1,800 s cap per new fold, covering reference reconstruction and LOSO;
  - a 7,200 s cap for the whole extension;
  - each fold's deadline = min(fold start + 1,800 s, extension start + 7,200 s);
  - the deadline is checked before every fit;
  - each worker is killed at its deadline + 5 s.
- **Timed-out folds:** a fold that times out keeps its completed units and is reported as partial. The next fold starts under the remaining total cap.
- **Disk:**
  - 200 MB per fold (fold 0 used 71 MB);
  - 1,000 MB in total;
  - if a fold exceeds its cap, the extension stops.
- **Scope:** no repeats 1–4, no students, no GPU, no sealed set, no embedding regeneration. The extension stops after repeat 0, however fast it runs.

## 8. Limitations carried forward

1. **Two changes at once.** Selection exclusion and inner-validation design (and training sizes) change together. Differences are not attributable to own-label exclusion alone.
2. **Conditional exclusion.** Exclusion guarantees are conditional on the fixed historical partitions, which were built with label-balanced site grouping.
3. **Reconstructed references.** References are reconstructed, not recovered historical logits. Matching C and AUROC is corroboration, not proof.
4. **Separate issues.** The upstream QC choices (10-patient threshold audit) and adaptive development-set reuse across studies are separate issues, unaffected here.
