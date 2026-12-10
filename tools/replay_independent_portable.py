"""NEW in this repository (not part of the incoming package). Portable variant of independent/replay_independent.py.

The historical independent checker writes its JSON with Path.write_text, which produces CRLF line endings on
Windows. The original wrapper therefore reports a byte mismatch on Windows although the content is identical.
This wrapper runs the same unmodified historical script in a temporary directory and reports:
  - exact_result_bytes_match           raw bytes equal the saved result (expected True on Linux/macOS);
  - newline_normalized_bytes_match     bytes equal after CRLF -> LF normalisation (expected True everywhere).
It fails only if the newline-normalised bytes differ. It never writes into independent/ or revision_evidence/.

Usage: python -B tools/replay_independent_portable.py <new-output.json>
"""
from pathlib import Path
import hashlib, json, shutil, subprocess, sys, tempfile, zipfile

R = Path(__file__).resolve().parents[1] / "independent"
if len(sys.argv) != 2:
    raise SystemExit("usage: replay_independent_portable.py <new-output.json>")
out = Path(sys.argv[1])
if out.exists():
    raise SystemExit(f"refusing to overwrite {out}")
with tempfile.TemporaryDirectory(prefix="c1-independent-portable-") as td:
    d = Path(td)
    for rel in ["review/independent_checks.py", "source/composite_validation_v1.zip"]:
        q = d / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(R / "original" / rel, q)
    with zipfile.ZipFile(d / "source/composite_validation_v1.zip") as z:
        for n in z.namelist():
            p = Path(n)
            if p.is_absolute() or ".." in p.parts:
                raise ValueError("Unsafe archive member")
        z.extractall(d / "input")
    subprocess.run([sys.executable, "-B", str(d / "review/independent_checks.py")], check=True, capture_output=True, text=True)
    fresh = (d / "review/independent_results.json").read_bytes()
old = (R / "original/review/independent_results.json").read_bytes()
norm = fresh.replace(b"\r\n", b"\n")
result = {
    "wrapper": "tools/replay_independent_portable.py (new in this repository)",
    "historical_script_sha256": hashlib.sha256((R / "original/review/independent_checks.py").read_bytes()).hexdigest(),
    "exact_result_bytes_match": fresh == old,
    "newline_normalized_bytes_match": norm == old,
    "historical_result_sha256": hashlib.sha256(old).hexdigest(),
    "recomputed_result_sha256": hashlib.sha256(fresh).hexdigest(),
    "recomputed_newline_normalized_sha256": hashlib.sha256(norm).hexdigest(),
    "scope": "Historical fixture verification only, not independent validation of checker v3 or a medical rerun",
}
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
if not result["newline_normalized_bytes_match"]:
    sys.exit(1)
