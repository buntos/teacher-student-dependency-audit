"""Runner for composite validation v1 (CV1-PROTOCOL v1.0). Synthetic only; CPU only; writes only ./outputs/.

Order (enforced):
  0. verify freeze_manifest.json (protocol, fixtures, oracle, variants, runner) and hash the frozen C1 files;
  1. Tier S expectations from the oracle (spec sections only)            -> outputs/expected_tierS.json
  2. Tier L: re-run the unmodified synthetic constructions, export explicit sets only, oracle expectations
                                                                          -> outputs/tierL_export.json, expected_tierL.json
     (no check is run before both expectation files are written and hashed)
  3. Full + variants on Tier S; Full/V1/V2/V3 on Tier L(B); Tier L(C/A) consistency with saved checker-v2 outputs
  4. outputs/results.json, outputs/per_instance_tierS.csv, outputs/tierL_B_per_instance.csv

Usage: python -B run_comparison.py [--skip-large]
"""
import os, sys, json, glob, hashlib, time, csv, platform, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
C1DIR = os.path.normpath(os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "outputs")
sys.path.insert(0, os.path.join(HERE, "reference"))
import oracle as O                                            # noqa: E402  (independent; stdlib only)

FROZEN_C1 = ["checker_v2/c1_checker_v2.py", "checker_v2/lineage_v2.py", "checker_v2/run_synthetic_v2.py",
             "checker_v2/review_regression_tests.py", "checker_v2/outputs/synthetic/synthetic_v2_results.json",
             "checker_v2/outputs/review_regression_tests.json", "synthetic_dependency_checks.py",
             "synthetic_checks_round3.py", "c1_lineage.py"]
S_, V_, U_, NA_, NI_ = "supported", "violated", "unknown", "not_applicable", "not_implemented"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def frozen_files():
    return sorted(["PROTOCOL.md", "fixtures/build_fixtures.py", "reference/oracle.py", "variants.py", "run_comparison.py"]
                  + [os.path.relpath(p, HERE).replace(os.sep, "/") for p in glob.glob(os.path.join(HERE, "fixtures", "*.json"))])


def verify_freeze():
    man = json.load(open(os.path.join(HERE, "freeze_manifest.json")))
    bad = {f: "missing" for f in man["files"] if not os.path.isfile(os.path.join(HERE, f))}
    bad.update({f: "hash mismatch" for f, h in man["files"].items() if f not in bad and sha(os.path.join(HERE, f)) != h})
    extra = [f for f in frozen_files() if f not in man["files"]]
    if bad or extra:
        raise SystemExit(f"FREEZE VIOLATION: {bad} extra={extra}")
    return man


def c1_hashes():
    return {f: sha(os.path.join(C1DIR, f)) for f in FROZEN_C1 if os.path.isfile(os.path.join(C1DIR, f))}


def classify(obs, truth):
    if obs == NI_:
        return "not_implemented"
    if obs == truth:
        return "match"
    if obs == S_:
        return {V_: "missed_violation", U_: "false_supported_incomplete", NA_: "lost_not_applicable"}.get(truth, "other_mismatch")
    if obs == V_ and truth == S_:
        return "spurious_violation"
    return "other_mismatch"


def dump(obj, name):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, default=str)
    return sha(p)


# ====================================================================== Tier L helpers
def run_constructions():
    """Re-run the unmodified constructions with Ledger2 (as checker_v2/run_synthetic_v2.py does). Returns
    {name: (L, te, export)}; the export holds explicit sets only."""
    sys.path.insert(0, os.path.join(C1DIR, "checker_v2"))
    import c1_checker_v2 as C
    S = C.S
    A4_WHY = "synthetic constant class-conditional teacher (as checker_v2/run_synthetic_v2.py A4_SYN_WHY)"

    def go(cfg, D):
        saved = S.Ledger; S.Ledger = C.Ledger2
        try:
            L, art, rec, te, tr, ev = S.run(cfg, D)
        finally:
            S.Ledger = saved
        if any(t["arm"] == "A4" for t in L.targets):
            L.mark_no_generator("A4", A4_WHY)
        exp = {"sites": [str(x) for x in D["tss"].tolist()], "outer": [int(x) for x in rec[("outer",)]],
               "inner": [int(x) for x in rec[("inner",)]],
               "tblock": {str(k[1]): [int(x) for x in v] for k, v in rec.items() if k[0] == "tblock"},
               "donor": {str(k[1]): {str(a): int(b) for a, b in v.items()} for k, v in rec.items() if k[0] == "b2w_src"},
               "targets": [[t["arm"], int(t["key"]), int(t["recipient"])] for t in L.targets],
               "no_generator_arms": ["A4"]}
        return L, [int(i) for i in te], exp

    D = S.make_data(); res = {}
    for name, cfg in S.CONSTRUCTIONS.items():
        res["round2:" + name] = go(cfg, D)
    import synthetic_checks_round3 as R3                     # unmodified; wraps S.teacher on import
    for name, cfg in R3.CONS.items():
        res["round3:" + name] = go(cfg, D)
    return res, C


def consistency(name, L, te, C, saved):
    rnd, nm = name.split(":")
    B, Cc, A = C.check_B_v2(L), C.check_C_v2(L), C.check_A_v2(L, te)
    out = {"label": "CONSISTENCY with saved checker-v2 outputs (not an independent expectation)", "items": {}}
    it = out["items"]
    if rnd == "round2":
        sv = saved["round2"][nm]["v2"]
        it["A"] = {"fresh": [A["status_within_run"], A["status_upstream"]],
                   "saved": [sv["A"]["status_within_run"], sv["A"]["status_upstream"]]}
        for a in sv["B"]:
            it[f"B:{a}"] = {"fresh": [B[a]["counts"], B[a]["n_patient_in_generator_fit"], B[a]["n_site_in_generator_fit"]],
                            "saved": [sv["B"][a]["counts"], sv["B"][a]["n_patient_in_generator_fit"], sv["B"][a]["n_site_in_generator_fit"]]}
        for a in sv["C"]:
            for v in C.VIEWS:
                it[f"C:{a}:{v}"] = {"fresh": Cc[a][v]["status"], "saved": sv["C"][a][v]["status_counts"]}
    else:
        sv = saved["round3"][nm]
        it["A"] = {"fresh": A["status_within_run"], "saved": sv["A_v2"]}
        for a in sv["v2_B"]:
            it[f"B:{a}"] = {"fresh": [B[a]["counts"], B[a]["n_patient_in_generator_fit"]],
                            "saved": [sv["v2_B"][a]["counts"], sv["v2_B"][a]["n_patient_in_generator_fit"]]}
        for a in sv["v2_C_fixed_partitions_and_selection"]:
            it[f"C:{a}:fixed_partitions_and_selection"] = {"fresh": Cc[a]["fixed_partitions_and_selection"]["status"],
                                                          "saved": sv["v2_C_fixed_partitions_and_selection"][a]["status_counts"]}
        for a, st in sv["observed_v2"]["C_broad"].items():
            it[f"C:{a}:broad:aggregate"] = {"fresh": Cc[a]["broad"]["aggregate"]["status"], "saved": st}
    for k, v in it.items():
        v["equal"] = json.loads(json.dumps(v["fresh"], default=str)) == json.loads(json.dumps(v["saved"], default=str))
    out["all_equal"] = all(v["equal"] for v in it.values())
    return out


# ====================================================================== main
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--skip-large", action="store_true"); a = ap.parse_args()
    t0 = time.time(); os.makedirs(OUT, exist_ok=True)
    man = verify_freeze(); c1_before = c1_hashes()
    log = {"protocol": "CV1-PROTOCOL v1.0", "freeze_manifest_utc": man["frozen_utc"], "stages": []}

    # ---------------- stage 1: Tier S expectations (oracle only)
    fx_paths = sorted(glob.glob(os.path.join(HERE, "fixtures", "*.json")))
    fixtures = {json.load(open(p, encoding="utf-8"))["fixture"]: json.load(open(p, encoding="utf-8")) for p in fx_paths}
    expS = {n: O.expect_fixture(fx) for n, fx in fixtures.items()}
    hS = dump(expS, "expected_tierS.json"); log["stages"].append({"stage": 1, "expected_tierS_sha256": hS, "t": round(time.time() - t0, 1)})

    # ---------------- stage 2: Tier L export + expectations (no checks yet)
    constructions, C = ({}, None)
    if not a.skip_large:
        constructions, C = run_constructions()
        export = {n: v[2] for n, v in constructions.items()}
        hX = dump(export, "tierL_export.json")
        expL = {n: O.expect_large(e) for n, e in export.items()}
        hL = dump(expL, "expected_tierL.json")
        log["stages"].append({"stage": 2, "tierL_export_sha256": hX, "expected_tierL_sha256": hL, "t": round(time.time() - t0, 1)})

    # ---------------- stage 3: checks
    import variants as VR                                    # imports the frozen C1 checker
    results = {"tierS": {}, "tierL_B": {}, "tierL_consistency": {}}
    csv_rows = []
    for n, fx in fixtures.items():
        L = VR.build_ledger(fx["graph"])
        obs_rows, A = VR.evaluate_ledger(L, fx["graph"]["held_out"])
        exp_rows = expS[n]
        key = lambda r: (r["arm"], r["recipient"])
        ex = {key(r): r for r in exp_rows}; ob = {key(r): r for r in obs_rows}
        inst_missing = sorted(set(ex) ^ set(ob))
        tallies = {var: {p: {} for p in VR.PROPS} for var in VR.VARIANTS}
        pred_mismatch, full_mismatch, extra_mismatch, cv3 = [], [], [], []
        for k in sorted(set(ex) & set(ob)):
            e, o = ex[k], ob[k]
            for var in VR.VARIANTS:
                for p in VR.PROPS:
                    obs, tru, pre = o["observed"][var][p], e["truth"][p], e["predicted"][var][p]
                    cl = classify(obs, tru)
                    tallies[var][p][cl] = tallies[var][p].get(cl, 0) + 1
                    if obs != pre:
                        pred_mismatch.append({"inst": k, "variant": var, "prop": p, "observed": obs, "predicted": pre})
                    if var == "Full" and obs != tru:
                        full_mismatch.append({"inst": k, "prop": p, "observed": obs, "truth": tru, "derivation": e["derivation"]})
                    if var != "Full" and obs != NI_ and obs != o["observed"]["Full"][p] and pre == e["predicted"]["Full"][p]:
                        cv3.append({"inst": k, "variant": var, "prop": p, "observed": obs, "full": o["observed"]["Full"][p]})
                    csv_rows.append([n, k[0], k[1], o["source"], var, p, obs, tru, pre, cl])
            if o["full_combined_B"] != e["truth_full_combined_B"]:
                extra_mismatch.append({"inst": k, "field": "full_combined_B", "observed": o["full_combined_B"], "truth": e["truth_full_combined_B"]})
            for v in O.VIEWS:
                if o["full_label_coverage_gap"][v] != e["truth_label_coverage_gap"][v]:
                    extra_mismatch.append({"inst": k, "field": f"label_coverage_gap:{v}", "observed": o["full_label_coverage_gap"][v],
                                           "truth": e["truth_label_coverage_gap"][v]})
            if bool(o["full_B_coverage_gap_ops"]) != e["facts"]["generator_gap"]:
                extra_mismatch.append({"inst": k, "field": "B_coverage_gap", "observed": o["full_B_coverage_gap_ops"], "truth": e["facts"]["generator_gap"]})
        profiles = {}
        for k, o in ob.items():
            prof = tuple(o["observed"]["Full"][p] for p in VR.PROPS)
            profiles.setdefault(str(prof), []).append(list(k))
        results["tierS"][n] = {"n_instances": len(ob), "instance_set_mismatch": inst_missing,
                               "full_vs_truth_mismatches": full_mismatch, "full_extra_field_mismatches": extra_mismatch,
                               "variant_vs_prediction_mismatches": pred_mismatch, "cv3_unpredicted_differences": cv3,
                               "tallies": tallies, "full_profiles": profiles,
                               "outer_full": {k: A[k]["status"] for k in ("run", "upstream")}}
    # CV-4 (F2)
    f2 = {(r[1], r[2], r[4], r[5]): r[6] for r in csv_rows if r[0] == "F2_site_only"}
    cv4 = {"V2_recipient_supported_all9": all(f2[("B2", i, "V2", "recipient_fit_exclusion")] == S_ for i in range(9)),
           "V3_site_violated_3to8": all(f2[("B2", i, "V3", "site_exclusion")] == V_ for i in range(3, 9)),
           "V3_site_supported_0to2": all(f2[("B2", i, "V3", "site_exclusion")] == S_ for i in range(3)),
           "Full_site_violated_3to8": all(f2[("B2", i, "Full", "site_exclusion")] == V_ for i in range(3, 9)),
           "Full_site_supported_0to2": all(f2[("B2", i, "Full", "site_exclusion")] == S_ for i in range(3)),
           "Full_patient_supported_all9": all(f2[("B2", i, "Full", "recipient_fit_exclusion")] == S_ for i in range(9))}
    cv4["holds"] = all(cv4.values())
    results["cv4"] = cv4

    # Tier L(B) + consistency
    Lrows = []
    if constructions:
        saved = json.load(open(os.path.join(C1DIR, "checker_v2/outputs/synthetic/synthetic_v2_results.json")))
        for n, (L, te, _) in constructions.items():
            obsB = {(r["arm"], r["key"], r["recipient"]): r for r in VR.evaluate_B_only(L)}
            expB = {(r["arm"], r["key"], r["recipient"]): r for r in expL[n]}
            summ = {"instance_set_equal": set(obsB) == set(expB), "by_arm": {}, "mismatch_examples": []}
            for k in sorted(set(obsB) & set(expB)):
                o, e = obsB[k], expB[k]
                d = summ["by_arm"].setdefault(k[0], {"n": 0, "truth_patient": {}, "truth_site": {}, "Full_patient_match": 0,
                                                    "Full_site_match": 0, "V1_match_truth": 0, "V2_match_truth": 0,
                                                    "V3_site_match_truth": 0, "V1_match_pred": 0, "V2_match_pred": 0,
                                                    "V3_match_pred": 0, "donor_equals_source": 0,
                                                    "site_violation_without_patient_violation": 0})
                d["n"] += 1
                d["truth_patient"][e["truth_patient"]] = d["truth_patient"].get(e["truth_patient"], 0) + 1
                d["truth_site"][e["truth_site"]] = d["truth_site"].get(e["truth_site"], 0) + 1
                d["Full_patient_match"] += o["Full_patient"] == e["truth_patient"]
                d["Full_site_match"] += o["Full_site"] == e["truth_site"]
                d["V1_match_truth"] += o["V1_patient"] == e["truth_patient"]
                d["V2_match_truth"] += o["V2_patient"] == e["truth_patient"]
                d["V3_site_match_truth"] += o["V3_site"] == e["truth_site"]
                d["V1_match_pred"] += o["V1_patient"] == e["scored_patient"]
                d["V2_match_pred"] += o["V2_patient"] == e["binary_patient"]
                d["V3_match_pred"] += o["V3_site"] == e["binary_site"]
                d["donor_equals_source"] += (e["donor"] is None) or (e["donor"] == o["source"])
                d["site_violation_without_patient_violation"] += (e["truth_site"] == V_ and e["truth_patient"] != V_)
                if (o["Full_patient"] != e["truth_patient"] or o["Full_site"] != e["truth_site"]) and len(summ["mismatch_examples"]) < 10:
                    summ["mismatch_examples"].append({"inst": k, "observed": o, "expected": e})
                Lrows.append([n, *k, o["source"], e["donor"], e["truth_patient"], e["truth_site"], o["Full_patient"], o["Full_site"],
                              o["V1_patient"], o["V2_patient"], o["V3_site"]])
            summ["full_matches_all"] = all(d["Full_patient_match"] == d["n"] and d["Full_site_match"] == d["n"] for d in summ["by_arm"].values())
            summ["variants_match_predictions_all"] = all(d["V1_match_pred"] == d["n"] and d["V2_match_pred"] == d["n"]
                                                         and d["V3_match_pred"] == d["n"] for d in summ["by_arm"].values())
            results["tierL_B"][n] = summ
            results["tierL_consistency"][n] = consistency(n, L, te, C, saved)

    # ---------------- stage 4: write
    with open(os.path.join(OUT, "per_instance_tierS.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["fixture", "arm", "recipient", "source", "variant", "property", "observed", "truth", "predicted", "class"])
        w.writerows(csv_rows)
    if Lrows:
        with open(os.path.join(OUT, "tierL_B_per_instance.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["construction", "arm", "key", "recipient", "source", "oracle_donor", "truth_patient",
                                           "truth_site", "Full_patient", "Full_site", "V1_patient", "V2_patient", "V3_site"])
            w.writerows(Lrows)
    c1_after = c1_hashes()
    summary = {
        "CV1_full_correct_tierS": all(not r["full_vs_truth_mismatches"] and not r["full_extra_field_mismatches"]
                                      and not r["instance_set_mismatch"] for r in results["tierS"].values()),
        "CV1_full_correct_tierL_B": all(r["full_matches_all"] and r["instance_set_equal"] for r in results["tierL_B"].values()) if results["tierL_B"] else None,
        "CV2_variants_match_predictions_tierS": all(not r["variant_vs_prediction_mismatches"] for r in results["tierS"].values()),
        "CV2_variants_match_predictions_tierL_B": all(r["variants_match_predictions_all"] for r in results["tierL_B"].values()) if results["tierL_B"] else None,
        "CV3_no_unpredicted_differences": all(not r["cv3_unpredicted_differences"] for r in results["tierS"].values()),
        "CV4_site_isolation": cv4["holds"],
        "tierL_consistency_all_equal": all(r["all_equal"] for r in results["tierL_consistency"].values()) if results["tierL_consistency"] else None,
        "frozen_C1_files_unchanged": c1_before == c1_after}
    results.update({"summary": summary, "log": log, "frozen_c1_sha256": c1_before, "variant_fields": VR.FIELDS,
                    "environment": {"python": platform.python_version(), "checker": VR.C.CHECKER_VERSION},
                    "wall_s": round(time.time() - t0, 1)})
    dump(results, "results.json")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
