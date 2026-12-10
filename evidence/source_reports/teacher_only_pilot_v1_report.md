# C1 teacher-only CPU pilot v1 (repeat 0 / outer fold 0): report

- **Date:** 2026-12-04.
- **Protocol:** `PILOT_PROTOCOL_v1.md`, frozen in `freeze.json` before any real-data fit. The freeze was verified at run start.
- **Outcome:**
  - The reconstructed reference **passed every gate**.
  - The strict (recipient-block-excluded) variant **stopped by protocol rule**: a required grouped inner split is infeasible.
  - **The run is incomplete.**
  - No alternative variant was interpreted, and the protocol was not changed.

## 1. What ran

| Phase | Status | Logistic fits (completed / planned) | Preprocessing fits (completed / planned) |
|---|---|---|---|
| T1: reconstructed reference (B2, A6 × keys 0, 1, 2, 9) | **complete**; all 8 units saved | 360 / 360 | 24 / 24 |
| T2: block-excluded selection | **stopped** in unit key 0 / B2, at block 1 (after block 0 finished) | 45 / 1,080 | 3 / 72 |
| T2 final fits | — (planned to be reused from T1) | 0 / 0 | — |
| B2w variants W0, W1, W1d, W2 (no fitting) | **not run**: the worker stops at the first protocol stop, before this phase | — | — |
| **Total** | | **405 / 1,440** | **27 / 96** |

- **Counting.** Counts come from `outputs/call_log.jsonl`. The 1,440 / 96 formula was verified against the implementation on synthetic data before the freeze: observed 1,440 / 96.
- **Partial work.** Block 0 of T2 unit key 0 / B2 completed, but units are saved only when the whole unit completes. Those 45 fits appear in the call log only. No T2 target was produced.
- **No other fits** were made: no students, no GPU, no other folds.

## 2. Structural properties checked

| Check | Result |
|---|---|
| Freeze: protocol, config, code, 6 frozen modules, 8 input files, saved reference | all SHA-256 match |
| Outer-test set regenerated = saved outer-test set (66 patients, 6 sites S19, S20, S22–S25); outer-train 284 | match |
| Teacher-block split kind | "site" for all 4 keys (no fallback) = saved |
| Numerical threads | 1. `threadpoolctl` reports OpenBLAS and OpenMP at 1 thread each. |
| T2 exclusion boundary | for the block that ran, A = P ∖ b_j was asserted patient- and site-disjoint from b_j, and every inner fit and validation set was asserted disjoint from b_j |
| **Strict inner split feasibility** (post-stop diagnostic, labels and sites only, no fitting) | **infeasible in 3 of 12 (key, block) cases.** See §4. |

## 3. Observed numerical results

### 3.1 Reconstructed reference targets (T1): gates

| Key | Arm | C saved = reproduced | Cross-fit AUROC (reproduced) | \|Δ AUROC\| vs saved | Edge flag = saved | Rebuilt-from-coefficients vs returned logits (max \|Δ\|) | Non-converged fits |
|---|---|---|---|---|---|---|---|
| 0 | B2 | 0.00316 ✓ | 0.783711 | **0.0** | ✓ | 0.0 | 0 / 45 |
| 0 | A6 | 0.00316 ✓ | 0.676160 | 0.0 | ✓ | 0.0 | 0 |
| 1 | B2 | 0.001 ✓ | 0.831225 | 0.0 | ✓ | 0.0 | 0 |
| 1 | A6 | 0.01 ✓ | 0.666667 | 0.0 | ✓ | 0.0 | 0 |
| 2 | B2 | 1 ✓ | 0.790331 | 0.0 | ✓ | 0.0 | 0 |
| 2 | A6 | 0.01 ✓ | 0.676407 | 0.0 | ✓ | 0.0 | 0 |
| 9 | B2 | 0.00316 ✓ | 0.799682 | 0.0 | ✓ | 0.0 | 0 |
| 9 | A6 | 0.00316 ✓ | 0.715670 | 0.0 | ✓ | 0.0 | 0 |

- **Strength of this evidence.** The selected C and the saved AUROC are reproduced exactly; the pre-set tolerance was 1e-6. This is **corroboration**: the historical procedure, run on today's hash-identified inputs, makes the same selection decision and the same rank statistic.
- **What it is not.** It is **not** proof that the historical soft targets are recovered. The original logits were not saved, so target-level identity is unverifiable.
- **What was saved** (`outputs/units/T1_*.npz`), labelled as **reconstructed reference targets**:
  - the logits;
  - per-C OOF scores;
  - all 45 coefficient vectors per unit;
  - preprocessing states;
  - fit-set hashes and site pseudonyms.

### 3.2 Selection comparison (T1 vs T2) and permutation comparison (W0 vs W1)

**Not available.** No T2 target vector was completed, and the B2w phase did not run. **No effect sizes are reported.**

For the same reason, the expected B2w AUROC invariance was not checked on real data. It was checked on synthetic data.

## 4. Why the strict variant stopped

The frozen T2 procedure needs a site-grouped 3-fold split of A = P ∖ b_j for every block j. Each fold must hold 20–47% of A's patients and keep its mutant fraction within ±0.20; these are the historical inner-split constraints. The protocol forbids a patient-level fallback.

Post-stop diagnostic (`outputs/diagnostics_strict_split.json`; added after the run, not in `run_meta.json` output hashes):

| Key | Excluded block | n(A) | Sites in A | Largest site share of A | Feasible at protocol seed | Exhaustive check: any feasible assignment |
|---|---|---|---|---|---|---|
| 0 | 0 | 118 | 12 | 0.31 | yes | yes |
| **0** | **1** | 136 | 11 | **0.50** | **no** | **none** |
| **0** | **2** | 132 | 7 | **0.52** | **no** | **none** |
| 1 | 0 | 155 | 8 | 0.44 | yes | yes |
| **1** | **1** | 141 | 10 | **0.48** | **no** | **none** |
| 1 | 2 | 108 | 14 | 0.34 | yes | (not enumerated) |
| 2 | 0, 1, 2 | 109–120 | 11–19 | 0.18–0.24 | yes | — |
| 9 | 0, 1, 2 | 151–211 | 13–22 | 0.25–0.33 | yes | — |

**Cause.**
- In 3 cases a single site holds more than 47% of A, so no grouped 3-fold assignment can satisfy the size constraint.
- This is **structural**: it follows from site sizes once a whole teacher block (about a third of the partition, and its sites) is removed.
- It does **not** depend on the seed.
- It affects inner partitions 0 and 1; the outer-train partition (key 9) and partition 2 are feasible.

**Implication.** Under the frozen rules, a fully grouped, block-excluded selection cannot be run for every teacher block of this fold. Any way forward changes the protocol, and each option changes what "strict" means. These options need your decision and were **not** tried:
1. **Relax the inner size constraint for T2.** For example, allow a 2-fold grouped split, or a larger maximum share, where a dominant site makes 3 folds infeasible.
2. **Group-aware leave-sites-out selection inside A.** The dominant site then forms its own fold.
3. **Report T2 only for the 9 feasible (key, block) cases.** This would be a partial comparison; both arms of a unit need all 3 blocks for a complete target vector, so complete vectors would exist only for keys 2 and 9.
4. **Run the B2w comparison (W0 vs W1, W1d) on the saved T1 logits.** It needs **no fitting** and does not depend on T2. It did not run only because the worker stops at the first protocol stop.

## 5. Reconstruction limitations

- **T1 matches history only at the level of saved decisions** (C, AUROC, edge, kind). The historical soft targets cannot be compared, because they were not saved.
- **Input identity.** It rests on today's SHA-256. No earlier hash exists for the RNA counts or WSI means (the v2 preflight covered only the tile and v1-OOF files), so identity with the v2 run's inputs is inferred from mtimes and from the exact reproduction above.
- **Thread count.** The historical thread count is unknown. Single-threaded fits here reproduced the saved AUROC exactly.
- **Partitions are historical and label-stratified.** Every strictness statement would be conditional on them.
- **The upstream QC-threshold dependency** (10-patient audit, 2 cohort patients) is unaffected and remains a separate limitation.
- **B2w within-block alternatives:** even when run, their donor choice uses the recipient's class label by design. They would not make B2w label-independent.

## 6. Measured runtime and cost of further work

| Item | Measured |
|---|---|
| Fitting-phase wall time (worker, including cohort load) | **8.4 s** (cap 1,800 s) |
| T1: 360 logistic fits | 4.5 s wall (B2 2.2 s, A6 2.3 s); mean 0.012 s per fit, max 0.62 s |
| `rna_fit` | about 0.07 s per call (T1: 12 calls, 0.84 s) |
| T2 (45 fits + 3 `rna_fit`) | 0.4 s |
| Output size | 7.9 MB (cap 200 MB) |

**Estimated cost at these rates** (projections, not measurements):
- full r0/f0 pilot (1,440 + 96 fits): about 25 s;
- repeat 0 (5 folds): about 2 min;
- all 25 folds: about 10 min.

**Runtime is not the constraint; protocol feasibility is.** Folds were not extended.

## 7. Artifacts

`outputs/` contains:
- `partitions.npz`
- `units/T1_k{0,1,2,9}_{B2,A6}.{npz,json}`
- `call_log.jsonl` (432 calls)
- `worker_status.json`, including data fingerprints and the stop record
- `run_meta.json`: versions, thread pools, pip-freeze hash, freeze verification, output hashes
- `metrics.json` and `metrics_selection.csv`: empty selection and permutation sections, plus the observed fit counts
- `console.txt`
- `diagnostics_strict_split.json` (post-stop)

All exports use cohort positions and site pseudonyms only.

## 8. Stop

The pilot is stopped as required. No further fitting, no protocol change, and no extension to other folds.
