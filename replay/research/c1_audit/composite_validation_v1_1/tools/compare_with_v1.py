"""Compare v1.1 passing replays with the saved v1 outputs (CV1.1-SPEC section 7, step 5).
Byte equality for the five deterministic output files; semantic equality of the scientific sections of results.json
(tierS, tierL_B, tierL_consistency, cv4, summary). Environment/timing/log fields are reported separately.
Usage: python -B -I compare_with_v1.py --attempt-dir validation/attempt_NN --out <json>
"""
import os, sys, json, hashlib, argparse
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1OUT = os.path.join(os.path.dirname(HERE), "composite_validation_v1", "outputs")
SCI = ["tierS", "tierL_B", "tierL_consistency", "cv4", "summary"]
DET = ["expected_tierS.json", "expected_tierL.json", "tierL_export.json", "per_instance_tierS.csv", "tierL_B_per_instance.csv"]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--attempt-dir", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    v1res = json.load(open(os.path.join(V1OUT, "results.json"), encoding="utf-8"))
    rep = {"v1_outputs_dir": "composite_validation_v1/outputs", "scenarios": {}}
    for sc in ("pass_full", "pass_portable_copy"):
        d = os.path.join(a.attempt_dir, sc)
        gr = json.load(open(os.path.join(d, "gate_report.json"), encoding="utf-8"))
        res = json.load(open(os.path.join(d, "results.json"), encoding="utf-8"))
        byte = {f: gr["output_sha256"].get(f) == sha(os.path.join(V1OUT, f)) for f in DET}
        sem = {k: json.dumps(res[k], sort_keys=True) == json.dumps(v1res[k], sort_keys=True) for k in SCI}
        nonsci = {k: {"v1": v1res.get(k), "v1_1": res.get(k)} for k in ("environment", "wall_s")}
        nonsci["frozen_c1_sha256_equal"] = res["frozen_c1_sha256"] == v1res["frozen_c1_sha256"]
        nonsci["log_expectation_hashes_equal"] = (
            [{k: v for k, v in s.items() if k.endswith("sha256")} for s in res["log"]["stages"]]
            == [{k: v for k, v in s.items() if k.endswith("sha256")} for s in v1res["log"]["stages"]])
        rep["scenarios"][sc] = {"verdict": gr["verdict"], "exit_code": gr["exit_code"], "byte_equal": byte,
                                "scientific_sections_equal": sem, "non_scientific": nonsci,
                                "replay_packages": gr["replay_environment"].get("packages"),
                                "all_scientific_equal": all(byte.values()) and all(sem.values())}
    rep["scientific_result_changed"] = not all(s["all_scientific_equal"] for s in rep["scenarios"].values())
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps({k: {"byte": v["byte_equal"], "sem": v["scientific_sections_equal"]} for k, v in rep["scenarios"].items()}, indent=1))
    print("scientific_result_changed:", rep["scientific_result_changed"])
    sys.exit(1 if rep["scientific_result_changed"] else 0)


if __name__ == "__main__":
    main()
