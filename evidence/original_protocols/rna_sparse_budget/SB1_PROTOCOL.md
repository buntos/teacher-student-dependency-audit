# SB-1: RNA-guided WSI-only learning under sparse tile budgets (exploratory protocol, 2026-11-22)

**Status:** FROZEN before any evaluated fit.
- `sb_01_run.py` asserts the SHA-256 of this file, of `sb_core.py` and of itself.
- `sb_02_analysis.py` asserts the SHA of this file and of itself.
- All SHAs are recorded in `sb_freeze.json`.
- **Before the freeze, only one thing was run:** a timing benchmark (`--bench`: outer fold r0/f0, seed/draw 0, all K). Its predictions were discarded and no metric was computed. It took 252 s per fold-seed, with peak VRAM 1.20 GB, peak RSS 1.26 GB and the GPU at 43 °C. The full run is estimated at about 5.1 h.

**Classification: exploratory.**
- It uses the **same development cohort and outer folds** as v1/v2, whose positive result motivated it.
- It is a controlled re-examination of budget dependence, not confirmation.
- **Prohibited:**
  - the sealed test cohort;
  - downloads or slides;
  - new datasets or encoders;
  - changes to the frozen v1/v2 files, which are imported read-only.

## 1. Data, folds, budgets
- **Cohort:** 350 TCGA-LUAD development patients; TP53 labels 170/180 (frozen).
- **Embeddings:** 64 stored Virchow2 tile embeddings per patient (`p_rep_v2_tiles.npz`, fp16).
  - The stored tiles are an approximately uniform random sample of QC-passing tissue: median candidate pool 25,713 tiles per slide; the 64 tiles are ≈ 0.25% of candidates.
- **RNA:** raw counts, training-time only.
- **Folds:**
  - Outer: 5 repeats × 5 TSS-grouped folds, `site_folds(tss, y, 5, seed=r)`, identical to v2.
  - Inner: 3 site-grouped folds, seed 1000 + 10r + f, identical to v2.
- **Budgets: K ∈ {8, 16, 32, 64} tiles per patient.**
  - **Sampling rule:** for draw d ∈ {0, 1, 2}, patient p's 64 tiles are permuted by `RandomState(int(sha256("sb1|p|d")[:8], 16))`. The K-bag is the first K tiles of that permutation.
  - Bags are nested (8 ⊂ 16 ⊂ 32 ⊂ 64). The run asserts this.
  - The **same K-bag** is used whenever patient p is in a training partition and when p is evaluated, for every arm.
  - Training and evaluation use the same K within each matched comparison.
  - Draw d is tied to training seed d, so seed variability and subset variability are confounded by design. They are reported jointly as "seed/draw" variability.
- **K = 64:** the bag is all 64 tiles, permuted. ABMIL is permutation-invariant, so K = 64 reproduces the v2 setting. This is a sanity check against v2's A2, A5, B2 and B2w; small differences can come from GPU non-determinism and float summation order.
- **Tile z-scoring:** fitted on training-partition tiles of the K-bags only.

## 2. Student, tuning budget (identical to v2)
- **Student:** the same ABMIL in every arm (Linear 2560→128, ReLU, Dropout, gated attention, linear head).
  - AdamW, lr 5e-4, batch size 32.
  - Inference sees WSI tile embeddings only.
- **Per arm, budget, fold and seed:** 64 configurations.
  - weight decay {1e-4, 1e-1} × epochs {1, 2, 3, 5, 8, 12, 20, 30} × 4 arm-specific values.
  - Chosen by best pooled inner out-of-fold AUROC; ties go to the smaller weight decay, then the earlier axis value, then fewer epochs.
  - Refit on outer-train for the selected epochs. No early stopping on evaluated patients.
- **Seeds:** {0, 1, 2}. Initialisation and mini-batch order are identical across arms for a given seed.

## 3. Arms (identical search budget per arm)

| Arm | Role | Axis (4 values) | Teacher (cross-fitted inside each training partition; same `split3` seed 3000 + key as v2) |
|---|---|---|---|
| **A2** | Strongly tuned supervised ERM (PI arm A) | dropout {0, 0.25, 0.5, 0.75} | none |
| **C** | RNA-free self-distillation control (PI arm C): born-again ABMIL teacher trained on the **same K-bags** | KD (α, T) grid | ABMIL ERM (dropout 0.25, wd 1e-4), teacher epoch chosen by cross-fit AUROC; v2's A5 procedure applied to K-bags |
| **B2** | Conventional RNA-teacher distillation (PI arm B) | KD grid | v1/v2 RNA teacher (log-CPM HVG-2048, L2-logistic, C by cross-fit), independent of K |
| B2w | Secondary: within-class-shuffled RNA teacher (molecular specificity) | KD grid | B2 logits permuted among same-class patients (seed 600000 + key) |
| A7 | Secondary, K < 64 only: **dense-WSI privileged teacher**. Teacher is the born-again ABMIL on all 64 tiles; the student sees K tiles in training and at inference. Controls for "any teacher that saw more evidence". | KD grid | As C, but on 64-tile bags (equals C at K = 64) |
| **R\*** | Strongest matched RNA-free student: per (K, fold, seed), whichever of {A2, C} has the higher best inner-CV AUROC; ties go to A2. Uses no outer data. | union of A2 and C (2× B2's budget; conservative against B2) | — |

- **KD grid:** (α, T) ∈ {(0.25, 2), (0.5, 2), (0.75, 2), (0.5, 4)}.
- **KD loss:** (1−α)·BCE(y) + α·T²·BCE(z/T, σ(t/T)).
- C, B2, B2w and A7 share this grid and loss exactly.

## 4. Estimands
- **Point estimate:** for arm g at budget K, the pooled out-of-fold AUROC over 350 patients, averaged over 15 members (5 repeats × 3 seeds/draws).
- **Primary quantity:** **Δ(K) = B2(K) − R\*(K)** for each K.
- **Primary interaction:** **I = Δ(8) − Δ(64)**. Also reported: the OLS slope of Δ(K) on log2 K (4 points), per bootstrap replicate.
- **Secondary contrasts at each K:**
  - B2 − A2;
  - B2 − C;
  - B2 − B2w;
  - B2 − A7 (K < 64);
  - A7 − C (K < 64);
  - C − A2.
- **Budget-loss curves:** L_g(K) = g(64) − g(K) for g ∈ {A2, C, R\*, B2}.
- **Uncertainty:**
  - **Primary:** TSS-cluster bootstrap, 2,000 resamples, seed 20261124. The same resampled patients are used for every arm and every K, so contrasts are paired across arms and budgets. The resampling unit is the TSS site: each resampled patient carries all 15 member predictions (repeat × seed/draw). Members enter only through the member-averaged AUROC and are never treated as independent observations. Intervals are percentile 95%, conditional on the fitted models.
  - **Secondary:** a two-stage bootstrap that resamples sites and the 15 members (seed 20261125), so that refit and seed/draw variability are included.
- **Aggregation robustness:** each primary Δ(K) and I is also reported as fold-mean AUROC, the mean over 75 site-held-out fold × seed evaluations.
- **Other metrics:**
  - AUPRC;
  - Brier score;
  - calibration intercept and slope;
  - ECE (10 bins);
  - per-fold AUROC SD;
  - seed/draw SD;
  - per-site AUROC SD (sites with ≥ 5 per class);
  - selected hyperparameters;
  - R\* choices;
  - teacher cross-fit AUROCs by K.

## 5. Pre-specified decision rules
**Thresholds:** MPI = +0.02 AUROC. Interpretation labels as in v2: MEANINGFUL_AND_SUPPORTED, MEANINGFUL_POINT_NOT_SUPPORTED, INCONCLUSIVE, NO_MEANINGFUL_GAIN.

**Three gates:**
- **G1, budget dependence:** I ≥ 0.02 with a bootstrap lower bound > 0, **and** the log2 K slope's upper bound < 0. Fold-mean I must also be ≥ 0.02; otherwise the result is labelled AGGREGATION-SENSITIVE and G1 fails.
- **G2, RNA specificity at small budgets:** at K* = the smallest K with Δ(K) ≥ 0.02 and lower bound > 0, B2 − A7 ≥ 0.02 with lower bound > 0, **and** B2 − B2w has lower bound > 0.
- **G3, a remaining limitation that ordinary distillation does not remove:** B2's own budget loss L_B2(8) = B2(64) − B2(8) ≥ 0.03 with lower bound > 0.
  - Meaning: the RNA-distilled student still degrades materially when evidence is sparse.

**Decision:**
- **GO** (develop one new mechanism) only if G1, G2 and G3 all hold.
- **Empirical finding, NO-GO for a method:**
  - G1 and G2 hold but G3 fails: ordinary distillation already captures the advantage; or
  - G1 holds but G2 fails: the advantage is a generic privileged-teacher effect.
- **NO-GO:** G1 fails, so there is no budget dependence.
- **Pareto check (descriptive):** whether B2 at some K < 64 matches or exceeds R\* at a larger K (within 0.005 AUROC point estimate, with the paired CI of the difference including 0). If so, the theoretical reduction in encoder calls is reported **separately** from measured speed.

## 6. Computation (Stage 2)
These are measured separately:
- embedding loading into GPU;
- bag gathering and normalisation (aggregation);
- RNA-teacher fitting;
- self- and dense-teacher fitting;
- student search and refit per arm and K;
- inference;
- peak GPU memory (`torch.cuda.max_memory_allocated`);
- peak RSS;
- total wall time.

**Encoder calls:** embeddings are cached, so **no end-to-end encoder saving is measured or claimed**. Theoretical reductions in image-encoder calls are reported as K / 64 (relative to the stored set) and K / 25,713 (relative to the median QC-passing candidate pool), clearly labelled theoretical.

## 7. Stop rule
Write `RNA_GUIDED_SPARSE_WSI_FEASIBILITY_RESULTS.md` with one GO / NO-GO decision, then stop. A mechanism is proposed only if GO.
