"""Independent expected outcomes for composite validation v1 (CV1-PROTOCOL v1.0, sections 3-6).

INDEPENDENCE
  - Python standard library only. Imports NO C1 module (no c1_checker_v2, lineage_v2, c1_lineage,
    synthetic_dependency_checks) and reads no checker output.
  - Tier S: reads only the `spec` section of each fixture (explicit sets, donor maps, label / gap paths, held-out
    findings). Tier L(B): reads only the explicit-set export (sites, fold vectors, teacher blocks, donor maps, target
    instance list); generating-fit rows are derived here as P_key \\ block(d(i)).

For every instance and property it returns the TRUTH (protocol semantics) and the PREDICTED output of every variant.
"""
import json, sys

S, V, U, NA, NI = "supported", "violated", "unknown", "not_applicable", "not_implemented"
# cut categories per view (protocol section 3; literal, not imported)
CUTS = {"broad": {"label_definition"},
        "fixed_partitions": {"label_definition", "membership", "teacher_assignment"},
        "fixed_partitions_and_selection": {"label_definition", "membership", "teacher_assignment", "select"}}
VIEWS = list(CUTS)
VARIANTS = ["V0", "V1", "V2", "V3", "V4", "V5", "Full"]
PROPS = (["outer_isolation_run", "outer_isolation_upstream", "recipient_fit_exclusion", "site_exclusion"]
         + [f"label_ancestry:{v}" for v in VIEWS])
IMPLEMENTS = {"V0": {"outer_isolation_run", "outer_isolation_upstream"},
              "V1": {"recipient_fit_exclusion"},
              "V2": {"recipient_fit_exclusion"},
              "V3": {"recipient_fit_exclusion", "site_exclusion"},
              "V4": {"recipient_fit_exclusion", "site_exclusion"} | {f"label_ancestry:{v}" for v in VIEWS},
              "V5": set(PROPS), "Full": set(PROPS)}


# ------------------------------------------------------------------ fit / site exclusion
def fit_exclusion(recipient, scored, gen_rows, gen_complete, gen_status, site):
    """gen_rows: list of row sets (one per generating fit); gen_complete: list of bools. Returns truth + binary preds."""
    rows = set().union(*gen_rows) if gen_rows else set()
    sites_in = {site[k] for k in rows}
    pat, sit = recipient in rows, site[recipient] in sites_in
    if gen_status == "none_by_construction":
        truth_p = truth_s = NA
    elif not gen_rows:
        truth_p = truth_s = U
    else:
        gap = not all(gen_complete)
        truth_p = V if pat else (U if gap else S)
        truth_s = V if sit else (U if gap else S)
    binary_p = V if pat else S                      # binary variants: lineage / generator status ignored
    binary_s = V if sit else S
    scored_p = V if scored in rows else S           # V1: scored patient instead of recipient
    full_combined = V if V in (truth_p, truth_s) else (U if U in (truth_p, truth_s) else (NA if truth_p == NA else S))
    return {"truth_patient": truth_p, "truth_site": truth_s, "binary_patient": binary_p, "binary_site": binary_s,
            "scored_patient": scored_p, "full_combined": full_combined,
            "facts": {"recipient_in_rows": pat, "site_in_rows": sit, "scored_in_rows": scored in rows,
                      "n_rows": len(rows), "generator_gap": bool(gen_rows) and not all(gen_complete)}}


# ------------------------------------------------------------------ label ancestry
def label_ancestry(label_paths, gap_paths, cats):
    out = {}
    for v, cut in CUTS.items():
        def uncut(path):
            return not any(cats.get(o) in cut for o in path)
        lab = any(uncut(p) for p in label_paths); gap = any(uncut(p) for p in gap_paths)
        out[v] = {"truth": V if lab else (U if gap else S), "binary": V if lab else S, "coverage_gap": gap}
    return out


# ------------------------------------------------------------------ outer isolation
def outer(spec_outer):
    out = {}
    for origin in ("run", "upstream"):
        d = spec_outer[origin]
        viol, inc = bool(d["violating_ops"]), bool(d["incomplete_ops"])
        out[origin] = {"truth": V if viol else (U if inc else S), "binary": V if viol else S}
    return out


def predict(truth, binary, scored=None):
    """Per-variant predicted outputs for one instance: {variant: {prop: status}}."""
    pv = {}
    for var in VARIANTS:
        pv[var] = {}
        for p in PROPS:
            if p not in IMPLEMENTS[var]:
                pv[var][p] = NI
            elif var == "Full":
                pv[var][p] = truth[p]
            elif var == "V1":
                pv[var][p] = scored
            else:
                pv[var][p] = binary[p]
    return pv


def expect_fixture(fx):
    sp = fx["spec"]; site = {int(k): v for k, v in sp["site"].items()}; cats = sp["categories"]
    o = outer(sp["outer"]); res = []
    for t in sp["targets"]:
        gens = t["generator"]
        fe = fit_exclusion(t["recipient"], t["source"], [set(sp["fits"][g]["rows"]) for g in gens],
                           [sp["fits"][g]["complete"] for g in gens], t["generator_status"], site)
        la = label_ancestry(t["label_paths"], t["gap_paths"], cats)
        truth = {"outer_isolation_run": o["run"]["truth"], "outer_isolation_upstream": o["upstream"]["truth"],
                 "recipient_fit_exclusion": fe["truth_patient"], "site_exclusion": fe["truth_site"],
                 **{f"label_ancestry:{v}": la[v]["truth"] for v in VIEWS}}
        binary = {"outer_isolation_run": o["run"]["binary"], "outer_isolation_upstream": o["upstream"]["binary"],
                  "recipient_fit_exclusion": fe["binary_patient"], "site_exclusion": fe["binary_site"],
                  **{f"label_ancestry:{v}": la[v]["binary"] for v in VIEWS}}
        res.append({"arm": t["arm"], "recipient": t["recipient"], "truth": truth,
                    "truth_full_combined_B": fe["full_combined"],
                    "truth_label_coverage_gap": {v: la[v]["coverage_gap"] for v in VIEWS},
                    "predicted": predict(truth, binary, fe["scored_patient"]), "facts": fe["facts"],
                    "derivation": t["derivation"]})
    return res


# ------------------------------------------------------------------ Tier L(B): large constructions from exported sets
def expect_large(exp):
    """exp: {"sites": [...], "outer": [...], "inner": [...], "tblock": {key: [...]}, "donor": {key: {i: d}},
    "targets": [[arm, key, recipient], ...], "no_generator_arms": [...]}"""
    site = exp["sites"]; fo, fi = exp["outer"], exp["inner"]
    tr = [i for i in range(len(fo)) if fo[i] != 0]
    tri = [fi[m] for m in range(len(tr))]
    res = []
    cache = {}
    for arm, key, r in exp["targets"]:
        key = int(key)
        if key not in cache:
            Pk = tr if key == 9 else [tr[m] for m in range(len(tr)) if tri[m] != key]
            f = exp["tblock"][str(key)]
            assert len(f) == len(Pk), (key, len(f), len(Pk))
            blk = {Pk[m]: f[m] for m in range(len(Pk))}
            cache[key] = (Pk, blk)
        Pk, blk = cache[key]
        if arm in exp["no_generator_arms"]:
            res.append({"arm": arm, "key": key, "recipient": r, "donor": None, "truth_patient": NA, "truth_site": NA,
                        "binary_patient": S, "binary_site": S, "scored_patient": S})
            continue
        d = int(exp["donor"][str(key)][str(r)]) if arm == "B2w" else r
        rows = {i for i in Pk if blk[i] != blk[d]}
        fe = fit_exclusion(r, d, [rows], [True], "identified", site)
        res.append({"arm": arm, "key": key, "recipient": r, "donor": d, "truth_patient": fe["truth_patient"],
                    "truth_site": fe["truth_site"], "binary_patient": fe["binary_patient"],
                    "binary_site": fe["binary_site"], "scored_patient": fe["scored_patient"]})
    return res


if __name__ == "__main__":       # self-test on fixtures: prints truth tallies only (no C1, no comparison)
    for p in sys.argv[1:]:
        fx = json.load(open(p, encoding="utf-8")); r = expect_fixture(fx)
        tally = {}
        for x in r:
            for k, v in x["truth"].items():
                tally.setdefault(k, {}).setdefault(v, 0); tally[k][v] += 1
        print(fx["fixture"], json.dumps(tally))
