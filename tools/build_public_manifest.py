"""NEW in this repository. Writes manifest_sha256.json for the public tree (a DERIVATIVE of the incoming
package manifest, which is preserved unchanged as provenance/incoming_package_manifest_sha256.json).

The format keeps the key "files" that verify_saved_evidence.py reads. Every tracked file except the manifest
itself is listed. Usage (from the repository root): python -B tools/build_public_manifest.py
"""
from pathlib import Path
import hashlib, json, subprocess

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv"}


def tracked():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        names = [n for n in out.decode("utf-8").split("\0") if n]
        if names:
            return names
    except (OSError, subprocess.CalledProcessError):
        pass
    return [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
            if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS)]


files = {}
for rel in sorted(tracked()):
    if rel == "manifest_sha256.json":
        continue
    files[rel] = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
inc = ROOT / "provenance/incoming_package_manifest_sha256.json"
doc = {
    "release": "teacher-student-dependency-audit public subset",
    "derivative_of": {
        "incoming_package_manifest": "provenance/incoming_package_manifest_sha256.json",
        "incoming_package_manifest_sha256": hashlib.sha256(inc.read_bytes()).hexdigest(),
        "relationship": "Files present in both manifests have identical hashes; this manifest omits excluded files "
                        "(see provenance/public_subset_record.json) and adds files new in this repository.",
    },
    "files": files,
}
(ROOT / "manifest_sha256.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"{len(files)} files listed")
