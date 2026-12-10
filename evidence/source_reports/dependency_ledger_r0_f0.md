# C1 dependency ledger, repeat 0 / outer fold 0 (v2 controlled pipeline, with SB-1 differences)

- **Date:** 2026-12-04.
- **Machine-readable ledger:** `dependency_ledger_r0_f0.json`.
- **Built by:** `build_ledger_r0_f0.py`.
- **Synthetic validation of the checking mechanism:** `synthetic_dependency_checks.py` → `verification_results.json`.

> **Status of this ledger: RECONSTRUCTED, not recorded.**
> - The original v2 / SB-1 runs saved no patient-level lineage.
> - Patient and site sets were re-derived by re-running the deterministic fold generators on the frozen cohort: `site_folds`, `split3` and the B2w permutation. That is computation only; no model was fitted or refitted.
> - What each operation reads is **declared from the frozen code**, cited by path and line, and was not observed during the run.
> - Saved artifacts corroborate where they exist: test indices, selected teacher C/epoch, student hyperparameters, inner scores and fold predictions. The `status` field of each operation says which evidence applies.
> - **Pseudonyms:** `P001…P350` are positions in the sorted frozen cohort; `S01…S33` are positions in the sorted list of tissue-source-site (TSS) codes. No real identifiers are exported.

**Status values used in the ledger** (count of the 272 operations):

| Status | Meaning | Count |
|---|---|---|
| `saved` | A saved artifact records the result | 34 |
| `saved+rederived` | Saved and also matched by the generator | 1 |
| `code-derived` | Set or lineage follows from the code; no artifact records it | 79 |
| `unknown-values` | The lineage is code-derived, but the produced values (logits, weights, scores) were never saved | 157 |
| `inferred-from-timestamps` | Only file dates support it | 1 |

---

## 1. Reassessment of `audit_c1.md`

The audit's conclusions are separated into three questions, which were partly merged before.

| Question | Revised conclusion | Basis |
|---|---|---|
| **(i) Outer-test isolation within each run** | **Holds for r0/f0** (check A passes within the run). Outer-test labels and RNA enter no fit, preprocessing fit, selection or target. Outer-test WSI features enter only the per-patient prediction. The only use of outer-test labels is the prevalence-balanced fold assignment, which defines evaluation membership. | Code-derived ledger + saved test indices; §3A |
| **(ii) Compliance with the declared teacher cross-fitting protocol** | **The code implements the declared recipe.** The protocol says targets are cross-fitted inside each training partition with C/epoch "chosen by cross-fit", and B2w permutes the cross-fitted logits. **The declared recipe is not strict cross-fitting**, and it delivers different guarantees per arm (§3B, §3C). | Ledger checks B and C |
| **(iii) Adaptive reuse of outer-test results across studies** | Several design decisions of v1 → v2 → SB-1 were **documented** as responses to earlier outer-fold results; a few are inferences only (§1.2). Reusing identical folds is itself appropriate for paired comparisons and is not evaluation leakage. | Project documents, cited |

### 1.1 Corrections to `audit_c1.md`

1. **D1 ("minor", "affects all teacher arms equally") is withdrawn.**
   - A shared selection rule does not establish equal effects.
   - The arms reach their soft targets through **different pathways**:
     - **A4:** the target is a deterministic function of the recipient's own label (±log 4).
     - **B2w:** the recipient's label chooses the class pool. In addition, the teacher that generated the target was fitted on the recipient itself in 560/852 r0/f0 targets.
     - **B2, A6:** C is chosen from a 15-value grid by pooled cross-fit AUROC that includes the recipient's own score and label.
     - **A5:** the epoch is chosen from 8 checkpoints the same way, for a different model class.
   - The **size** of own-label influence on real targets is **unknown**: no teacher logits were saved.
   - In the synthetic v2 analogue, B2 and A6 share an identical selection rule. A single recipient-label flip changed **0/30** B2 targets and **1/30** A6 targets. That is the same rule with different empirical sensitivity. This is synthetic evidence about the mechanism, not about the real arms.
2. **"A patient's own target comes from teacher models that excluded that patient's entire site"** (`audit_c1.md` §2.4) is **false for B2w**:
   - for 560 of 852 B2w targets in r0/f0, the generating teacher was fitted on the recipient and its site;
   - it is true for B2, A6 and A5 (0/852 each).
3. **"The code follows the stated protocol" needs the distinction above.**
   - Fit-level exclusion (check B) holds for B2, A6 and A5. It does not hold for B2w; A4 has no fitted teacher.
   - Strict recipient-label independence (check C) fails for **every** teacher arm.
4. **D5 is refined in §1.2.** Documented decisions are separated from timestamp inferences. Fold reuse is not, by itself, counted as a problem.

### 1.2 Which decisions were informed by earlier outer-test results

"Outer-test results" here means out-of-fold predictions or contrasts computed on the outer folds that the next study reused.

| # | Decision (study) | Earlier outer-fold information | Evidence | Classification |
|---|---|---|---|---|
| 1 | Run the RNA-guided pilot on the **same TP53 cohort, target and folds** (v1) | TP53 pilot primary result D−C = −0.007, plus post-hoc fusion analyses of TP53 OOF predictions | `ONCOLOGY_NEXT_METHOD_DECISION.md` L16, L36–37, L45–82 | **Documented** |
| 2 | Run a confirmatory v2 at all | v1 B−A = +0.038 | `RNA_GUIDED_WSI_BASELINE_RESULTS.md` §4 item 2 (L156–161); v2 protocol "whose positive result motivated this protocol" | **Documented** |
| 3 | Add label-smoothing / constant-soft-target controls (A3, A4) | v1 Bs−A = −0.042 (shuffled control not neutral) | v1 results L138 and L156–159 | **Documented** |
| 4 | Replace the full RNA shuffle by a **within-class** shuffle (B2w) | v1 Bs non-neutral | v1 results L138 states the problem; the v2 protocol does not cite it as the reason | **Inferred from content** (not from timestamps) |
| 5 | Extend the epoch grid below 10 (v2) | v1 inner-CV edge hits (inner), **and** A's calibration slope 0.17 on outer OOF | v1 results L133–136 cite both; the v2 protocol cites only the inner edge hits | **Documented**; the motivation mixes inner and outer information |
| 6 | Strengthen the comparator: R\* meta-arm, A2 with tuned dropout | "Comparator under-regularised": A logit SD and calibration from outer OOF; edge hits from inner CV | `RNA_GUIDED_WSI_CONTROLLED_VALIDATION.md` §1 table, "Weakness → addressed in v2" | **Documented** |
| 7 | Aggregation-robustness rule (fold-mean AUROC; AGGREGATION-SENSITIVE label) | `cv0_audit_v1.json`: pooled vs fold-mean B−A on v1 outer OOF | v2 protocol §4 ("The v1 audit found…"); the protocol lists the audit as run before the freeze | **Documented** |
| 8 | Tune KD α, T (v2) | None needed: v1 had fixed them | v1 results L159 | Documented; **not** outer-derived |
| 9 | KD grid includes (0.5, 2), v1's setting | v1 B result | v2 protocol attributes the grid to literature values | **Inference only** (overlap noted, motive not documented) |
| 10 | SB-1 hypothesis "B2's gain grows as the tile budget shrinks" | `nm0` post-hoc analysis of v2 OOF predictions (coverage tertiles Δ +0.009/+0.020/+0.020) | `RNA_GUIDED_NOVEL_METHOD_DESIGN.md` L60–79; SB-1 protocol "same … outer folds as v1/v2, whose positive result motivated it" | **Documented** |
| 11 | SB-1 gate thresholds (for example G3 ≥ 0.03) and the A7 dense-teacher control | No source recorded | Only file order: SB-1 frozen 2026-11-22 15:34, after v2 results, `nm0`/`nm1` and the MAMA-MIA closure | **Timestamp inference only**; cannot be attributed |
| 12 | MPI = 0.02; TSS-cluster bootstrap | Fixed in the TP53 / v1 protocols before their results | Frozen protocol SHAs | **Not** outer-informed |

**What this means.**
- Within each run, the outer test is isolated (check A).
- Across the sequence, the questions, comparators and estimands of v2 and SB-1 were partly chosen after seeing outer-fold results on those same folds.
- Their CIs do not account for that choice. Both protocols say so ("not external confirmation"). They remain valid **paired** comparisons on fixed folds, but they are not independent tests of hypotheses formed on those folds.

---

## 2. Ledger summary, r0/f0

### 2.1 Partitions (re-derived; outer-test indices also saved)

| Set | Patients | Sites | Defined by |
|---|---|---|---|
| cohort | 350 (170 mutant) | 33 | `load_cohort` (frozen ID file SHA `f87c3d…`) |
| outer_test | 66 (34 mutant) | 6 | `site_folds(tss, y, 5, seed=0)` fold 0. Saved `te` equals the generator. No site is shared with outer_train. |
| outer_train = P9 | 284 | 27 | complement |
| inner_train_j / inner_val_j | 193/91, 202/82, 173/111 | 15/12, 16/11, 23/4 | `site_folds(…, 3, seed=1000)` on outer_train |
| teacher blocks P{key}\_block{j} | e.g. P9: 73/133/78 | 8/14/5 | `split3(y_P, tss_P, 3000+key)`; site-grouped (saved split kind "site"); prevalence-balanced |

Full membership lists (pseudonymous) and site lists are under `sets` in the JSON.

### 2.2 Operations

There are 272 operations in total; the JSON lists each one with parents, sets and status. The table below aggregates over blocks and arms. "Labels influencing" is the transitive set of patients whose labels reach the operation, **excluding** the partition-assignment pathways. **Including** them, every in-run operation is influenced by the labels of all 350 cohort patients, through the prevalence-balanced outer assignment `R:outer`; the JSON gives both columns.

| Operation (ID pattern) | Type | Code | Fits / selects on | Labels influencing (excl. partition pathways) | Applied to | Status |
|---|---|---|---|---|---|---|
| `U:stage28_split` | membership | `scripts/28…` L310–318 | — (no TP53 label) | — | cohort | saved (SHA) |
| `U:qc_threshold_choice` | upstream selection (image QC) | `scripts/18…` L51, 71 | 2 cohort patients' slides, 0 in r0/f0 outer test | — | all tiles | inferred from timestamps |
| `U:tile_sampling` → `U:virchow2_tiles` → `U:virchow2_mean` | per-patient | `prep_04_extract.py` L1–10 | — (frozen external encoder) | — | each patient | saved (SHA); encoder pre-training data unknown |
| `U:rna_universe` | per-patient | `scripts/33…` L429–436, 784 | — (annotation rule) | — | each patient | saved (SHA) |
| `U:stage33_hvg_fit` | preprocess fit | `scripts/33…` L510–534 | 263 cohort patients (47 in r0/f0 outer test) | — | **not consumed by C1** | code-derived |
| `U:labels` | label definition | `tp53_common.py` L50–65 | — | own label | each patient | saved (source SHA) |
| `R:outer` | membership | `cv_01_run.py` L88–92 | — | direct read: all 350 (prevalence balance) | cohort | saved + re-derived |
| `R:inner` | membership | `cv_01_run.py` L26–27 | — | direct read: outer_train | outer_train | code-derived |
| `T{key}:assign` | teacher assignment | `rgw_core.py` L64–73 | — | direct read: P{key} | P{key} | code-derived; split kind saved |
| `T{key}:B2:b{j}:prep` | preprocess fit (CPM filter, HVG-2048, z) | `rgw_core.py` L42–49, 81–83 | RNA of P∖block j (label-free) | — | P{key} | code-derived |
| `T{key}:B2:b{j}:fit` / `:pred` | model fit (15 C) / per-patient OOF score | `rgw_core.py` L84–88 | RNA + labels of P∖block j | P∖block j | block j | values unknown |
| `T{key}:B2:select` | select C | `rgw_core.py` L84–91 | labels + scores of **all of P** | P | — | **saved:** C = 0.00316, 0.001, 1, 0.00316 (keys 0, 1, 2, 9) |
| `T{key}:A6:*` | same pattern, mean-pooled WSI | `cv_core.py` L92–106 | WSI means of P∖block j | P (via selection) | block j | **saved:** C = 0.00316, 0.01, 0.01, 0.00316 |
| `T{key}:A5:*` | same pattern, ABMIL self-teacher, epoch selection | `cv_core.py` L109–122 | tiles + labels of P∖block j | P (via selection) | block j | **saved:** epochs 12, 8, 20, 5 |
| `T{key}:{B2,A6,A5}:b{j}:target` | per-patient soft target | `cv_01_run.py` L29–33 | — | P | block j | values unknown |
| `T{key}:B2w:permute` | target construction (pooled) | `cv_core.py` L130–133 | labels of P (class pools); B2 targets of P | P | P | code-derived; cross-fit AUROC saved |
| `T{key}:A4:target` | per-patient target from own label | `cv_core.py` L134 | own label | own label (row-wise) | P | code-derived |
| `S:{arm}:in{j}:norm` | tile z-score fit | `cv_01_run.py` L35–40 | tiles of inner_train_j | — | inner_train_j, inner_val_j | code-derived |
| `S:{arm}:in{j}:fit` / `:pred` | student fit (64 configurations × 3 seeds) / inner prediction | `cv_01_run.py` L46–54 | tiles + labels + targets of inner_train_j | inner_train_j | inner_val_j | values unknown |
| `S:{arm}:select` | select (wd, axis value, epochs) | `cv_01_run.py` L54–55 | labels of the inner_val sets (= outer_train) | outer_train | — | **saved** hp + inner_best |
| `S:{arm}:norm_refit`, `S:{arm}:refit` | refit on outer_train, fixed epochs | `cv_01_run.py` L35–40, 56 | tiles + labels + key-9 targets of outer_train | outer_train | — | values unknown |
| `S:{arm}:predict_outer` | per-patient WSI-only prediction | `cv_01_run.py` L57 | — | outer_train | outer_test (66) | **saved:** fold predictions equal `cv_oof.npz` |
| `S:Rstar:select` | comparator choice | `cv_01_run.py` L65–67 | inner_best of A2…A6 | outer_train | — | **saved:** A6 for all three seeds |
| `EVAL` | evaluation | `cv_02_analysis.py` L22–23, 55–56 | outer_test labels | — | — | saved results; no in-run descendants |

Outer-test labels reach in-run operations **only** through `R:outer`, the prevalence-balanced assignment that defines evaluation membership. Check A exempts this pathway as the legitimate role of the labels, but it is recorded in the JSON.

**Saved student selections, r0/f0** ([wd, axis value, epochs] for seeds 0/1/2):
- A2: [0.1, drop 0.75, 8], [1e-4, drop 0.75, 1], [1e-4, drop 0.0, 2].
- B2: (α, T) = (0.75, 2) in all three seeds, with 12, 30 and 12 epochs.
- A6: (0.5, 4) with 30, 30 and 20 epochs. **30 is the upper edge of the epoch grid.**
- R\* selected A6 for all three seeds. A6 is itself a teacher arm whose C was chosen on the recipients' labels. R\* is therefore not free of the check-C pathway.

---

## 3. Dependency checks on the reconstructed ledger (reported separately)

The same code as the synthetic validation is used (`check_A`, `check_B`, `check_C` in `synthetic_dependency_checks.py`), applied to declared rather than observed reads.

### A. Outer-test isolation within the run: **PASS**
- 0 direct and 0 inherited violations among in-run operations. 0 outer-test predictions carry outer-test influence.
- Membership assignment (`R:outer`) reads outer-test labels for prevalence balancing. This is exempt as its legitimate role.
- Upstream, the QC-threshold audit read 2 cohort patients' slides, image only, none in this fold's outer test. In other folds these 2 patients can be outer-test patients. That would be an image-only, TP53-label-free upstream dependency. Its role in choosing 0.80 is inferred from dates only.
- The Stage 33 HVG fit read 47 r0/f0 outer-test patients but is not an ancestor of any C1 operation.

### B. Recipient excluded from the fit that generates its target

| Arm | Targets (keys 0, 1, 2, 9) | Recipient patient in generating fit | Recipient site in generating fit | Verdict |
|---|---|---|---|---|
| B2 (RNA) | 852 | 0 | 0 | PASS |
| A6 (linear WSI) | 852 | 0 | 0 | PASS |
| A5 (self-teacher) | 852 | 0 | 0 | PASS |
| **B2w** | 852 | **560** (key 0: 132/193; key 1: 122/202; key 2: 122/173; key 9: 184/284) | **560** | **FAIL** |
| A4 | 852 | — (no fitted teacher) | — | not applicable |

**Mechanism of the B2w failure.**
- The recipient i receives `t[π(i)]`, where π(i) is a same-class patient of the partition.
- When π(i) lies in a different teacher block from i, the model that scored π(i) was fitted on P∖block(π(i)). That set contains i and i's site.
- The `b2w_recipient_table` in the JSON lists, for every recipient, the source, both blocks and the flag. All entries are pseudonymous.

**Supplementary.** For B2, A6 and A5, recipient data also reaches the target's ancestry through the fits of the *other* blocks. Their scores enter the pooled selection.

### C. Recipient label absent from every ancestor of its target: **FAIL for all teacher arms (852/852 each)**

Number of recipients flagged per pathway (all 852 targets per arm):

| Pathway | B2 | A6 | A5 | B2w | A4 |
|---|---|---|---|---|---|
| Partition membership (prevalence-balanced outer/inner folds) | 852 | 852 | 852 | 852 | 852 |
| Teacher-block assignment (prevalence-balanced `split3`) | 852 | 852 | 852 | 852 | — |
| Selection of C / epoch on pooled cross-fit scores incl. the recipient's | 852 | 852 | 852 | 852 | — |
| Other blocks' fits (trained on the recipient's label) feeding that selection | 852 | 852 | 852 | 852 | — |
| Target construction reads the recipient's label | — | — | — | 852 (class pool) | — |
| Target is a direct function of own label | — | — | — | — | 852 |

- Excluding the two partition pathways, all teacher arms remain flagged in every target.
- Model-fit exclusion (check B) therefore does **not** establish strict cross-fitting here.
- **Magnitude:** the ledger shows *that* each pathway exists, not *how much* it moves any target. That would need the teacher logits, which were not saved (§ next steps).

---

## 4. Material SB-1 differences for r0/f0

| Item | v2 | SB-1 | Effect on dependencies |
|---|---|---|---|
| Tile bags | all 64 stored tiles | first K ∈ {8, 16, 32, 64} of a per-patient SHA-seeded permutation; draw = seed (`sb_core.py` L31–45) | per-patient and label-free; the same bag is used in training and evaluation |
| Tile normalisation | partition tiles | partition K-bags (`sb_01_run.py` L57–61) | same patient sets |
| RNA teacher (B2, B2w) | `cv_core.teachers` | `teacher_xfit` with identical keys and seeds (L36–45) | identical lineage. **Saved C per key equals v2 for all 4 keys** [saved]. B2w therefore has the same check-B failure pattern. |
| Self-teacher C | A5 on 64 tiles | A5 procedure on K-bags, per K and draw (L64–70) | same pathways as A5; one teacher per (K, draw) |
| Dense teacher A7 | — | A5 procedure on 64 tiles; the student sees K tiles (L47–51) | same pathways as A5; saved epochs 12, 8, 20, 5 match v2's A5 |
| Arms / R\* | A2–A6, B2, B2w; R\* over A2…A6 | A2, C, B2, B2w (+A7 for K < 64); R\* over {A2, C} (L91) | A3, A4, A6 absent. Saved r0/f0 R\* picks: A2 at K = 8; mixed at K = 16 and 32; C at K = 64 |
| Run-time input provenance | preflight with tile and v1 OOF SHAs | **none** | no run-time evidence of the inputs |

---

## 5. Limits of this reconstruction

- **Reads are declared from code.** Undeclared data access in the historical run (for example a global array read inside a helper) would not appear. The code was read for this, and the frozen SHAs match, but that is code-derived evidence.
- **Sets come from re-running deterministic generators on today's inputs.** For the outer-test set, the saved indices confirm the match. For inner and teacher blocks there is no saved record; they rely on the code and input hashes matching. They do match today, but no run-time hash exists for the RNA, label or loader inputs.
- **Student operations are aggregated over 64 configurations × 3 seeds.** This is exact at the set level, because every configuration uses the same patient sets.
- **No value-level claims.** The ledger cannot say how much any pathway changed any soft target or prediction.
