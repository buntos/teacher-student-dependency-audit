# C1 fixed-prediction selection diagnostic: spec v1 (frozen before results are computed)

- **Date:** 2026-12-06.
- **Authorisation:** user message of 2026-12-06 ("Continue C1 with a no-refitting diagnostic…").
- **Files:**
  - Executable: `diag_run.py`.
  - Configuration: `diag_config.json`.
  - Freeze: `freeze.json` (spec, config, code, frozen modules, inputs, every unit file used, and their run metadata). The run refuses to start on any mismatch.
- **No fitting:** no model, preprocessing or selection candidate is fitted. The only computations are:
  - inference (matrix products of saved coefficients with features transformed by saved preprocessing states);
  - AUROC tables over saved predictions.
- **Read only:** all v1, v2, Track A and repeat-0 extension artifacts.

## 1. Feasibility: where candidate-level OOF predictions exist

| Source | Contains candidate-level teacher OOF predictions for every C? |
|---|---|
| Historical v2 run (`results/.../rna_guided_wsi_cv/`) | **No.** `cv_fold_outputs.json` holds the selected C, cross-fit AUROC, kind and edge per (fold, key, arm). `cv_oof.npz` holds **student** outer-test predictions. No per-C teacher predictions, candidate models or preprocessing states were saved. **Missing: historical candidate OOF predictions for all 40 (fold, key, arm) units.** |
| Reconstructed reference units (`teacher_only_pilot_v1/outputs/units/T1_*` for fold 0; `teacher_only_v2_repeat0_ext/outputs/fold{1..4}/units/T1_*`) | **Yes, for 40 / 40 units:** `oof_by_C` (15 × \|P\|); all 45 candidate coefficient vectors and intercepts (15 C × 3 block models); fitted preprocessing state per block model; P and teacher blocks; lineage hashes. |

**Consequence.**
- The diagnostic is feasible, but only on **reconstructed** candidate artifacts.
- These were produced by re-running the frozen historical procedure, which matched the saved C and AUROC in 40 / 40 units. They are not historical-run artifacts.
- Aggregate AUROC tables are not used to reconstruct anything.

## 2. Compatibility checks (per unit; a failure excludes the unit, which stays in the denominator)

1. **Hashes:** the SHA-256 of each T1 (and V2, for the comparison) unit file equals its run's `run_meta.json` output hash.
2. **Reference integrity:** T1 `gates.pass` is true; `oof_by_C` has shape (15, |P|); `t` equals `oof_by_C[C_index]`.
3. **Alignment:** P and blocks equal those regenerated with the frozen generators and seeds; block fit sets hash to lineage `fit_sha1`; V2 P and blocks equal T1 P and blocks.
4. **Coverage:** all 15 C × 3 block models are present (coefficients, intercepts, preprocessing state for each block), and `oof_by_C` is finite everywhere.
5. **Regeneration by inference.** For every C and block j, `prep_apply(saved state_j, X[P ∩ b_j]) @ coef[C, j] + intercept[C, j]` must equal `oof_by_C[C, b_j]` (atol 1e-8).
   - This confirms that the saved predictions are the outputs of the saved complete candidate models.
   - Nothing is fitted.

## 3. Diagnostic definition

For each fold f ∈ {0, …, 4} (repeat 0), key ∈ {0, 1, 2, 9}, arm ∈ {B2, A6} and recipient block j ∈ {0, 1, 2}:

**Fixed inputs:**
- candidate OOF matrix O = `oof_by_C` (15 × |P|);
- labels y_P;
- blocks fb;
- the C grid (GRID_T).

**Reference selection** (historical): c_ref = first_max over C of AUROC(y_P, O[C, :]), using the historical tie rule (first C exceeding the running best by more than 1e-12). This equals the saved/reproduced C.

**Diagnostic selection:**
- c_diag(j) = first_max over C of AUROC(y_P[fb ≠ j], O[C, fb ≠ j]): the same predictions, with the recipient block's scoring rows omitted, and the same tie rule.
- **Feasibility:** the scoring labels y_P[fb ≠ j] must contain both classes. Otherwise the block is recorded as infeasible, with no substitute.

**Diagnostic target** for b_j: O[c_diag(j), fb = j]. This is the prediction of the historical-procedure block-j candidate model at c_diag(j). That model was fitted on P ∖ b_j, so it excluded b_j during fitting.

**Not altered:** candidate training data, fitted preprocessing, predictions, validation assignments and partitions.

## 4. What this diagnostic does and does not remove

- **Removed:** only the recipient block's **explicit** rows in the selection score.
- **Retained (indirect dependencies):**
  - O[C, fb ≠ j] are predictions from block models fitted on P ∖ b_k (k ≠ j), and those fit sets **include b_j** (patients, sites and labels).
  - The recipient block's labels therefore still influence the scores used to choose c_diag(j).
- **Not claimed:** this is **not** strict cross-fitting and **not** an isolated or causal estimate of total own-label influence.
- **Conditional:** it is also conditional on the fixed historical partitions (label-balanced site grouping).

## 5. Metrics

**Per (fold, key, arm, block):**
- c_ref, c_diag, and c_loso (from the V2 units);
- whether C changed, grid steps, edge flags with side;
- n scoring rows and positives.

**Margins:**
- **diagnostic margin over the reference C:** AUROC_diag(c_diag) − AUROC_diag(c_ref), on the diagnostic table;
- **runner-up margins:** diagnostic best − runner-up, and reference best − runner-up.

**Agreement:** c_diag = c_loso.

**Per (fold, key, arm), target instances (all 3 blocks):**
- diagnostic vs reference: |Δsoft| at **T = 2 and T = 4** (σ(float32(t)/T), the frozen student transform; KD axis T ∈ {2, 4}), with T = 1 supplementary;
- for each: median, p90, max, mean |Δ|, signed mean, and counts above 0.01 / 0.05;
- Spearman ρ and Kendall τ;
- number of instances changed;
- **descriptive** comparison with LOSO: the same statistics for LOSO vs reference (recomputed from saved units), and diagnostic vs LOSO.
  - Both use the same candidate block models: the V2 final refit equals the T1 block model at the same C exactly. Diagnostic vs LOSO targets therefore differ only where c_diag ≠ c_loso.

**Unique patients:** per arm and transform, the maximum |Δ| over each patient's 12 instances (4 folds × 3 keys). Reported separately from instance summaries.

**Units:** 40 (fold, key, arm) units = 120 block-units planned. Completed, excluded and infeasible counts are reported against these denominators.

**Interpretation rules:**
- **Descriptive only:** no significance tests.
- **No decomposition:** the two comparisons are **not** subtracted to form a causal decomposition. "LOSO minus diagnostic" is not interpreted as a design effect, nor "diagnostic minus reference" as an own-label effect.
