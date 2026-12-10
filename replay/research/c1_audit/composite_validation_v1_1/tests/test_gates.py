"""Gate validation for run_comparison_v1_1.py (CV1.1-SPEC section 6). Each scenario runs in its own subprocess
with a fresh output directory. Faults are injected only (i) in memory via pre_run_hook or (ii) in DISPOSABLE copies
of the inventoried tree under a temporary directory. No frozen artifact is modified.

Scenarios and required outcome (exit code, verdict):
  pass_full              project tree, all tiers                              -> 0 PASS
  pass_portable_copy     disposable copy holding ONLY inventoried files       -> 0 PASS
  injected_mismatch      one F1 expected status changed in memory             -> 1 FAIL (CV1_full_correct_tierS)
  coverage_vacuous       fixture F7 hidden from the frozen runner in memory   -> 1 FAIL (coverage_tierS_*)
  missing_dependency     disposable copy without tp53_common.py               -> 3 DEPENDENCY_MISSING, no comparison
  hash_mismatch          disposable copy, one byte appended to a module       -> 4 DEPENDENCY_HASH_MISMATCH, no comparison
  skip_tier              project tree, --skip-large                           -> 2 INCOMPLETE, tier-L criteria "skipped"

Usage: python -B -I tests/test_gates.py --record-dir <new dir>
Writes <record-dir>/<scenario>/{gate_report.json, stdout.txt} and <record-dir>/validation_summary.json; exits nonzero
if any scenario deviates from its required outcome.
"""
import os, sys, json, shutil, subprocess, tempfile, argparse, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # composite_validation_v1_1
RESEARCH = os.path.normpath(os.path.join(HERE, "..", ".."))
RUNNER = os.path.join(HERE, "run_comparison_v1_1.py")
INV = os.path.join(HERE, "dependency_inventory.json")

DRIVER = r'''
import sys, json
sys.path.insert(0, sys.argv[1])
import run_comparison_v1_1 as G
mode = sys.argv[2]
def hook(R):
    if mode == "injected_mismatch":
        orig = R.O.expect_fixture
        def injected(fx):
            rows = orig(fx)
            if fx["fixture"] == "F1_valid_grouped_oof":
                rows[0]["truth"]["recipient_fit_exclusion"] = "violated"
            return rows
        R.O.expect_fixture = injected
    elif mode == "coverage_vacuous":
        import glob as _g, types
        def g2(pattern):
            return [p for p in _g.glob(pattern) if "F7_terminal_pooled_fit" not in p]
        R.glob = types.SimpleNamespace(glob=g2)
sys.exit(G.main(sys.argv[3:], pre_run_hook=hook))
'''

SCEN = {
    "pass_full":          {"root": "project", "args": [], "hook": None, "exit": 0, "verdict": "PASS"},
    "pass_portable_copy": {"root": "copy", "args": [], "hook": None, "exit": 0, "verdict": "PASS"},
    "injected_mismatch":  {"root": "project", "args": [], "hook": "injected_mismatch", "exit": 1, "verdict": "FAIL",
                           "must_fail": ["CV1_full_correct_tierS"]},
    "coverage_vacuous":   {"root": "project", "args": [], "hook": "coverage_vacuous", "exit": 1, "verdict": "FAIL",
                           "must_fail": ["coverage_tierS_fixtures_and_targets", "coverage_tierS_cells"]},
    "missing_dependency": {"root": "copy", "delete": "research_direction_discovery_v1/tp53_pilot/tp53_common.py",
                           "args": [], "hook": None, "exit": 3, "verdict": "DEPENDENCY_MISSING"},
    "hash_mismatch":      {"root": "copy", "tamper": "c1_audit/synthetic_checks_round3.py",
                           "args": [], "hook": None, "exit": 4, "verdict": "DEPENDENCY_HASH_MISMATCH"},
    "skip_tier":          {"root": "project", "args": ["--skip-large"], "hook": None, "exit": 2, "verdict": "INCOMPLETE",
                           "must_skip": ["CV1_full_correct_tierL_B", "CV2_variants_match_predictions_tierL_B",
                                         "tierL_consistency_all_equal", "coverage_tierL_B_records",
                                         "coverage_tierL_consistency_items"]},
}


def make_copy(dst):
    inv = json.load(open(INV, encoding="utf-8"))
    for rel in inv["files"]:
        s = os.path.join(RESEARCH, *rel.split("/")); d = os.path.join(dst, *rel.split("/"))
        os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(s, d)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--record-dir", required=True)
    ap.add_argument("--only", nargs="*"); a = ap.parse_args()
    rec = os.path.abspath(a.record_dir); os.makedirs(rec, exist_ok=False)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    summary = {"python": sys.executable.replace(os.sep, "/").split("/")[-1], "scenarios": {}}
    for name, sc in SCEN.items():
        if a.only and name not in a.only:
            continue
        tmp = tempfile.mkdtemp(prefix=f"cv11_{name}_")
        try:
            root = RESEARCH
            if sc["root"] == "copy":
                root = os.path.join(tmp, "research"); make_copy(root)
                if sc.get("delete"):
                    os.remove(os.path.join(root, *sc["delete"].split("/")))
                if sc.get("tamper"):
                    with open(os.path.join(root, *sc["tamper"].split("/")), "ab") as f:
                        f.write(b"\n# injected byte change (disposable copy)\n")
            out = os.path.join(tmp, "out")
            argv = ["--research-root", root, "--out", out] + sc["args"]
            if sc["hook"]:
                cmd = [sys.executable, "-B", "-I", "-c", DRIVER, HERE, sc["hook"]] + argv
            else:
                cmd = [sys.executable, "-B", "-I", RUNNER] + argv
            t0 = time.time()
            p = subprocess.run(cmd, capture_output=True, text=True, env=env)
            d = os.path.join(rec, name); os.makedirs(d)
            with open(os.path.join(d, "stdout.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(p.stdout + ("\n--- stderr ---\n" + p.stderr if p.stderr else ""))
            gp = os.path.join(out, "gate_report.json")
            gr = json.load(open(gp, encoding="utf-8")) if os.path.isfile(gp) else None
            if gr:
                shutil.copy2(gp, os.path.join(d, "gate_report.json"))
                if os.path.isfile(os.path.join(out, "results.json")):
                    shutil.copy2(os.path.join(out, "results.json"), os.path.join(d, "results.json"))
            checks = {"exit_code": p.returncode == sc["exit"],
                      "gate_report_written_before_exit": gr is not None,
                      "verdict": bool(gr) and gr["verdict"] == sc["verdict"]}
            if gr and sc["verdict"].startswith("DEPENDENCY"):
                checks["comparison_not_executed"] = gr.get("comparison_executed") is False
                checks["fault_named"] = (sc.get("delete") in gr["preflight"]["missing_files"]) if sc.get("delete") else \
                    any(m["file"] == sc["tamper"] for m in gr["preflight"]["hash_mismatches"])
            for k in sc.get("must_fail", []):
                checks[f"fails:{k}"] = bool(gr) and gr["criteria"][k]["status"] == "fail"
            for k in sc.get("must_skip", []):
                checks[f"skipped:{k}"] = bool(gr) and gr["criteria"][k]["status"] == "skipped"
            if gr and sc["verdict"] in ("PASS", "INCOMPLETE"):
                checks["no_failed_criteria"] = gr["failed"] == []
            if gr and name == "injected_mismatch":
                checks["only_injected_criterion_failed"] = gr["failed"] == ["CV1_full_correct_tierS"]
            summary["scenarios"][name] = {"required_exit": sc["exit"], "observed_exit": p.returncode,
                                          "required_verdict": sc["verdict"], "observed_verdict": gr and gr["verdict"],
                                          "failed_criteria": gr and gr.get("failed"), "skipped_criteria": gr and gr.get("skipped"),
                                          "checks": checks, "ok": all(checks.values()), "wall_s": round(time.time() - t0, 1),
                                          "output_sha256": gr and gr.get("output_sha256")}
            print(name, "OK" if all(checks.values()) else "DEVIATION", p.returncode, gr and gr["verdict"], flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    summary["all_ok"] = all(s["ok"] for s in summary["scenarios"].values())
    with open(os.path.join(rec, "validation_summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, indent=1)
    sys.exit(0 if summary["all_ok"] else 1)


if __name__ == "__main__":
    main()
