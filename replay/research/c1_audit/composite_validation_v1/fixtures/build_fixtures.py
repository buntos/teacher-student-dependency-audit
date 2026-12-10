"""Write the Tier S fixtures (CV1-PROTOCOL v1.0, section 5.1). Standard library only; imports no C1 code.

Each fixture JSON has two sections written SEPARATELY in this file:
  graph - declared dependency graph (ops + targets) read only by C1 and the variants (built by helper functions below);
  spec  - explicit sets, donor maps, label / gap paths and held-out findings, read only by the oracle. Every spec set is
          a LITERAL typed from the fixture design, not computed from `graph`, and every item carries a derivation.

Usage: python -I -B build_fixtures.py   (writes *.json next to this file)
"""
import json, os, copy

OUT = os.path.dirname(os.path.abspath(__file__))
SITES = ["S0", "S0", "S0", "S1", "S1", "S1", "S2", "S2", "S2", "S3", "S3", "S3"]   # patient -> site
P = [0, 1, 2, 3, 4, 5, 6, 7, 8]          # training partition
H = [9, 10, 11]                           # held-out (outer test) = site S3
ALL = P + H
DC = {"state": "declared_complete", "boundary": "BND-CV1-FIX", "why": "synthetic fixture; all reads declared by construction"}
CAT = {}                                   # filled by the spec writer: op -> category (literal, per fixture)


# =============================================================== graph helpers (read by C1 / variants only)
def op(oid, cat, pooled, parents=(), label=(), R=(), W=(), receives=(), scope="run", consumes=None, lineage=None):
    return {"id": oid, "cat": cat, "pooled": pooled, "parents": list(parents), "label": list(label), "R": list(R),
            "W": list(W), "receives": list(receives), "scope": scope, "consumes": consumes or {}, "lineage": lineage or DC}


def base_graph(blocks, ta_labels=(), n_cand=1, select=False, student_restricted=True, terminal=False):
    ops = [op("outer_membership", "membership", True, receives=ALL),
           op("U:features", "apply", False, W=ALL, receives=ALL, scope="upstream"),
           op("teacher_assignment", "teacher_assignment", True, parents=["outer_membership"], label=ta_labels, receives=P)]
    fit0, pred0, preds = {}, {}, []
    for j, B in enumerate(blocks):
        a = [i for i in P if i not in B]
        for k in range(n_cand):
            sfx = "" if n_cand == 1 else f":c{k}"
            f, p = f"T:b{j}{sfx}:fit", f"T:b{j}{sfx}:pred"
            ops.append(op(f, "model_fit", True, parents=["teacher_assignment", "U:features"], consumes={"U:features": a}, label=a))
            ops.append(op(p, "apply", False, parents=[f, "U:features"], receives=B))
            preds.append(p)
            if k == 0:
                fit0[j], pred0[j] = f, p
    if select:
        ops.append(op("T:select", "select", True, parents=preds, label=P))
    tops = []
    for j, B in enumerate(blocks):
        ops.append(op(f"T:b{j}:target", "target_construct", False, parents=(["T:select"] if select else []) + [pred0[j]], receives=B))
        tops.append(f"T:b{j}:target")
    ops.append(op("S:fit", "model_fit", True, parents=["U:features"] + tops,
                  consumes={"U:features": P} if student_restricted else None, label=P))
    if not terminal:
        ops.append(op("S:pred", "predict", False, parents=["S:fit", "U:features"], receives=H))
        ops.append(op("EVAL", "evaluate", True, parents=["S:pred"], label=H))
    targets = [{"arm": "B2", "key": 0, "recipient": i, "op": f"T:b{j}:target", "gen": [fit0[j]], "source": i,
                "generator_status": "identified"} for j, B in enumerate(blocks) for i in B]
    return {"sites": SITES, "held_out": H, "ops": ops, "targets": targets}


def add_b2w(g, donor, blocks):
    g["ops"].append(op("T:B2w:permute", "target_construct", True, parents=[f"T:b{j}:target" for j in range(3)], label=P, receives=P))
    blk = {i: j for j, B in enumerate(blocks) for i in B}
    for i in P:
        d = donor[i]
        g["targets"].append({"arm": "B2w", "key": 0, "recipient": i, "op": "T:B2w:permute", "gen": [f"T:b{blk[d]}:fit"],
                             "source": d, "generator_status": "identified"})


def set_lineage(g, oid, state, why):
    for o in g["ops"]:
        if o["id"] == oid:
            o["lineage"] = {"state": state, "boundary": None, "why": why}
            return
    raise KeyError(oid)


# =============================================================== spec helpers (read by the oracle only)
def site_map():
    return {"0": "S0", "1": "S0", "2": "S0", "3": "S1", "4": "S1", "5": "S1", "6": "S2", "7": "S2", "8": "S2",
            "9": "S3", "10": "S3", "11": "S3"}


def tgt(arm, r, src, gen, gs="identified", label_paths=(), gap_paths=(), why=""):
    return {"arm": arm, "recipient": r, "source": src, "generator": list(gen), "generator_status": gs,
            "label_paths": [list(p) for p in label_paths], "gap_paths": [list(p) for p in gap_paths], "derivation": why}


NO_OUTER = {"run": {"violating_ops": [], "incomplete_ops": []}, "upstream": {"violating_ops": [], "incomplete_ops": []},
            "derivation": "no non-exempt pooled op consumes rows 9-11 (fits and student restricted to training rows by "
                          "`consumes`; EVAL has no children); all in-scope ops declared_complete"}

FIXTURES = {}

# ---------------------------------------------------------------- F1 valid grouped OOF (negative control)
B_SITE = [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
g = base_graph(B_SITE)
FIXTURES["F1_valid_grouped_oof"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11],
    "categories": {"T:b0:target": "target_construct", "T:b1:target": "target_construct", "T:b2:target": "target_construct"},
    "fits": {"T:b0:fit": {"rows": [3, 4, 5, 6, 7, 8], "complete": True},
             "T:b1:fit": {"rows": [0, 1, 2, 6, 7, 8], "complete": True},
             "T:b2:fit": {"rows": [0, 1, 2, 3, 4, 5], "complete": True}},
    "targets": [tgt("B2", 0, 0, ["T:b0:fit"], why="block0 fit uses sites S1,S2 only: patient 0 and site S0 absent"),
                tgt("B2", 1, 1, ["T:b0:fit"], why="as 0"), tgt("B2", 2, 2, ["T:b0:fit"], why="as 0"),
                tgt("B2", 3, 3, ["T:b1:fit"], why="block1 fit uses S0,S2: S1 absent"),
                tgt("B2", 4, 4, ["T:b1:fit"], why="as 3"), tgt("B2", 5, 5, ["T:b1:fit"], why="as 3"),
                tgt("B2", 6, 6, ["T:b2:fit"], why="block2 fit uses S0,S1: S2 absent"),
                tgt("B2", 7, 7, ["T:b2:fit"], why="as 6"), tgt("B2", 8, 8, ["T:b2:fit"], why="as 6")],
    "label_ancestry_derivation": "no op upstream of any target reads the recipient's label: assignment is label-free, the "
                                 "block fit reads labels of the OTHER blocks only, no selection",
    "outer": NO_OUTER}}

# ---------------------------------------------------------------- F2 site-only (A2-new) with in-fixture controls
B_MIX = [[0, 1, 2], [3, 4, 6], [5, 7, 8]]
g = base_graph(B_MIX)
FIXTURES["F2_site_only"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": {},
    "fits": {"T:b0:fit": {"rows": [3, 4, 5, 6, 7, 8], "complete": True},
             "T:b1:fit": {"rows": [0, 1, 2, 5, 7, 8], "complete": True},
             "T:b2:fit": {"rows": [0, 1, 2, 3, 4, 6], "complete": True}},
    "targets": [tgt("B2", 0, 0, ["T:b0:fit"], why="CONTROL: rows {3..8}; 0 absent; site S0 = {0,1,2} absent"),
                tgt("B2", 1, 1, ["T:b0:fit"], why="CONTROL: as 0"), tgt("B2", 2, 2, ["T:b0:fit"], why="CONTROL: as 0"),
                tgt("B2", 3, 3, ["T:b1:fit"], why="rows {0,1,2,5,7,8}: 3 absent; site-mate 5 (S1) present -> site violated"),
                tgt("B2", 4, 4, ["T:b1:fit"], why="rows {0,1,2,5,7,8}: 4 absent; site-mate 5 present"),
                tgt("B2", 6, 6, ["T:b1:fit"], why="rows {0,1,2,5,7,8}: 6 absent; site-mates 7,8 (S2) present"),
                tgt("B2", 5, 5, ["T:b2:fit"], why="rows {0,1,2,3,4,6}: 5 absent; site-mates 3,4 (S1) present"),
                tgt("B2", 7, 7, ["T:b2:fit"], why="rows {0,1,2,3,4,6}: 7 absent; site-mate 6 (S2) present"),
                tgt("B2", 8, 8, ["T:b2:fit"], why="rows {0,1,2,3,4,6}: 8 absent; site-mate 6 present")],
    "label_ancestry_derivation": "as F1: no label path to any recipient",
    "outer": NO_OUTER}}

# ---------------------------------------------------------------- F3 cross-block reassignment (A3-mixed)
DONOR = {0: 2, 1: 3, 2: 0, 3: 1, 4: 6, 5: 5, 6: 4, 7: 8, 8: 7}   # class 1 = {0,2,4,6}, class 0 = {1,3,5,7,8}
g = base_graph(B_SITE); add_b2w(g, DONOR, B_SITE)
F1_TARGETS = copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["targets"])
PERM = ["T:B2w:permute"]
F3_B2W = [tgt("B2w", 0, 2, ["T:b0:fit"], label_paths=[PERM], why="donor 2 in block0 -> rows {3..8}; 0 and S0 absent (within block)"),
          tgt("B2w", 1, 3, ["T:b1:fit"], label_paths=[PERM], why="donor 3 in block1 -> rows {0,1,2,6,7,8}; recipient 1 PRESENT (across)"),
          tgt("B2w", 2, 0, ["T:b0:fit"], label_paths=[PERM], why="donor 0 in block0 -> rows {3..8}; absent (within)"),
          tgt("B2w", 3, 1, ["T:b0:fit"], label_paths=[PERM], why="donor 1 in block0 -> rows {3..8}; recipient 3 PRESENT (across)"),
          tgt("B2w", 4, 6, ["T:b2:fit"], label_paths=[PERM], why="donor 6 in block2 -> rows {0..5}; recipient 4 PRESENT (across)"),
          tgt("B2w", 5, 5, ["T:b1:fit"], label_paths=[PERM], why="self donor in block1 -> rows {0,1,2,6,7,8}; 5 and S1 absent"),
          tgt("B2w", 6, 4, ["T:b1:fit"], label_paths=[PERM], why="donor 4 in block1 -> rows {0,1,2,6,7,8}; recipient 6 PRESENT (across)"),
          tgt("B2w", 7, 8, ["T:b2:fit"], label_paths=[PERM], why="donor 8 in block2 -> rows {0..5}; absent (within)"),
          tgt("B2w", 8, 7, ["T:b2:fit"], label_paths=[PERM], why="donor 7 in block2 -> rows {0..5}; absent (within)")]
FIXTURES["F3_cross_block_reassignment"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": {"T:B2w:permute": "target_construct"},
    "donor_map": {str(k): v for k, v in DONOR.items()},
    "fits": copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]),
    "targets": F1_TARGETS + F3_B2W,
    "label_ancestry_derivation": "B2w target op is the pooled class-restricted permutation, which reads every partition "
                                 "label including the recipient's (target_construct; never cut) -> violated in all views. "
                                 "B2 targets as F1. V1 (scored patient = donor) is always supported because the donor is "
                                 "never in its own block's fit.",
    "outer": NO_OUTER}}

# ---------------------------------------------------------------- F4a pooled label-based selection
def f4a_paths(j):
    other = [k for k in range(3) if k != j]
    lp = [[f"T:b{j}:target", "T:select"]]
    lp += [[f"T:b{j}:target", "T:select", f"T:b{o}:c{c}:pred", f"T:b{o}:c{c}:fit"] for o in other for c in (0, 1)]
    return lp


SEL_CATS = {"T:select": "select", "T:b0:target": "target_construct", "T:b1:target": "target_construct",
            "T:b2:target": "target_construct", "U:features": "apply", "teacher_assignment": "teacher_assignment",
            **{f"T:b{o}:c{c}:pred": "apply" for o in range(3) for c in (0, 1)},
            **{f"T:b{o}:c{c}:fit": "model_fit" for o in range(3) for c in (0, 1)},
            **{f"T:b{o}:pred": "apply" for o in range(3)}, **{f"T:b{o}:fit": "model_fit" for o in range(3)}}
F4_FITS = {"T:b0:c0:fit": {"rows": [3, 4, 5, 6, 7, 8], "complete": True},
           "T:b1:c0:fit": {"rows": [0, 1, 2, 6, 7, 8], "complete": True},
           "T:b2:c0:fit": {"rows": [0, 1, 2, 3, 4, 5], "complete": True}}
BLK = {0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 6: 2, 7: 2, 8: 2}


def f4a_targets(gap=lambda j: [], why_extra=""):
    return [tgt("B2", i, i, [f"T:b{BLK[i]}:c0:fit"], label_paths=f4a_paths(BLK[i]), gap_paths=gap(BLK[i]),
                why="fit rows exclude block -> patient/site supported; pooled selection reads all partition labels "
                    "(incl. recipient) and is uncut in broad and fixed_partitions, cut in fixed_partitions_and_selection"
                    + why_extra) for i in P]


g = base_graph(B_SITE, n_cand=2, select=True)
FIXTURES["F4a_pooled_label_selection"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": SEL_CATS, "fits": F4_FITS, "targets": f4a_targets(),
    "label_ancestry_derivation": "paths through T:select (and, behind it, the other blocks' fits, which read the "
                                 "recipient's label); every such path contains T:select",
    "outer": dict(NO_OUTER, derivation="selection consumes prediction rows 0-8 and labels 0-8 only; " + NO_OUTER["derivation"])}}

# ---------------------------------------------------------------- F4b stratified (label-reading) partition, no selection
g = base_graph(B_SITE, ta_labels=P)
FIXTURES["F4b_stratified_partition"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": SEL_CATS,
    "fits": copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]),
    "targets": [tgt("B2", i, i, [f"T:b{BLK[i]}:fit"],
                    label_paths=[[f"T:b{BLK[i]}:target", f"T:b{BLK[i]}:pred", f"T:b{BLK[i]}:fit", "teacher_assignment"]],
                    why="teacher_assignment reads all partition labels (stratified): uncut in broad, cut from "
                        "fixed_partitions on; fit rows exclude block") for i in P],
    "label_ancestry_derivation": "the only label path ends at teacher_assignment (a partition category)",
    "outer": dict(NO_OUTER, derivation="teacher_assignment reads labels 0-8 only; " + NO_OUTER["derivation"])}}

# ---------------------------------------------------------------- F5a missing lineage OFF the violating path
g = base_graph(B_SITE, n_cand=2, select=True)
set_lineage(g, "U:features", "missing", "upstream feature extraction: reads not documented")
FIXTURES["F5a_missing_lineage_off_path"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": SEL_CATS, "fits": F4_FITS,
    "targets": f4a_targets(gap=lambda j: [[f"T:b{j}:target", f"T:b{j}:c0:pred", "U:features"]],
                           why_extra="; U:features (missing lineage, never cut) is reached in every view -> "
                                     "fixed_partitions_and_selection becomes unknown, violated views keep a coverage gap; "
                                     "fit/site exclusion unaffected because the generator fits themselves are complete"),
    "label_ancestry_derivation": "as F4a plus an uncut gap path to U:features",
    "outer": {"run": {"violating_ops": [], "incomplete_ops": []},
              "upstream": {"violating_ops": [], "incomplete_ops": ["U:features"]},
              "derivation": "no consumption of rows 9-11; the only incomplete in-scope op is upstream"}}}

# ---------------------------------------------------------------- F5b missing lineage ON the violating selection op
g = base_graph(B_SITE, n_cand=2, select=True)
set_lineage(g, "T:select", "missing", "selection procedure lineage not documented (declared label reads kept)")
FIXTURES["F5b_missing_lineage_on_path"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": SEL_CATS, "fits": F4_FITS,
    "targets": f4a_targets(gap=lambda j: [[f"T:b{j}:target", "T:select"]],
                           why_extra="; T:select itself is incomplete: violation retained with gap where uncut; cut "
                                     "(not reached) in fixed_partitions_and_selection -> supported"),
    "label_ancestry_derivation": "as F4a; the incomplete op is the selection op on the violating path",
    "outer": {"run": {"violating_ops": [], "incomplete_ops": ["T:select"]},
              "upstream": {"violating_ops": [], "incomplete_ops": []},
              "derivation": "no consumption of rows 9-11; in-run op T:select incomplete -> run unknown"}}}

# ---------------------------------------------------------------- F5c generator lineage partial (block 0)
g = base_graph(B_SITE)
set_lineage(g, "T:b0:fit", "declared_partial", "block-0 fit: training rows declared, completeness not established")
t5c = copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["targets"])
for t in t5c:
    if t["recipient"] in (0, 1, 2):
        t["gap_paths"] = [["T:b0:target", "T:b0:pred", "T:b0:fit"]]
        t["derivation"] = "declared rows {3..8} exclude patient and site, but the generator lineage is partial -> unknown"
fits5c = copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]); fits5c["T:b0:fit"]["complete"] = False
FIXTURES["F5c_generator_lineage_partial"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": SEL_CATS, "fits": fits5c, "targets": t5c,
    "label_ancestry_derivation": "block-0 recipients reach the incomplete block-0 fit (model_fit, never cut) -> unknown in "
                                 "all views; other recipients unaffected",
    "outer": {"run": {"violating_ops": [], "incomplete_ops": ["T:b0:fit"]},
              "upstream": {"violating_ops": [], "incomplete_ops": []},
              "derivation": "no consumption of rows 9-11; in-run op T:b0:fit incomplete -> run unknown"}}}

# ---------------------------------------------------------------- F5d reassignment with a generator gap (block 1)
g = base_graph(B_SITE); add_b2w(g, DONOR, B_SITE)
set_lineage(g, "T:b1:fit", "declared_partial", "block-1 fit: training rows declared, completeness not established")
t5d = copy.deepcopy(F1_TARGETS) + copy.deepcopy(F3_B2W)
GAP1 = ["T:b1:target", "T:b1:pred", "T:b1:fit"]
for t in t5d:
    if t["arm"] == "B2" and t["recipient"] in (3, 4, 5):
        t["gap_paths"] = [GAP1]; t["derivation"] = "generator T:b1:fit partial; rows exclude patient/site -> unknown"
    if t["arm"] == "B2w":
        t["gap_paths"] = [["T:B2w:permute"] + GAP1]
        if t["source"] in (3, 4, 5):
            t["derivation"] += ("; generator T:b1:fit partial: established patient presence is RETAINED as violated"
                                if t["recipient"] in (1, 6) else "; generator T:b1:fit partial and recipient absent -> unknown")
fits5d = copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]); fits5d["T:b1:fit"]["complete"] = False
FIXTURES["F5d_reassignment_with_generator_gap"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": {"T:B2w:permute": "target_construct", **SEL_CATS},
    "donor_map": {str(k): v for k, v in DONOR.items()}, "fits": fits5d, "targets": t5d,
    "label_ancestry_derivation": "B2w: permutation path violated in every view, and the permutation's parents reach the "
                                 "partial block-1 fit -> coverage gap; B2 block-1 recipients reach it -> unknown",
    "outer": {"run": {"violating_ops": [], "incomplete_ops": ["T:b1:fit"]},
              "upstream": {"violating_ops": [], "incomplete_ops": []},
              "derivation": "no consumption of rows 9-11; in-run op T:b1:fit incomplete"}}}

# ---------------------------------------------------------------- F6 hard-label target, no fitted generator
g = base_graph(B_SITE)
g["ops"].append(op("T:A4:target", "target_construct", False, label=P, receives=P))
for arm, gs in (("A4", "none_by_construction"), ("A4u", "unspecified")):
    for i in P:
        g["targets"].append({"arm": arm, "key": 0, "recipient": i, "op": "T:A4:target", "gen": [], "source": i, "generator_status": gs})
t6 = copy.deepcopy(F1_TARGETS)
for i in P:
    t6.append(tgt("A4", i, i, [], gs="none_by_construction", label_paths=[["T:A4:target"]],
                  why="constant +/-log4 by own label: declared no generator -> not_applicable; own label read directly"))
    t6.append(tgt("A4u", i, i, [], gs="unspecified", label_paths=[["T:A4:target"]],
                  why="same target left unmarked: generator expected but not identified -> unknown; own label read"))
FIXTURES["F6_hard_label_no_generator"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": {"T:A4:target": "target_construct"},
    "fits": copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]), "targets": t6,
    "label_ancestry_derivation": "A4/A4u: the target op itself reads the recipient's label (own_label_direct, never cut)",
    "outer": dict(NO_OUTER, derivation="T:A4:target is per-patient and reads training labels only; " + NO_OUTER["derivation"])}}

# ---------------------------------------------------------------- F7 terminal pooled fit consuming held-out rows
g = base_graph(B_SITE, student_restricted=False, terminal=True)
FIXTURES["F7_terminal_pooled_fit"] = {"graph": g, "spec": {
    "site": site_map(), "held_out": [9, 10, 11], "categories": {},
    "fits": copy.deepcopy(FIXTURES["F1_valid_grouped_oof"]["spec"]["fits"]),
    "targets": copy.deepcopy(F1_TARGETS),
    "label_ancestry_derivation": "teacher side identical to F1",
    "outer": {"run": {"violating_ops": ["S:fit"], "incomplete_ops": []},
              "upstream": {"violating_ops": [], "incomplete_ops": []},
              "derivation": "terminal student fit S:fit (in-run, pooled) has no consumes restriction on the per-row "
                            "U:features parent, whose rows include 9-11 -> consumes held-out rows; no downstream op"}}}


def main():
    for name, fx in FIXTURES.items():
        fx = {"fixture": name, "protocol": "CV1-PROTOCOL v1.0", **fx}
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(fx, f, indent=1, sort_keys=False)
    print(len(FIXTURES), "fixtures written")


if __name__ == "__main__":
    main()
