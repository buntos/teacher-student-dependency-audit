# composite_validation_v1_1: CV1.1 amendment, harness and published-method comparison

This folder closes independent-review findings R1–R4 of `composite_validation_v1` without changing v1. It then adds a paper-level comparison with published methods.

| File | Purpose |
|---|---|
| `review_closure.md` | Per finding: disposition, changed files, validation, limitations |
| `CV1_1_SPEC.md` | Amendment spec: scope wording, dependency policy, count units, coverage, exit codes, test scenarios |
| `run_comparison_v1_1.py` | Gated runner: pre-flight inventory check, then the frozen v1 runner unchanged, then the gate and exit code |
| `dependency_inventory.json`, `requirements_replay.txt` | 37 pinned project files; package versions (original run inferred, kept separate from replay records) |
| `tests/test_gates.py` | 7 validation scenarios, with faults injected in memory or in disposable copies |
| `tools/` | Dependency tracing, inventory building, freezing, comparison with v1, bundle building |
| `freeze_manifest_v1_1.json` | Freeze taken before any validation run |
| `AMENDMENTS.md` | Attempt log and disclosed pre-freeze development |
| `dependency_trace/` | Audit-hook trace; the replay outputs are regenerable and are excluded from the bundle |
| `validation/attempt_01/` | Gate reports, scenario summary, `comparison_with_v1.json` |
| `validation/bundle_check.json`, `validation/final_zip_vs_checked_manifest.json` | Replay from the extracted portable ZIP; documentation-only differences between the checked build and the delivered build |
| `comparison_report_addendum.md` | Corrected wording and units for the v1 report |
| `published_method_comparison.md`, `published_method_matrix.csv`, `published_comparison_evidence/` | A/B/C/D capability comparison with sources |
| `contribution_statement_v1_1.md` | Bounded contribution wording |
| `review_evidence/` | The review report and ZIP as received, plus their verified extraction |

## Commands

Run from this folder with the project `.venv` Python.

Gated replay:

    python -B -I run_comparison_v1_1.py --out <new dir>

All gate scenarios:

    python -B -I tests/test_gates.py --record-dir <new dir>

The Tier L replay re-runs existing small synthetic teacher and student fits. Nothing reads real data.
