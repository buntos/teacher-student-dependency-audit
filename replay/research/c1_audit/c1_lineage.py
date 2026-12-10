"""C1 lineage library (round 3): parameterised reconstruction of v2 and SB-1 dependencies for any (repeat, fold).

RECONSTRUCTION, NOT RECORDED PROVENANCE. Patient and site sets come from re-running the deterministic generators of
the frozen code on today's (hash-matched) inputs. Operation reads are DECLARED from the frozen code. No model is fitted.
build_ledger_r0_f0.py and its outputs are left untouched; run_all_folds.py checks that this library reproduces them.

Additional checks (beyond check_A/B/C of synthetic_dependency_checks.py):
  label_paths()       path-based recipient-label search that can BLOCK chosen categories (for example partition
                      construction, or partition + selection). Independent of the influence-propagation code; used to
                      cross-validate it and to give verdicts conditional on fixed partitions.
  modality_reach()    which data modalities (R = RNA counts, W = WSI-derived) are read anywhere in an operation's
                      ancestry. Availability-only edges (cohort membership requires an RNA row) are excluded.
  check_isolation()   held-out isolation restricted to the ancestry of chosen sink operations (used for the v1/v2
                      protocol guarantee that inner-validation labels/RNA never enter teacher fitting or selection
                      for that inner split).
"""
import os, sys, json, csv, hashlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from synthetic_dependency_checks import Ledger, check_A, check_B, check_C, PARTITION_CATS, A_EXEMPT, sha256_file  # noqa: E402,F401
PROD = os.path.normpath(os.path.join(HERE, "..", "research_direction_discovery_v1"))
sys.path.insert(0, os.path.join(PROD, "rna_guided_wsi_cv")); sys.path.insert(0, os.path.join(PROD, "rna_sparse_budget"))
import cv_core, sb_core                     # noqa: E402  constants/pure functions; torch only imported inside functions
from rgw_core import site_folds, split3, load_cohort, RD, ROOT   # noqa: E402

RDC = "research/research_direction_discovery_v1/"
LINE = {
    "outer_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "88-92"), "inner_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "26-27"),
    "outer_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "118-122"), "inner_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "32-34"),
    "split3": (RDC + "rna_guided_wsi/rgw_core.py", "64-73"),
    "rna_prep": (RDC + "rna_guided_wsi/rgw_core.py", "42-54, 81-83"), "rna_fit": (RDC + "rna_guided_wsi/rgw_core.py", "84-88"),
    "rna_sel": (RDC + "rna_guided_wsi/rgw_core.py", "84-91"),
    "a6_prep": (RDC + "rna_guided_wsi_cv/cv_core.py", "96-97"), "a6_fit": (RDC + "rna_guided_wsi_cv/cv_core.py", "98-102"),
    "a6_sel": (RDC + "rna_guided_wsi_cv/cv_core.py", "98-106"),
    "a5_prep": (RDC + "rna_guided_wsi_cv/cv_core.py", "116"), "a5_fit": (RDC + "rna_guided_wsi_cv/cv_core.py", "114-120"),
    "a5_sel": (RDC + "rna_guided_wsi_cv/cv_core.py", "121-122"),
    "b2w_v2": (RDC + "rna_guided_wsi_cv/cv_core.py", "130-133"), "a4": (RDC + "rna_guided_wsi_cv/cv_core.py", "134"),
    "b2w_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "39-43"), "dense_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "47-51"),
    "self_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "64-72"), "bag_sb": (RDC + "rna_sparse_budget/sb_core.py", "31-45; sb_01_run.py 56"),
    "s_norm_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "35-40"), "s_inner_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "46-55"),
    "s_refit_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "56-57"), "rstar_v2": (RDC + "rna_guided_wsi_cv/cv_01_run.py", "65-67"),
    "s_norm_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "57-61"), "s_inner_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "73-84"),
    "s_refit_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "85-86"), "rstar_sb": (RDC + "rna_sparse_budget/sb_01_run.py", "91-92"),
}


# =============================================================== extra checks
def modality_reach(L, oid, memo=None):
    memo = {} if memo is None else memo
    if oid in memo:
        return memo[oid]
    o = L.ops[oid]; mods = {m for m in ("R", "W") if o["reads"][m]}
    cons = o.get("consumes", {})
    for p in o["parents"]:
        if p in cons and not cons[p]:
            continue                               # availability-only edge: no rows consumed
        mods |= modality_reach(L, p, memo)
    memo[oid] = mods
    return mods


def label_paths(L, t, blocked):
    """Path-based search, written independently of Ledger._finalize. Returns the categories of ops whose DIRECT label
    reads include the recipient r and that are reachable from r's target op without passing through an op whose
    category is in `blocked`. State = (op, row_relevant): a per-patient op contributes its direct read of r's label
    only if r's row reaches the path (the consuming op takes r's row: consumes[p] contains r, or no restriction and,
    for a per-patient consumer, r is among its receives). Pooled ancestors are always traversed."""
    r = t["recipient"]; seen, st, hits = set(), [(t["op"], True)], set()
    while st:
        oid, rel = st.pop()
        if (oid, rel) in seen:
            continue
        seen.add((oid, rel)); o = L.ops[oid]
        if o["cat"] in blocked:
            continue
        if r in o["reads"]["label"] and (o["pooled"] or rel):
            hits.add("own_label_direct" if (not o["pooled"] and oid == t["op"]) else o["cat"])
        cons = o.get("consumes", {})
        for p in o["parents"]:
            if L.ops[p]["pooled"]:
                st.append((p, False)); continue
            if p in cons:
                keep = cons[p]
            elif not o["pooled"] and o["receives"]:
                keep = o["receives"]
            else:
                keep = None
            prel = (keep is None or r in keep) and (o["pooled"] or rel)
            st.append((p, prel))
    return hits


BLOCK_SETS = {"broad": {"label_definition"},
              "fixed_partitions": {"label_definition"} | PARTITION_CATS,
              "fixed_partitions_and_selection": {"label_definition", "select"} | PARTITION_CATS}


def conditional_C(L, arms=None):
    out = {}
    for t in L.targets:
        if arms and t["arm"] not in arms:
            continue
        d = out.setdefault(t["arm"], {v: {"n_flagged": 0, "pathways": {}} for v in BLOCK_SETS} | {"n_targets": 0})
        d["n_targets"] += 1
        for v, blk in BLOCK_SETS.items():
            h = label_paths(L, t, blk)
            if h:
                d[v]["n_flagged"] += 1
            for c in h:
                d[v]["pathways"][c] = d[v]["pathways"].get(c, 0) + 1
    return out


def check_isolation(L, held, sinks):
    """Held-out set must not be read by pooled ops (except membership) nor inherited, within ancestry of sinks."""
    held = frozenset(int(i) for i in held); scope = set(sinks)
    for s in sinks:
        scope |= L.ancestors(s)
    bad = []
    for oid in scope:
        o = L.ops[oid]
        if o["cat"] in A_EXEMPT:
            continue
        d = (o["reads"]["label"] | o["reads"]["R"] | o["reads"]["W"]) & held
        org = "upstream" if o["scope"] == "upstream" else "run"
        if o["pooled"] and d:
            bad.append((oid, "direct", org, len(d)))
        elif not o["pooled"] and (o["reads"]["label"] & held):
            bad.append((oid, "row label", org, len(o["reads"]["label"] & held)))
        for p in o["parents"]:
            for kind in ("label", "data"):
                for c, s in L.ops[p]["inf"][kind].items():
                    if c not in A_EXEMPT and (s & held):
                        bad.append((oid, f"inherited {kind} via {c}", "upstream" if c.startswith("upstream") else "run", len(s & held)))
    bad = sorted(set(bad)); run = [b for b in bad if b[2] == "run"]; up = [b for b in bad if b[2] == "upstream"]
    return {"pass_run_origin": not run, "n_violations_run_origin": len(run), "n_violations_upstream_origin": len(up),
            "n_held_out_upstream_hits": max([b[3] for b in up], default=0),
            "examples": (run or up)[:5], "n_ops_in_scope": len(scope)}


# =============================================================== shared context
class Ctx:
    def __init__(self):
        d = load_cohort(); self.ids, self.y, self.tss = d["ids"], d["y"], d["tss"]
        self.n = len(self.ids); assert self.n == 350 and int(self.y.sum()) == 170
        self.PS = {i: f"P{i + 1:03d}" for i in range(self.n)}
        self.SS = {s: f"S{k + 1:02d}" for k, s in enumerate(sorted(set(self.tss.tolist())))}
        self.FO2 = {(o["r"], o["f"]): o for o in json.load(open(RD + "rna_guided_wsi_cv/cv_fold_outputs.json"))}
        self.OOF2 = np.load(RD + "rna_guided_wsi_cv/cv_oof.npz")
        self.FOS = {(o["r"], o["f"]): o for o in json.load(open(RD + "rna_sparse_budget/sb_fold_outputs.json"))}
        self.OOFS = np.load(RD + "rna_sparse_budget/sb_oof.npz")
        split = {r["case_submitter_id"]: r["split"] for r in csv.DictReader(open(ROOT + "results/wsi_patch_budget_v1/patient_splits.csv"))}
        pos = {p: i for i, p in enumerate(self.ids)}
        self.qc_in = [pos[p] for p in os.listdir(ROOT + "results/final_tissue_threshold_audit_v1") if p in pos]
        self.s33 = [i for i, p in enumerate(self.ids) if split[p] == "train"]


def fold_sets(ctx, r, f):
    y, tss = ctx.y, ctx.tss; ALL = np.arange(ctx.n)
    fo, _ = site_folds(tss, y, 5, seed=r)
    te, tr = ALL[fo == f], ALL[fo != f]
    inner, _ = site_folds(tss[tr], y[tr], 3, seed=1000 + 10 * r + f, size_tol=(0.20, 0.47), prev_tol=0.20)
    parts = {j: tr[inner != j] for j in range(3)}; parts[9] = tr
    ival = {j: tr[inner == j] for j in range(3)}
    blocks, kinds = {}, {}
    for key in (0, 1, 2, 9):
        P = parts[key]; b, kinds[key] = split3(y[P], tss[P], 3000 + 1000 * r + 10 * f + key); blocks[key] = b
    return te, tr, parts, ival, blocks, kinds


def b2w_donors(y_P, k):
    """Exact replica of cv_core.py L130-133 / sb_01_run.py L40-42 applied to position indices: donor position per recipient."""
    t = np.arange(len(y_P)); w = t.copy(); rng = np.random.RandomState(600000 + k)
    for c in (0, 1):
        ix = np.where(y_P == c)[0]; w[ix] = t[rng.permutation(ix)]
    return w


def _upstream(L, ctx):
    U = "upstream"; ALL = np.arange(ctx.n)
    L.declare("U:stage28_split", "membership", True, receives=ALL, scope=U, status="saved")
    L.declare("U:qc_threshold_choice", "upstream_select", True, W=ctx.qc_in, receives=ALL, scope=U, status="inferred-from-timestamps")
    L.declare("U:tile_sampling", "apply", False, parents=["U:qc_threshold_choice"], W=ALL, receives=ALL, scope=U, status="code-derived")
    L.declare("U:virchow2_tiles", "apply", False, parents=["U:tile_sampling"], W=ALL, receives=ALL, scope=U, status="saved")
    L.declare("U:virchow2_mean", "apply", False, parents=["U:virchow2_tiles"], W=ALL, receives=ALL, scope=U, status="saved")
    L.declare("U:rna_universe", "apply", False, R=ALL, receives=ALL, scope=U, status="saved")
    L.declare("U:stage33_hvg_fit", "upstream_preprocess_fit", True, parents=["U:rna_universe"], R=ctx.s33,
              consumes={"U:rna_universe": ctx.s33}, scope=U, status="code-derived")
    L.declare("U:labels", "label_definition", False, label=ALL, receives=ALL, scope=U, status="saved")
    L.declare("U:cohort", "membership", True, parents=["U:stage28_split", "U:virchow2_mean", "U:rna_universe"],
              consumes={"U:virchow2_mean": [], "U:rna_universe": []}, receives=ALL, scope=U, status="saved")


def _teacher_block_arm(L, key, P, fb, aid, arm, up, mod, lines, status_sel, prefix=""):
    """Teacher with 3 cross-fit blocks + pooled selection. Returns (target op ids, generator map patient->fit ops)."""
    preds, fits, pres, gen, ops = [], [], [], {}, []
    for j in range(3):
        a, b = P[fb != j], P[fb == j]
        pr = L.declare(f"{prefix}T{key}:{arm}:b{j}:prep", "preprocess_fit", True, parents=[aid, up], consumes={up: a}, **{mod: a},
                       source=LINE[lines[0]], status="code-derived")
        ft = L.declare(f"{prefix}T{key}:{arm}:b{j}:fit", "model_fit", True, parents=[pr, up], consumes={up: a}, label=a, **{mod: a},
                       source=LINE[lines[1]], status="unknown-values")
        pd_ = L.declare(f"{prefix}T{key}:{arm}:b{j}:pred", "apply", False, parents=[pr, ft, up], **{mod: b}, receives=b,
                        source=LINE[lines[1]], status="unknown-values")
        preds.append(pd_); fits.append(ft); pres.append(pr)
    sid = L.declare(f"{prefix}T{key}:{arm}:select", "select", True, parents=preds, label=P, **{mod: P}, source=LINE[lines[2]],
                    status=status_sel)
    for j in range(3):
        b = P[fb == j]
        tid = L.declare(f"{prefix}T{key}:{arm}:b{j}:target", "target_construct", False, parents=[sid, preds[j]], receives=b,
                        status="unknown-values")
        ops.append(tid)
        for i in b:
            L.target(arm, key, i, tid, [pres[j], fits[j]], i); gen[int(i)] = [pres[j], fits[j]]
    return ops, gen


def _b2w(L, key, P, y, k, b2_ops, gen_b2, line, prefix=""):
    don = b2w_donors(y[P], k)
    pid = L.declare(f"{prefix}T{key}:B2w:permute", "target_construct", True, parents=b2_ops, label=P, receives=P,
                    source=LINE[line], status="code-derived")
    for m, i in enumerate(P):
        s = int(P[don[m]]); L.target("B2w", key, i, pid, gen_b2[s], s)
    return [pid]


def build_v2(ctx, r, f):
    y = ctx.y; ALL = np.arange(ctx.n)
    te, tr, parts, ival, blocks, kinds = fold_sets(ctx, r, f)
    L = Ledger(tss=ctx.tss); _upstream(L, ctx)
    L.declare("R:outer", "membership", True, parents=["U:cohort", "U:labels"], label=ALL, receives=ALL, source=LINE["outer_v2"])
    L.declare("R:inner", "membership", True, parents=["R:outer"], label=tr, receives=tr, source=LINE["inner_v2"])
    TE = {}
    for key in (0, 1, 2, 9):
        P = parts[key]; fb = blocks[key]; k = 1000 * r + 10 * f + key; pop = "R:outer" if key == 9 else "R:inner"
        aid = L.declare(f"T{key}:assign", "teacher_assignment", True, parents=[pop], label=P, receives=P, source=LINE["split3"])
        TE[key] = {}
        b2, gen_b2 = _teacher_block_arm(L, key, P, fb, aid, "B2", "U:rna_universe", "R", ("rna_prep", "rna_fit", "rna_sel"), "saved")
        TE[key]["B2"] = b2
        TE[key]["A6"], _ = _teacher_block_arm(L, key, P, fb, aid, "A6", "U:virchow2_mean", "W", ("a6_prep", "a6_fit", "a6_sel"), "saved")
        TE[key]["A5"], _ = _teacher_block_arm(L, key, P, fb, aid, "A5", "U:virchow2_tiles", "W", ("a5_prep", "a5_fit", "a5_sel"), "saved")
        TE[key]["B2w"] = _b2w(L, key, P, y, k, b2, gen_b2, "b2w_v2")
        a4 = L.declare(f"T{key}:A4:target", "target_construct", False, parents=[pop, "U:labels"], label=P, receives=P, source=LINE["a4"])
        for i in P:
            L.target("A4", key, i, a4, [], i)
        TE[key]["A4"] = [a4]
    sel = {}; inner_preds = {j: [] for j in range(3)}; outer_preds = {}
    for arm in cv_core.ARMS:
        ip = []
        for j in range(3):
            a, b = parts[j], ival[j]
            nm = L.declare(f"S:{arm}:in{j}:norm", "preprocess_fit", True, parents=["R:inner", "U:virchow2_tiles"],
                           consumes={"U:virchow2_tiles": a}, W=a, source=LINE["s_norm_v2"])
            ft = L.declare(f"S:{arm}:in{j}:fit", "model_fit", True, parents=[nm, "U:virchow2_tiles"] + TE[j].get(arm, []),
                           consumes={"U:virchow2_tiles": a}, W=a, label=a, source=LINE["s_inner_v2"])
            p_ = L.declare(f"S:{arm}:in{j}:pred", "apply", False, parents=[nm, ft, "U:virchow2_tiles"], W=b, receives=b,
                           source=LINE["s_inner_v2"])
            ip.append(p_); inner_preds[j].append(ft)
        sel[arm] = L.declare(f"S:{arm}:select", "select", True, parents=ip, label=tr, W=tr, source=LINE["s_inner_v2"])
        nr = L.declare(f"S:{arm}:norm_refit", "preprocess_fit", True, parents=["R:outer", "U:virchow2_tiles"],
                       consumes={"U:virchow2_tiles": tr}, W=tr, source=LINE["s_norm_v2"])
        rf = L.declare(f"S:{arm}:refit", "model_fit", True, parents=[nr, sel[arm], "U:virchow2_tiles"] + TE[9].get(arm, []),
                       consumes={"U:virchow2_tiles": tr}, W=tr, label=tr, source=LINE["s_refit_v2"])
        outer_preds[arm] = L.declare(f"S:{arm}:predict_outer", "apply", False, parents=[nr, rf, "U:virchow2_tiles"], W=te,
                                     receives=te, source=LINE["s_refit_v2"], role="outer_prediction")
    L.declare("S:Rstar:select", "select", True, parents=[sel[a] for a in cv_core.RNA_FREE], source=LINE["rstar_v2"])
    L.declare("EVAL", "evaluate", True, parents=list(outer_preds.values()), label=te)
    meta = {"te": te, "tr": tr, "parts": parts, "ival": ival, "blocks": blocks, "kinds": kinds,
            "inner_fit_sinks": inner_preds, "outer_preds": outer_preds, "rstar": "S:Rstar:select"}
    return L, meta


def build_sb1(ctx, r, f):
    """SB-1: separate reconstruction. Shared with v2 (same function, same arguments, same seeds - verified textually and
    by object identity in run_all_folds.py): outer/inner partitions, split3 blocks, RNA teacher, B2w donors, dense teacher
    (= v2 A5 procedure on the same 64 tiles). SB-1-specific: K-bags (per-patient, hash, draw = seed), self-teacher C on
    K-bags per (K<64, draw), K-bag normalisation, arms/R* set."""
    y = ctx.y; ALL = np.arange(ctx.n)
    te, tr, parts, ival, blocks, kinds = fold_sets(ctx, r, f)
    L = Ledger(tss=ctx.tss); _upstream(L, ctx)
    L.declare("R:outer", "membership", True, parents=["U:cohort", "U:labels"], label=ALL, receives=ALL, source=LINE["outer_sb"])
    L.declare("R:inner", "membership", True, parents=["R:outer"], label=tr, receives=tr, source=LINE["inner_sb"])
    for K in sb_core.KS:
        for d in sb_core.SEEDS:
            L.declare(f"U:kbag:K{K}:d{d}", "apply", False, parents=["U:virchow2_tiles"], W=ALL, receives=ALL, scope="upstream",
                      source=LINE["bag_sb"], note="first K of sha256('sb1|pid|d') permutation; per patient, label-free")
    TE = {}
    for key in (0, 1, 2, 9):
        P = parts[key]; fb = blocks[key]; k = 1000 * r + 10 * f + key; pop = "R:outer" if key == 9 else "R:inner"
        aid = L.declare(f"T{key}:assign", "teacher_assignment", True, parents=[pop], label=P, receives=P, source=LINE["split3"])
        TE[key] = {}
        b2, gen_b2 = _teacher_block_arm(L, key, P, fb, aid, "B2", "U:rna_universe", "R", ("rna_prep", "rna_fit", "rna_sel"), "saved")
        TE[key]["B2"] = b2; TE[key]["B2w"] = _b2w(L, key, P, y, k, b2, gen_b2, "b2w_sb")
        TE[key]["A7"], _ = _teacher_block_arm(L, key, P, fb, aid, "A7", "U:virchow2_tiles", "W", ("a5_prep", "a5_fit", "a5_sel"), "saved")
        for K in sb_core.KS[:-1]:
            for d in sb_core.SEEDS:
                TE[key][f"C|K{K}|d{d}"], _ = _teacher_block_arm(L, key, P, fb, aid, f"C_K{K}", f"U:kbag:K{K}:d{d}", "W",
                                                                ("a5_prep", "a5_fit", "a5_sel"), "saved", prefix=f"d{d}:")
        for d in sb_core.SEEDS:
            TE[key][f"C|K64|d{d}"] = TE[key]["A7"]          # sb_01_run.py L66-67: at K=64 C uses the dense teacher
    inner_fits = {j: [] for j in range(3)}; outer_preds = {}
    for K in sb_core.KS:
        for sd in sb_core.SEEDS:
            bag = f"U:kbag:K{K}:d{sd}"; sel = {}
            for arm in sb_core.arms_for(K):
                tk = (lambda key: TE[key].get(f"C|K{K}|d{sd}", [])) if arm == "C" else (lambda key, a=arm: TE[key].get(a, []))
                ip = []
                for j in range(3):
                    a, b = parts[j], ival[j]
                    nm = L.declare(f"S:K{K}s{sd}:{arm}:in{j}:norm", "preprocess_fit", True, parents=["R:inner", bag],
                                   consumes={bag: a}, W=a, source=LINE["s_norm_sb"])
                    ft = L.declare(f"S:K{K}s{sd}:{arm}:in{j}:fit", "model_fit", True, parents=[nm, bag] + tk(j),
                                   consumes={bag: a}, W=a, label=a, source=LINE["s_inner_sb"])
                    ip.append(L.declare(f"S:K{K}s{sd}:{arm}:in{j}:pred", "apply", False, parents=[nm, ft, bag], W=b, receives=b))
                    inner_fits[j].append(ft)
                sel[arm] = L.declare(f"S:K{K}s{sd}:{arm}:select", "select", True, parents=ip, label=tr, W=tr, source=LINE["s_inner_sb"])
                nr = L.declare(f"S:K{K}s{sd}:{arm}:norm_refit", "preprocess_fit", True, parents=["R:outer", bag],
                               consumes={bag: tr}, W=tr, source=LINE["s_norm_sb"])
                rf = L.declare(f"S:K{K}s{sd}:{arm}:refit", "model_fit", True, parents=[nr, sel[arm], bag] + tk(9),
                               consumes={bag: tr}, W=tr, label=tr, source=LINE["s_refit_sb"])
                outer_preds[f"{arm}|K{K}|s{sd}"] = L.declare(f"S:K{K}s{sd}:{arm}:predict_outer", "apply", False,
                                                             parents=[nr, rf, bag], W=te, receives=te, role="outer_prediction")
            L.declare(f"S:K{K}s{sd}:Rstar:select", "select", True, parents=[sel[a] for a in sb_core.RNA_FREE_MATCHED],
                      source=LINE["rstar_sb"])
    L.declare("EVAL", "evaluate", True, parents=list(outer_preds.values()), label=te)
    meta = {"te": te, "tr": tr, "parts": parts, "ival": ival, "blocks": blocks, "kinds": kinds,
            "inner_fit_sinks": inner_fits, "outer_preds": outer_preds}
    return L, meta
