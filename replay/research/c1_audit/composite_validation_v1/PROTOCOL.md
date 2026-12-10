# Composite validation v1: protocol

- **Version:** CV1-PROTOCOL v1.0.
- **Written:** 2026-12-07.
- **Frozen:** the SHA-256 hashes of this file, the fixtures, the reference oracle, the variant definitions and the runner are recorded in `freeze_manifest.json` **before** any comparison result is computed. The runner refuses to run if any hash differs.
- **Scope:** synthetic only, CPU only.
  - No real data is read or fitted. There is no student training, no download and no competitor software.
  - The large constructions (Tier L, below) re-run the existing synthetic pipelines, which contain small synthetic logistic fits. This is permitted because those fixtures already require the fits. No new model is trained to test set-membership logic.
- **Prospective status:** this is a prospective specification of **this comparison**. It does not claim that the earlier synthetic cases are unseen: several fixtures re-express cases already inspected in checker v2.
- **Basis:** `../literature_positioning_v2/focused_comparison_plan.md`, Parts A and B, with the corrections in §8.

## 1. Claims tested

| ID | Claim | Tested by |
|---|---|---|
| CV-1 | **Correctness.** On every small fixture, the frozen C1 checker v2 ("Full") returns, for each target instance and each property (§3), the status derived independently by the reference oracle. On the large constructions it does so for recipient fit exclusion and site exclusion. | Tier S and Tier L(B) |
| CV-2 | **Component necessity.** Each reduced variant (§4) departs from the independent expectation **only** at the instances and properties where its omitted rule matters, and at exactly the instances the oracle predicts for that variant. | Tier S and Tier L(B) |
| CV-3 | **Semantic consistency.** On every property a reduced variant implements, it agrees with Full wherever no omitted rule applies. A difference is explained by an omitted rule, never by different semantics for a shared rule. | Tier S and Tier L(B) |
| CV-4 | **Site isolation (A2-new).** If the recipient is excluded from the generating fit but a site-mate is included: the recipient-only check gives `supported`, the recipient-plus-site check gives `violated`, and Full gives `violated` **for the site component**. Full does not have to outperform the recipient-plus-site variant there. The case isolates grouping; it says nothing about the novelty of the combination. | F2 |
| CV-5 | **Joint reporting.** For a single target instance, Full reports outer isolation, recipient fit exclusion, site exclusion, label ancestry under each view and evidence/applicability qualifiers **together**, and instances with mixed profiles exist. | All Tier S |

**Not tested, and not claimed from this comparison:**
- novelty or priority;
- superiority over any published method;
- the behaviour of ArgusEyes, Roth's grammar, bioLeak or any static analyser;
- real-world prevalence;
- any student-performance or causal effect;
- the fidelity of manually declared graphs.

## 2. Tiers

- **Tier S (small explicit fixtures, independent expectations).** Fixtures `F1`–`F7` in `fixtures/`, with at most 12 patients and 4 sites. Each fixture file has two sections that are written separately:
  - `graph`: the declared dependency graph read **only** by C1 and the variants;
  - `spec`: explicit patient sets, site map, generator rows, donor assignments, label paths, missing-evidence paths and held-out findings, read **only** by the oracle. Each spec item has a short human-readable derivation.

  A disagreement between graph and spec is a discrepancy to investigate. It is never fixed by editing the spec to match C1.
- **Tier L (existing large constructions).** Round 2 (`strict`, `recipient_label_selection`, `outer_contamination`, `v2_analogue`) and round 3 (`v2_analogue`, `pooled_within_block`, `nested_within_block`) are re-run with the unmodified pipelines and the same seeds.
  - **L(B): independent.** Recipient fit exclusion and site exclusion per instance. The oracle derives these from explicit sets exported from each construction (§5.2), not from the checker graph.
  - **L(C/A): consistency only.** Label ancestry views and outer isolation have no independent expectation at this scale. They are compared with the saved `checker_v2/outputs/synthetic/synthetic_v2_results.json` and labelled **consistency**, not correctness.

## 3. Properties and statuses

Statuses: `supported` | `violated` | `unknown` | `not_applicable`. Variants may also report `not_implemented` for a property they lack. `not_implemented` is **never** counted as `supported`.

| Property | Level | Definition (protocol) |
|---|---|---|
| `outer_isolation_run` / `outer_isolation_upstream` | fixture | No non-exempt pooled operation consumes held-out rows (directly or through rows of per-row parents after `consumes` restriction). No per-patient op reads held-out labels. No evaluation output is consumed downstream. No op inherits held-out influence from a non-exempt category. Exempt categories: `membership`, `label_definition`. Origin is the scope of the consuming op. |
| `recipient_fit_exclusion` | instance | The final recipient i is not among the rows consumed by the generating fit(s) of its target. For a reassigned target with donor d(i), the generating fit is the donor's: the condition is i ∉ F_{d(i)}. |
| `site_exclusion` | instance | S(i) ∩ F_{d(i)} = ∅, where S(i) is the set of patients sharing i's site, **including i**. So a patient violation implies a site violation. The informative case is a site violation without a patient violation. |
| `label_ancestry[view]` | instance | No uncut dependency path carries the recipient's label into the recipient's target. Views and their cut categories: `broad` = {label_definition}; `fixed_partitions` = + {membership, teacher_assignment}; `fixed_partitions_and_selection` = + {select}. A path is cut if **any** op on it, including the label-reading op, has a cut category. |
| `generator_applicability` | instance | `not_applicable` only for a justified `none_by_construction` declaration; `unknown` if a generator is expected but not identified. |

**Precedence (§3, Full semantics):**
- `violated` if a violation is established from declared evidence. It is **retained** even if some required lineage is incomplete, and the coverage gap is reported.
- Otherwise `unknown` if required lineage is incomplete.
- Otherwise `supported`.
- `not_applicable` only as defined above.

**Required lineage per property:**
- Fit and site exclusion: the lineage of the generating fit(s) only.
- Label ancestry: every op reachable on an uncut path from the target.
- Outer isolation: every op in scope (run ops and their ancestors), split by origin.

The B scope limitation is stated in advance: incompleteness of an **ancestor** of a generator (not the generator itself) does not affect fit/site exclusion. It is caught by label ancestry or outer isolation only where those properties reach it (F5a is designed to show this).

## 4. Variants (our baselines, not published competitors)

Every variant receives the **same** `Ledger2` graph built from the fixture's `graph` section. Each records which fields it uses; fields it ignores are recorded, not withheld. "Binary" means lineage states and generator status are ignored: `violated` if violation evidence is found, otherwise `supported`. A target with no identified generator has an empty consumed set and is therefore `supported`, so binary variants have no `unknown` and no `not_applicable`.

| Variant | Properties implemented | Rule | Fields used | Fields ignored |
|---|---|---|---|---|
| V0 split-overlap | outer isolation (run, upstream) | C1 isolation scan, binary | ops: category, pooled, scope, reads, parents, `consumes`, `receives`; held-out set | targets, generators, site map, lineage |
| V1 scored-patient OOF | recipient fit exclusion | **scored patient** (target `source`) ∉ consumed rows of generating fit, binary | targets: `source`, generators; ops: reads, parents, `consumes` | recipient, site map, lineage, generator status |
| V2 recipient fit only | recipient fit exclusion | recipient ∉ consumed rows, binary | + target `recipient` | `source`, site map, lineage, generator status |
| V3 recipient + site | + site exclusion | + S(recipient) ∩ consumed rows = ∅, binary | + site map | lineage, generator status |
| V4 = V3 + label ancestry | + label ancestry (3 views) | + C1 label traversal per view, binary | + label reads of all ops, categories | lineage, generator status |
| V5 = V4 + outer isolation | + outer isolation | everything in Full **except** completeness and applicability | all fields except lineage and generator status | lineage, generator status |
| **Full** | all | frozen `checker_v2/c1_checker_v2.py` (`check_A_v2`, `b_instance`, `c_instance`), four statuses | all | none |

**Full component split.** Full's per-instance B verdict is split into components from its own `b_instance` output, as follows:
- `not_applicable`: both components are `not_applicable`.
- No generator identified: both `unknown`.
- Otherwise, the patient component is `violated` if `patient_in_generator_fit`, else `unknown` if `coverage_gap_ops`, else `supported`. The site component is computed the same way from `site_in_generator_fit`.

**Shared primitives.** The reduced variants call the same frozen C1 primitives as Full (`consumed_rows`, `label_search`, `_isolation_scan` via `check_A_v2`) and drop rules. Any difference therefore comes from an omitted rule (CV-3).

**Deviation from the plan's variant list.** The plan's V4 and V5 coincide once V0–V3 are explicitly binary. Here, V4 = V3 + label ancestry (binary), and V5 = Full without completeness and applicability (it adds outer isolation). V5 vs Full isolates the completeness/applicability component.

## 5. Expected outcomes

### 5.1 Tier S

The oracle (`reference/oracle.py`) uses only the Python standard library and reads only the `spec` section. It does **not** import any C1 module and does not read checker outputs. For each instance and property it computes:
1. the **truth**: the status under §3;
2. the **predicted output of each variant** under §4, from the same spec. For example, V1 is predicted from `source` ∈ rows, and binary variants from the evidence with lineage ignored.

| Fixture | Intended protocol | Case (plan Part A / B) |
|---|---|---|
| F1 `valid_grouped_oof` | 9 training patients (3 sites) + 3 held-out (site S3). Site-grouped teacher blocks; each block's fit uses the other blocks. Label-free assignment; no selection; student fit restricted to training rows. | 1 (negative control) |
| F2 `site_only` | As F1, but blocks are patient-level: B0 = {0,1,2} (= site S0) and B1 = {3,4,6}, B2 = {5,7,8} (mixed sites). Recipients 0–2 are in-fixture controls (A2-control); recipients 3–8 have site-mates in their generating fit (A2-new). | 2 (new) |
| F3 `cross_block_reassignment` | F1 plus a B2w-style class-restricted donor permutation over the partition, with an explicit donor map that mixes within-block, across-block and self donors. | 3, A3-mixed (new) |
| F4a `pooled_label_selection` | F1 with two candidates per block; a pooled selection op reads all partition labels. | 4 |
| F4b `stratified_partition` | F1 with label-reading (stratified) teacher assignment; no selection. Separates the partition path from the selection path. | 4 (view contrast) |
| F5a `missing_lineage_off_path` | F4a; the upstream per-patient feature op has `missing` lineage. It is not on the violating path. | 5, A5-new(a) |
| F5b `missing_lineage_on_path` | F4a; the violating selection op has `missing` lineage, but its declared label reads are kept. | 5, A5-new(b) |
| F5c `generator_lineage_partial` | F1; block-0 fit lineage `declared_partial`, declared reads kept. | 5 (generator gap) |
| F5d `reassignment_with_generator_gap` | F3; block-1 fit lineage `declared_partial`. An established violation is retained with its gap. | 5 (precedence) |
| F6 `hard_label_no_generator` | F1 plus a constant own-label target: arm A4 is declared `none_by_construction`; arm A4u is the same target left unmarked. | 6 |
| F7 `terminal_pooled_fit` | F1, but the terminal student fit has no `consumes` restriction on the per-row feature op, so it consumes held-out rows. No downstream op. | 7 |

Per-instance expectations and derivations are in each fixture's `spec`.

### 5.2 Tier L(B)

For each construction, the runner first runs the unmodified pipeline and **exports explicit sets only**:
- the site of every patient;
- the outer and inner fold vectors;
- the teacher-block vector of each teacher key;
- the B2w donor map of each key;
- the list of target instances `(arm, key, recipient)`.

The export contains no checker output and no ledger generator field. The oracle then derives:
- the partition P_key: outer-train for key 9; outer-train minus inner fold `key` otherwise;
- the donor d(i): from the donor map for B2w, otherwise i;
- the generating-fit rows: P_key \ block(d(i)). This is the construction rule in `synthetic_dependency_checks.teacher` (pooled block fits and nested final fits are both fitted on P \ block j);
- patient and site status by §3. For arm A4 (constant teacher, declared `none_by_construction` exactly as in checker v2) the status is `not_applicable`.

Expected counts are **not** copied from earlier outputs. The export and the oracle expectations are written and hashed before any check is run.

## 6. Unknown and not_applicable

- `unknown` and `not_applicable` are distinct from `supported` and from each other in every tally.
- When a variant returns `supported` and the truth is:
  - `violated`: **missed violation**;
  - `unknown`: **false supported (incomplete evidence)**;
  - `not_applicable`: **lost not_applicable**.
- A variant `violated` where the truth is `supported` is a **spurious violation**.
- `not_implemented` is tallied separately and earns no agreement credit.
- An established violation with incomplete lineage must stay `violated`; the coverage gap is a separate field.

## 7. Success, failure and interpretation rules

1. **CV-1 holds** if Full matches the truth for every Tier S instance and property, and for every Tier L(B) instance. **Any** mismatch fails CV-1. It is then investigated and reported, and the expectation is **not** edited to match C1. A mismatch traced to a fixture encoding error (graph ≠ spec) is reported as such. It is corrected only through a dated, hashed amendment that leaves the original result in place.
2. **CV-2 holds for a variant** if its observed output equals the oracle's prediction for that variant on every instance. A mismatch means the variant implementation or the prediction is wrong; it is reported.
3. **CV-3 holds** if, for every property a variant implements, each instance where it differs from Full is one where the oracle predicted the difference because of an omitted rule.
4. **Necessity on these fixtures.** Component X is *necessary for distinction D on these fixtures* if the variant that adds X (compared with the next smaller variant) changes at least one instance of D from an error to a match and introduces no new errors. That is the only meaning given to "necessary". It does not mean necessary in general.
5. **CV-4 holds** if, on F2: V2 gives `supported` for all 9 recipients; V3 and Full give `violated` on the site component for recipients 3–8 and `supported` for 0–2; and Full's patient component is `supported` for all 9.
6. **Interpretation of the combination.** The report must say whether results show (a) several parallel checks sharing an instance model, (b) integration, meaning shared instance keying, shared consumed-row semantics and uniform evidence qualification, or (c) an interaction, meaning one component's verdict changes because of another's. Only (c) is called an interaction.
7. **Tier L(C/A)** results are reported as consistency with saved outputs. A consistency mismatch is a reproducibility discrepancy, not a correctness failure.

## 8. Corrections relative to the comparison plan

- **A2-new expected outcome, corrected:**
  - recipient-only check `supported`;
  - recipient-plus-site check `violated`;
  - Full `violated` **for the site-exclusion component**.

  Full need not outperform V3 on this case.
- **Scored patient.** The plan said the scored patient is not stored on ledger targets. That was wrong. Ledger targets carry `source`, which is the donor for B2w (`c1_lineage.py` L224, `synthetic_dependency_checks.teacher`). V1 uses `source`; no new annotation is needed.
- **Variant list:** V4 and V5 are re-specified (§4).
