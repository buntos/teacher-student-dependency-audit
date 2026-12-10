"""Synthetic mechanism tests for checker v2 (no real patient data). Separate from historical-freeze verification.

Usage (from any directory):  python -B c1_audit/checker_v2/run_synthetic_v2.py [--out DIR] [--no-perturbations]
Writes only DIR/synthetic_v2_results.json (default DIR = checker_v2/outputs/synthetic). It never writes next to the
v1 scripts and never creates or edits a freeze file.

Parts
  0. historical_freeze_verification: compares the authentic historical freeze files (if present) with the current
     source files. A missing freeze file or source file is reported as not_checked. This is code-identity evidence
     only and is independent of the synthetic mechanism tests.
  1. Round-2 constructions (v1 synthetic pipeline, unmodified, run with Ledger2): v1 and v2 checks on the same graph,
     expected v2 statuses, and the v1 supplementary perturbations, compared with the frozen verification_results.json.
  2. Round-3 constructions (synthetic_checks_round3.py, unmodified, imported): v1 and v2 checks, conditional views,
     and recipient perturbations, compared with the frozen verification_results_round3.json. The timing benchmark of
     round 3 is not repeated (it is not a check).
"""
import os, sys, json, time, argparse, platform
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import c1_checker_v2 as V                                        # noqa: E402
S = V.S
PROD = os.path.normpath(os.path.join(V.C1, "..", "research_direction_discovery_v1"))
A4_SYN_WHY = "synthetic constant class-conditional teacher: target = +/-log 4 by own label (synthetic_dependency_checks.teacher, A4 block)"

FREEZES = {
    "rna_guided_wsi/protocol_freeze.json": {"sha256": "rna_guided_wsi/RNA_GUIDED_WSI_BASELINE_PROTOCOL.md",
                                            "rgw_core_sha256": "rna_guided_wsi/rgw_core.py",
                                            "rgw_01_pilot_sha256": "rna_guided_wsi/rgw_01_pilot.py",
                                            "rgw_02_analysis_sha256": "rna_guided_wsi/rgw_02_analysis.py",
                                            "rgw_00_preflight_sha256": "rna_guided_wsi/rgw_00_preflight.py"},
    "rna_guided_wsi_cv/protocol_freeze.json": {"protocol": "rna_guided_wsi_cv/RNA_GUIDED_WSI_CONTROLLED_PROTOCOL.md",
                                               "cv_core": "rna_guided_wsi_cv/cv_core.py", "cv_01_run": "rna_guided_wsi_cv/cv_01_run.py",
                                               "cv_02_analysis": "rna_guided_wsi_cv/cv_02_analysis.py",
                                               "cv_00_preflight": "rna_guided_wsi_cv/cv_00_preflight.py"},
    "rna_sparse_budget/sb_freeze.json": {"protocol": "rna_sparse_budget/SB1_PROTOCOL.md", "sb_core": "rna_sparse_budget/sb_core.py",
                                         "sb_01_run": "rna_sparse_budget/sb_01_run.py", "sb_02_analysis": "rna_sparse_budget/sb_02_analysis.py"},
}


def historical_freeze_verification():
    out = {}
    for fz, keys in FREEZES.items():
        p = os.path.join(PROD, fz)
        if not os.path.isfile(p):
            out[fz] = {"status": "not_checked", "reason": "authentic freeze file not present"}
            continue
        rec = json.load(open(p)); items = {}
        for k, rel in keys.items():
            q = os.path.join(PROD, rel)
            if k not in rec:
                items[k] = {"status": "not_checked", "reason": "key absent in freeze file"}
            elif not os.path.isfile(q):
                items[k] = {"file": rel, "status": "not_checked", "reason": "source file not present"}
            else:
                items[k] = {"file": rel, "status": "matches" if S.sha256_file(q) == rec[k] else "mismatch"}
        sts = [v["status"] for v in items.values()]
        out[fz] = {"status": "mismatch" if "mismatch" in sts else ("matches" if all(s == "matches" for s in sts) else "partially_checked"),
                   "frozen_utc": rec.get("frozen_utc"), "items": items}
    return out


def run_with_ledger2(fn, *a, **k):
    saved = S.Ledger; S.Ledger = V.Ledger2
    try:
        return fn(*a, **k)
    finally:
        S.Ledger = saved


def finish_graph(L):
    if any(t["arm"] == "A4" for t in L.targets):
        L.mark_no_generator("A4", A4_SYN_WHY)
    unk = [o for o in L.order if V.lineage_of(L, o)["state"] != "observed"]
    return unk


EXPECT2 = {
    "strict": {"A": "supported", "B": {"B2": "supported"}, "C_broad": {"B2": "supported"}},
    "recipient_label_selection": {"A": "supported", "B": {"B2": "supported"}, "C_broad": {"B2": "violated"}},
    "outer_contamination": {"A": "violated", "B": {"B2": "supported"}, "C_broad": {"B2": "supported"}},
    "v2_analogue": {"A": "supported", "B": {"B2": "supported", "B2w": "violated", "A4": "not_applicable", "A6": "supported"},
                    "C_broad": {"B2": "violated", "B2w": "violated", "A4": "violated", "A6": "violated"}},
}


def compare_v1_v2(B1, C1_, B2, C2):
    """v1 pass booleans vs v2 statuses on the same graph: consistent unless v2 refines a v1 pass to not_applicable/unknown."""
    rows = {}
    for a in B1:
        rows[a] = {"B_v1_pass": B1[a]["pass"], "B_v2_status": B2[a]["status"],
                   "B_v1_n_patient_in_fit": B1[a]["n_patient_in_generator_fit"], "B_v2_n_patient_in_fit": B2[a]["n_patient_in_generator_fit"],
                   "C_v1_flagged": C1_[a]["n_recipient_label_in_ancestry"], "C_v2_broad_violated": C2[a]["broad"]["n_flagged"]}
        rows[a]["same_findings"] = (rows[a]["B_v1_n_patient_in_fit"] == rows[a]["B_v2_n_patient_in_fit"]
                                    and rows[a]["C_v1_flagged"] == rows[a]["C_v2_broad_violated"])
    return rows


def round2(D, perturb, frozen):
    res = {}
    for name, cfg in S.CONSTRUCTIONS.items():
        tc = time.time()
        L, art, rec, te, tr, ev = run_with_ledger2(S.run, cfg, D)
        non_observed = finish_graph(L)
        A1, B1, C1_ = S.check_A(L, te), S.check_B(L), S.check_C(L)
        A2, B2, C2 = V.check_A_v2(L, te), V.check_B_v2(L), V.check_C_v2(L)
        exp = EXPECT2[name]
        obs = {"A": A2["status_within_run"], "B": {a: B2[a]["status"] for a in exp["B"]},
               "C_broad": {a: C2[a]["broad"]["aggregate"]["status"] for a in exp["C_broad"]}}
        r = {"n_ops": len(L.order), "n_targets": len(L.targets), "non_observed_ops": non_observed,
             "v1": {"A": A1["pass_within_run"], "B": {a: B1[a]["pass"] for a in B1}, "C": {a: C1_[a]["pass"] for a in C1_},
                    "matches_frozen_v1_observed": None},
             "v2": {"A": {k: A2[k] for k in ("status_within_run", "status_upstream")} | {"run_n_direct": A2["run"]["n_direct"],
                                                                                          "run_n_direct_via_per_row_parent": A2["run"]["n_direct_via_per_row_parent"]},
                    "B": {a: {k: B2[a][k] for k in ("status", "pass", "counts", "n_patient_in_generator_fit", "n_site_in_generator_fit")} for a in B2},
                    "C": {a: {v: {"status_counts": C2[a][v]["status"], "aggregate": C2[a][v]["aggregate"], "pathways": C2[a][v]["pathways"]}
                              for v in V.VIEWS} for a in C2}},
             "expected_v2": exp, "observed_v2": obs, "v2_as_expected": obs == exp and not non_observed,
             "v1_vs_v2_same_graph": compare_v1_v2(B1, C1_, B2, C2)}
        fv = frozen["constructions"][name]["observed"] if frozen else None
        if fv is not None:
            r["v1"]["matches_frozen_v1_observed"] = ({"A": A1["pass_within_run"], "B": {a: B1[a]["pass"] for a in fv["B"]},
                                                     "C": {a: C1_[a]["pass"] for a in fv["C"]}} == fv)
        if perturb:   # same procedure and seeds as v1 main(); compared with the frozen results
            pa = {}
            frz = {k: v for k, v in rec.items() if k[0] in ("outer", "inner", "tblock", "nest")}
            D1 = dict(D); D1["y"] = D["y"].copy(); D1["y"][te] = 1 - D1["y"][te]
            D1["R"] = D["R"].copy(); D1["R"][te] = D["R"][np.random.RandomState(11).permutation(te)]
            _, a1, *_ = run_with_ledger2(S.run, cfg, D1, frozen=frz)
            pa["outer_labels_flipped_and_outer_RNA_permuted"] = S.diff_training(art, a1, include_te_pred=True)
            D2 = dict(D); D2["W"] = D["W"].copy(); D2["W"][te] = D["W"][te] + np.random.RandomState(12).normal(0, 2, D["W"][te].shape)
            _, a2, *_ = run_with_ledger2(S.run, cfg, D2, frozen=frz)
            pa["outer_WSI_features_perturbed (outer predictions excluded: they legitimately change)"] = S.diff_training(art, a2, include_te_pred=False)
            single = []
            for k in np.random.RandomState(14).choice(te, 8, replace=False):
                D3 = dict(D); D3["y"] = D["y"].copy(); D3["y"][k] = 1 - D3["y"][k]
                _, a3, *_ = run_with_ledger2(S.run, cfg, D3, frozen=frz)
                single.append(S.diff_training(art, a3, include_te_pred=True)["any_training_artifact_changed"])
            pa["single_outer_label_flips (8 patients, one at a time)"] = {"n": len(single), "n_any_training_artifact_changed": int(sum(single))}
            sample = np.random.RandomState(7).choice(tr, 30, replace=False)
            pc = run_with_ledger2(S.perturb_recipient_label, cfg, D, tr, rec, sample)
            pc_re = run_with_ledger2(S.perturb_recipient_label, cfg, D, tr, rec, sample, recompute_blocks=True) if cfg["assign"] == "stratified" else None
            pb = run_with_ledger2(S.perturb_recipient_data, cfg, D, tr, rec, sample, np.random.RandomState(13))
            sp = {"outer_test (assignments frozen; separate from recipient-label check)": pa,
                  "recipient_label_flip_key9 (assignments frozen)": pc,
                  "recipient_label_flip_key9 (teacher blocks recomputed)": pc_re,
                  "recipient_data_and_label_replaced_key9 (assignments + teacher selections frozen)": pb}
            r["supplementary_perturbations"] = S.jsonable(sp)
            if frozen:
                r["perturbations_equal_frozen"] = S.jsonable(sp) == frozen["constructions"][name]["supplementary_perturbations"]
        r["seconds"] = round(time.time() - tc, 1)
        res[name] = r
        print(f"round2 {name:26s} v2 {obs} expected={r['v2_as_expected']} v1==frozen={r['v1']['matches_frozen_v1_observed']} "
              f"pert==frozen={r.get('perturbations_equal_frozen')} ({r['seconds']}s)", flush=True)
    return res


def round3(D, perturb, frozen):
    import synthetic_checks_round3 as R3                         # unmodified; wraps S.teacher on import
    from c1_lineage import conditional_C
    res = {}
    for name, cfg in R3.CONS.items():
        L, art, rec, te, tr, ev = run_with_ledger2(S.run, cfg, D)
        non_observed = finish_graph(L)
        B1, C1_ = S.check_B(L), S.check_C(L); cond1 = conditional_C(L)
        A2, B2, C2 = V.check_A_v2(L, te), V.check_B_v2(L), V.check_C_v2(L)
        exp = R3.EXPECT[name]
        exp_v2 = {"B": {a: ("supported" if v else "violated") for a, v in exp["B"].items()},
                  "C_broad": {a: ("supported" if v else "violated") for a, v in exp["C_broad"].items()},
                  "C_fixed_sel_violated": dict(exp.get("C_fixed_sel_flagged", {}))}
        if "A4" in cfg["arms"]:
            exp_v2["B"]["A4"] = "not_applicable"
        obs = {"B": {a: B2[a]["status"] for a in exp_v2["B"]},
               "C_broad": {a: C2[a]["broad"]["aggregate"]["status"] for a in exp_v2["C_broad"]},
               "C_fixed_sel_violated": {a: C2[a]["fixed_partitions_and_selection"]["n_flagged"] > 0 for a in exp_v2["C_fixed_sel_violated"]}}
        r = {"A_v2": A2["status_within_run"], "expected_v2": exp_v2, "observed_v2": obs,
             "v2_as_expected": obs == exp_v2 and not non_observed,
             "views_v2_equal_v1_counts": all(C2[a][v]["n_flagged"] == cond1[a][v]["n_flagged"] for a in cond1
                                             for v in ("broad", "fixed_partitions", "fixed_partitions_and_selection")),
             "v1_vs_v2_same_graph": compare_v1_v2(B1, C1_, B2, C2),
             "v2_B": {a: {k: B2[a][k] for k in ("status", "counts", "n_patient_in_generator_fit")} for a in B2},
             "v2_C_fixed_partitions_and_selection": {a: {"status_counts": C2[a]["fixed_partitions_and_selection"]["status"],
                                                         "pathways": C2[a]["fixed_partitions_and_selection"]["pathways"]} for a in C2}}
        if frozen:
            fz = frozen["constructions"][name]
            r["v1_equal_frozen"] = (S.jsonable({a: {k: v for k, v in B1[a].items() if k != "examples"} for a in B1}) == fz["B"]
                                    and S.jsonable(cond1) == fz["C_conditional"])
        if perturb:
            rng = np.random.RandomState(11); samp = rng.choice(tr, 30, replace=False)
            pdat = run_with_ledger2(S.perturb_recipient_data, cfg, D, tr, rec, samp, np.random.RandomState(12))
            plab = run_with_ledger2(S.perturb_recipient_label, cfg, D, tr, rec, samp)
            r["perturb_recipient_data_and_label_generator"] = S.jsonable(pdat)
            r["perturb_recipient_label_own_target"] = S.jsonable(plab)
            # agreement of the v2 B verdict with the generator perturbation, per arm
            r["B2w_generator_changed_vs_v2_violated"] = {"generator_changed": pdat["B2w"]["generator_changed"], "n": pdat["B2w"]["n"],
                                                         "v2_B2w_status": B2["B2w"]["status"]}
            if frozen:
                r["perturbations_equal_frozen"] = (S.jsonable(pdat) == fz["perturb_recipient_data_and_label_generator"]
                                                   and S.jsonable(plab) == fz["perturb_recipient_label_own_target"])
        res[name] = r
        print(f"round3 {name:22s} v2 expected={r['v2_as_expected']} views==v1={r['views_v2_equal_v1_counts']} "
              f"v1==frozen={r.get('v1_equal_frozen')} pert==frozen={r.get('perturbations_equal_frozen')}", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "outputs", "synthetic"))
    ap.add_argument("--no-perturbations", action="store_true"); a = ap.parse_args()
    t0 = time.time(); D = S.make_data()
    def load(n):
        p = os.path.join(V.C1, n)
        return json.load(open(p)) if os.path.isfile(p) else None
    fr2, fr3 = load("verification_results.json"), load("verification_results_round3.json")
    out = {"label": "SYNTHETIC MECHANISM TESTS (checker v2) - not evidence about the historical runs",
           "checker": V.CHECKER_VERSION,
           "historical_freeze_verification": historical_freeze_verification(),
           "frozen_v1_results_available": {"round2": fr2 is not None, "round3": fr3 is not None},
           "round2": round2(D, not a.no_perturbations, fr2), "round3": round3(D, not a.no_perturbations, fr3)}
    import scipy, sklearn
    out["all_v2_as_expected"] = all(r["v2_as_expected"] for k in ("round2", "round3") for r in out[k].values())
    out["environment"] = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__}
    out["wall_s"] = round(time.time() - t0, 1)
    os.makedirs(a.out, exist_ok=True)
    json.dump(S.jsonable(out), open(os.path.join(a.out, "synthetic_v2_results.json"), "w"), indent=1, default=str)
    print("ALL_V2_AS_EXPECTED", out["all_v2_as_expected"], "freeze:",
          {k: v["status"] for k, v in out["historical_freeze_verification"].items()}, "wall", out["wall_s"])


if __name__ == "__main__":
    main()
