# C1 teacher-only CPU pilot: protocol v2, LOSO selection (frozen before any real-data fit)

- **Date:** 2026-12-06.
- **Authorisation:** user message of 2026-12-06 ("Continue C1 along two separate tracks"), Track B. Single fold: repeat 0 / outer fold 0.
- **Files:**
  - Executable: `pilot_v2_run.py`.
  - Configuration: `pilot_v2_config.json`.
  - Plan: `plan_counts.json`, computed from labels and sites only, with no features read and no fitting.
- **Freeze:** `freeze.json` holds the SHA-256 of:
  - this file, the config, the code and the plan;
  - the frozen modules and the inputs;
  - the v1 reference files used.

  The run refuses to start if any differs.
- **v1 is preserved unchanged** (`../teacher_only_pilot_v1/`): its protocol, partial outputs and stopped status are read only.
- **Track A** (`../b2w_reference_analysis_v1/`) is separate. This protocol does not depend on it.

## 0. Correction of the v1 interpretation

The v1 stop shows that **one specific inner validation design is infeasible**: a site-grouped 3-fold split of P ∖ b_j with each fold holding 20–47% of the patients. In 3 of 12 cases one site holds more than 47%.

It does **not** show that recipient-block-excluded selection is infeasible. A different inner validation scheme can keep the recipient block, and its sites, completely excluded. v2 uses leave-one-site-out (LOSO), which has no fold-size constraint.

## 1. Change from v1 (decided before fitting)

| Element | v1 (T2) | v2 |
|---|---|---|
| Inner validation inside A = P ∖ b_j | site-grouped 3-fold, sizes 20–47%, prevalence ±0.20, seed 200000 + 10k + j | **leave-one-site-out**: one fold per site of A, deterministic site order, no seed |
| Selection criterion | pooled inner cross-fit AUROC, historical tie rule | unchanged: **pooled** held-out AUROC over all of A, historical tie rule |
| Final model | reused from T1 (block model at C_j) | **refitted** (preprocessing + logistic at C_j on all of A). Its equality with the v1 T1 block model at the same C is a compatibility gate. |
| Applied to | all blocks, both arms | unchanged: **all 12 (key, block) cases and both B2 and A6**, not only the 3 that failed in v1 |
| Reference | T1, computed in the same run | v1 T1 units, reused after compatibility checks (§4) |
| B2w permutation phase | inside the run | moved to the separate Track A |

Everything else is fixed and unchanged:
- outer partitions, inner partitions and teacher blocks (historical);
- features, preprocessing definitions and the C grid;
- `logit_fit` settings (L2, lbfgs, max_iter 5000);
- the tie rule.

## 2. Interpretation boundaries (fixed in advance)

1. **Exclusion is conditional on the fixed partitions.** The outer folds, inner partitions and teacher blocks are historical and were built by prevalence-balanced site grouping, which reads labels. v2 excludes the recipient block's patients and sites from every learned step **given** those partitions.
2. **Two things change at once.** The v1 reference → v2 comparison changes:
   - the recipient-label exclusion property (pooled selection over P → selection on A only);
   - the inner validation design and training sizes:
     - v1 selection: cross-fit with 3 block models, each trained on about 2/3 of P;
     - v2 selection: LOSO fits trained on A minus one site.

   Target differences are therefore **not attributable solely** to removing own-label influence.
3. **Reconstructed, not recovered.** Reference targets are **reconstructed reference targets** (v1 T1). Matching the historical C and AUROC does not prove target-level identity with the historical run.
4. **Units.**
   - Target instances (patient × key) are reported separately from unique patients.
   - Repeated instances are not independent observations. No inference is made.
   - No student-performance effect is inferred.
5. **Upstream QC.** The QC-threshold dependency (10-patient audit) is a separate limitation and is unaffected.

## 3. Procedure (for every key ∈ {0, 1, 2, 9}, arm ∈ {B2, A6}, recipient block j ∈ {0, 1, 2})

1. **Remove the recipient block.** A = P ∖ b_j.
   - Assert that A and b_j are patient-disjoint and site-disjoint, and that both are disjoint from the outer-test set.
   - b_j enters no learned step that follows.
2. **Hold out one site at a time.** For each site s of A, in sorted site-code order:
   - training set A ∖ s, held-out set A ∩ s;
   - assert no overlap with b_j, and that site s is absent from the training set.
3. **Fit on the training sites only.**
   - Preprocessing: B2 uses `rna_fit` (CPM filter, HVG-2048, z-score); A6 uses `zfit`.
   - Then 15 L2-logistic fits (`logit_fit`, GRID_T), each predicting the held-out site.
4. **Pool the held-out predictions** over all sites of A, for each C.
5. **Select C_j** by pooled held-out AUROC over A, using the historical tie rule: the first C exceeding the running best by more than 1e-12.
   - A single-class held-out site is kept. The criterion is pooled, not a mean of per-site AUROCs.
6. **Final fit.** Fit preprocessing and the logistic model at C_j on all of A, then predict b_j. These are the v2 targets for b_j.

## 4. Preflight (no fitting; any failure → stop with diagnosis, return code 6, zero fits)

**Exclusion and splits:**
- Patient and site exclusion at every stage, for every (key, block): A vs b_j, A and b_j vs the outer-test set.
- A has ≥ 2 sites, and A has both classes (the pooled selection labels).
- Every LOSO training subset A ∖ s has both classes and n ≥ 20.

**Preprocessing support:**
- B2: every training subset, including the final A, has ≥ 2,048 genes passing the CPM filter.
  - This is computed label-free with the `rna_fit` filter expression and then discarded.
- A6: `zfit` needs n ≥ 2, which is covered by n ≥ 20.

**Fit counts:** the exact planned counts, recomputed in the run, must equal `plan_counts.json` and the config.

**Outer-test set:** regenerated = saved historical outer-test set.

**v1 references:** for each of the 8 T1 units:
- the npz and json exist;
- their SHA-256 equals v1 `run_meta.json` output hashes;
- `gates.pass` is true;
- P and blocks equal the regenerated ones;
- `oof_by_C` has shape (15, |P|);
- t equals `oof_by_C` at the selected C;
- block fit sets match v1 lineage hashes.

**No fallback.** If anything fails, Track B stops. Sites are never silently omitted, there is no patient-level split, and no other fallback is used.

**Plan from labels and sites only** (`plan_counts.json`): all 12 (key, block) cases are structurally feasible.

| Key | Block | n(A) | Sites in A (= LOSO folds) | Single-class held-out sites | LOSO training n |
|---|---|---|---|---|---|
| 0 | 0 | 118 | 12 | 4 | 81–117 |
| 0 | 1 | 136 | 11 | 4 | 68–135 |
| 0 | 2 | 132 | 7 | 2 | 64–131 |
| 1 | 0 | 155 | 8 | 2 | 87–154 |
| 1 | 1 | 141 | 10 | 5 | 73–140 |
| 1 | 2 | 108 | 14 | 7 | 71–107 |
| 2 | 0 | 109 | 16 | 6 | 83–108 |
| 2 | 1 | 120 | 19 | 7 | 99–119 |
| 2 | 2 | 117 | 11 | 3 | 91–116 |
| 9 | 0 | 211 | 19 | 6 | 143–210 |
| 9 | 1 | 151 | 13 | 5 | 114–150 |
| 9 | 2 | 206 | 22 | 9 | 138–205 |

## 5. Fit counts (exact; planned before fitting)

| Phase | Logistic fits | Preprocessing fits | Formula |
|---|---|---|---|
| LOSO selection | 4,860 | 324 (162 `rna_fit` + 162 `zfit`) | 2 arms × Σ_(key,block) n_sites(A) (= 162) × 15 C; preprocessing 2 × 162 |
| Final fits | 24 | 24 (12 + 12) | 2 arms × 12 (key, block) |
| **Total** | **4,884** | **348** | |

- **Synthetic check before the freeze.** The synthetic data has different partitions, so its plan is 4,164 / 300. The synthetic run observed exactly 4,164 / 300 (LOSO 4,140 + final 24; preprocessing 138 + 138 + 24).
- **Stop-path check.** A forced preflight failure returned code 6 with 0 fits.
- **Real run.** Fits are counted from `outputs/call_log.jsonl`.

## 6. Gates and tolerances

| Gate | Rule |
|---|---|
| Freeze | every SHA-256 in `freeze.json` matches |
| Preflight | §4, all pass |
| Final refit vs v1 T1 block model at the same C (same fit set A, same preprocessing definition) | max \|Δ logit\| ≤ 1e-6. On failure: save the partial unit, stop (return code 7), and make no comparison. |

## 7. Metrics (v2 targets vs v1 reconstructed reference, per arm × partition key)

**Selection:**
- C_reference vs C_j for each block;
- the number of blocks where C changed, and the grid steps;
- the number of instances whose target changed.

**Target differences:**
- logit differences: median, p90 and max of |Δ|, plus the signed mean;
- probability differences σ(t/T) for T = 1, 2, 4: median, p90, max and mean of |Δ|, the signed mean, and counts of |Δ| > 0.01 and > 0.05.

**Rank agreement:** Spearman ρ and Kendall τ over the target vector, plus within-block Spearman.

**Descriptive only:** AUROC, Brier score and logit SD of each target vector.

**Selection design:** n(A), the number of LOSO folds and training sizes vs v1 cross-fit training sizes, single-class held-out sites, selection AUROC, and the edge flag.

**Unique patients:** for each patient, the maximum |Δp| (T = 1) over that patient's instances.

## 8. Resources

- **Device and threads:** CPU only, one numerical thread. Thread variables are set before numpy loads, and `threadpoolctl` is recorded.
- **Time limit:** a hard 1,800 s fitting cap.
  - The deadline is checked before every fit and every preprocessing fit.
  - The supervisor kills the worker at cap + 5 s.
- **Partial runs:** units are saved as each (key, arm) completes. A partial run is reported as partial, with no protocol change.
- **Disk:** cap 200 MB.
- **Scope:** no other folds, no students, no GPU, no sealed set. The pilot stops after this fold whatever the runtime.

## 9. Artifacts (`outputs/`)

| File | Content |
|---|---|
| `preflight.json` | every preflight result, the LOSO structure, v1 compatibility, data fingerprints |
| `partitions.npz` | outer test/train, inner labels, P_key, blocks |
| `units/V2_k{key}_{arm}.npz` | per block: P, fb, v2 targets, C_j, A, LOSO held-out scores (15 × \|A\|), held-out site pseudonym per row, LOSO coefficients (float32), intercepts, n_iter, preprocessing states per held-out site, final preprocessing state, final coefficients |
| `units/V2_k{key}_{arm}.json` | per block: selection tables, C_j, LOSO fold sizes, site pseudonyms, fit-set hashes, final-vs-v1 check |
| `call_log.jsonl` | one line per fit |
| `worker_status.json` | phase, counts, fingerprints |
| `run_meta.json` | versions, thread pools, freeze verification, wall time, output size and hashes |
| `metrics.json`, `metrics_comparison.csv` | §7 metrics |
| `console.txt` | stdout and stderr |

Exports contain cohort positions and site pseudonyms only.
