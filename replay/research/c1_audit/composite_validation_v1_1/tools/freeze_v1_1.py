"""Write freeze_manifest_v1_1.json (CV1.1-SPEC section 7). Refuses if a manifest or validation/ already exists.
Amendments get a new manifest name passed with --name (e.g. freeze_manifest_v1_1_a1.json)."""
import os, sys, json, hashlib, datetime, argparse
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["CV1_1_SPEC.md", "run_comparison_v1_1.py", "tests/test_gates.py", "dependency_inventory.json",
         "tools/trace_dependencies.py", "tools/build_inventory.py", "tools/compare_with_v1.py", "tools/freeze_v1_1.py",
         "dependency_trace/dependency_trace.json"]
ap = argparse.ArgumentParser(); ap.add_argument("--name", default="freeze_manifest_v1_1.json")
ap.add_argument("--amendment", default=None); ap.add_argument("--extra", nargs="*", default=[]); a = ap.parse_args()
p = os.path.join(HERE, a.name)
if os.path.exists(p):
    raise SystemExit(f"{a.name} exists")
if a.amendment is None and os.path.exists(os.path.join(HERE, "validation")):
    raise SystemExit("validation/ exists: the initial freeze must precede every validation run")
sha = lambda f: hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest()
man = {"spec": "CV1.1-SPEC v1.0", "amendment": a.amendment,
       "frozen_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
       "files": {f: sha(f) for f in FILES + a.extra}}
json.dump(man, open(p, "w", encoding="utf-8", newline="\n"), indent=1)
print(json.dumps(man, indent=1))
