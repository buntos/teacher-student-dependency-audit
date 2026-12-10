"""Build dependency_inventory.json for CV1.1 (R2). Run once, before the v1.1 freeze.

Sources of expected hashes (each file records every independent source that names it; all must agree):
  v1_freeze_manifest      composite_validation_v1/freeze_manifest.json (frozen 2026-12-06T22:11:28Z)
  v1_results_frozen_c1    composite_validation_v1/outputs/results.json -> frozen_c1_sha256 (recorded by the v1 run)
  v1_results_log          composite_validation_v1/outputs/results.json -> log.stages (expectation-file hashes)
  review_receipt          independent review rerun_receipt.json (recorded/actual/additional/original_outputs)
  review_manifest         independent review MANIFEST.sha256 (rerun/ and input/ trees)
  amendment_time          SHA-256 of the project file now (2026-12-07)
The file list comes from dependency_trace/dependency_trace.json (audit-hook trace of the frozen v1 runner).
Refuses to overwrite an existing inventory.
"""
import os, sys, json, hashlib, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # composite_validation_v1_1
C1 = os.path.dirname(HERE)                                                   # c1_audit
RESEARCH = os.path.dirname(C1)
V1 = os.path.join(C1, "composite_validation_v1")
REV = os.path.join(HERE, "review_evidence", "extracted", "composite_independent_review")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    out = os.path.join(HERE, "dependency_inventory.json")
    if os.path.exists(out):
        raise SystemExit("dependency_inventory.json exists; record amendments separately")
    trace = json.load(open(os.path.join(HERE, "dependency_trace", "dependency_trace.json"), encoding="utf-8"))
    v1man = json.load(open(os.path.join(V1, "freeze_manifest.json"), encoding="utf-8"))
    v1res = json.load(open(os.path.join(V1, "outputs", "results.json"), encoding="utf-8"))
    rec = json.load(open(os.path.join(REV, "review", "rerun_receipt.json"), encoding="utf-8"))
    revman = {}
    for line in open(os.path.join(REV, "MANIFEST.sha256"), encoding="utf-8"):
        h, p = line.strip().split(None, 1)
        revman[p.lstrip("*")] = h

    sources = {}

    def add(rel, src, h):
        sources.setdefault(rel, {})[src] = h

    for f, h in v1man["files"].items():
        add(f"c1_audit/composite_validation_v1/{f}", "v1_freeze_manifest", h)
    for f, h in v1res["frozen_c1_sha256"].items():
        add(f"c1_audit/{f}", "v1_results_frozen_c1", h)
    st = {k: v for s in v1res["log"]["stages"] for k, v in s.items() if k.endswith("_sha256")}
    for k, f in (("expected_tierS_sha256", "expected_tierS.json"), ("tierL_export_sha256", "tierL_export.json"),
                 ("expected_tierL_sha256", "expected_tierL.json")):
        add(f"c1_audit/composite_validation_v1/outputs/{f}", "v1_results_log", st[k])
    for f, d in rec["recorded_dependency_checks"].items():
        add(f"c1_audit/{f}", "review_receipt", d["actual_sha256"])
    for f, h in rec["additional_import_dependencies_sha256"].items():
        add(f, "review_receipt", h)
    for f, h in rec["original_outputs_sha256"].items():
        add(f"c1_audit/composite_validation_v1/outputs/{f}", "review_receipt", h)
    for p, h in revman.items():
        if p.startswith("rerun/") and not p.startswith("rerun/c1_audit/composite_validation_v1/outputs/"):   # replay outputs excluded
            add(p[len("rerun/"):], "review_manifest", h)
        elif p.startswith("input/composite_validation_v1/"):
            add("c1_audit/" + p[len("input/"):], "review_manifest", h)

    # file classes ---------------------------------------------------------------------------------------
    traced = {v for k, v in trace["project_modules_imported"].items() if not k.startswith(("__main__", "__mp_main__"))}
    opened = {k[len("research/"):] for k, m in trace["project_files_opened"].items()
              if k.startswith("research/") and "__pycache__" not in k and "composite_validation_v1_1/" not in k
              and m == ["r"]}
    cls = {}
    for f in sorted(opened | traced):
        if f.startswith("c1_audit/composite_validation_v1/"):
            cls[f] = "v1_package"
        elif f.endswith(".py") and f in traced:
            cls[f] = "imported_project_module"
        elif f == "c1_audit/checker_v2/outputs/synthetic/synthetic_v2_results.json":
            cls[f] = "baseline_data_read"
        else:
            cls[f] = "hash_snapshot_only"        # opened only by the v1 runner's c1_hashes() before/after snapshot
    for f in ("expected_tierS.json", "expected_tierL.json", "tierL_export.json", "per_instance_tierS.csv",
              "tierL_B_per_instance.csv", "results.json"):
        cls[f"c1_audit/composite_validation_v1/outputs/{f}"] = "v1_reference_output"

    files, problems = {}, []
    for f, c in sorted(cls.items()):
        p = os.path.join(RESEARCH, f)
        now = sha(p)
        src = dict(sources.get(f, {}))
        src["amendment_time"] = now
        if len(set(src.values())) != 1:
            problems.append({f: src})
        files[f] = {"class": c, "sha256": now, "required": True, "expected_hash_sources": src,
                    "independent_prior_record": any(k != "amendment_time" for k in src)}
    if problems:
        raise SystemExit(f"hash sources disagree: {problems}")

    env_rev = rec["environment"]
    inv = {
        "inventory": "CV1.1 dependency inventory",
        "paths_relative_to": "research/ (the --research-root of run_comparison_v1_1.py)",
        "discovery": "tools/trace_dependencies.py audit-hook trace of the frozen v1 runner (dependency_trace/dependency_trace.json); "
                     "imports resolved from the project tree plus every project file opened for reading",
        "class_meaning": {
            "v1_package": "frozen v1 protocol/fixtures/oracle/variants/runner and its freeze manifest",
            "imported_project_module": "project Python module imported (directly or transitively) by the v1 runner",
            "baseline_data_read": "saved checker-v2 output read for Tier L(C/A) consistency",
            "hash_snapshot_only": "not imported; opened only by the v1 runner's before/after hash snapshot (FROZEN_C1)",
            "v1_reference_output": "saved v1 outputs; used only to compare a replay with v1, never as expectations"},
        "files": files,
        "python_packages": {
            "required": {"numpy": "arrays in all constructions", "scipy": "scipy.stats.rankdata in rgw_core",
                         "scikit-learn": "LogisticRegression in rgw_core.logit_fit (synthetic teacher and student fits)"},
            "not_required": {"torch": "imported only inside rgw_core/cv_core/sb_core functions that the comparison never calls"},
            "original_v1_run": {
                "python": v1res["environment"]["python"] + " (recorded by v1 results.json)",
                "numpy": "2.5.2 (NOT recorded by v1; inferred)", "scipy": "1.18.0 (NOT recorded by v1; inferred)",
                "scikit-learn": "1.9.0 (NOT recorded by v1; inferred)",
                "inference_basis": "same project .venv; dist-info directories dated 2026-08-19, before the v1 run on 2026-12-06; "
                                   "checker_v2/outputs/synthetic/synthetic_v2_results.json records numpy 2.5.2, scipy 1.18.0, sklearn 1.9.0"},
            "amendment_trace_replay": {k: trace["replay_environment"][k] for k in ("python", "numpy", "scipy", "scikit-learn", "threads")},
            "independent_review_replay": {"python": env_rev["python"], "numpy": env_rev["numpy"], "scipy": env_rev["scipy"],
                                          "scikit-learn": env_rev["scikit-learn"], "threads": "1 (OPENBLAS/OMP/MKL)",
                                          "result": "byte-identical expectation/export/CSV outputs (review rerun_receipt.json)"},
            "version_policy": "a missing required package rejects the run (exit 3); a version different from original_v1_run is "
                              "recorded as a warning, not a rejection, because the review replay under different versions was "
                              "byte-identical; requirements_replay.txt pins the original (inferred) versions"},
        "real_data": "none required; trace opened no file under data/ or results/ (real_data_or_results_files_opened = [])",
    }
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(inv, f, indent=1)
    print(json.dumps({c: sum(1 for v in files.values() if v["class"] == c) for c in inv["class_meaning"]}, indent=1))
    print("no independent prior record:", [f for f, v in files.items() if not v["independent_prior_record"]])


if __name__ == "__main__":
    main()
