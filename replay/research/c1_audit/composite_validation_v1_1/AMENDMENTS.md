# CV1.1 amendments and attempt log

| Attempt | Freeze manifest | Record | Outcome |
|---|---|---|---|
| attempt_01 | `freeze_manifest_v1_1.json` (2026-12-07T15:39:39Z) | `validation/attempt_01/` | All 7 gate scenarios met their required exit code and verdict; both passing replays scientifically identical to v1 |

No amendment to the frozen v1.1 specification, runner, tests or inventory was needed. No attempt failed.

## Pre-freeze development (disclosed)

- `tools/trace_dependencies.py` was edited once before freezing, to also record third-party top-level packages. The first trace output was deleted and the trace re-run. Both trace runs were discovery runs, not validation runs, and both were full v1 replays with outputs written to `dependency_trace/replay_outputs/`.
- The runner and tests were checked for syntax only (`py_compile`) before the freeze. They were not executed before the freeze.
- Files written after the freeze are documentation and packaging only: `comparison_report_addendum.md`, `review_closure.md`, `published_method_comparison.md`, `published_method_matrix.csv`, `contribution_statement_v1_1.md`, `README.md`, `requirements_replay.txt`, `AMENDMENTS.md`, `tools/build_bundle.py` and `published_comparison_evidence/`. None of them is read by the runner or the tests.
