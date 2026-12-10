# Addendum to composite validation v1 `comparison_report.md` (CV1.1)

**Status.** This addendum corrects wording and units in the v1 report. The v1 report itself is unchanged and stays in `composite_validation_v1/`.

**Validation.** Every number below was re-checked by the v1.1 gated replay (`validation/attempt_01/`). The independent review's figures (`review_evidence/…/independent_results.json`) agree with them.

**Scope of the changes.** Nothing here changes a scientific verdict. The v1.1 replays produced byte-identical expectation, export and CSV files and identical scientific sections of `results.json` (`validation/attempt_01/comparison_with_v1.json`).

## A1. Scope wording (R1): replaces report §1 "Data" and PROTOCOL §1

The v1 report and protocol said:

> "There was no real-data fitting, no student training, no download and no competitor software."

That is literally inaccurate. The corrected statement:

> No real patient data were accessed and no real-data teacher/student performance experiment was conducted. Tier S and the independent set calculations require no fitting. Tier L reproduces the existing synthetic pipelines, including their small synthetic teacher **and student** fits (L2-logistic, including distillation arms), solely to regenerate the audited graphs and block/donor sets. Their predictive performance is not evaluated. There was no download and no competitor software.

The v1 replays, the independent review's replay and the v1.1 replays all ran these synthetic fits. No other fitting was run.

## A2. Consistency label and count (R4): replaces report §2 last bullet and §3 last row

The v1 report gave the last row as "Tier L(C/A) consistency … All 67 items equal". The items actually counted are:

| Kind | Items | What is compared (fresh v2 check vs saved `checker_v2/outputs/synthetic/synthetic_v2_results.json`) |
|---|---|---|
| A (outer isolation) | 7 | One per construction |
| B (fit/site exclusion aggregates) | 18 | One per construction × arm: counts and n in generator fit |
| C (label ancestry) | 42 | Per arm × view, plus round-3 broad aggregates |
| **Total** | **67** | All equal |

- Label ancestry and outer isolation (C + A) alone account for **49** items.
- The 18 B items are aggregate consistency checks. They duplicate, at the aggregate level, the per-record independent Tier L(B) expectations.
- Corrected row: "Tier L consistency with saved checker-v2 outputs (A, B and C; consistency, not correctness) | All 67 items equal (7 A + 18 B + 42 C; A + C = 49)."

## A3. Counting units (R4)

| Unit | Count | Note |
|---|---|---|
| Small target instances | 135 | 11 fixtures |
| Full property statuses (target × property cells) | 945 = 135 × 7 | |
| Small CSV rows | 6,615 = 135 × 7 variants × 7 properties | |
| Fixture-level outer-isolation verdicts | 22 = 11 fixtures × {run, upstream} | Of the 945 cells, 270 are these 22 verdicts repeated once per target |
| Large target-instance records | 10,908 | Each carries a patient and a site status, so 21,816 property statuses were compared with independent expectations |
| Independent experimental repetitions | 0 | Large records share patients, partitions and constructions; small fixtures share one 12-patient layout. Counts are coverage, not replication |

## A4. Units in the report §4 table

Replace the column header "n" with "n (unit)":

| Row | n | Unit | Comment |
|---|---|---|---|
| F7 outer isolation | 9 | Target cells | **One** fixture-level verdict (F7, run origin) repeated for 9 targets |
| F3 B2w reassignment | 4 | Target cells (recipient fit exclusion) | 4 targets |
| F2 site-mate | 6 | Target cells (site exclusion) | 6 targets |
| F2 site control | 3 | Target cells (site exclusion) | 3 targets |
| F4a pooled selection | 9 | Target cells (one view) | 9 targets |
| F4a + F4b paths × 3 views | 54 | Target × property cells | 2 fixtures × 9 targets × 3 views |
| F5a–d incomplete lineage → `unknown` | 86 | Target × property cells | 45 are outer-isolation cells, i.e. **4** fixture-level verdicts repeated per target (F5a upstream, F5b run, F5c run, F5d run). 41 are target-level cells. This is why V0 shows "41 n/i" |
| F5d retained violation | 35 | Target × property cells | 27 label-ancestry cells (9 targets × 3 views) + 4 fit + 4 site |
| F6 declared no-generator | 18 | Target × property cells | 9 targets × {fit, site} |
| F6 unmarked missing generator | 18 | Target × property cells | 9 targets × {fit, site} |

Report §5 row "F7, any" is a single fixture-level outer verdict, not 9 independent findings.

## A5. Reproducibility and exit status (R2, R3)

The v1 package depended on 14 project files outside its directory: 9 imported modules, 1 baseline read and 4 files that were only hashed. The v1 runner hashed 9 of them; the 5 transitively imported helpers were not hashed, and a missing file was skipped silently. Its runner returned exit code 0 even when a criterion failed.

The v1.1 harness adds:
- a pinned 37-file inventory, checked before any comparison runs;
- explicit skip handling;
- coverage gates;
- nonzero exit codes.

See `CV1_1_SPEC.md` and `review_closure.md`. The v1 outputs were inspected directly: all required summary fields are `true`, so the v1 pass result stands.
