"""Gated runner for composite validation, CV1.1 amendment (CV1.1-SPEC v1.0). Synthetic only; CPU only.

What changes relative to v1 (review findings R2, R3):
  * PRE-FLIGHT: every file in dependency_inventory.json must exist under --research-root and match its pinned SHA-256
    BEFORE any comparison code is imported. Missing -> exit 3; hash mismatch -> exit 4. Required Python packages
    must import (missing -> exit 3); version differences are recorded as warnings.
  * EXECUTION: the FROZEN v1 runner (composite_validation_v1/run_comparison.py, unmodified) is executed in-process
    with its output directory redirected to --out. Scientific logic is therefore identical to v1.
  * GATE: after v1 has written its diagnostic outputs, required criteria are evaluated, gate_report.json is written,
    and only then the process exits:  0 PASS | 1 FAIL (a criterion is false or coverage is incomplete)
    | 2 INCOMPLETE (a required tier was skipped; never reported as a pass) | 3 dependency missing
    | 4 dependency hash mismatch | 5 runtime error.
  * Coverage requirements (CV1.1-SPEC section 4) prevent an empty or partial comparison from passing vacuously.
  * Every project module actually imported must be in the inventory and loaded from --research-root.

Usage: python -B -I run_comparison_v1_1.py [--research-root R] [--out DIR] [--skip-large]
In-memory fault injection (tests only): main(argv, pre_run_hook=f) calls f(v1_runner_module) before execution.
"""
import os, sys, json, hashlib, time, platform, argparse, traceback, csv

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = "CV1.1-SPEC v1.0"
EXIT = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2, "DEPENDENCY_MISSING": 3, "DEPENDENCY_HASH_MISMATCH": 4, "RUNTIME_ERROR": 5}

# ---------------------------------------------------------------- coverage requirements (CV1.1-SPEC section 4)
# Structural denominators of the declared fixtures/constructions (target enumeration), not expected verdicts.
REQ_TIER_S = {"F1_valid_grouped_oof": 9, "F2_site_only": 9, "F3_cross_block_reassignment": 18,
              "F4a_pooled_label_selection": 9, "F4b_stratified_partition": 9, "F5a_missing_lineage_off_path": 9,
              "F5b_missing_lineage_on_path": 9, "F5c_generator_lineage_partial": 9,
              "F5d_reassignment_with_generator_gap": 18, "F6_hard_label_no_generator": 27, "F7_terminal_pooled_fit": 9}
N_PROPS, N_VARIANTS = 7, 7
REQ_TIER_L = {"round2:strict": {"B2": 606}, "round2:recipient_label_selection": {"B2": 606},
              "round2:outer_contamination": {"B2": 606},
              "round2:v2_analogue": {"B2": 606, "A6": 606, "B2w": 606, "A4": 606},
              "round3:v2_analogue": {"B2": 606, "A6": 606, "B2w": 606, "A4": 606},
              "round3:pooled_within_block": {"B2": 606, "A6": 606, "B2w": 606, "A4": 606},
              "round3:nested_within_block": {"B2": 606, "A6": 606, "B2w": 606}}
REQ_CONSISTENCY = {"A": 7, "B": 18, "C": 42}
V1_SUMMARY_FLAGS = {"CV1_full_correct_tierS": "S", "CV2_variants_match_predictions_tierS": "S",
                    "CV3_no_unpredicted_differences": "S", "CV4_site_isolation": "S",
                    "CV1_full_correct_tierL_B": "L", "CV2_variants_match_predictions_tierL_B": "L",
                    "tierL_consistency_all_equal": "L", "frozen_C1_files_unchanged": "S"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, default=str)


def preflight(root, inv):
    missing, mismatch, ok = [], [], {}
    for rel, d in inv["files"].items():
        p = os.path.join(root, *rel.split("/"))
        if not os.path.isfile(p):
            missing.append(rel)
        else:
            h = sha(p)
            (ok.__setitem__(rel, h) if h == d["sha256"] else mismatch.append({"file": rel, "expected": d["sha256"], "actual": h}))
    pk, pk_missing, warnings = {}, [], []
    from importlib import metadata
    orig = inv["python_packages"]["original_v1_run"]
    for name in inv["python_packages"]["required"]:
        try:
            v = metadata.version(name)
            pk[name] = v
            o = orig.get(name, "").split(" ")[0]
            if o and v != o:
                warnings.append(f"{name} {v} differs from original v1 run {o} (inferred)")
        except metadata.PackageNotFoundError:
            pk_missing.append(name)
    return {"files_checked": len(inv["files"]), "files_ok": len(ok), "missing_files": missing,
            "hash_mismatches": mismatch, "missing_packages": pk_missing, "package_versions": pk,
            "version_warnings": warnings}


def crit(status, detail):
    return {"status": status, "detail": detail}


def evaluate(root, out, inv, skip_large, R):
    res = json.load(open(os.path.join(out, "results.json"), encoding="utf-8"))
    sm = res["summary"]
    c = {}
    # (a) v1 scientific criteria; skipped tiers are explicit
    for flag, tier in V1_SUMMARY_FLAGS.items():
        v = sm.get(flag)
        if v is None:
            c[flag] = crit("skipped" if (tier == "L" and skip_large) else "fail",
                           "tier L skipped by --skip-large" if (tier == "L" and skip_large) else "criterion not evaluated")
        else:
            c[flag] = crit("pass" if v is True else "fail", v)
    # (b) coverage, Tier S
    ts = res["tierS"]
    got = {n: r["n_instances"] for n, r in ts.items()}
    c["coverage_tierS_fixtures_and_targets"] = crit(
        "pass" if got == REQ_TIER_S and all(not r["instance_set_mismatch"] for r in ts.values()) else "fail",
        {"required": REQ_TIER_S, "observed": got, "total_required": sum(REQ_TIER_S.values()), "total_observed": sum(got.values())})
    with open(os.path.join(out, "per_instance_tierS.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    n_t = sum(REQ_TIER_S.values())
    full_cells = sum(1 for r in rows if r["variant"] == "Full")
    c["coverage_tierS_cells"] = crit(
        "pass" if (len(rows) == n_t * N_VARIANTS * N_PROPS and full_cells == n_t * N_PROPS) else "fail",
        {"csv_rows_required": n_t * N_VARIANTS * N_PROPS, "csv_rows_observed": len(rows),
         "full_cells_required": n_t * N_PROPS, "full_cells_observed": full_cells})
    # (c) coverage, Tier L
    if skip_large:
        for k in ("coverage_tierL_B_records", "coverage_tierL_consistency_items"):
            c[k] = crit("skipped", "tier L skipped by --skip-large")
    else:
        obs = {}
        for n, r in res["tierL_B"].items():
            obs[n] = {a: d["n"] for a, d in r["by_arm"].items()}
        okL = obs == REQ_TIER_L and all(r["instance_set_equal"] for r in res["tierL_B"].values())
        c["coverage_tierL_B_records"] = crit("pass" if okL else "fail",
                                             {"required_total": sum(sum(v.values()) for v in REQ_TIER_L.values()),
                                              "observed_total": sum(sum(v.values()) for v in obs.values()),
                                              "observed": obs})
        kinds = {"A": 0, "B": 0, "C": 0}
        for r in res["tierL_consistency"].values():
            for k in r["items"]:
                kinds[k.split(":")[0]] += 1
        c["coverage_tierL_consistency_items"] = crit("pass" if kinds == REQ_CONSISTENCY else "fail",
                                                     {"required": REQ_CONSISTENCY, "observed": kinds,
                                                      "total_observed": sum(kinds.values())})
    # (d) dependencies unchanged during the run and imports resolved from the inventory
    post = {rel: sha(os.path.join(root, *rel.split("/"))) for rel in inv["files"]}
    changed = [rel for rel, h in post.items() if h != inv["files"][rel]["sha256"]]
    c["dependencies_unchanged_during_run"] = crit("pass" if not changed else "fail", changed)
    rootn = os.path.normcase(os.path.normpath(root))
    stray, outside = [], []
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if not f:
            continue
        fn = os.path.normcase(os.path.normpath(os.path.abspath(f)))
        if fn.startswith(rootn + os.sep):
            rel = os.path.relpath(os.path.abspath(f), root).replace(os.sep, "/")
            if rel not in inv["files"] and not rel.startswith("c1_audit/composite_validation_v1_1/"):
                stray.append(rel)
        elif name in ("c1_checker_v2", "synthetic_dependency_checks", "synthetic_checks_round3", "c1_lineage",
                      "verify_b2w_independent", "rgw_core", "tp53_common", "cv_core", "sb_core", "oracle", "variants",
                      "run_comparison"):
            outside.append({name: f})
    c["imports_resolved_from_inventory"] = crit("pass" if not stray and not outside else "fail",
                                                {"not_in_inventory": stray, "loaded_outside_root": outside})
    return c, res


def main(argv=None, pre_run_hook=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--research-root", default=os.path.normpath(os.path.join(HERE, "..", "..")))
    ap.add_argument("--out", default=os.path.join(HERE, "outputs"))
    ap.add_argument("--inventory", default=os.path.join(HERE, "dependency_inventory.json"))
    ap.add_argument("--skip-large", action="store_true")
    a = ap.parse_args(argv)
    root, out = os.path.abspath(a.research_root), os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    if os.listdir(out):
        raise SystemExit(f"--out {out} is not empty; each run needs a fresh directory")
    t0 = time.time()
    for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(v, "1")
    inv = json.load(open(a.inventory, encoding="utf-8"))
    report = {"spec": SPEC, "runner": "run_comparison_v1_1.py", "utc_start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "args": {"skip_large": a.skip_large, "research_root_basename": os.path.basename(root)},
              "inventory_sha256": sha(a.inventory),
              "replay_environment": {"python": platform.python_version(), "platform": platform.platform(),
                                     "threads": {v: os.environ.get(v) for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}},
              "original_v1_environment": inv["python_packages"]["original_v1_run"],
              "fault_injection": pre_run_hook is not None}

    def finish(verdict, **extra):
        report.update(extra)
        report.update({"verdict": verdict, "exit_code": EXIT[verdict], "wall_s": round(time.time() - t0, 1)})
        write_json(os.path.join(out, "gate_report.json"), report)          # diagnostics first ...
        print(json.dumps({"verdict": verdict, "exit_code": EXIT[verdict]}, indent=1))
        return EXIT[verdict]                                                # ... exit status second

    pf = preflight(root, inv)
    report["preflight"] = pf
    report["replay_environment"]["packages"] = pf["package_versions"]
    if pf["missing_files"] or pf["missing_packages"]:
        return finish("DEPENDENCY_MISSING", comparison_executed=False)
    if pf["hash_mismatches"]:
        return finish("DEPENDENCY_HASH_MISMATCH", comparison_executed=False)

    v1dir = os.path.join(root, "c1_audit", "composite_validation_v1")
    try:
        sys.path.insert(0, v1dir)
        import run_comparison as R                                           # frozen v1 runner, hash-verified above
        R.OUT = out
        if pre_run_hook:
            pre_run_hook(R)
        saved_argv = sys.argv
        sys.argv = ["run_comparison.py"] + (["--skip-large"] if a.skip_large else [])
        try:
            R.main()
        finally:
            sys.argv = saved_argv
    except BaseException as e:                                               # includes SystemExit from v1 freeze check
        return finish("RUNTIME_ERROR", comparison_executed=True, error=repr(e), traceback=traceback.format_exc())

    try:
        criteria, res = evaluate(root, out, inv, a.skip_large, R)
    except Exception as e:
        return finish("RUNTIME_ERROR", comparison_executed=True, error=repr(e), traceback=traceback.format_exc())
    st = [v["status"] for v in criteria.values()]
    verdict = "FAIL" if "fail" in st else ("INCOMPLETE" if "skipped" in st else "PASS")
    return finish(verdict, comparison_executed=True, criteria=criteria,
                  failed=[k for k, v in criteria.items() if v["status"] == "fail"],
                  skipped=[k for k, v in criteria.items() if v["status"] == "skipped"],
                  output_sha256={f: sha(os.path.join(out, f)) for f in sorted(os.listdir(out)) if f != "gate_report.json"})


if __name__ == "__main__":
    sys.exit(main())
