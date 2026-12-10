"""Reproduce independent-review findings R1-R4 on the v1 checker, then run the v2 regression tests.
Synthetic graphs only; no real patient data is read. Writes only the JSON given by --out.

Usage: python -B review_regression_tests.py [--out PATH] [--old-bundle PATH_TO_c1_review_bundle.zip]
  --old-bundle is optional; when given, R4 is reproduced by running the ORIGINAL synthetic entry point inside a
  temporary extraction of that bundle (it cannot touch the project tree). Without it, R4 reproduction is not_checked.
"""
import os, sys, json, argparse, subprocess, tempfile, zipfile, platform
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import c1_checker_v2 as V                                       # noqa: E402
S = V.S                                                         # v1 module, unmodified
from c1_lineage import check_isolation as check_isolation_v1    # noqa: E402  (v1, unmodified)

RESULTS = {"reproduction_v1": {}, "tests_v2": {}}


def rec_test(name, got, expected, note=""):
    ok = got == expected
    RESULTS["tests_v2"][name] = {"observed": got, "expected": expected, "pass": ok, "note": note}
    print(("PASS " if ok else "FAIL ") + name, got if not ok else "", flush=True)
    return ok


def G(ledger_cls):
    return ledger_cls(tss=["site0", "site1", "site2", "site3"])


DC = {"state": "declared_complete", "boundary": "BND-TEST", "why": "synthetic test graph; all reads declared"}


# ------------------------------------------------------------------ graphs from the review (and variants)
def terminal_fit(cls, lineage=True):
    L = G(cls); kw = {"lineage": DC} if (lineage and cls is V.Ledger2) else {}
    L.declare("test_features", "apply", False, W=[1], receives=[1], **kw)
    L.declare("training_fit", "model_fit", True, parents=["test_features"], consumes={"test_features": [1]}, label=[0], **kw)
    return L


def with_downstream(cls):
    L = terminal_fit(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("outer_prediction", "predict", False, parents=["training_fit"], W=[1], receives=[1], **kw)
    return L


def legit_prediction(cls):
    L = G(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("fit", "model_fit", True, W=[0], label=[0], **kw)
    L.declare("prediction", "predict", False, parents=["fit"], W=[1], receives=[1], **kw)
    return L


def excluded_parent_rows(cls):
    """Per-row feature op over train (0, 2) and held-out (1) rows; the pooled fit consumes only rows 0 and 2."""
    L = G(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("features_all", "apply", False, W=[0, 1, 2], receives=[0, 1, 2], **kw)
    L.declare("fit", "model_fit", True, parents=["features_all"], consumes={"features_all": [0, 2]}, label=[0, 2], **kw)
    L.declare("prediction", "predict", False, parents=["fit", "features_all"], W=[1], receives=[1], **kw)
    return L


def unrestricted_parent_rows(cls):
    """Same as above but the pooled fit declares no `consumes`: by v1 semantics it consumes every row of the parent."""
    L = G(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("features_all", "apply", False, W=[0, 1, 2], receives=[0, 1, 2], **kw)
    L.declare("fit", "model_fit", True, parents=["features_all"], label=[0, 2], **kw)
    return L


def partition_exempt(cls):
    """Membership op reads held-out labels to build folds: exempt in A (legitimate role)."""
    L = G(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("labels", "label_definition", False, label=[0, 1, 2], receives=[0, 1, 2], **kw)
    L.declare("outer_membership", "membership", True, parents=["labels"], label=[0, 1, 2], receives=[0, 1, 2], **kw)
    L.declare("fit", "model_fit", True, parents=["outer_membership"], W=[0, 2], label=[0, 2], **kw)
    return L


def upstream_origin(cls):
    """Upstream pooled op consumes held-out rows via a per-row upstream parent; in-run fit is clean."""
    L = G(cls); kw = {"lineage": DC} if cls is V.Ledger2 else {}
    L.declare("U:rows", "apply", False, R=[0, 1, 2], receives=[0, 1, 2], scope="upstream", **kw)
    L.declare("U:hvg", "upstream_preprocess_fit", True, parents=["U:rows"], scope="upstream", **kw)
    L.declare("fit", "model_fit", True, parents=["U:hvg", "U:rows"], consumes={"U:rows": [0, 2]}, label=[0, 2], **kw)
    return L


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=os.path.join(HERE, "outputs", "review_regression_tests.json"))
    ap.add_argument("--old-bundle", default=None); a = ap.parse_args()

    # =============================================== 1. reproduce R1-R4 on v1 (unmodified functions)
    R = RESULTS["reproduction_v1"]
    L = terminal_fit(S.Ledger, lineage=False)
    A = S.check_A(L, [1])
    R["R1_terminal_fit"] = {"v1_pass_within_run": A["pass_within_run"], "fit_propagated_data":
                            {k: sorted(v) for k, v in L.ops["training_fit"]["inf"]["data"].items()},
                            "reproduced": A["pass_within_run"] is True and sorted(L.ops["training_fit"]["inf"]["data"]["model_fit"]) == [0, 1]}
    R["R1_with_downstream"] = {"v1_pass_within_run": S.check_A(with_downstream(S.Ledger), [1])["pass_within_run"]}
    R["R1_legit_prediction"] = {"v1_pass_within_run": S.check_A(legit_prediction(S.Ledger), [1])["pass_within_run"]}
    R["R1_isolation_equivalent"] = {"v1_check_isolation_pass_run_origin":
                                    check_isolation_v1(terminal_fit(S.Ledger, False), [1], ["training_fit"])["pass_run_origin"]}
    R["R1_isolation_equivalent"]["reproduced"] = R["R1_isolation_equivalent"]["v1_check_isolation_pass_run_origin"] is True
    L = S.Ledger(tss=["site0", "site1"])
    L.declare("imported_model", "model_fit", True, status="missing_fit_lineage")
    L.declare("prediction", "predict", False, parents=["imported_model"], W=[0], receives=[0])
    L.target("missing_lineage", 0, 0, "prediction", ["imported_model"], 0)
    a1, b1, c1 = S.check_A(L, [1])["pass_within_run"], S.check_B(L)["missing_lineage"]["pass"], S.check_C(L)["missing_lineage"]["pass"]
    R["R2_missing_lineage"] = {"v1_A": a1, "v1_B": b1, "v1_C": c1, "reproduced": a1 is True and b1 is True and c1 is True}
    L = S.Ledger(tss=["site0", "site1"])
    L.declare("constant", "own_label_direct", False, label=[0], receives=[0])
    L.target("A4", 0, 0, "constant", [], 0)
    b = S.check_B(L)["A4"]
    R["R3_no_generator"] = {"v1_B_pass": b["pass"], "v1_n_without_fitted_generator": b["n_without_fitted_generator"],
                            "reproduced": b["pass"] is True and b["n_without_fitted_generator"] == 1}
    # R4: original synthetic entry point inside a temporary extraction of the previous bundle
    if a.old_bundle and os.path.isfile(a.old_bundle):
        with tempfile.TemporaryDirectory() as td:
            zipfile.ZipFile(a.old_bundle).extractall(td)
            freeze_present = os.path.isfile(os.path.join(td, "research_direction_discovery_v1", "rna_guided_wsi", "protocol_freeze.json"))
            p = subprocess.run([sys.executable, "-B", os.path.join(td, "c1_audit", "synthetic_dependency_checks.py")],
                               cwd=td, capture_output=True, text=True, timeout=600)
            tail = [l for l in p.stderr.strip().splitlines() if l.strip()][-1:] if p.stderr else []
            tail = [l.replace(td.replace("\\", "\\\\"), "<tmpdir>").replace(td, "<tmpdir>") for l in tail]   # no local paths in output
            R["R4_original_entry_point"] = {"bundle": os.path.basename(a.old_bundle), "freeze_file_in_bundle": freeze_present,
                                            "returncode": p.returncode, "stderr_last_line": tail,
                                            "reproduced": p.returncode != 0 and any("FileNotFoundError" in l and "protocol_freeze.json" in l for l in tail)}
    else:
        R["R4_original_entry_point"] = {"status": "not_checked", "reason": "--old-bundle not given"}
    print("reproduction:", json.dumps({k: v.get("reproduced", v.get("status")) for k, v in R.items()}), flush=True)

    # =============================================== 2. v2 regression tests
    L2 = V.Ledger2
    # --- R1: check A
    A = V.check_A_v2(terminal_fit(L2), [1])
    rec_test("R1_terminal_fit_flagged", (A["status_within_run"], A["run"]["n_direct"], A["run"]["n_direct_via_per_row_parent"]),
             ("violated", 1, 1), "review counterexample: pooled fit consumes held-out row 1 through a per-row parent")
    A = V.check_A_v2(with_downstream(L2), [1])
    rec_test("R1_with_downstream_prediction", (A["status_within_run"], A["run"]["n_direct"], A["run"]["n_inherited"]),
             ("violated", 1, 1), "flagged at the fit (direct) and at the prediction (inherited)")
    A = V.check_A_v2(legit_prediction(L2), [1])
    rec_test("R1_legitimate_heldout_prediction", A["status_within_run"], "supported", "per-patient prediction on held-out features is allowed")
    A = V.check_A_v2(excluded_parent_rows(L2), [1])
    rec_test("R1_parent_rows_excluded_by_consumes", A["status_within_run"], "supported",
             "parent contains held-out row 1 but the fit consumes only rows 0 and 2")
    A = V.check_A_v2(unrestricted_parent_rows(L2), [1])
    rec_test("R1_parent_rows_unrestricted", A["status_within_run"], "violated",
             "no consumes restriction: the pooled fit consumes all parent rows (v1 declared semantics)")
    A = V.check_A_v2(partition_exempt(L2), [1])
    rec_test("R1_partition_construction_exempt", A["status_within_run"], "supported", "membership reads held-out labels by design")
    A = V.check_A_v2(upstream_origin(L2), [1])
    rec_test("R1_upstream_vs_run_origin", (A["status_within_run"], A["status_upstream"]), ("supported", "violated"),
             "upstream op consumes held-out rows: upstream origin, not in-run")
    # --- R1: check_isolation
    I = V.check_isolation_v2(terminal_fit(L2), [1], ["training_fit"])
    rec_test("R1_isolation_terminal_fit", I["status_run_origin"], "violated")
    I = V.check_isolation_v2(excluded_parent_rows(L2), [1], ["fit"])
    rec_test("R1_isolation_parent_rows_excluded", I["status_run_origin"], "supported")
    I = V.check_isolation_v2(legit_prediction(L2), [1], ["prediction"])
    rec_test("R1_isolation_legitimate_prediction", I["status_run_origin"], "supported")

    # --- R2: lineage completeness
    def missing_graph(state="missing", fit_reads=None, generator=True):
        L = L2(tss=["site0", "site1"])
        lin = {"state": state, "why": "fit imported; training set not documented"} if state in ("missing", "declared_partial") else (DC if state == "declared_complete" else None)
        L.declare("imported_model", "model_fit", True, lineage=lin, **(fit_reads or {}))
        L.declare("prediction", "predict", False, parents=["imported_model"], W=[0], receives=[0], lineage=DC)
        L.target("t", 0, 0, "prediction", ["imported_model"] if generator else [], 0)
        return L
    for state in ("missing", None):
        L = missing_graph(state)
        got = (V.check_A_v2(L, [1])["status_within_run"], V.check_B_v2(L)["t"]["status"], V.check_C_v2(L)["t"]["broad"]["aggregate"]["status"])
        rec_test(f"R2_missing_lineage_{state or 'unspecified'}", got, ("unknown", "unknown", "unknown"),
                 "review counterexample (empty reads, lineage not complete) must not pass")
    L = missing_graph("missing", fit_reads={"label": [0], "W": [0]})
    b = V.check_B_v2(L)["t"]
    rec_test("R2_violation_retained_despite_gap", (b["status"], b["n_violated_with_coverage_gap"]), ("violated", 1),
             "recipient 0 is a documented read of a fit whose remaining lineage is missing")
    L = missing_graph("declared_complete", fit_reads={"label": [1], "W": [1]})
    L.set_values("imported_model", "unavailable")
    b = V.check_B_v2(L)["t"]
    rec_test("R2_values_unavailable_lineage_complete", (b["status"], b["n_generator_values_unavailable"]), ("supported", 1),
             "missing weights/logits alone do not make known fit membership unknown")
    L = G(L2); L.declare("x", "model_fit", True, W=[0], label=[0])
    rec_test("R2_default_declare_is_unspecified", V.lineage_of(L, "x")["state"], "unspecified")
    try:
        G(L2).declare("x", "model_fit", True, lineage={"state": "declared_complete"}); err = None
    except AssertionError as e:
        err = "AssertionError"
    rec_test("R2_declared_complete_requires_boundary", err, "AssertionError")
    L = G(S.Ledger); L.declare("x", "model_fit", True, W=[0], label=[0])
    rec_test("R2_v1_ledger_ops_treated_unspecified", V.check_A_v2(L, [1])["status_within_run"], "unknown",
             "a v1 ledger without lineage metadata cannot yield supported")

    # --- R3: not_applicable and mixed denominators
    L = L2(tss=["site0", "site1"]); L.declare("constant", "target_construct", False, label=[0], receives=[0], lineage=DC)
    L.target("A4", 0, 0, "constant", [], 0); L.mark_no_generator("A4", "constant own-label teacher by construction")
    b = V.check_B_v2(L)["A4"]
    rec_test("R3_no_generator_by_construction", (b["status"], b["pass"], b["counts"]["not_applicable"]), ("not_applicable", None, 1))
    L = L2(tss=["site0", "site1"]); L.declare("constant", "target_construct", False, label=[0], receives=[0], lineage=DC)
    L.target("A4", 0, 0, "constant", [], 0)
    b = V.check_B_v2(L)["A4"]
    rec_test("R3_empty_generator_unmarked_is_unknown", (b["status"], b["pass"]), ("unknown", None))
    L = L2(tss=["site0", "site1", "site2"])
    L.declare("fit", "model_fit", True, W=[2], label=[2], lineage=DC)
    L.declare("pred", "predict", False, parents=["fit"], W=[0, 1], receives=[0, 1], lineage=DC)
    L.declare("c", "target_construct", False, label=[0, 1], receives=[0, 1], lineage=DC)
    L.target("mix", 0, 0, "pred", ["fit"], 0); L.target("mix", 0, 1, "c", [], 1, generator_status="none_by_construction")
    L.target("mix", 0, 2, "pred", [], 2, generator_status="expected_unidentified")
    b = V.check_B_v2(L)["mix"]
    rec_test("R3_mixed_denominators", (b["counts"], b["status"], b["pass"], b["denominator_assessable"]),
             ({"supported": 1, "violated": 0, "unknown": 1, "not_applicable": 1}, "unknown", None, 1))
    rec_test("R3_boolean_compat", [V.tri(s) for s in V.STATUSES], [True, False, None, None])
    try:
        L = G(L2); L.declare("f", "model_fit", True, W=[0], lineage=DC); L.target("A4", 0, 0, "f", ["f"], 0)
        L.mark_no_generator("A4", "x"); err = None
    except ValueError:
        err = "ValueError"
    rec_test("R3_cannot_mark_target_with_generator_as_free", err, "ValueError")

    RESULTS["all_v2_tests_pass"] = all(t["pass"] for t in RESULTS["tests_v2"].values())
    RESULTS["n_tests"] = len(RESULTS["tests_v2"]); RESULTS["n_pass"] = sum(t["pass"] for t in RESULTS["tests_v2"].values())
    RESULTS["all_findings_reproduced"] = all(v.get("reproduced", False) for k, v in RESULTS["reproduction_v1"].items()
                                             if k in ("R1_terminal_fit", "R1_isolation_equivalent", "R2_missing_lineage", "R3_no_generator", "R4_original_entry_point"))
    RESULTS["environment"] = {"python": platform.python_version(), "checker": V.CHECKER_VERSION}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(S.jsonable(RESULTS), open(a.out, "w"), indent=1, default=str)
    print(f"v2 tests {RESULTS['n_pass']}/{RESULTS['n_tests']} pass; findings reproduced: {RESULTS['all_findings_reproduced']}")


if __name__ == "__main__":
    main()
