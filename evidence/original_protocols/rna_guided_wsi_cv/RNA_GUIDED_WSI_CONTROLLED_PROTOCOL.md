# RNA-guided WSI controlled validation: frozen protocol v2 (2026-11-21)

**Status:** FROZEN before any evaluated fit.
- `cv_01_run.py` asserts the SHA-256 of this file, of `cv_core.py` and of itself.
- `cv_02_analysis.py` asserts the SHA of this file and of itself.
- Before the freeze, three things were run:
  - the preflight (`cv_00_preflight.json`, all PASS);
  - a read-only audit of the v1 outputs (`cv0_audit_v1.json`);
  - one timing benchmark (`--bench`: outer fold r0/f0, seed 0). Its predictions were discarded and never scored. It took 101 s per fold-seed, so the full run is estimated at about 1.9 h, with 0.99 GB VRAM and the GPU at 43 °C.

**Scope:**
- This is a controlled comparison of **established** regularisation and distillation baselines. No new method is implemented.
- **Prohibited:** WSI extraction, encoder fine-tuning, downloads, PFI analysis, the sealed test cohort, and any change to earlier frozen experiments.
- **Not external confirmation.** The new results use the **same development cohort and the same outer folds** as v1, whose positive result motivated this protocol. They are a controlled re-examination, not confirmation.

**Hyperparameter provenance.** No hyperparameter or model choice below was selected using v1 outer-fold performance. The new grids were set from:
- v1 *inner-CV* diagnostics (the epoch-10 lower-edge hits) and standard literature values:
  - label smoothing ε;
  - KD α/T;
  - the Tf-KD correct-class probability 0.8.

## 1. Data, folds, preprocessing (identical to v1)
- **Cohort and inputs:**
  - 350 TCGA-LUAD development patients; TP53 labels 170/180 (frozen);
  - frozen Virchow2 embeddings of 64 tiles per patient;
  - RNA raw counts (training-time only).
- **Outer CV:** 5 repeats × 5 TSS-grouped folds from `site_folds(tss, y, 5, seed=r)`, identical to v1.
- **Inner CV:** 3 site-grouped folds (seed 1000+10r+f) on outer-training patients.
- **Fitted on the training partition only** (inner-train sets for tuning, outer-train for the refit):
  - tile z-scoring;
  - the RNA pipeline;
  - all teachers.

## 2. Student and shared tuning budget
- **Student:** the same ABMIL in every arm. Linear(2560→128) → ReLU → Dropout → gated attention (128→64) → Linear(128→1).
  - AdamW, lr 5e-4, batch size 32.
  - Inference takes WSI embeddings only (`predict(net, X)`).
- **Shared axes for every arm:**
  - weight decay ∈ {1e-4, 1e-1};
  - epoch checkpoints ∈ {1, 2, 3, 5, 8, 12, 20, 30}.
  - These extend v1's grid downwards, because v1's lower edge (10 epochs) bound in 73% of A fits.
- **Arm-specific axis:** exactly **4 values** per arm, giving **64 configurations per arm, seed and fold**.
- **Selection:** the configuration with the best pooled inner out-of-fold AUROC.
  - Ties go to the smaller weight decay, then the earlier axis value, then fewer epochs.
  - The model is refitted on outer-train for the selected epochs.
  - No early stopping on any evaluated patient.
- **Seeds:** {0, 1, 2}, each tuned separately. Initialisation and mini-batch order are identical across arms for a given seed.

## 3. Arms

| Arm | Description | Arm-specific axis (4 values) | Teacher (cross-fitted inside each training partition, same `split3` seed 3000+key) |
|---|---|---|---|
| **A2** | Strongly tuned supervised ERM | dropout ∈ {0, 0.25, 0.5, 0.75} | none |
| **A3** | ERM + label smoothing, target y(1−ε)+ε/2 | ε ∈ {0.05, 0.10, 0.20, 0.30} | none |
| **A4** | Teacher-free KD (Yuan et al. 2020 Tf-KD_reg form): fixed class-conditional soft targets | (α, T) ∈ KD grid | constant logit ±log(4), i.e. p = 0.8 for the true class at T = 1; RNA-independent |
| **A5** | WSI-only self-distillation (born-again): same-architecture ABMIL ERM teacher | (α, T) ∈ KD grid | ABMIL ERM (dropout 0.25, wd 1e-4, seed 7000+key). Teacher epoch ∈ EP chosen by pooled cross-fit AUROC |
| **A6** | Linear WSI-teacher KD: modality-swap control of the RNA teacher | (α, T) ∈ KD grid | L2-logistic on z-scored mean-pooled V2; C ∈ logspace(−6, 1, 15) by cross-fit AUROC (pipeline identical to the RNA teacher) |
| **B2** | RNA-teacher KD | (α, T) ∈ KD grid | v1 RNA teacher (log-CPM HVG-2048 z-scored, L2-logistic, C by cross-fit) |
| **B2w** | **Within-class-shuffled RNA teacher** (molecular-specificity control) | (α, T) ∈ KD grid | B2's cross-fitted logits permuted among same-class patients of the partition (seed 600000+key). This keeps each class's soft-target distribution and label agreement, and breaks only the patient–RNA link |
| **R\*** | **Strongest pre-specified RNA-free student** (meta-arm) | union of A2–A6 (5× B2's budget) | For each fold and seed, the RNA-free arm with the highest best-inner-CV AUROC is chosen; ties follow the order A2, A3, A4, A5, A6. No outer data is used |

- **KD grid:** (α, T) ∈ {(0.25, 2), (0.5, 2), (0.75, 2), (0.5, 4)}.
- **KD loss:** (1−α)·BCE(y) + α·T²·BCE(z/T, σ(t/T)).
- All distillation arms (A4, A5, A6, B2, B2w) share the same grid and loss. This controls temperature and loss weighting.
- **Teacher capacity:** A6 and B2 teachers are the same model class (L2-logistic) with the same cross-fit and selection procedure; only the input modality differs. A5's teacher has the student's own capacity.

## 4. Estimands and decision rules
- **Point estimate:** pooled out-of-fold AUROC over 350 patients, averaged over 15 members (5 repeats × 3 seeds). This matches v1.
- **Primary contrast:** **Δ1 = B2 − R\***.
- **Molecular-specificity contrast (co-primary for Q2):** **Δ2 = B2 − B2w**.
- **Secondary:**
  - B2 − each of A2…A6;
  - B2w − R\*;
  - A5 − A2, A6 − A2, A3 − A2, A4 − A2;
  - B2 − v1 B and A2 − v1 A, descriptive only, on the same folds.
- **Conservative sensitivity:** B2 − max over {A2…A6, R\*} of the out-of-fold AUROC. This is a post-hoc maximum that is biased **against** B2, and it is labelled as such.
- **Uncertainty:**
  - **Primary:** TSS-cluster bootstrap, 2,000 resamples, seed 20261121. Paired, percentile 95% CI, conditional on the fitted models.
  - **Secondary:** a two-stage bootstrap (sites plus the 15 members resampled; seed 20261123) to include refit, seed and fold-assignment variability.
- **MPI = +0.02 AUROC.** The interpretation labels are as in v1:
  - MEANINGFUL_AND_SUPPORTED;
  - MEANINGFUL_POINT_NOT_SUPPORTED;
  - INCONCLUSIVE;
  - NO_MEANINGFUL_GAIN.
- **Aggregation robustness.** The v1 audit found that pooled AUROC inflates gaps between models with different cross-fold logit offsets. Each primary Δ is therefore also reported as:
  - fold-mean AUROC (mean over 75 site-held-out fold × seed evaluations);
  - fold-rank-pooled AUROC.
  - A primary conclusion that holds under pooled AUROC but not under fold-mean AUROC (Δ < MPI) is labelled **AGGREGATION-SENSITIVE**.
- **Answers:**
  - **Q1 (survives well-regularised RNA-free students):** YES if Δ1 is MEANINGFUL_AND_SUPPORTED and not aggregation-sensitive. PARTIAL if Δ1 > 0 with lower CI > 0 but Δ1 < MPI. Otherwise NO.
  - **Q2 (molecular information responsible):** YES if Δ2 is MEANINGFUL_AND_SUPPORTED **and** B2 − A6 has lower CI > 0. PARTIAL if Δ2's lower CI > 0 but Δ2 < MPI. Otherwise NO.
- **Secondary metrics:**
  - AUPRC;
  - balanced accuracy at p = 0.5;
  - Brier score;
  - calibration intercept and slope;
  - ECE (10 bins);
  - per-fold AUROC mean, SD and range;
  - seed SD;
  - per-site AUROC (sites with ≥ 5 per class);
  - selected hyperparameters and grid-edge hits;
  - R\* arm choices;
  - teacher cross-fit AUROCs.
- **Sensitivity analysis:** exclude the same 7 patients as v1 (`tp53_sensitivity_exclusions.json`), with bootstrap seed 20261122.
- **Cost:** seconds per arm (including teacher time), inference ms per patient, peak RSS and VRAM, GPU temperature. Thermal pause at ≥ 85 °C.

## 5. Stop rule
Write `RNA_GUIDED_WSI_CONTROLLED_VALIDATION.md` and stop. No new method, target, encoder or patch count.
