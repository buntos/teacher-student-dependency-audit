"""C1 synthetic dependency checks (study C1, 2026-12-04).

PURPOSE
    To validate the dependency-CHECKING MECHANISM used in the C1 audit, on fully synthetic patients, sites,
    features and labels. It does NOT show that the historical v1/v2/SB-1 runs passed or failed these checks.
    The real-data ledger (build_ledger_r0_f0.py) is a reconstruction from code and generators, not recorded
    provenance.

WHAT IS CHECKED (reported separately)
    A  Outer-test isolation: outer-test labels or data must not influence any fitting or selection operation,
       directly or through ancestors. Exemption: partition-membership operations (they legitimately define who is
       evaluated). Per-patient application to outer-test features (prediction) is allowed.
    B  Recipient exclusion from teacher fitting: the patient and site of a soft-target recipient must not be
       read by the fitted operations (preprocessing fit + model fit) that GENERATE that recipient's target.
    C  Recipient-label independence: the recipient's label must not reach ANY ancestor of its soft target
       (partition assignment, preprocessing, hyperparameter/epoch selection, fits whose outputs feed selection,
       target construction). Each pathway category is reported, so that label-stratified partition assignment
       can be told apart from selection on the recipient's own out-of-fold score.

MECHANISM
    Every operation runs inside a Ledger context. Patient data (y, R = synthetic RNA counts, W = synthetic WSI
    features) can only be read through Ledger.read(), which records exactly which patients' rows were read.
    Intermediate artifacts can only be consumed through Ledger.use(), which records the parent edge. The checks
    are SET-BASED on this observed graph, so they flag an invalid dependency even when a perturbation happens not
    to change any selected configuration or output. Perturbation tests are run as supplementary evidence only.
    Each operation declares whether it is pooled (mixes patients: fit, selection, assignment) or per-patient
    (row i depends only on row i plus pooled ancestors: prediction, transform, row-wise targets). Influence is
    propagated through pooled operations. A per-patient operation mis-declared as such could hide mixing.
    This is a limitation of the mechanism.

PRODUCTION CODE REUSED (read-only import; hashes recorded in the output)
    rgw_core.py: rna_fit, rna_apply (CPM filter, HVG, z-score), zfit, logit_fit (L2-logistic), auc, GRID_T
    tp53_common.py (via rgw_core): site_folds (TSS-grouped, prevalence-balanced assignment)
SIMPLIFIED (not production)
    - The student is an L2-logistic regression on patient-level synthetic features with soft targets
      (weighted duplicated rows, as production v1 arm E `lin_fit`). It replaces ABMIL on 64 tile embeddings.
    - The KD loss is the soft-target cross-entropy mixture (1-a)*y + a*sigmoid(t/T), without the T^2 factor.
    - Epoch selection is represented by a (C x axis) configuration grid.
    - The teacher grid is GRID_T[::2] (8 values).
    - The A5 self-distillation teacher and split3's stratified fallback are omitted.
    - grouped_label_free() is site_folds without the prevalence constraint (reads no labels).

Run (from anywhere):  python -B research/c1_audit/synthetic_dependency_checks.py
Writes only:          research/c1_audit/verification_results.json
"""
import os, sys, json, time, hashlib, platform
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.normpath(os.path.join(HERE, "..", "research_direction_discovery_v1"))
sys.path.insert(0, os.path.join(PROD, "rna_guided_wsi"))
from rgw_core import site_folds, rna_fit, rna_apply, logit_fit, auc, zfit, GRID_T   # noqa: E402  (pure helpers)

FIELD = {"y": "label", "R": "R", "W": "W"}
A_EXEMPT = {"membership", "label_definition"}          # legitimate role of outer-test labels: defining membership
PARTITION_CATS = {"membership", "teacher_assignment"}
FIT_CATS = {"model_fit", "preprocess_fit"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _merge(dst, src):
    for c, s in src.items():
        dst[c] = dst.get(c, frozenset()) | s


# =============================================================== ledger (observed or declared lineage)
class Ledger:
    def __init__(self, data=None, tss=None):
        self._D = data
        self.tss = np.asarray(tss if tss is not None else data["tss"])
        self.ops, self.order, self.vals, self.targets, self.cur = {}, [], {}, [], None

    # ---- observed mode (synthetic pipeline): reads and parent edges are recorded as they happen
    def begin(self, oid, cat, pooled, scope="run", **meta):
        assert self.cur is None, f"op {oid} opened inside {self.cur['id']}"
        assert oid not in self.ops, f"duplicate op {oid}"
        self.cur = {"id": oid, "cat": cat, "pooled": pooled, "scope": scope, "meta": meta, "parents": [],
                    "reads": {"label": set(), "R": set(), "W": set()}}

    def read(self, field, idx):
        idx = np.asarray(idx, dtype=int)
        self.cur["reads"][FIELD[field]].update(idx.tolist())
        return self._D[field][idx]

    def use(self, oid):
        if oid not in self.cur["parents"]:
            self.cur["parents"].append(oid)
        return self.vals[oid]

    def end(self, value=None, receives=()):
        o, self.cur = self.cur, None
        return self._finalize(o, value, receives)

    # ---- declared mode (reconstructed lineage of a historical run; no data access)
    def declare(self, oid, cat, pooled, parents=(), label=(), R=(), W=(), receives=(), scope="run", consumes=None, **meta):
        """consumes: {parent_id: rows} restricts which rows of a per-patient parent this op uses (default: all rows)."""
        assert self.cur is None and oid not in self.ops, oid
        o = {"id": oid, "cat": cat, "pooled": pooled, "scope": scope, "meta": meta, "parents": list(parents),
             "reads": {"label": set(map(int, label)), "R": set(map(int, R)), "W": set(map(int, W))},
             "consumes": {k: frozenset(int(i) for i in v) for k, v in (consumes or {}).items()}}
        return self._finalize(o, None, receives)

    def _finalize(self, o, value, receives):
        for p in o["parents"]:
            assert p in self.ops, f"{o['id']}: unknown parent {p}"
        o["reads"] = {k: frozenset(v) for k, v in o["reads"].items()}
        o["receives"] = frozenset(int(i) for i in receives)
        inf = {"label": {}, "data": {}}
        row = {"label": set(), "data": set()}
        cons = o.get("consumes", {})
        for p in o["parents"]:
            P = self.ops[p]
            _merge(inf["label"], P["inf"]["label"]); _merge(inf["data"], P["inf"]["data"])
            if not P["pooled"]:
                rl, rd = P["row"]["label"], P["row"]["data"]
                keep = cons.get(p) if p in cons else (o["receives"] if (not o["pooled"] and o["receives"]) else None)
                if keep is not None:        # rows of a per-patient parent that this op actually consumes
                    rl, rd = rl & keep, rd & keep
                row["label"] |= rl; row["data"] |= rd
        own_lab = set(o["reads"]["label"]); own_dat = own_lab | o["reads"]["R"] | o["reads"]["W"]
        if o["pooled"]:   # a pooled op mixes everything it reads, including rows of per-patient parents
            lab = own_lab | row["label"]; dat = own_dat | row["data"] | row["label"]
            if lab:
                _merge(inf["label"], {o["cat"]: frozenset(lab)})
            if dat:
                _merge(inf["data"], {o["cat"]: frozenset(dat)})
            o["row"] = {"label": frozenset(), "data": frozenset()}
        else:             # per-patient: row i depends on row i's own reads + pooled ancestors
            o["row"] = {"label": frozenset(own_lab | row["label"]), "data": frozenset(own_dat | row["data"])}
        o["inf"] = inf
        self.ops[o["id"]] = o; self.order.append(o["id"]); self.vals[o["id"]] = value
        return o["id"]

    def target(self, arm, key, recipient, op, generator_fits, source):
        self.targets.append({"arm": arm, "key": key, "recipient": int(recipient), "op": op,
                             "gen": list(generator_fits), "source": int(source)})

    def ancestors(self, oid):
        seen, st = set(), list(self.ops[oid]["parents"])
        while st:
            p = st.pop()
            if p not in seen:
                seen.add(p); st.extend(self.ops[p]["parents"])
        return seen


# =============================================================== checks A, B, C
def check_A(L, te):
    """Outer-test isolation. Direct: a pooled (fit/selection) op reads outer-test labels or data, a per-patient op reads
    outer-test labels, or an evaluation output is consumed downstream. Inherited: an op whose parents carry outer-test
    influence from a non-exempt category. Upstream-originated influence is reported separately from in-run origin."""
    te = frozenset(int(i) for i in te)
    children = {o: [] for o in L.order}
    for o in L.order:
        for p in L.ops[o]["parents"]:
            children[p].append(o)
    run_ops = [o for o in L.order if L.ops[o]["scope"] == "run"]
    relevant = set(run_ops)
    for o in run_ops:
        relevant |= L.ancestors(o)
    direct, inherited = [], []
    for oid in L.order:
        if oid not in relevant:
            continue
        o = L.ops[oid]; cat = o["cat"]
        if cat in A_EXEMPT:
            continue
        lab = o["reads"]["label"] & te; feat = (o["reads"]["R"] | o["reads"]["W"]) & te
        if cat == "evaluate":
            if children[oid]:
                direct.append({"op": oid, "scope": o["scope"], "why": "evaluation output consumed downstream"})
            continue
        if o["pooled"] and (lab or feat):
            direct.append({"op": oid, "cat": cat, "scope": o["scope"], "n_te_labels": len(lab), "n_te_data": len(feat),
                           "why": "pooled fit/selection reads outer-test " + ("labels" if lab else "data")})
        elif not o["pooled"] and lab:
            direct.append({"op": oid, "cat": cat, "scope": o["scope"], "n_te_labels": len(lab),
                           "why": "per-patient application reads outer-test labels"})
        inh = {"run": {"label": set(), "data": set()}, "upstream": {"label": set(), "data": set()}}
        for p in o["parents"]:
            P = L.ops[p]
            for kind in ("label", "data"):
                for c, s in P["inf"][kind].items():
                    if c in A_EXEMPT:
                        continue
                    inh["upstream" if c.startswith("upstream") else "run"][kind] |= s & te
        for origin in ("run", "upstream"):
            if inh[origin]["label"] or inh[origin]["data"]:
                inherited.append({"op": oid, "cat": cat, "scope": o["scope"], "origin": origin,
                                  "n_te_labels": len(inh[origin]["label"]), "n_te_data": len(inh[origin]["data"]),
                                  "outer_prediction": o["meta"].get("role") == "outer_prediction"})
    res = {}
    for origin in ("run", "upstream"):
        d = [x for x in direct if (x["scope"] == "upstream") == (origin == "upstream")]
        i = [x for x in inherited if x["origin"] == origin]
        res[origin] = {"pass": not d and not i, "n_direct": len(d), "n_inherited": len(i),
                       "outer_predictions_tainted": sum(x["outer_prediction"] for x in i),
                       "direct": d[:12], "inherited_examples": i[:6]}
    res["pass_within_run"] = res["run"]["pass"]
    return res


def _agg_targets(L, fn):
    out = {}
    for t in L.targets:
        k = t["arm"]
        out.setdefault(k, []).append((t, fn(t)))
    return out


def check_B(L):
    """Recipient patient/site excluded from the fitted ops that generate its target (direct generator).
    Supplementary: recipient data reaching the target through ANY fitted op in its ancestry (e.g. via selection)."""
    res = {}
    for arm, rows in _agg_targets(L, lambda t: None).items():
        n = pf = sf = nogen = tr_ = 0; ex = []
        for t, _ in rows:
            n += 1; r = t["recipient"]
            if not t["gen"]:
                nogen += 1
            reads = set()
            for g in t["gen"]:
                o = L.ops[g]; reads |= o["reads"]["label"] | o["reads"]["R"] | o["reads"]["W"]
            sites = {L.tss[i] for i in reads}
            p_ = r in reads; s_ = L.tss[r] in sites
            pf += p_; sf += s_
            anc = set()
            for c, s in L.ops[t["op"]]["inf"]["data"].items():
                if c in FIT_CATS:
                    anc |= s
            tr_ += r in anc
            if (p_ or s_) and len(ex) < 5:
                ex.append({"key": t["key"], "recipient": r, "source": t["source"], "patient_in_generator_fit": p_,
                           "site_in_generator_fit": s_})
        res[arm] = {"n_targets": n, "n_patient_in_generator_fit": pf, "n_site_in_generator_fit": sf,
                    "n_without_fitted_generator": nogen, "pass": pf == 0 and sf == 0,
                    "supplementary_n_recipient_data_in_any_fitted_ancestor": tr_, "examples": ex}
    return res


def check_C(L):
    """Recipient label must not reach any ancestor of its target. Pathway categories reported separately."""
    res = {}
    for arm, rows in _agg_targets(L, lambda t: None).items():
        n = nf = nf_np = 0; by = {}
        for t, _ in rows:
            n += 1; r = t["recipient"]; o = L.ops[t["op"]]
            cats = {c for c, s in o["inf"]["label"].items() if r in s}
            if not o["pooled"] and r in o["row"]["label"]:
                cats.add("own_label_direct")
            if cats:
                nf += 1
            if cats - PARTITION_CATS:
                nf_np += 1
            for c in cats:
                by[c] = by.get(c, 0) + 1
        res[arm] = {"n_targets": n, "n_recipient_label_in_ancestry": nf, "pass": nf == 0,
                    "n_flagged_excluding_partition_assignment": nf_np,
                    "recipients_by_pathway_category": dict(sorted(by.items()))}
    return res


# =============================================================== synthetic pipeline
GRID = GRID_T[::2]                                     # 8 values, 1e-6 .. 10
SGRID = [0.01, 0.1, 1.0]
AXES = {"ERM": [("erm", None)], "LS": [("ls", 0.1), ("ls", 0.2)], "KD": [("kd", 0.25), ("kd", 0.5), ("kd", 0.75)]}
T_KD = 2.0
TF = float(np.log(0.8 / 0.2))
RNA_FREE = ["ERM", "LS"]


def grouped_label_free(tss, k, seed, size_tol, max_tries=1000):
    """site_folds without the prevalence constraint: reads site metadata only, never labels."""
    sites = sorted(set(tss.tolist())); n = len(tss); size = {s: int((tss == s).sum()) for s in sites}
    for t in range(max_tries):
        rng = np.random.RandomState(seed * 10007 + t)
        order = [sites[i] for i in rng.permutation(len(sites))]
        load = np.zeros(k); fmap = {}
        for s in order:
            j = int(np.argmin(load + rng.uniform(0, 1e-6, k))); fmap[s] = j; load[j] += size[s]
        f = np.array([fmap[s] for s in tss])
        if all(size_tol[0] * n <= (f == j).sum() <= size_tol[1] * n for j in range(k)):
            return f
    raise RuntimeError("no feasible label-free grouped assignment")


def assign(L, oid, cat, mode, idx, k, seed, size_tol, prev_tol, parent, frozen, fkey, rec):
    L.begin(oid, cat, True)
    if parent:
        L.use(parent)
    if frozen is not None and fkey in frozen:
        f = frozen[fkey]
    else:
        tss_i = L.tss[idx]                     # site codes = grouping metadata, not patient data
        if mode == "stratified":
            f, _ = site_folds(tss_i, L.read("y", idx), k, seed=seed, size_tol=size_tol, prev_tol=prev_tol)
        else:
            f = grouped_label_free(tss_i, k, seed, size_tol)
    rec[fkey] = f
    return L.end(f, receives=idx), f


def prep_fit(mod, X):
    return rna_fit(X) if mod == "R" else dict(zip(("m", "s"), zfit(X)))


def prep_apply(mod, P, X):
    return rna_apply(P, X) if mod == "R" else (X - P["m"]) / P["s"]


def _select_first_max(scores):
    best, bi = -1, None
    for i, a in enumerate(scores):          # production rule: first value exceeding the running best by 1e-12
        if a > best + 1e-12:
            best, bi = a, i
    return bi


def _fit_pred_block(L, tag, mod, a, b, Cs, parent):
    """prep fit on a; one model per C on a; per-patient predictions on b. Returns (prep_op, {ci: fit}, {ci: pred})."""
    L.begin(f"{tag}:prep", "preprocess_fit", True); L.use(parent)
    pre = L.end(prep_fit(mod, L.read(mod, a)))
    fits, preds = {}, {}
    for ci in Cs:
        L.begin(f"{tag}:C{ci}:fit", "model_fit", True); pp = L.use(pre)
        fits[ci] = L.end(logit_fit(prep_apply(mod, pp, L.read(mod, a)), L.read("y", a), GRID[ci]))
        L.begin(f"{tag}:C{ci}:pred", "apply", False); pp = L.use(pre); m = L.use(fits[ci])
        v = m.decision_function(prep_apply(mod, pp, L.read(mod, b)))
        preds[ci] = L.end(dict(zip(b.tolist(), v.tolist())), receives=b)
    return pre, fits, preds


def teacher(L, cfg, key, P, part_op, frozen, rec):
    """Teacher targets for partition P. Returns {arm: {"ops": [...]}}, gen_of {arm: {patient: [fit ops]}}, models."""
    aid, f = assign(L, f"T{key}:assign", "teacher_assignment", cfg["assign"], P, 3, 3000 + key, (0.20, 0.47), 0.20,
                    part_op, frozen, ("tblock", key), rec)
    out, gen_of, models = {}, {}, {}
    for mod, arm in (("R", "B2"), ("W", "A6")):
        if arm not in cfg["arms"] and not (arm == "B2" and "B2w" in cfg["arms"]):
            continue
        ops, gen_of[arm] = [], {}
        allC = list(range(len(GRID)))
        if cfg["teacher_select"] == "pooled":
            blk = {j: _fit_pred_block(L, f"T{key}:{arm}:b{j}", mod, P[f != j], P[f == j], allC, aid) for j in range(3)}
            L.begin(f"T{key}:{arm}:select", "select", True)
            fk = ("tsel", key, arm)
            if frozen is not None and fk in frozen:
                cb = frozen[fk]
                for j in range(3):
                    L.use(blk[j][2][cb])
            else:
                order = np.concatenate([P[f == j] for j in range(3)]); yP = L.read("y", order); sc = []
                for ci in allC:
                    pv = {}
                    for j in range(3):
                        pv.update(L.use(blk[j][2][ci]))
                    sc.append(auc(yP, np.array([pv[int(i)] for i in order])))
                cb = _select_first_max(sc)
            rec[fk] = cb
            sid = L.end(cb)
            for j in range(3):
                b = P[f == j]
                L.begin(f"T{key}:{arm}:b{j}:target", "target_construct", False); L.use(sid); v = L.use(blk[j][2][cb])
                tid = L.end(dict(v), receives=b); ops.append(tid)
                for i in b:
                    L.target(arm, key, i, tid, [blk[j][0], blk[j][1][cb]], i); gen_of[arm][int(i)] = [blk[j][0], blk[j][1][cb]]
                models[(key, arm, j)] = L.vals[blk[j][1][cb]].coef_.ravel().copy()
        else:   # nested: C for block j chosen only from P \ block j (label-free inner assignment in the strict design)
            sel = []
            for j in range(3):
                a, b = P[f != j], P[f == j]
                nid, g = assign(L, f"T{key}:{arm}:b{j}:nest:assign", "teacher_assignment", cfg["assign"], a, 3,
                                5000 + 10 * key + j, (0.20, 0.47), 0.20, aid, frozen, ("nest", key, arm, j), rec)
                inner = {m: _fit_pred_block(L, f"T{key}:{arm}:b{j}:nest{m}", mod, a[g != m], a[g == m], allC, nid)
                         for m in range(3)}
                L.begin(f"T{key}:{arm}:b{j}:nest:select", "select", True)
                fk = ("nsel", key, arm, j)
                if frozen is not None and fk in frozen:
                    cj = frozen[fk]
                    for m in range(3):
                        L.use(inner[m][2][cj])
                else:
                    order = np.concatenate([a[g == m] for m in range(3)]); ya = L.read("y", order); sc = []
                    for ci in allC:
                        pv = {}
                        for m in range(3):
                            pv.update(L.use(inner[m][2][ci]))
                        sc.append(auc(ya, np.array([pv[int(i)] for i in order])))
                    cj = _select_first_max(sc)
                rec[fk] = cj; sel.append(cj)
                nsid = L.end(cj)
                L.begin(f"T{key}:{arm}:b{j}:final:prep", "preprocess_fit", True); L.use(aid)
                pre = L.end(prep_fit(mod, L.read(mod, a)))
                L.begin(f"T{key}:{arm}:b{j}:final:fit", "model_fit", True); pp = L.use(pre); c_ = L.use(nsid)
                fit = L.end(logit_fit(prep_apply(mod, pp, L.read(mod, a)), L.read("y", a), GRID[c_]))
                L.begin(f"T{key}:{arm}:b{j}:target", "target_construct", False); pp = L.use(pre); m_ = L.use(fit)
                v = m_.decision_function(prep_apply(mod, pp, L.read(mod, b)))
                tid = L.end(dict(zip(b.tolist(), v.tolist())), receives=b); ops.append(tid)
                for i in b:
                    L.target(arm, key, i, tid, [pre, fit], i); gen_of[arm][int(i)] = [pre, fit]
                models[(key, arm, j)] = L.vals[fit].coef_.ravel().copy()
            rec[("tsel", key, arm)] = tuple(sel)
        out[arm] = {"ops": ops}
    if "B2w" in cfg["arms"]:     # production cv_core.teachers L130-133: within-class permutation of B2 logits
        L.begin(f"T{key}:B2w:permute", "target_construct", True)
        tv = {}
        for tid in out["B2"]["ops"]:
            tv.update(L.use(tid))
        yP = L.read("y", P); t = np.array([tv[int(i)] for i in P])
        rng = np.random.RandomState(600000 + key); w = t.copy(); src = np.arange(len(P))
        for c in (0, 1):
            ix = np.where(yP == c)[0]; pm = rng.permutation(ix); w[ix] = t[pm]; src[ix] = pm
        pid = L.end(dict(zip(P.tolist(), w.tolist())), receives=P)
        for m, i in enumerate(P):
            s = int(P[src[m]]); L.target("B2w", key, i, pid, gen_of["B2"][s], s)
        out["B2w"] = {"ops": [pid]}; rec[("b2w_src", key)] = {int(P[m]): int(P[src[m]]) for m in range(len(P))}
    if "A4" in cfg["arms"]:      # constant class-conditional teacher: a deterministic function of the own label
        L.begin(f"T{key}:A4:target", "target_construct", False)
        v = np.where(L.read("y", P) == 1, TF, -TF); tid = L.end(dict(zip(P.tolist(), v.tolist())), receives=P)
        for i in P:
            L.target("A4", key, i, tid, [], i)
        out["A4"] = {"ops": [tid]}
    if "B2" not in cfg["arms"]:
        out.pop("B2", None)
    return out, models


def student_fit(X, y, t, ax, C):
    kind, v = ax
    if kind == "erm":
        s = y.astype(float)
    elif kind == "ls":
        s = y * (1 - v) + v / 2
    else:
        s = (1 - v) * y + v / (1 + np.exp(-t / T_KD))
    X2 = np.vstack([X, X]); y2 = np.r_[np.ones(len(y)), np.zeros(len(y))]; w = np.r_[s, 1 - s]; keep = w > 0
    return logit_fit(X2[keep], y2[keep], C, w[keep])


def student(L, cfg, arm, tr, te, fi, inner_op, outer_op, TE):
    splits = [(tr[fi != j], tr[fi == j]) for j in range(3)]
    configs = [(C, ax) for C in SGRID for ax in AXES[arm if arm in AXES else "KD"]]
    has_t = arm not in RNA_FREE

    def targets(key, idx):
        tv = {}
        for tid in TE[key][arm]["ops"]:
            tv.update(L.use(tid))
        return np.array([tv[int(i)] for i in idx])

    def fit_op(oid, norm_op, idx, key, ax, C):
        L.begin(oid, "model_fit", True); m, s = L.use(norm_op)
        t = targets(key, idx) if has_t else None
        return L.end(student_fit((L.read("W", idx) - m) / s, L.read("y", idx), t, ax, C))

    def pred_op(oid, norm_op, model_op, idx, **meta):
        L.begin(oid, "apply", False, **meta); m, s = L.use(norm_op); mdl = L.use(model_op)
        return L.end(dict(zip(idx.tolist(), mdl.decision_function((L.read("W", idx) - m) / s).tolist())), receives=idx)

    L.begin(f"S:{arm}:norm_refit", "preprocess_fit", True); L.use(outer_op)
    fit_idx = np.union1d(tr, te) if cfg.get("contaminate_norm") else tr
    nref = L.end(zfit(L.read("W", fit_idx)))
    if not cfg.get("select_on_test"):
        norm_in, preds = [], {}
        for j, (a, b) in enumerate(splits):
            L.begin(f"S:{arm}:in{j}:norm", "preprocess_fit", True); L.use(inner_op)
            norm_in.append(L.end(zfit(L.read("W", a))))
        for ci, (C, ax) in enumerate(configs):
            for j, (a, b) in enumerate(splits):
                f_ = fit_op(f"S:{arm}:in{j}:c{ci}:fit", norm_in[j], a, j, ax, C)
                preds[ci, j] = pred_op(f"S:{arm}:in{j}:c{ci}:pred", norm_in[j], f_, b)
        L.begin(f"S:{arm}:select", "select", True)
        order = np.concatenate([b for _, b in splits]); yb = L.read("y", order); sc = []
        for ci in range(len(configs)):
            pv = {}
            for j in range(3):
                pv.update(L.use(preds[ci, j]))
            sc.append(auc(yb, np.array([pv[int(i)] for i in order])))
        best = _select_first_max(sc); sid = L.end((best, sc[best]))
        L.begin(f"S:{arm}:refit", "model_fit", True); m, s = L.use(nref); L.use(sid)
        t = targets(9, tr) if has_t else None
        C, ax = configs[best]
        rf = L.end(student_fit((L.read("W", tr) - m) / s, L.read("y", tr), t, ax, C))
        pid = pred_op(f"S:{arm}:predict_outer", nref, rf, te, role="outer_prediction")
    else:   # deliberate contamination: configuration chosen by outer-test AUROC
        fits, preds = {}, {}
        for ci, (C, ax) in enumerate(configs):
            fits[ci] = fit_op(f"S:{arm}:c{ci}:fit_tr", nref, tr, 9, ax, C)
            preds[ci] = pred_op(f"S:{arm}:c{ci}:pred_te", nref, fits[ci], te)
        L.begin(f"S:{arm}:select", "select", True)
        yt = L.read("y", te); sc = []
        for ci in range(len(configs)):
            pv = L.use(preds[ci]); sc.append(auc(yt, np.array([pv[int(i)] for i in te])))
        best = _select_first_max(sc); sid = L.end((best, sc[best]))
        rf = fits[best]
        L.begin(f"S:{arm}:predict_outer", "apply", False, role="outer_prediction"); L.use(sid); v = L.use(preds[best])
        pid = L.end(dict(v), receives=te)
    return {"select_op": sid, "pred_op": pid, "config": [configs[best][0], list(configs[best][1])],
            "inner_best": float(L.vals[sid][1]), "norm": L.vals[nref], "coef": L.vals[rf].coef_.ravel().copy(),
            "te_pred": np.array([L.vals[pid][int(i)] for i in te])}


def run(cfg, D, frozen=None):
    L = Ledger(D); rec = {}
    allp = np.arange(len(D["y"]))
    oid, fo = assign(L, "R:outer", "membership", cfg["assign"], allp, 5, 0, (0.12, 0.28), 0.15, None, frozen, ("outer",), rec)
    te, tr = allp[fo == 0], allp[fo != 0]
    iid, fi = assign(L, "R:inner", "membership", cfg["assign"], tr, 3, 1000, (0.20, 0.47), 0.20, oid, frozen, ("inner",), rec)
    TE, models = {}, {}
    for key in (0, 1, 2, 9):
        P, pop = (tr, oid) if key == 9 else (tr[fi != key], iid)
        TE[key], m = teacher(L, cfg, key, P, pop, frozen, rec); models.update(m)
    S = {arm: student(L, cfg, arm, tr, te, fi, iid, oid, TE) for arm in cfg["arms"]}
    L.begin("S:Rstar:select", "select", True)
    best = {a: L.use(S[a]["select_op"])[1] for a in RNA_FREE}
    rstar = max(RNA_FREE, key=lambda a: (best[a], -RNA_FREE.index(a))); L.end(rstar)
    L.begin("EVAL", "evaluate", True)
    for a in cfg["arms"]:
        L.use(S[a]["pred_op"])
    yt = L.read("y", te); ev = {a: float(auc(yt, S[a]["te_pred"])) for a in cfg["arms"]}; L.end(ev)
    art = {"teacher_targets": {}, "teacher_selection": {}, "teacher_models": models, "student": S, "rstar": rstar}
    for key in TE:
        for arm, d in TE[key].items():
            tv = {}
            for tid in d["ops"]:
                tv.update(L.vals[tid])
            art["teacher_targets"][(key, arm)] = tv
    for k_, v in rec.items():
        if k_[0] == "tsel":
            art["teacher_selection"][(k_[1], k_[2])] = v
    return L, art, rec, te, tr, ev


# =============================================================== perturbation helpers (supplementary evidence)
def diff_training(a1, a2, include_te_pred):
    """Compare training-side artifacts; optionally outer-test predictions. Exact comparison (deterministic CPU fits)."""
    ch = {"teacher_targets": 0, "teacher_selection": 0, "student_config": 0, "student_norm": 0, "student_coef": 0,
          "rstar": int(a1["rstar"] != a2["rstar"]), "te_pred": 0}
    mx = 0.0
    for k in a1["teacher_targets"]:
        x = np.array([a1["teacher_targets"][k][i] for i in sorted(a1["teacher_targets"][k])])
        y = np.array([a2["teacher_targets"][k][i] for i in sorted(a1["teacher_targets"][k])])
        d = float(np.abs(x - y).max()); mx = max(mx, d); ch["teacher_targets"] += d > 0
    for k in a1["teacher_selection"]:
        ch["teacher_selection"] += a1["teacher_selection"][k] != a2["teacher_selection"][k]
    for arm in a1["student"]:
        s1, s2 = a1["student"][arm], a2["student"][arm]
        ch["student_config"] += s1["config"] != s2["config"]
        ch["student_norm"] += not (np.array_equal(s1["norm"][0], s2["norm"][0]) and np.array_equal(s1["norm"][1], s2["norm"][1]))
        ch["student_coef"] += not np.array_equal(s1["coef"], s2["coef"])
        if include_te_pred:
            ch["te_pred"] += not np.array_equal(s1["te_pred"], s2["te_pred"])
    if not include_te_pred:
        ch.pop("te_pred")
    return {"n_changed": ch, "any_training_artifact_changed": any(v for k, v in ch.items() if k != "te_pred"),
            "max_abs_teacher_target_change": mx}


def teacher_only(cfg, D, tr, frozen):
    L = Ledger(D); L.declare("R:outer", "membership", True, receives=np.arange(len(D["y"])))
    rec = {}
    TE, models = teacher(L, cfg, 9, tr, "R:outer", frozen, rec)
    tv = {}
    for arm, d in TE.items():
        tv[arm] = {}
        for tid in d["ops"]:
            tv[arm].update(L.vals[tid])
    return tv, models, rec


def perturb_recipient_label(cfg, D, tr, rec, sample, recompute_blocks=False):
    """Flip ONLY the recipient's label; assignments frozen (optionally teacher blocks recomputed). Does t_i change?"""
    frozen = {k: v for k, v in rec.items() if k[0] in ("outer", "inner", "tblock", "nest")}
    if recompute_blocks:
        frozen = {k: v for k, v in frozen.items() if k[0] not in ("tblock", "nest")}
    base, _, brec = teacher_only(cfg, D, tr, frozen)
    out = {arm: {"n": 0, "target_changed": 0, "selection_changed": 0, "target_changed_without_selection_change": 0,
                 "blocks_changed": 0} for arm in base}
    for i in sample:
        D2 = dict(D); D2["y"] = D["y"].copy(); D2["y"][i] = 1 - D2["y"][i]
        tv, _, r2 = teacher_only(cfg, D2, tr, frozen)
        blocks_changed = not np.array_equal(r2[("tblock", 9)], brec[("tblock", 9)])
        for arm in base:
            o = out[arm]; o["n"] += 1
            ch = tv[arm][int(i)] != base[arm][int(i)]
            sel_arm = {"B2": "B2", "A6": "A6", "B2w": "B2"}.get(arm)       # A4 has no teacher selection
            sk = ("tsel", 9, sel_arm)
            sel_ch = sel_arm is not None and (sk in brec) and (r2.get(sk) != brec.get(sk))
            o["target_changed"] += ch; o["selection_changed"] += sel_ch
            o["target_changed_without_selection_change"] += ch and not sel_ch
            o["blocks_changed"] += blocks_changed
    return out


def perturb_recipient_data(cfg, D, tr, rec, sample, rng):
    """Replace the recipient's RNA and WSI rows and flip its label, with assignments AND teacher selections frozen.
    Does the model that GENERATES the recipient's target change? (fit-level exclusion, check B)."""
    frozen = {k: v for k, v in rec.items() if k[0] in ("outer", "inner", "tblock", "nest", "tsel", "nsel")}
    _, base_models, brec = teacher_only(cfg, D, tr, frozen)
    blocks = brec[("tblock", 9)]; pos = {int(p): m for m, p in enumerate(tr)}
    src = rec.get(("b2w_src", 9), {})
    arms = [a for a in ("B2", "A6", "B2w") if a in cfg["arms"]]
    out = {a: {"n": 0, "generator_changed": 0, "structural_B_flag": 0, "flag_and_changed": 0,
               "flag_but_unchanged": 0, "changed_without_flag": 0} for a in arms}
    for i in sample:
        D2 = dict(D)
        for fld in ("R", "W"):
            D2[fld] = D[fld].copy(); D2[fld][i] = D[fld][rng.randint(len(D["y"]))] * 1.5 + 1.0
        D2["y"] = D["y"].copy(); D2["y"][i] = 1 - D2["y"][i]
        _, models, _ = teacher_only(cfg, D2, tr, frozen)
        for a in arms:
            gen_arm, who = (("B2", src[int(i)]) if a == "B2w" else (a, int(i)))
            j = int(blocks[pos[who]])
            changed = not np.array_equal(models[(9, gen_arm, j)], base_models[(9, gen_arm, j)])
            flag = j != int(blocks[pos[int(i)]])          # recipient's block differs from the generator's block
            o = out[a]; o["n"] += 1; o["generator_changed"] += changed; o["structural_B_flag"] += flag
            o["flag_and_changed"] += flag and changed; o["flag_but_unchanged"] += flag and not changed
            o["changed_without_flag"] += changed and not flag
    return out


# =============================================================== data and constructions
def make_data(seed=20261204, N=240, n_sites=30, G=150, p=12):
    rng = np.random.RandomState(seed)
    site = rng.choice(n_sites, size=N, p=rng.dirichlet(np.full(n_sites, 3.0)))
    tss = np.array([f"X{s:02d}" for s in site])
    z = rng.normal(0, 1, N) + rng.normal(0, 0.5, n_sites)[site]
    y = (rng.rand(N) < 1 / (1 + np.exp(-1.5 * z))).astype(int)
    mu = rng.normal(3, 1, G); load = np.zeros(G); load[:20] = rng.choice([-0.8, 0.8], 20)
    lograte = mu + np.outer(z, load) + rng.normal(0, 0.3, (n_sites, G))[site] + rng.normal(0, 0.3, (N, G))
    pr = np.exp(lograte); pr /= pr.sum(1, keepdims=True)
    R = rng.poisson(pr * rng.randint(40000, 160000, N)[:, None]).astype(np.float64)
    wl = np.zeros(p); wl[:4] = 0.6
    W = np.outer(z, wl) + rng.normal(0, 0.5, (n_sites, p))[site] + rng.normal(0, 1, (N, p))
    return {"tss": tss, "y": y, "R": R, "W": W}


CONSTRUCTIONS = {
    "strict": {"desc": "valid strict cross-fitting: label-free grouped assignment at every level; teacher C for block j "
                       "chosen by nested CV inside P\\block j; student tuned on inner folds only",
               "assign": "label_free", "teacher_select": "nested", "arms": ["ERM", "LS", "B2"]},
    "recipient_label_selection": {"desc": "recipients excluded from teacher fits, but teacher C chosen by pooled "
                                          "cross-fit AUROC over the whole partition (uses recipients' labels); "
                                          "otherwise identical to strict",
                                  "assign": "label_free", "teacher_select": "pooled", "arms": ["ERM", "LS", "B2"]},
    "outer_contamination": {"desc": "strict teacher, but student feature normaliser fitted on outer-train + outer-test "
                                    "features, and student configuration chosen by outer-test AUROC",
                            "assign": "label_free", "teacher_select": "nested", "arms": ["ERM", "LS", "B2"],
                            "contaminate_norm": True, "select_on_test": True},
    "v2_analogue": {"desc": "synthetic analogue of the v2 code structure: prevalence-stratified site_folds at outer, "
                            "inner and teacher-block level; pooled teacher selection; B2, B2w (within-class "
                            "permutation), A4 (constant class-conditional teacher), A6 (linear WSI teacher)",
                    "assign": "stratified", "teacher_select": "pooled",
                    "arms": ["ERM", "LS", "B2", "B2w", "A4", "A6"]},
}
EXPECT = {
    "strict": {"A": True, "B": {"B2": True}, "C": {"B2": True}},
    "recipient_label_selection": {"A": True, "B": {"B2": True}, "C": {"B2": False}},
    "outer_contamination": {"A": False, "B": {"B2": True}, "C": {"B2": True}},
    "v2_analogue": {"A": True, "B": {"B2": True, "B2w": False, "A4": True, "A6": True},
                    "C": {"B2": False, "B2w": False, "A4": False, "A6": False}},
}


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, np.ndarray):
        return x.tolist()
    return x


def main():
    import scipy, sklearn
    t0 = time.time()
    D = make_data()
    N = len(D["y"])
    out = {"label": "SYNTHETIC VERIFICATION OF THE CHECKING MECHANISM - not evidence about the historical runs",
           "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                           "sklearn": sklearn.__version__},
           "code_sha256": {"synthetic_dependency_checks.py": sha256_file(os.path.abspath(__file__)),
                           "reused rgw_core.py": sha256_file(os.path.join(PROD, "rna_guided_wsi", "rgw_core.py")),
                           "reused tp53_common.py": sha256_file(os.path.join(PROD, "tp53_pilot", "tp53_common.py"))},
           "reused_rgw_core_matches_v1_freeze": sha256_file(os.path.join(PROD, "rna_guided_wsi", "rgw_core.py")) ==
           json.load(open(os.path.join(PROD, "rna_guided_wsi", "protocol_freeze.json")))["rgw_core_sha256"],
           "synthetic_data": {"seed": 20261204, "patients": N, "sites": int(len(set(D["tss"]))), "genes": D["R"].shape[1],
                              "wsi_features": D["W"].shape[1], "positives": int(D["y"].sum()),
                              "splits": "outer k=5 seed 0 fold 0 (r0/f0 analogue); inner k=3 seed 1000; teacher blocks "
                                        "k=3 seed 3000+key; nested teacher folds seed 5000+10*key+j; B2w seed 600000+key",
                              "perturbation_sample": "30 outer-train recipients, RandomState(7)"},
           "constructions": {}}
    for name, cfg in CONSTRUCTIONS.items():
        tc = time.time()
        L, art, rec, te, tr, ev = run(cfg, D)
        A, B, C = check_A(L, te), check_B(L), check_C(L)
        exp = EXPECT[name]
        obs = {"A": A["pass_within_run"], "B": {a: B[a]["pass"] for a in exp["B"]}, "C": {a: C[a]["pass"] for a in exp["C"]}}
        sample = np.random.RandomState(7).choice(tr, 30, replace=False)
        # supplementary perturbations
        pa = {}
        frz = {k: v for k, v in rec.items() if k[0] in ("outer", "inner", "tblock", "nest")}
        D1 = dict(D); D1["y"] = D["y"].copy(); D1["y"][te] = 1 - D1["y"][te]
        D1["R"] = D["R"].copy(); D1["R"][te] = D["R"][np.random.RandomState(11).permutation(te)]
        _, a1, *_ = run(cfg, D1, frozen=frz)
        pa["outer_labels_flipped_and_outer_RNA_permuted"] = diff_training(art, a1, include_te_pred=True)
        D2 = dict(D); D2["W"] = D["W"].copy(); D2["W"][te] = D["W"][te] + np.random.RandomState(12).normal(0, 2, D["W"][te].shape)
        _, a2, *_ = run(cfg, D2, frozen=frz)
        pa["outer_WSI_features_perturbed (outer predictions excluded: they legitimately change)"] = diff_training(art, a2, include_te_pred=False)
        single = []
        for k in np.random.RandomState(14).choice(te, 8, replace=False):   # one outer-test label at a time
            D3 = dict(D); D3["y"] = D["y"].copy(); D3["y"][k] = 1 - D3["y"][k]
            _, a3, *_ = run(cfg, D3, frozen=frz)
            single.append(diff_training(art, a3, include_te_pred=True)["any_training_artifact_changed"])
        pa["single_outer_label_flips (8 patients, one at a time)"] = {"n": len(single), "n_any_training_artifact_changed": int(sum(single))}
        pc = perturb_recipient_label(cfg, D, tr, rec, sample)
        pc_re = perturb_recipient_label(cfg, D, tr, rec, sample, recompute_blocks=True) if cfg["assign"] == "stratified" else None
        pb = perturb_recipient_data(cfg, D, tr, rec, sample, np.random.RandomState(13))
        res = {"description": cfg["desc"], "n_ops": len(L.order), "n_soft_targets": len(L.targets),
               "outer_test_auroc_synthetic": ev,
               "check_A_outer_test_isolation": A, "check_B_recipient_excluded_from_generating_teacher_fit": B,
               "check_C_recipient_label_not_in_target_ancestry": C,
               "expected": exp, "observed": obs, "mechanism_behaved_as_expected": obs == exp,
               "supplementary_perturbations": {
                   "outer_test (assignments frozen; separate from recipient-label check)": pa,
                   "recipient_label_flip_key9 (assignments frozen)": pc,
                   "recipient_label_flip_key9 (teacher blocks recomputed)": pc_re,
                   "recipient_data_and_label_replaced_key9 (assignments + teacher selections frozen)": pb},
               "seconds": round(time.time() - tc, 1)}
        out["constructions"][name] = res
        print(f"{name:28s} A={A['pass_within_run']} B={obs['B']} C={obs['C']} expected={obs == exp} ({res['seconds']}s)", flush=True)
    out["all_constructions_behaved_as_expected"] = all(r["mechanism_behaved_as_expected"] for r in out["constructions"].values())
    out["wall_s"] = round(time.time() - t0, 1)
    json.dump(jsonable(out), open(os.path.join(HERE, "verification_results.json"), "w"), indent=1)
    print("ALL_EXPECTED", out["all_constructions_behaved_as_expected"], "wall", out["wall_s"])


if __name__ == "__main__":
    main()
