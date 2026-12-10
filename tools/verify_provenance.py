"""NEW in this repository. Checks the relationship between the public tree and the incoming package.

1. Every file in provenance/public_subset_record.json "included" exists here with its original hash.
2. Each such hash equals the incoming package manifest (provenance/incoming_package_manifest_sha256.json).
3. No "excluded" path is present in the tree.
4. manifest_sha256.json lists exactly the files on disk (excluding itself and .git) with matching hashes.
Standard library only; no model code is imported. Usage: python -B tools/verify_provenance.py
"""
from pathlib import Path
import hashlib, json, sys

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", "__pycache__", ".venv", "venv"}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


rec = json.loads((ROOT / "provenance/public_subset_record.json").read_text(encoding="utf-8"))
inc = json.loads((ROOT / "provenance/incoming_package_manifest_sha256.json").read_text(encoding="utf-8"))["files"]
pub = json.loads((ROOT / "manifest_sha256.json").read_text(encoding="utf-8"))
problems = []
for e in rec["included"]:
    p = ROOT / e["path"]
    if not p.is_file():
        problems.append(("missing_included", e["path"]))
    elif sha(p) != e["sha256"] or inc.get(e["path"]) != e["sha256"]:
        problems.append(("hash_differs_from_incoming", e["path"]))
for e in rec["excluded"]:
    if (ROOT / e["path"]).exists() and e["path"] not in ("README.md", "manifest_sha256.json"):
        problems.append(("excluded_present", e["path"]))
if sha(ROOT / "provenance/incoming_package_manifest_sha256.json") != rec["incoming_package"]["internal_manifest_sha256"]:
    problems.append(("incoming_manifest_copy_changed", "provenance/incoming_package_manifest_sha256.json"))
def tree_files():
    """Tracked files in a git checkout; otherwise (e.g. the release ZIP) files on disk, ignoring local
    environments and the documented command outputs (new-*.json)."""
    try:
        import subprocess
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        names = {n for n in out.decode("utf-8").split("\0") if n}
        if names:
            return names
    except (OSError, subprocess.CalledProcessError):
        pass
    return {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
            if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP) and not p.name.startswith("new-")}


on_disk = tree_files() - {"manifest_sha256.json"}
listed = set(pub["files"])
problems += [("unlisted_file", x) for x in sorted(on_disk - listed)]
problems += [("listed_but_missing", x) for x in sorted(listed - on_disk)]
problems += [("public_manifest_hash_mismatch", x) for x in sorted(on_disk & listed) if sha(ROOT / x) != pub["files"][x]]
new_files = sorted(listed - {e["path"] for e in rec["included"]})
report = {"included_verified": len(rec["included"]), "excluded_absent": len(rec["excluded"]),
          "public_manifest_entries": len(listed), "new_in_repository": new_files, "problems": problems,
          "ok": not problems}
print(json.dumps(report, indent=2))
sys.exit(0 if report["ok"] else 1)
