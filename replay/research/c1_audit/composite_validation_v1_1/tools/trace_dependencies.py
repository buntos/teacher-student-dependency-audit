"""Dependency discovery for composite validation v1 (CV1.1 amendment, R2).

Runs the FROZEN v1 runner in-process (unchanged code) with its output directory redirected to a disposable
directory, and records with a Python audit hook:
  - every module imported from the project tree (transitive imports included),
  - every file opened under the project root (reads and writes, with mode),
  - every file opened outside the project root that is not part of the Python installation,
  - numerical-library versions and BLAS thread settings of THIS replay environment.
The v1 outputs/ directory is never written. Real patient data must not appear in the opened-file list; the
trace asserts that no file under <ROOT>/data or <ROOT>/results is opened.

Usage: python -B -I trace_dependencies.py --research-root <.../research> --out <dir>
"""
import os, sys, json, hashlib, argparse, platform, time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--research-root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    research = os.path.normpath(os.path.abspath(a.research_root))
    project = os.path.dirname(research)
    out = os.path.abspath(a.out)
    run_out = os.path.join(out, "replay_outputs")
    os.makedirs(run_out, exist_ok=False)
    v1 = os.path.join(research, "c1_audit", "composite_validation_v1")
    py_prefixes = tuple(os.path.normcase(os.path.normpath(p)) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix})

    opened = {}

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            p = os.path.normpath(os.path.abspath(os.fsdecode(args[0])))
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
            opened.setdefault(p, set()).add(mode or "r")
    sys.addaudithook(hook)

    sys.path.insert(0, v1)
    before = set(sys.modules)
    import run_comparison as R                         # frozen v1 runner (unmodified)
    R.OUT = run_out
    sys.argv = ["run_comparison.py"]
    t0 = time.time()
    R.main()
    wall = round(time.time() - t0, 1)

    mods = {}
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if not f:
            continue
        f = os.path.normpath(os.path.abspath(f))
        if os.path.normcase(f).startswith(os.path.normcase(research) + os.sep):
            mods[name] = os.path.relpath(f, research).replace(os.sep, "/")

    proj_files, other_files = {}, {}
    for p, modes in opened.items():
        nc = os.path.normcase(p)
        if nc.startswith(os.path.normcase(project) + os.sep):
            rel = os.path.relpath(p, project).replace(os.sep, "/")
            proj_files[rel] = sorted(modes)
        elif not nc.startswith(py_prefixes) and os.path.isfile(p):
            other_files[p] = sorted(modes)
    forbidden = [f for f in proj_files if f.startswith(("data/", "results/"))]

    import numpy, scipy, sklearn
    from importlib import metadata
    pkg_map = metadata.packages_distributions()
    third = {}
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if "." in name or not f or "site-packages" not in f.replace("\\", "/"):
            continue
        for dist in pkg_map.get(name, []):
            try:
                third[name] = {"distribution": dist, "version": metadata.version(dist)}
            except metadata.PackageNotFoundError:
                pass
    trace = {
        "third_party_top_level_imported": dict(sorted(third.items())),
        "tool": "trace_dependencies.py (CV1.1)",
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "research_root_basename": os.path.basename(research),
        "project_modules_imported": dict(sorted(mods.items())),
        "project_files_opened": dict(sorted(proj_files.items())),
        "other_non_python_files_opened": dict(sorted(other_files.items())),
        "real_data_or_results_files_opened": forbidden,
        "replay_environment": {"python": platform.python_version(), "implementation": platform.python_implementation(),
                               "platform": platform.platform(), "numpy": numpy.__version__, "scipy": scipy.__version__,
                               "scikit-learn": sklearn.__version__,
                               "threads": {v: os.environ.get(v) for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}},
        "wall_s": wall,
        "replay_output_sha256": {f: sha(os.path.join(run_out, f)) for f in sorted(os.listdir(run_out))},
    }
    with open(os.path.join(out, "dependency_trace.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(trace, f, indent=1)
    print(json.dumps({k: trace[k] for k in ("project_modules_imported", "real_data_or_results_files_opened", "replay_environment")}, indent=1))
    if forbidden:
        raise SystemExit(f"real data/results files were opened: {forbidden}")


if __name__ == "__main__":
    main()
