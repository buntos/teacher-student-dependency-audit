# CV1.1-SPEC v1.0: amendment to composite validation v1

**Status.** This is an amendment that adds a harness around CV1-PROTOCOL v1.0. It closes independent-review findings R1–R4 (`review_evidence/c1_composite_validation_independent_review.md`).

**Freeze.** It is frozen, together with the runner, the tests, the tools and the dependency inventory, before any v1.1 validation run (`freeze_manifest_v1_1.json`).

**What is preserved.** `composite_validation_v1/` stays byte-for-byte unchanged, and so do `checker_v2/` and all earlier protocols, outputs and positioning folders. The v1 scientific protocol, fixtures, oracle, variants, checker and criteria are **not** changed. The v1.1 runner executes the frozen v1 runner unmodified; it adds a pre-flight dependency check, coverage gates and an exit status.

## 1. Scope statement (R1)

This replaces the v1 wording "no student training". Both `PROTOCOL.md` §1 and `comparison_report.md` §1 used that wording, and it was inaccurate.

> No real patient data were accessed and no real-data teacher/student performance experiment was conducted. Tier S (hand-built fixtures) and the independent set calculations (oracle, review) require no model fitting. Tier L replays the existing synthetic pipelines (`synthetic_dependency_checks.run`, round 2 and round 3 constructions). This includes their small synthetic teacher fits and their synthetic student fits: L2-logistic `LogisticRegression` through `rgw_core.logit_fit`, including the distillation arms. These fits exist only to produce the dependency graphs and the block and donor sets that are audited. Their predictive performance is neither evaluated nor reported.

## 2. Dependency policy (R2)

- **Inventory.** `dependency_inventory.json` lists every project file that the frozen v1 runner needs, with paths relative to `research/`. It was discovered by `tools/trace_dependencies.py`, which ran the frozen v1 runner under a Python audit hook and recorded transitive imports and every file opened. It has 37 files in five classes:

  | Class | Files | Role |
  |---|---|---|
  | v1_package | 17 | Frozen v1 package files plus its freeze manifest |
  | imported_project_module | 9 | Project modules imported directly or transitively |
  | baseline_data_read | 1 | Saved checker-v2 output read for consistency |
  | hash_snapshot_only | 4 | Opened only by the v1 before/after hash snapshot |
  | v1_reference_output | 6 | Saved v1 outputs, used only for replay-vs-v1 comparison |

  The 9 imported modules include 5 that v1 never hashed: `verify_b2w_independent.py`, `rgw_core.py`, `tp53_common.py`, `cv_core.py` and `sb_core.py`.
- **Expected hashes.** Each file's expected SHA-256 was cross-checked against every independent prior record of it: the v1 freeze manifest, the v1 `results.json` `frozen_c1_sha256` and stage log, the independent review's `rerun_receipt.json`, and the review's `MANIFEST.sha256`. All available sources agree, and every one of the 37 files has at least one prior record.
- **Pre-flight.** Before any comparison code is imported, every inventoried file must exist under `--research-root` and match its pinned hash.
  - A missing file or missing required package gives exit 3.
  - A hash mismatch gives exit 4.
  - A before/after snapshot is kept only as an additional during-run check.
- **Import resolution.** After the run, every project module that was actually imported must be in the inventory and must have been loaded from `--research-root`. Otherwise the run fails.
- **Python packages.** numpy, scipy and scikit-learn are required. torch is not required: it is imported only inside functions that are never called. The versions are kept in three separate records:

  | Record | Python | numpy | scipy | scikit-learn | Basis |
  |---|---|---|---|---|---|
  | Original v1 run | 3.12.3 (recorded) | 2.5.2 | 1.18.0 | 1.9.0 | Package versions **inferred, not recorded by v1**: same `.venv`, dist-info dated 2026-08-19, matching the checker-v2 baseline record |
  | Independent-review replay | 3.12.16 | 2.3.5 | 1.17.0 | 1.8.0 | Byte-identical outputs |
  | Each new replay | — | — | — | — | Written to `gate_report.json` |

  A version difference is recorded as a warning, not a rejection.
- **Real data.** None is required. The trace opened no file under `data/` or `results/`. The portable bundle contains only inventoried files plus the v1.1 harness.

## 3. Units of count (R4)

| Unit | Definition | Count |
|---|---|---|
| Small target instance | One (fixture, arm, recipient) target in Tier S | 135 (11 fixtures) |
| Full property status / target-by-property cell | One property verdict of Full for one small target | 945 = 135 × 7 |
| Small CSV row | One target × variant × property | 6,615 = 135 × 7 × 7 |
| Fixture-level outer verdict | One (fixture, origin) outer-isolation verdict | 22 = 11 × {run, upstream} |
| Large target-instance record | One (construction, arm, key, recipient) record in Tier L(B) | 10,908 |
| Consistency item | One fresh-vs-saved comparison item in Tier L | 67 = 7 A + 18 B + 42 C; A+C alone = 49 |
| Independent experimental repetition | — | **None.** Large instances share patients, partitions and constructions; they are not replicates |

Outer-isolation verdicts are properties of a fixture, not of a target. The per-target tables repeat each fixture's verdict for every one of its targets. For example, F7's "9 targets violated" is a single fixture-level verdict repeated 9 times.

## 4. Coverage requirements

These are hard-coded in `run_comparison_v1_1.py` as `REQ_*`. They are structural denominators taken from the fixture and construction definitions, meaning the target enumeration. They are not expected verdicts. They were independently confirmed by the external review (`independent_results.json`).

- **Tier S targets per fixture.** The total is 135.

  | Fixture | Targets |
  |---|---|
  | F1 | 9 |
  | F2 | 9 |
  | F3 | 18 |
  | F4a | 9 |
  | F4b | 9 |
  | F5a | 9 |
  | F5b | 9 |
  | F5c | 9 |
  | F5d | 18 |
  | F6 | 27 |
  | F7 | 9 |

  The Tier S CSV must have 6,615 rows, of which 945 are Full rows.
- **Tier L(B) records per construction and arm.** Each arm listed has 606 records.

  | Construction | Arms |
  |---|---|
  | round2 strict | B2 |
  | round2 recipient_label_selection | B2 |
  | round2 outer_contamination | B2 |
  | round2 v2_analogue | B2, A6, B2w, A4 |
  | round3 v2_analogue | B2, A6, B2w, A4 |
  | round3 pooled_within_block | B2, A6, B2w, A4 |
  | round3 nested_within_block | B2, A6, B2w |

  That is 18 construction-arm groups and 10,908 records in total.
- **Tier L consistency items.** A = 7, B = 18, C = 42.

## 5. Gate semantics (R3)

Diagnostics are written first (v1 outputs, then `gate_report.json`), and the exit status is set afterwards.

| Exit | Verdict | Condition |
|---|---|---|
| 0 | PASS | Every required criterion is `pass` |
| 1 | FAIL | Any criterion is `fail`: a v1 summary flag is false, coverage is incomplete, a dependency changed during the run, or an import came from outside the inventory |
| 2 | INCOMPLETE | No failure, but a required criterion was `skipped` (Tier L with `--skip-large`). A skipped tier is never a pass |
| 3 | DEPENDENCY_MISSING | Pre-flight; the comparison is not executed |
| 4 | DEPENDENCY_HASH_MISMATCH | Pre-flight; the comparison is not executed |
| 5 | RUNTIME_ERROR | An exception in the comparison, including the v1 freeze check |

When a criterion is `fail` and another is `skipped`, the result is FAIL.

## 6. Validation scenarios (`tests/test_gates.py`)

Each scenario runs in its own subprocess with a fresh output directory. Faults are injected in memory or into a disposable copy of the inventoried tree in a temporary directory. Frozen artifacts are never touched.

| Scenario | Required outcome |
|---|---|
| pass_full | 0 PASS |
| pass_portable_copy (copy holding only the inventoried files) | 0 PASS |
| injected_mismatch (F1 truth changed in memory) | 1 FAIL; only `CV1_full_correct_tierS` fails |
| coverage_vacuous (F7 hidden from the runner in memory) | 1 FAIL on the coverage criteria |
| missing_dependency (`tp53_common.py` removed in the copy) | 3, no comparison |
| hash_mismatch (byte appended to `synthetic_checks_round3.py` in the copy) | 4, no comparison |
| skip_tier (`--skip-large`) | 2 INCOMPLETE; Tier L criteria `skipped` |

## 7. Order and amendment rule

1. Build the trace, then the inventory.
2. Write this spec, the runner and the tests.
3. Run `tools/freeze_v1_1.py`. It refuses to run if `validation/` exists.
4. Run `tests/test_gates.py --record-dir validation/attempt_NN`.
5. Run `tools/compare_with_v1.py`.

A failed attempt is kept in place. Any fix is recorded as a numbered amendment in `AMENDMENTS.md`, with a new freeze manifest, and the next attempt is written to a new directory.
