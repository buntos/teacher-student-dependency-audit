"""Build the portable CV1.1 review bundle (R2). Synthetic code/data only; no real patient data.

Layout of the ZIP (top folder c1_composite_validation_v1_1_bundle/):
  BUNDLE_README.md, MANIFEST.sha256
  research/<every file in dependency_inventory.json>          (pinned project dependencies + v1 package + v1 outputs)
  research/c1_audit/composite_validation_v1/{freeze.py, comparison_report.md}   (rest of the v1 package)
  research/c1_audit/composite_validation_v1_1/...             (harness, spec, docs, validation records, review files)
Excluded: __pycache__, dependency_trace/replay_outputs (regenerable; hashes kept in dependency_trace.json),
          review_evidence/extracted (the original review ZIP is included instead).
Usage: python -B -I build_bundle.py --zip <path.zip>   (refuses to overwrite)
"""
import os, sys, json, hashlib, zipfile, argparse

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH = os.path.normpath(os.path.join(HERE, "..", ".."))
TOP = "c1_composite_validation_v1_1_bundle"
EXCL = ("__pycache__", "dependency_trace/replay_outputs", "review_evidence/extracted")

README = """# C1 composite validation v1.1: portable review bundle

Synthetic data and code only. No real patient data are included or read.

## Layout

- `research/`: a minimal copy of the project tree.
  - Every file pinned in `research/c1_audit/composite_validation_v1_1/dependency_inventory.json`.
  - The complete frozen v1 package and its outputs.
  - The v1.1 harness.
- `MANIFEST.sha256`: SHA-256 of every file in this bundle.

## Setup

1. Install Python 3.12. The original run recorded 3.12.3.
2. Install the packages in `research/c1_audit/composite_validation_v1_1/requirements_replay.txt`, pinned to the original run's versions (inferred). The independent review reproduced byte-identical outputs with numpy 2.3.5, scipy 1.17.0 and scikit-learn 1.8.0.
3. Set `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1` and `MKL_NUM_THREADS=1`. The runner sets these if they are unset.

## Run

From the bundle root:

    sha256sum -c MANIFEST.sha256
    python -B -I research/c1_audit/composite_validation_v1_1/run_comparison_v1_1.py --research-root research --out <new empty dir>
    python -B -I research/c1_audit/composite_validation_v1_1/tests/test_gates.py --record-dir <new dir>

The runner checks all 37 inventoried files before running anything. A missing file gives exit 3, a hash mismatch exit 4.

It then replays the frozen v1 runner. The replay re-runs the existing synthetic pipelines, including their small synthetic teacher and student fits, and takes about 15 s on one CPU.

Finally it writes `gate_report.json`. Exit codes: 0 PASS, 1 FAIL, 2 INCOMPLETE (a tier was skipped), 5 runtime error.

Note that `tests/test_gates.py` resolves `--research-root` relative to its own location, which is `research/` in this bundle.

## Read first

- `research/c1_audit/composite_validation_v1_1/README.md`
- `research/c1_audit/composite_validation_v1_1/review_closure.md`
"""


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--zip", required=True); a = ap.parse_args()
    if os.path.exists(a.zip):
        raise SystemExit("zip exists")
    inv = json.load(open(os.path.join(HERE, "dependency_inventory.json"), encoding="utf-8"))
    files = {}
    for rel in inv["files"]:
        files["research/" + rel] = os.path.join(RESEARCH, *rel.split("/"))
    v1 = os.path.join(RESEARCH, "c1_audit", "composite_validation_v1")
    for f in ("freeze.py", "comparison_report.md"):
        files[f"research/c1_audit/composite_validation_v1/{f}"] = os.path.join(v1, f)
    for dp, dn, fn in os.walk(HERE):
        rel_dir = os.path.relpath(dp, HERE).replace(os.sep, "/")
        if any(rel_dir == e or rel_dir.startswith(e + "/") or rel_dir.endswith("__pycache__") for e in EXCL):
            continue
        for f in fn:
            rel = (rel_dir + "/" + f).lstrip("./") if rel_dir != "." else f
            files["research/c1_audit/composite_validation_v1_1/" + rel] = os.path.join(dp, f)
    bad = [k for k in files if k.split("/")[1] in ("data", "results")]
    assert not bad, bad
    man = "".join(f"{sha(p)}  {k}\n" for k, p in sorted(files.items()))
    with zipfile.ZipFile(a.zip, "w", zipfile.ZIP_DEFLATED) as z:
        for k, p in sorted(files.items()):
            z.write(p, f"{TOP}/{k}")
        z.writestr(f"{TOP}/BUNDLE_README.md", README)
        z.writestr(f"{TOP}/MANIFEST.sha256", man + f"{hashlib.sha256(README.encode()).hexdigest()}  BUNDLE_README.md\n")
    print(json.dumps({"files": len(files) + 2, "zip_sha256": sha(a.zip), "zip_bytes": os.path.getsize(a.zip)}))


if __name__ == "__main__":
    main()
