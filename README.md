# Dependency Auditing in Teacher–Student Learning

Code, synthetic test constructions and saved aggregate evidence for a **post hoc audit of information dependencies in teacher–student (distillation) pipelines**. In these pipelines the predictions of one model become the training targets of another.

**Status:**
- Research software, release `v0.1.1`; not production-ready.
- It accompanies an **unpublished** manuscript. No DOI or publication venue exists yet.
- The repository holds a curated public subset of the author's reproducibility package (see [Provenance](#provenance)).

---

## The problem

Excluding a patient from a teacher's training does not settle every dependency of the target that a student finally receives. The dependency set changes once three things come into play:
- configuration selection on pooled out-of-fold predictions;
- reassignment of predictions between patients;
- label-dependent partition construction.

The method audits each **final training target**. It follows the target to:
- its **recipient**, the patient whose training row receives it, which may differ from the patient whose features produced the prediction;
- the **generating fits** that produced it;
- the **rows those fits consumed**;
- the **label paths** that reach it.

The audit then reports three properties separately.

| Check | Question | Verdict basis |
|---|---|---|
| **A: outer-evaluation isolation** | Did any operation in scope consume outer-test labels or data, directly, through a per-row parent, or as inherited pooled influence? Applying a model to test features is allowed, and evaluation must be terminal | All non-exempt operations of the run, and of the declared upstream scope |
| **B: recipient/group exclusion from generating fits** | Were the target's recipient, and the recipient's group (for example a tissue source site), absent from the rows consumed by the fits that generated the target? | Explicitly listed generating fits, including preprocessing fits |
| **C: own-label dependency paths** | Does the recipient's **own label** reach its target through selection, partition construction or target construction? | Three declared views: `broad`, `fixed_partitions`, `fixed_partitions_and_selection` |

Each verdict has one of four statuses:

| Status | Meaning |
|---|---|
| `supported` | No evidence of the dependency, and the required lineage is complete within its declared boundary |
| `violated` | The dependency is established. A violation is never hidden by a lineage gap; the gap is reported separately |
| `unknown` | Required lineage is incomplete (`declared_partial`, `missing` or `unspecified`) |
| `not_applicable` | The target has no generator by design. This applies to B only |

### Structural findings vs protocol-relative interpretation

The A/B/C profile is a **structural property of a declared graph**. A `violated` B or C does not by itself mean the experiment was wrong: a dependency can be exactly what a protocol permits. Example: B2w shuffles predictions within class by design, so its targets depend on class labels.

Interpreting a finding requires mapping it to a specific protocol clause. That step is a documented expert judgement, kept separate from the automated profile. The profile is not a "safety score". For example, it does **not** certify that a whole group was excluded from selection. That needs a separate set check: see the `group_boundary` control in `revision_evidence/checker_v3_validation.json`.

### Scope

- **The graphs are declared by hand** from frozen code, splits and run records. They are not traced automatically.
- `declared_complete` means complete within a named boundary. Hidden reads by arbitrary Python code are not detected.
- The medical case study is **retrospective** and uses **one** 350-patient TCGA-LUAD development cohort.
- See [Limitations](#limitations).

---

## Repository map

Paths are kept exactly as in the incoming package, because imports and verification scripts depend on them.

| Path | Content |
|---|---|
| `checker_v3/c1_checker_v3.py` | **Corrected checker (v3).** Validates the input graph and implements A and C. B and the ledger are reused unchanged from the frozen v2 |
| `checker_v3/verify_revision.py` | 32 no-fitting regression checks:<ul><li>test-label access through row parents;</li><li>source scope and category;</li><li>exemptions;</li><li>terminal evaluation;</li><li>witness paths;</li><li>the group-boundary control;</li><li>replay of the 945 saved Tier S cells;</li><li>validation of all 495 witness paths;</li><li>a cost measurement</li></ul> |
| `checker_v3/requirements_verified.txt` | Pins for the v3 checks |
| `replay/research/c1_audit/` | Frozen historical modules that v3 imports:<ul><li>`synthetic_dependency_checks.py` (Ledger);</li><li>`checker_v2/`;</li><li>`c1_lineage.py` (medical graph builder; needs non-distributed inputs);</li><li>`verify_b2w_independent.py`</li></ul> |
| `replay/research/c1_audit/composite_validation_v1/` | Synthetic validation (CV1):<ul><li>11 small fixtures (F1–F7) with separately specified expectations;</li><li>the reference oracle;</li><li>the reduced variants;</li><li>the frozen protocol;</li><li>saved outputs, including the 10,908-record large set</li></ul> |
| `replay/research/c1_audit/composite_validation_v1_1/` | CV1.1 gated runner:<ul><li>37-file pinned dependency inventory;</li><li>gate tests (7 scenarios);</li><li>spec, amendment log and addendum;</li><li>saved validation records</li></ul> |
| `replay/research/research_direction_discovery_v1/` | Frozen historical pipeline modules needed for imports (`rgw_core`, `cv_core`, `sb_core`, `tp53_common`) |
| `independent/` | Independent calculation:<ul><li>`original/review/independent_checks.py`: a separate set-propagation implementation that does not import the checker or the oracle;</li><li>its input `composite_validation_v1.zip` and saved result;</li><li>wrapper `replay_independent.py`</li></ul> |
| `evidence/` | Saved aggregate medical evidence (CSV), frozen protocols and configurations, reconstruction code (record only), source reports |
| `revision_evidence/` | Saved results of the checker v3 checks, the independent replay, protocol identity and the aggregate verification |
| `assets/figure4_unit_data.csv` | Unit-level data behind the soft-target figure |
| `build_figure2.py` | Draws the C-view diagram (`assets/fig2_views.png`; Ukrainian labels; needs matplotlib) |
| `verify_saved_evidence.py` | Read-only checks: manifest, pinned files, aggregate arithmetic. Standard library only |
| `tools/` | New in this repository: provenance, protocol-identity and portable independent-replay checks; manifest builder |
| `provenance/`, `manifest_sha256.json`, `evidence_source_manifest.json` | Provenance records (see [Provenance](#provenance)) |
| `docs/REPRODUCIBILITY.md` | Evidence classes, inputs that are not distributed, checks executed, limits |
| `CHANGELOG.md` | Release history, including the documentation-only v0.1.1 correction |

---

## Installation

The code requires Python 3.12; it was verified with 3.12.3 and 3.12.16.

```text
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux/macOS
python -m pip install -r requirements.txt            # numpy==2.3.5, scipy==1.17.0
```

Optional extras:
- `requirements-replay.txt` adds scikit-learn 1.8.0, for the historical CV1.1 replay and gate tests;
- `requirements-figures.txt` adds matplotlib.

No GPU, no dataset download and no medical data are needed for any command below.

## Commands

Run all commands from the repository root. Outputs go to new files; the `new-*.json` names are git-ignored. No command overwrites a saved record.

**1. Minimal synthetic example: one constructed graph with cross-block reassignment**

```text
python -B checker_v3/c1_checker_v3.py replay/research/c1_audit/composite_validation_v1/fixtures/F3_cross_block_reassignment.json > new-f3-profile.json
```

The output is a JSON profile with keys `A`, `B` and `C`.
- In `B.B2w`, 4 targets are `violated`: their recipient lies in the generating fit after reassignment. The other 5 are `supported`.
- `B.B2`, which has no reassignment, is 9/9 `supported`.
- `C.instances[*].views[*].witnesses` holds the replayable label paths.

The input format is described in `docs/REPRODUCIBILITY.md` §3: a graph with `sites`, `ops`, `targets` and `held_out`, optionally wrapped in `graph`.

**2. Checker v3 test suite (no fitting)**

```text
python -B checker_v3/verify_revision.py new-validation.json
```

Expected result: `"all_passed": true`, 32 checks, 945 cells with no mismatches, and 495 witness paths validated.

**3. Independent verification**

```text
python -B independent/replay_independent.py new-independent.json
```

This re-runs the unmodified historical independent calculation and requires byte-identical output. That holds on Linux/macOS.

On **Windows** the historical script writes CRLF line endings, so the byte comparison fails even though the content is identical. Use the portable wrapper instead:

```text
python -B tools/replay_independent_portable.py new-independent-portable.json
```

It reports both the raw and the newline-normalised comparison.

**4. Saved-evidence and provenance checks (standard library only)**

```text
python verify_saved_evidence.py
python -B tools/verify_provenance.py
python -B tools/verify_protocols.py
```

**5. Optional: historical CV1.1 replay and gate tests.** These rerun existing *small synthetic* teacher and student fits (scikit-learn); they never use medical data.

```text
python -m pip install -r requirements-replay.txt
cd replay/research/c1_audit/composite_validation_v1_1
python -B -I run_comparison_v1_1.py --out <new-empty-directory>
python -B -I tests/test_gates.py --record-dir <new-empty-directory>
```

The replay takes about 10 s and the gate tests about 45 s. The replay's five deterministic outputs should be byte-identical to those in `composite_validation_v1/outputs/`.

**Do not run as verification:** `evidence/reconstruction_code/**/ext_run.py`, `evidence/original_protocols/**/cv_core.py`, or the medical loaders in `c1_lineage.py` / `tp53_common.py`. They need medical inputs that are not distributed, and some of them fit models. They are included as frozen records of the code behind the saved outputs.

### What works without medical data

| Works | Does not run here |
|---|---|
| Checker v3 on any synthetic or user-declared graph | Building the medical graphs (`c1_lineage.Ctx`) |
| All 11 small constructions, and the 945-cell comparison with the expectations | Rerunning A, B or C on the 50 medical graphs (25 folds × 2 pipelines) |
| The independent set calculation (945 cells, 10,908 records) | Recomputing teacher targets, AUROC or the per-patient diagnostics |
| The CV1.1 replay and gate tests (synthetic fits) | Any student training |
| Hash, manifest and arithmetic checks of every saved medical aggregate | |

---

## Main reported results and how to check them

Evidence class (see `docs/REPRODUCIBILITY.md` §1):

| Class | Meaning |
|---|---|
| H | Historical saved output |
| R | Reconstructed numerical output |
| S | Synthetic verification |
| P | Check executed for this repository |

| Result | Class | Evidence | Command |
|---|---|---|---|
| 11 small constructions, 135 targets, 7 properties = 945 cells. The reference implementation matches the expectations in all 945 (0 mismatches) | H + S | `composite_validation_v1/outputs/expected_tierS.json`, `evidence/synthetic_coverage.csv` | `python verify_saved_evidence.py` |
| **Checker v3** reproduces the same 945 cells with 0 mismatches. It passes 32 regression checks, including R2-01 (test label through a row parent), and validates 495 witness paths | S, P | `revision_evidence/checker_v3_validation.json` | `python -B checker_v3/verify_revision.py new-validation.json` |
| An independent set calculation reproduces 945 small cells and 10,908 large records | S | `independent/original/review/independent_results.json` | `python -B independent/replay_independent.py new-independent.json` |
| Large synthetic set: 10,908 target records. In each of the two B2w constructions, the recipient was in the generating fit for 399 of 606 targets | S (synthetic fits) | `composite_validation_v1/outputs/tierL_B_per_instance.csv`, `results.json` | Optional CV1.1 replay |
| Execution gates: 7 scenarios with their specified exit codes | S | `composite_validation_v1_1/validation/attempt_01/` | Optional `tests/test_gates.py` |
| Medical, **historical checker v2**: A_run `supported` in 25/25 folds for every arm of both pipelines (v2/CV and SB-1). **Not** a validation by checker v3 | H | `evidence/structural_v2_per_fold.csv` | `python verify_saved_evidence.py` (identity and arithmetic only) |
| Medical: in B2w the final recipient was in the generating fit for 13,756 of 21,000 targets per pipeline (5 repeats × 5 folds of one cohort; overlapping instances) | H | `evidence/structural_v2_per_fold.csv` | same |
| Medical upstream A for B2: 9/25 folds `violated` and 16/25 `unknown`. The violations are conditional on a reconstructed QC edge | H | `evidence/structural_v2_per_fold.csv`, `evidence/upstream_flagged_folds.csv` | same |
| Repeat 0, B2w donor maps: recipients in the donor fit for W0 (historical) 2,768/4,200; W1 0; W1d 0. AUROC equals the reference | H/R | `evidence/repeat0_b2w.csv` | same |
| Recipient-block-excluded selection using LOSO: median absolute soft-target change relative to the reference targets. B2: 0.039 at T = 2, 0.021 at T = 4. A6: 0.066 at T = 2, 0.044 at T = 4. Medians over 20 fold × key unit-level medians, with 4,200 target instances per teacher and comparison. Reconstructed targets only; no student effect | R | `evidence/diag_targets.csv` (`loso_vs_ref`), `assets/figure4_unit_data.csv` | same |
| Fixed-prediction selection diagnostic: median absolute soft-target change relative to the reference targets. B2: 0.018 at T = 2, 0.010 at T = 4. A6: 0.034 at T = 2, 0.021 at T = 4. Medians over 20 fold × key unit-level medians, with 4,200 target instances per teacher and comparison. Reconstructed targets only; not strict cross-fitting and not a causal decomposition; no student effect | R | `evidence/diag_targets.csv` (`diag_vs_ref`), `assets/figure4_unit_data.csv` | same |
| The frozen protocols match their freeze records | P | `revision_evidence/protocol_identity.json` | `python -B tools/verify_protocols.py` |

---

## Limitations

The full list is in `docs/REPRODUCIBILITY.md` §6. The main points:

- **Medical A was not rerun with checker v3.** The medical A results are historical **checker v2** outputs. The primary inputs are not available here, so the full medical A graphs were not rerun with the corrected rules. The saved "25/25 supported" is not a validation of v3.
- **One cohort, no independent replications.** All medical results come from the same 350-patient TCGA-LUAD development cohort. Repeated folds and overlapping target instances are not independent replications.
- **Reconstructed teacher targets are not recovered historical logits.**
- **No student-performance improvement was demonstrated.** The teacher-only diagnostics measure target sensitivity only.
- **The fixed-prediction diagnostic** is neither strict cross-fitting nor a causal decomposition.
- **The B2w repeated-random-reassignment comparison was not performed.**
- **Graphs are hand-declared.** Shared blind spots between the algorithms cannot be detected. Synthetic fixtures and expectations share one author. No separate human assessment of fixture adequacy has been made.
- **The literature comparison dossiers are excluded** from this repository, because a later revision withdrew one of their claims.

## Data availability

- **Not included:**
  - primary medical inputs (RNA counts, WSI features, splits, mutation calls);
  - per-patient predictions;
  - fitted coefficients.
- **Origin:** they derive from TCGA-LUAD open-access data in the NCI Genomic Data Commons and are subject to GDC/TCGA terms.
- **Included:** the required input paths and their recorded hashes, in `docs/REPRODUCIBILITY.md` §4 and the freeze files.
- **Identifiers:** saved reports use positional pseudonyms only (`P###`, `S##`); the mapping is not distributed. All published medical evidence consists of aggregates (fold-, key- and arm-level tables).

## Provenance

The repository was built from the author's reproducibility package `c1_monograph_v5_reproducibility.zip`:
- SHA-256 `7bdf7120b47b38440a75be18327b4da05647a67e71347d2380eba51e8a3946c0`;
- its internal manifest verified 147/147 files.

Curation:
- 118 files were copied **byte-identical at unchanged paths**.
- 30 were excluded: manuscript, editorial material, publisher template, figure artwork, review and response documents, superseded literature dossiers, and the package README/manifest.
- `provenance/public_subset_record.json` lists every file with its hash and the reason for any exclusion.
- The incoming manifest is preserved unchanged. `manifest_sha256.json` is a **derivative** manifest of this tree; no hash is reused for a modified file.
- `python -B tools/verify_provenance.py` checks all of this.

## Licence

**No licence has been chosen for this repository yet.** No `LICENSE` file is included, so no permission to reuse, modify or redistribute is granted beyond what applicable law and GitHub's terms of service allow, such as viewing and forking on GitHub. To ask about reuse, contact the author through the ORCID record below.

No third-party code is vendored. Third-party data are not redistributed.

## Release and citation

- **Release:** `v0.1.1`, the evidence snapshot identified by its tag and commit. It is a documentation-only patch of `v0.1.0`; the code and evidence files are unchanged (see `CHANGELOG.md`). `v0.1.0` and its assets remain available.
- **Release asset:** a curated ZIP of this tree (`git archive` of the tag). A `.sha256` checksum file is attached alongside it, and `manifest_sha256.json` inside the ZIP lists every file.
- **Citation:** `CITATION.cff`.
- **Author:** Buntovskyi V. S., Kharkiv National University of Radio Electronics, ORCID [0009-0003-7262-5763](https://orcid.org/0009-0003-7262-5763).
