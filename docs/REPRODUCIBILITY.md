# Reproducibility: evidence classes, provenance and limits

This document explains what each kind of evidence in this repository is, how it can be checked, and what cannot be reproduced from the public materials.

## 1. Four kinds of evidence

| Class | Meaning | Where | Re-checkable here? |
|---|---|---|---|
| **H — historical saved output** | Produced by earlier frozen runs; stored unchanged | `evidence/*.csv`, `evidence/source_reports/`, `replay/.../outputs/`, `replay/.../validation/attempt_01/` | Identity (hash) and aggregate arithmetic only, unless the class is also S |
| **R — reconstructed numerical output** | Teacher targets recomputed from frozen code, saved candidate coefficients and processing states; **not** recovered historical logits | `evidence/repeat0_*.csv`, `evidence/diag_targets.csv` | Aggregates only; the per-patient arrays and inputs are not distributed |
| **S — synthetic verification** | Controlled graphs with separately specified expectations; small synthetic teacher/student fits in the large constructions | `replay/.../composite_validation_v1/`, `checker_v3/`, `independent/` | Yes, fully (no medical data) |
| **P — packaging and reproducibility checks** | Checks executed when this repository was assembled (2026-12-10) | Commands in the README; results summarised in §5 | Yes |

The medical case study is retrospective. **No model was fitted on real data for this repository**, and no data were downloaded.

## 2. Software identifiers

| Identifier | What it is |
|---|---|
| `checker_v3/c1_checker_v3.py` | Corrected checker (2026-12-09). Reuses the frozen v2 ledger (`Ledger2`), `consumed_rows` and the B predicate unchanged; replaces A (consumed labels of row operations; pooled influence carried by source ID and scope) and C (same own-label predicate, queue traversal, replayable witness paths); adds input validation (`validate_ledger`) |
| `replay/research/c1_audit/checker_v2/` | Historical checker v2 (2026-12-06), frozen. Produced the saved medical structural outputs |
| `replay/research/c1_audit/synthetic_dependency_checks.py`, `c1_lineage.py` | Frozen v1 ledger and medical graph builder (the latter needs medical inputs) |
| "v2" / "CV" pipeline | The **historical controlled medical pipeline** (RNA-guided WSI, full budget) described by `evidence/original_protocols/rna_guided_wsi_cv/`. Unrelated to checker v2 |
| "SB-1" | Sparse-budget variant of that pipeline (`evidence/original_protocols/rna_sparse_budget/`) |
| CV1 / CV1.1 | Composite validation of the method on synthetic constructions, and its gated runner |

"C1" is an internal project identifier and survives in paths and records.

## 3. What checker v3 changes, and what it does not

- **A (outer-evaluation isolation).**
  - For every non-exempt per-row operation, the **whole consumed label set** is tested, not only direct reads. Consumed rows follow the frozen priority: an explicit `consumes[p]` (also when empty), otherwise a non-empty `receives` of the row consumer, otherwise all rows.
  - Test-label access that enters through a row parent is now detected. An example is R2-01: `label-source (label_definition, row, label={1}) → prediction (row, receives={1})` with outer test {1}.
  - Pooled influence is attributed to its source operation, keeping the source's own scope and category. A category name is not a hidden classification condition.
  - Test features at model application remain allowed, and evaluation must be terminal.
- **B (recipient/group exclusion from generating fits).** The code is unchanged from v2.
  - It checks the recipient and the recipient's group only in the listed generating fits, including preprocessing fits.
  - It does **not** certify that a whole group or block was excluded from selection.
- **C (own-label dependency paths).**
  - The predicate is unchanged from v2.
  - For each label source found, one source→target path is stored, with node IDs, rel flags, scope, category, pooled flag, and edges with their row-restriction rule and rows.
  - This is one replayable path per source, not an enumeration of all paths.
- **Not changed:** completeness states, category exemptions, `consumes` semantics, and the three C views (`broad`, `fixed_partitions`, `fixed_partitions_and_selection`).
- **Output format:** C now emits per-instance results with witnesses. Its JSON is not a byte-level replacement for the aggregated v2 `check_C_v2`.

## 4. Inputs that are not distributed

The medical graph builder (`c1_lineage.Ctx`) and the reconstruction code (`evidence/reconstruction_code/.../ext_run.py`, `evidence/original_protocols/rna_guided_wsi_cv/cv_core.py`) require primary inputs that are **not** in this repository. Paths below are relative to the original project root. Their hashes are recorded in the freeze files under `evidence/protocols/`.

| Input | Role |
|---|---|
| `results/wsi_patch_budget_v1/patient_splits.csv` | Original train/validation/test split, diagnosis, tissue source site |
| `results/research_direction_discovery_v1/p_rep/p_rep_v2_mean.npz` | Aligned WSI mean features (Virchow2 tiles) |
| `results/multimodal_encoder_updates_v1/stage33/rna_counts_universe_trainval.npy`, `rna_features_trainval_index.csv`, `rna_gene_params.csv` | RNA counts; patient and gene alignment |
| `results/research_direction_discovery_v1/endpoint_audit/raw/gdc/masked_maf_files.json`, `ssm_occurrences_selected_genes.json`, `cases_clinical.json` | WXS testing status, TP53 calls, clinical metadata (from the NCI GDC) |
| `results/research_direction_discovery_v1/rna_guided_wsi_cv/cv_fold_outputs.json`, SB-1 outputs, initial splits, QC membership | Saved decisions and AUROC; needed by the graph builder |
| Candidate coefficients, fitted preprocessing states and OOF matrices of the reconstructions | Primary numerical checks |

**Source of the data.** The source data are TCGA-LUAD open-access files from the NCI Genomic Data Commons. Use is subject to GDC/TCGA terms. This repository does not redistribute them, and it does not claim that the derived intermediate files are publicly hosted.

**What cannot run without these inputs:** `c1_lineage.Ctx`, `ext_run.py`, `cv_core.py` and the SB-1 code. Some of them would also **fit models** and must not be run as part of verification. They are included as frozen code records, so that the saved outputs can be traced to code.

`replay/research/research_direction_discovery_v1/tp53_pilot/tp53_common.py` contains a hard-coded absolute `ROOT` path from the original machine. Its data loaders are never called by any documented command.

**Cohort.** The cohort is 350 TCGA-LUAD patients from the **development** part of the project (33 tissue source sites; 170 TP53-positive and 180 negative). Patients and sites appear only as positional pseudonyms (`P001…P350`, `S01…S33`) in saved reports. The mapping is not distributed. Barcodes and identifiers were checked: none occur in the distributed files.

## 5. Checks executed for this repository (2026-12-10)

Environment: Windows 10, Python 3.12.3, in a fresh virtual environment.
- Core: numpy 2.3.5, scipy 1.17.0.
- Replay: also scikit-learn 1.8.0.

CI repeats the core checks on Ubuntu with Python 3.12.

| Command | Outcome |
|---|---|
| Incoming package: SHA-256 and internal manifest | `7bdf7120…46c0`; 147/147 files verified |
| Package evidence vs original project files (`evidence_source_manifest.json`) | 101/101 copied files byte-identical to the local originals |
| `python verify_saved_evidence.py` | `all_consistent: true`; 37 pinned files verified |
| `python -B checker_v3/verify_revision.py new-validation.json` | 32/32 checks pass; 945 Tier S cells, 0 mismatches; 495 witness paths validated. Identical to the saved record except timing/platform fields |
| `python -B independent/replay_independent.py new-independent.json` | **Windows: fails on raw bytes only.** The historical script writes CRLF on Windows; after CRLF→LF normalisation the SHA-256 equals the saved `b13c26ca…` and the JSON is equal. Exact bytes are expected on Linux/macOS (checked in CI) |
| `python -B tools/replay_independent_portable.py new-independent-portable.json` | Newline-normalised match on Windows |
| Minimal example: F3 fixture | B2w: 4 violated, 5 supported (recipient placed in its generating fit by cross-block reassignment); B2: 9 supported |
| `tools/verify_provenance.py`, `tools/verify_protocols.py` | OK; protocol identity recomputed equals the saved record |
| Optional: `run_comparison_v1_1.py --out <new>` | PASS (exit 0); all five deterministic outputs byte-identical to the saved ones; about 10 s; small synthetic fits only |
| Optional: `tests/test_gates.py --record-dir <new>` | 7/7 scenarios give the specified exit codes (0, 0, 1, 1, 3, 4, 2) |
| Optional: `python -B build_figure2.py` (matplotlib 3.11.2) | Exit 0; writes `assets/fig2_views.png`, which is git-ignored |

All of the above were rerun from fresh `git clone`s of the release candidate, with new virtual environments installed from `requirements.txt` / `requirements-replay.txt`. After every command, `git status --porcelain` was empty: the checks write only to new, git-ignored output files.

None of these commands loads medical data, downloads data or fits a model on real data. `checker_v3/verify_revision.py` replaces the fitting functions with a function that raises an error.

## 6. Limits of the evidence

1. **Medical A is historical.**
   - The saved medical structural outputs (`evidence/structural_v2_per_fold.csv`), including **A_run = supported in 25/25 folds**, were produced by **checker v2**.
   - The full medical A graphs were **not rerun with the corrected checker v3**, because the primary inputs are absent.
   - The saved "25/25 supported" is therefore not a validation of v3 on medical data.
2. **One cohort.** All medical results use the same 350-patient TCGA-LUAD development cohort.
   - The 25 outer folds come from 5 repeats × 5 folds of that cohort.
   - Overlapping target instances (for example 21,000 B2w targets per pipeline arm) are **not independent replications**.
   - The 945 small cells and 10,908 large records are coverage counts over constructed scenarios, not independent trials.
3. **Reconstructed targets are not historical logits.** The numerical diagnostics use teacher targets reconstructed from frozen code and saved coefficients. A match of the reconstructed C values and AUROC does not prove identity with the lost historical logits.
4. **No student effect.**
   - The teacher-only diagnostics measured target sensitivity only.
   - **No improvement (or change) in student performance was demonstrated.**
5. **The fixed-prediction diagnostic is not strict cross-fitting** and not a causal decomposition of the own-label effect.
6. **B2w repeated random reassignment was not performed.**
   - The repeat-0 B2w analysis compares the historical donor map (W0) with two fixed alternative maps, W1 (within-block) and W1d (within-block derangement), without fitting.
   - A comparison over repeated random reassignment maps was not carried out.
7. **Upstream A is conditional.**
   - The 9 "violated" upstream folds depend on a reconstructed edge from a 10-patient QC audit to the threshold choice. That edge is inferred from file timestamps.
   - These folds do not show actual use of the historical external test set.
8. **The graphs are hand-declared.** Agreement between algorithms on a declared graph cannot reveal a read that both missed. `declared_complete` is complete only within its stated boundary; hidden reads by arbitrary Python code are not detected.
9. **One author.** The synthetic fixtures and expectations were written by the same author. The independent calculation is a separate implementation for those constructions only. No separate human assessment of fixture adequacy has been made.
10. **Group exclusion from selection is not certified** by the A/B/C profile; see the `group_boundary` control in `revision_evidence/checker_v3_validation.json`.
11. **Cost figures are limited.** The cost figures (187 nodes, 319 edges, median about 6 ms over 7 passes on Linux, about 12 ms on this Windows machine; 228,163 bytes traced) are Python-traced measurements on the small set only. They are not RSS measurements and not a scalability result.
12. **Historical versions are inferred.** The numerical-library versions of the original CV1 run were inferred, not recorded.
13. **Literature comparison dossiers are not included.** A later revision withdrew one of their claims. The chapter's own comparison is the reference.

## 7. Provenance records

| File | Content |
|---|---|
| `provenance/public_subset_record.json` | Every file of the incoming package, with its SHA-256: either included (byte-identical, same relative path) or excluded, with the reason |
| `provenance/incoming_package_manifest_sha256.json` | The incoming package's own manifest, byte-identical |
| `manifest_sha256.json` | **Derivative**: the manifest of this public tree. It reuses no hash for a changed file: every included file has its original hash, and new files are listed with their own hashes |
| `evidence_source_manifest.json` | Original source path of each copied evidence file in the author's project |
| `independent/prior_continuity.json` | Continuity of the earlier independent calculation with the current files |
| `revision_evidence/*.json` | Saved results of the checker v3 checks, the independent replay, protocol identity and the aggregate verification |

Files that are new in this repository:
- `README.md`, `docs/`, `tools/`;
- `CITATION.cff`;
- `requirements*.txt`, `.gitattributes`, `.gitignore`, `.github/`;
- `manifest_sha256.json`.
