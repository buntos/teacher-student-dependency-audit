"""NEW in this repository. Recomputes the protocol/freeze identity checks recorded in
revision_evidence/protocol_identity.json, and checks every included protocol/config/code file whose
name appears in a freeze record. Standard library only. Usage: python -B tools/verify_protocols.py
"""
from pathlib import Path
import hashlib, json, sys

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(rel):
    return json.loads((EV / rel).read_text(encoding="utf-8"))


report, ok = {}, True
# 1. The four identities saved in revision_evidence/protocol_identity.json
cv = load("original_protocols/rna_guided_wsi_cv/protocol_freeze.json")
sb = load("original_protocols/rna_sparse_budget/sb_freeze.json")
ext = load("protocols/teacher_only_v2_repeat0_ext/freeze.json")["sha256"]
pv2 = load("protocols/teacher_only_pilot_v2/freeze.json")["sha256"]
recomputed = {
    "rna_guided_wsi_cv": {"protocol_sha256": sha(EV / "original_protocols/rna_guided_wsi_cv/RNA_GUIDED_WSI_CONTROLLED_PROTOCOL.md")},
    "rna_sparse_budget": {"protocol_sha256": sha(EV / "original_protocols/rna_sparse_budget/SB1_PROTOCOL.md")},
    "ext/ext_run.py": {"sha256": sha(EV / "reconstruction_code/teacher_only_v2_repeat0_ext/ext_run.py")},
    "v2/PILOT_PROTOCOL_v2.md": {"sha256": sha(EV / "protocols/teacher_only_pilot_v2/PILOT_PROTOCOL_v2.md")},
}
recomputed["rna_guided_wsi_cv"]["freeze_match"] = recomputed["rna_guided_wsi_cv"]["protocol_sha256"] == cv["protocol"]
recomputed["rna_sparse_budget"]["freeze_match"] = recomputed["rna_sparse_budget"]["protocol_sha256"] == sb["protocol"]
recomputed["ext/ext_run.py"]["freeze_match"] = recomputed["ext/ext_run.py"]["sha256"] == ext["ext/ext_run.py"]
recomputed["v2/PILOT_PROTOCOL_v2.md"]["freeze_match"] = (recomputed["v2/PILOT_PROTOCOL_v2.md"]["sha256"]
                                                         == ext["v2/PILOT_PROTOCOL_v2.md"] == pv2["pilot_v2/PILOT_PROTOCOL_v2.md"])
saved = json.loads((ROOT / "revision_evidence/protocol_identity.json").read_text(encoding="utf-8"))
report["protocol_identity_recomputed_equals_saved"] = recomputed == saved
report["protocol_identity"] = recomputed
ok &= report["protocol_identity_recomputed_equals_saved"] and all(v["freeze_match"] for v in recomputed.values())

# 2. Other included files named in freeze records (matched by file name; hash must equal)
freeze_hashes = {}
for f in EV.rglob("*freeze*.json"):
    d = json.loads(f.read_text(encoding="utf-8"))
    for k, h in (d.get("sha256") or {}).items():
        freeze_hashes.setdefault(Path(k).name, set()).add(h)
checked = {}
for p in sorted(EV.rglob("*")):
    if p.is_file() and p.name in freeze_hashes and "freeze" not in p.name:
        rel = p.relative_to(ROOT).as_posix()
        checked[rel] = sha(p) in freeze_hashes[p.name]
report["files_matching_their_freeze_record"] = checked
ok &= all(checked.values())
report["ok"] = bool(ok)
print(json.dumps(report, indent=2))
sys.exit(0 if ok else 1)
