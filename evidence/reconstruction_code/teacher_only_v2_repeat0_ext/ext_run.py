"""C1 teacher-only v2, repeat-0 extension (protocol v2.1): outer folds 1-4 of repeat 0, teachers B2 and A6.
Spec: EXTENSION_PROTOCOL_v2.1.md; config ext_config.json. Fold 0 is reused from v1 (T1) and v2 (LOSO) after checks.

Commands:
  python -B ext_run.py plan                         labels/sites only (no features, no fitting) -> plan_counts.json
  python -B ext_run.py synthetic OUT                all code paths on synthetic data (folds 0-4)
  python -B ext_run.py freeze                       write freeze.json
  python -B ext_run.py run                          verify freeze; per fold: worker (preflight -> T1 -> V2) with
                                                    per-fold and total caps; then analysis (no fitting)
  python -B ext_run.py worker FOLD OUT DEADLINE     (internal)
  python -B ext_run.py analyse OUT                  (internal)

Procedures are those of teacher_only_pilot_v1 (T1 reference reconstruction) and teacher_only_pilot_v2 (LOSO
selection), parametrised by outer fold only. Frozen historical helpers are imported read-only and called unchanged.
"""
import os
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"
import sys, json, time, hashlib, platform, subprocess, csv, textwrap
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
C1 = os.path.dirname(HERE)
ROOTP = os.path.normpath(os.path.join(C1, "..", ".."))
PROD = os.path.join(ROOTP, "research", "research_direction_discovery_v1")
for sub in ("tp53_pilot", "rna_guided_wsi", "rna_guided_wsi_cv"):
    sys.path.insert(0, os.path.join(PROD, sub))
sys.path.insert(0, C1)
CFG = json.load(open(os.path.join(HERE, "ext_config.json")))
OUT_REAL = os.path.join(HERE, "outputs")
F0 = {k: os.path.join(ROOTP, v) for k, v in CFG["fold0_reuse"].items()}
G_ = 15


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _np_default(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def sha_arr(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(a.tobytes() + str(a.dtype).encode() + str(a.shape).encode()).hexdigest()


def sha_idx(idx):
    return hashlib.sha1(np.sort(np.asarray(idx, dtype=np.int64)).tobytes()).hexdigest()[:16]


def first_max(scores):
    """Historical tie rule: first C exceeding the running best by > 1e-12."""
    best, bi = -1, None
    for i, a in enumerate(scores):
        if a > best + 1e-12:
            best, bi = a, i
    return bi, best


def dump(obj, path):
    json.dump(obj, open(path, "w"), indent=1, default=_np_default)


# ============================================================ data / partitions
def load(synthetic, need_features=True):
    if synthetic:
        import synthetic_dependency_checks as S
        D = S.make_data()
        return {"y": D["y"], "tss": D["tss"], "counts": D["R"], "Xw": D["W"], "n": len(D["y"])}
    from tp53_common import load_cohort
    d = load_cohort()
    assert len(d["ids"]) == 350 and int(d["y"].sum()) == 170
    out = {"y": d["y"], "tss": d["tss"], "n": len(d["ids"])}
    if need_features:
        out.update(counts=d["counts"], Xw=d["Xw"])
    return out


def partitions(D, f):
    from tp53_common import site_folds
    from rgw_core import split3
    r = CFG["repeat"]; y, tss = D["y"], D["tss"]; ALL = np.arange(D["n"])
    fo, _ = site_folds(tss, y, 5, seed=r)
    te, tr = ALL[fo == f], ALL[fo != f]
    inner, _ = site_folds(tss[tr], y[tr], 3, seed=1000 + 10 * r + f, size_tol=(0.20, 0.47), prev_tol=0.20)
    parts = {j: tr[inner != j] for j in range(3)}; parts[9] = tr
    blocks = {key: split3(y[parts[key]], tss[parts[key]], 3000 + 1000 * r + 10 * f + key) for key in CFG["keys"]}
    return te, tr, inner, parts, blocks


def loso_structure(D, te, parts, blocks):
    """Labels and sites only: exact LOSO structure, feasibility of every required split, planned fit counts (v2 rules)."""
    y, tss = D["y"], D["tss"]; rows = []; problems = []
    for key in CFG["keys"]:
        P = parts[key]; fb, kind = blocks[key]
        if kind != "site":
            problems.append(f"key {key}: teacher blocks not site-grouped ({kind})")
        for j in range(3):
            A, bj = P[fb != j], P[fb == j]; sites = sorted(set(tss[A].tolist()))
            r_ = {"key": key, "block": j, "n_A": int(len(A)), "n_pos_A": int(y[A].sum()), "n_block": int(len(bj)), "n_sites_A": len(sites),
                  "A_block_patient_disjoint": not (set(A.tolist()) & set(bj.tolist())),
                  "A_block_site_disjoint": not (set(tss[A].tolist()) & set(tss[bj].tolist())),
                  "A_outer_test_disjoint": not (set(A.tolist()) & set(te.tolist())),
                  "block_outer_test_disjoint": not (set(bj.tolist()) & set(te.tolist())),
                  "A_both_classes": bool(0 < y[A].sum() < len(A)), "folds": []}
            for s in sites:
                ho = A[tss[A] == s]; trn = A[tss[A] != s]
                r_["folds"].append({"n_heldout": int(len(ho)), "n_pos_heldout": int(y[ho].sum()), "n_train": int(len(trn)),
                                    "n_pos_train": int(y[trn].sum()), "train_both_classes": bool(0 < y[trn].sum() < len(trn)),
                                    "heldout_single_class": bool(y[ho].sum() in (0, len(ho)))})
            r_["n_heldout_sites_single_class"] = int(sum(f_["heldout_single_class"] for f_ in r_["folds"]))
            r_["min_n_train"] = int(min([f_["n_train"] for f_ in r_["folds"]] or [0]))
            r_["max_n_train"] = int(max([f_["n_train"] for f_ in r_["folds"]] or [0]))
            for nm in ("A_block_patient_disjoint", "A_block_site_disjoint", "A_outer_test_disjoint", "block_outer_test_disjoint", "A_both_classes"):
                if not r_[nm]:
                    problems.append(f"key {key} block {j}: {nm} false")
            if len(sites) < 2:
                problems.append(f"key {key} block {j}: fewer than 2 sites in A")
            for i, f_ in enumerate(r_["folds"]):
                if not f_["train_both_classes"]:
                    problems.append(f"key {key} block {j}: LOSO train subset #{i} single-class")
                if f_["n_train"] < CFG["preflight"]["min_train_n"]:
                    problems.append(f"key {key} block {j}: LOSO train subset #{i} n={f_['n_train']} < min_train_n")
            rows.append(r_)
    # T1 reference splits (block cross-fit) must also have both classes in every block-model fit set
    for key in CFG["keys"]:
        P = parts[key]; fb, _ = blocks[key]
        for j in range(3):
            if not (0 < y[P[fb != j]].sum() < (fb != j).sum()):
                problems.append(f"key {key}: T1 block-model fit set without block {j} single-class")
    sites_sum = sum(r_["n_sites_A"] for r_ in rows); na = len(CFG["arms"]); nu = len(rows)
    counts = {"T1_logit_fits": na * len(CFG["keys"]) * 3 * G_, "T1_prep_fits": na * len(CFG["keys"]) * 3,
              "V2_loso_logit_fits": na * sites_sum * G_, "V2_loso_prep_fits": na * sites_sum,
              "V2_final_logit_fits": na * nu, "V2_final_prep_fits": na * nu, "sum_sites_over_key_block": sites_sum}
    counts["total_logit_fits"] = counts["T1_logit_fits"] + counts["V2_loso_logit_fits"] + counts["V2_final_logit_fits"]
    counts["total_prep_fits"] = counts["T1_prep_fits"] + counts["V2_loso_prep_fits"] + counts["V2_final_prep_fits"]
    return rows, counts, problems


def plan():
    D = load(False, need_features=False)
    SS = {s: f"S{k + 1:02d}" for k, s in enumerate(sorted(set(D["tss"].tolist())))}
    out = {"what": "Exact per-fold LOSO structure and planned fit counts from labels and sites only (no features, no fitting).",
           "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "folds": {}}
    for f in CFG["new_folds"]:
        te, tr, inner, parts, blocks = partitions(D, f)
        rows, counts, problems = loso_structure(D, te, parts, blocks)
        for r_ in rows:
            P = parts[r_["key"]]; fb, _ = blocks[r_["key"]]
            r_["sites_A"] = sorted({SS[s] for s in D["tss"][P[fb != r_["block"]]]})
            r_["sites_block"] = sorted({SS[s] for s in D["tss"][P[fb == r_["block"]]]})
        out["folds"][str(f)] = {"n_te": int(len(te)), "n_tr": int(len(tr)), "te_sites": sorted({SS[s] for s in D["tss"][te]}),
                                "block_kinds": {k: blocks[k][1] for k in blocks}, "counts": counts, "structural_problems": problems,
                                "feasible": not problems, "per_key_block": rows}
        print(f"fold {f}: n_tr={len(tr)} counts={counts['total_logit_fits']}/{counts['total_prep_fits']} problems={problems}")
        for r_ in rows:
            print("  ", r_["key"], r_["block"], "nA", r_["n_A"], "sites", r_["n_sites_A"], "1-class ho", r_["n_heldout_sites_single_class"],
                  "train", r_["min_n_train"], "-", r_["max_n_train"])
    tot = {k: sum(out["folds"][str(f)]["counts"][k] for f in CFG["new_folds"]) for k in ("total_logit_fits", "total_prep_fits")}
    out["extension_totals"] = tot
    dump(out, os.path.join(HERE, "plan_counts.json")); print("totals", tot)


# ============================================================ worker (one fold)
class Budget(Exception):
    pass


def worker(f, out, deadline, synthetic):
    import rgw_core, cv_core
    from rgw_core import split3, auc, GRID_T, rna_apply
    os.makedirs(os.path.join(out, "units"), exist_ok=True)
    r = CFG["repeat"]; GRID = list(GRID_T)
    status = {"fold": f, "phase": "load", "t_start": time.time(), "deadline": deadline, "n_logit_fits": 0, "n_prep_fits": 0,
              "units_completed": []}

    def save_status(**kw):
        status.update(kw); dump(status, os.path.join(out, "worker_status.json"))
    logf = open(os.path.join(out, "call_log.jsonl"), "a")

    def log(rec):
        logf.write(json.dumps(rec, default=_np_default) + "\n"); logf.flush()
    save_status()
    D = load(synthetic); y, tss = D["y"], D["tss"]; DATA = {"B2": D["counts"], "A6": D["Xw"]}
    fp = {"y": sha_arr(y), "tss": hashlib.sha256("|".join(map(str, tss)).encode()).hexdigest(), "counts": sha_arr(D["counts"]),
          "Xw": sha_arr(D["Xw"]), "counts_shape": list(D["counts"].shape), "Xw_shape": list(D["Xw"].shape)}
    te, tr, inner, parts, blocks = partitions(D, f)
    SS = {s: f"S{k + 1:02d}" for k, s in enumerate(sorted(set(tss.tolist())))}
    # ---------------- preflight (no fitting)
    save_status(phase="preflight", data_fingerprint=fp)
    rows, counts, problems = loso_structure(D, te, parts, blocks)
    pf = {"fold": f, "data_fingerprint": fp, "loso_structure": rows, "planned_counts_recomputed": counts}
    ref = None
    if not synthetic:
        plan_f = json.load(open(os.path.join(HERE, "plan_counts.json")))["folds"][str(f)]["counts"]
        pf["planned_counts_equal_frozen_plan"] = plan_f == json.loads(json.dumps(counts))
        if not pf["planned_counts_equal_frozen_plan"]:
            problems.append("planned fit counts differ from the frozen plan")
        FO = {(o["r"], o["f"]): o for o in json.load(open(os.path.join(ROOTP, CFG["saved_reference"])))}
        ref = FO[(r, f)]
        if sorted(ref["te"]) != sorted(te.tolist()):
            problems.append("outer-test set differs from the saved historical outer-test set")
    hvg_req = CFG["preflight"]["hvg_required"] if not synthetic else min(CFG["preflight"]["hvg_required"], D["counts"].shape[1])

    def n_genes_pass(Cm):
        cpm = Cm / Cm.sum(1, keepdims=True) * 1e6
        return int(((cpm >= 1.0).mean(0) >= 0.2).sum())
    hv = []
    for key in CFG["keys"]:
        P = parts[key]; fb, _ = blocks[key]
        for j in range(3):
            A = P[fb != j]                                        # also the T1 block-model fit set
            for s in sorted(set(tss[A].tolist())) + [None]:
                trn = A if s is None else A[tss[A] != s]
                g = n_genes_pass(D["counts"][trn]); hv.append(g)
                if g < hvg_req:
                    problems.append(f"key {key} block {j} site {SS.get(s, 'full A')}: only {g} genes pass the CPM filter")
    pf["hvg_genes_passing_min"] = int(min(hv)); pf["hvg_required"] = int(hvg_req)
    pf["problems"] = problems; pf["pass"] = not problems
    dump(pf, os.path.join(out, "preflight.json"))
    np.savez(os.path.join(out, "partitions.npz"), te=te, tr=tr, inner=inner, **{f"P{k}": v for k, v in parts.items()},
             **{f"fb{k}": blocks[k][0] for k in blocks})
    if problems:
        save_status(phase="preflight_failed", problems=problems); print("PREFLIGHT FAILED", problems, flush=True)
        return 6
    save_status(phase="T1", preflight_pass=True)
    # ---------------- recorder for the frozen teacher functions
    orig = {"logit_fit": rgw_core.logit_fit, "rna_fit": rgw_core.rna_fit, "zfit": rgw_core.zfit}
    rec = {"fits": [], "preps": [], "ctx": {}, "nfit": 0, "nprep": 0}

    def check():
        if time.time() > deadline:
            raise Budget("wall-clock cap reached")

    def w_logit(X, yy, C, w=None):
        check(); t0 = time.perf_counter(); m = orig["logit_fit"](X, yy, C, w)
        log(dict(rec["ctx"], kind="logit_fit", C=float(C), n_fit=int(len(yy)), n_pos=int(np.sum(yy)), n_iter=int(np.max(m.n_iter_)),
                 converged=bool(np.max(m.n_iter_) < 5000), wall_s=round(time.perf_counter() - t0, 5)))
        rec["fits"].append((float(C), int(len(yy)), m.coef_.ravel().astype(np.float64).copy(), float(m.intercept_[0]), int(np.max(m.n_iter_))))
        rec["nfit"] += 1
        return m

    def w_rna(Cm):
        check(); t0 = time.perf_counter(); P_ = orig["rna_fit"](Cm); rec["preps"].append(P_); rec["nprep"] += 1
        log(dict(rec["ctx"], kind="rna_fit", n_fit=int(len(Cm)), wall_s=round(time.perf_counter() - t0, 5)))
        return P_

    def w_z(X):
        check(); m, s = orig["zfit"](X); rec["preps"].append({"m": m, "s": s}); rec["nprep"] += 1
        log(dict(rec["ctx"], kind="zfit", n_fit=int(len(X))))
        return m, s
    rgw_core.logit_fit = w_logit; cv_core.logit_fit = w_logit; rgw_core.rna_fit = w_rna; cv_core.zfit = w_z

    def prep_apply(arm, pr, X):
        return rna_apply(pr, X) if arm == "B2" else (X - pr["m"]) / pr["s"]
    T1 = {}
    try:
        # ---------------- phase T1: reconstructed reference (frozen functions, unchanged)
        for key in CFG["keys"]:
            P = parts[key]; k = 1000 * r + 10 * f + key; seed = 3000 + k; fb, kind = blocks[key]
            for arm in CFG["arms"]:
                t0 = time.time(); rec["ctx"] = {"phase": "T1", "fold": f, "key": key, "arm": arm}; rec["fits"], rec["preps"] = [], []
                if arm == "B2":
                    t, C, kind2, edge = rgw_core.teacher_xfit(DATA[arm][P], y[P], tss[P], seed); xa = auc(y[P], t)
                else:
                    t, dg = cv_core.lin_wsi_teacher_xfit(DATA[arm][P], y[P], tss[P], seed)
                    C, kind2, edge, xa = dg["C"], dg["kind"], dg["edge"], dg["xfit_auroc"]
                fits, preps = rec["fits"], rec["preps"]
                assert kind2 == kind and len(fits) == 3 * G_ and len(preps) == 3
                oof = np.zeros((G_, len(P))); coefs = np.zeros((G_, 3, fits[0][2].size)); icp = np.zeros((G_, 3)); nit = np.zeros((G_, 3), int)
                Xb = {j: prep_apply(arm, preps[j], DATA[arm][P[fb == j]]) for j in range(3)}
                for n, (Cc, nf, coef, b0, ni) in enumerate(fits):           # historical loop: C-major, block-minor
                    ci, j = n // 3, n % 3
                    assert Cc == GRID[ci] and nf == int((fb != j).sum())
                    coefs[ci, j] = coef; icp[ci, j] = b0; nit[ci, j] = ni; oof[ci, fb == j] = Xb[j] @ coef + b0
                table = [float(auc(y[P], oof[ci])) for ci in range(G_)]
                ci_sel, best = first_max(table)
                mx = float(np.max(np.abs(oof[ci_sel] - t)))
                gates = {"split_kind_site": kind == "site", "selection_table_reproduces_returned_C": GRID[ci_sel] == C,
                         "oof_from_recorded_coefs_equals_returned_logits": mx <= CFG["tolerances"]["oof_reconstruction_atol"],
                         "max_abs_oof_vs_returned": mx}
                ok = gates["split_kind_site"] and gates["selection_table_reproduces_returned_C"] and gates["oof_from_recorded_coefs_equals_returned_logits"]
                if ref is not None:
                    sv = ref["teach"][str(key)]["rna" if arm == "B2" else "lin_wsi"]
                    gates.update({"saved_C": sv["C"], "repro_C": float(C), "C_equal": float(C) == float(sv["C"]),
                                  "saved_xfit_auroc": sv["xfit_auroc"], "repro_xfit_auroc": float(xa),
                                  "auroc_abs_diff": abs(float(xa) - sv["xfit_auroc"]),
                                  "auroc_within_tol": abs(float(xa) - sv["xfit_auroc"]) <= CFG["tolerances"]["auroc_abs"],
                                  "saved_kind": sv["kind"], "kind_equal": sv["kind"] == kind,
                                  "saved_edge": sv["edge"], "edge_equal": bool(sv["edge"]) == bool(edge)})
                    ok = ok and gates["C_equal"] and gates["auroc_within_tol"] and gates["kind_equal"] and gates["edge_equal"]
                gates["pass"] = bool(ok)
                prep_save = {f"prep_b{j}_{kk}": vv for j in range(3) for kk, vv in preps[j].items()}
                lin = {"selection_patients_sha1": sha_idx(P), "selection_n": int(len(P)),
                       "blocks": {j: {"fit_n": int((fb != j).sum()), "fit_sha1": sha_idx(P[fb != j]),
                                      "fit_sites": sorted({SS[s] for s in tss[P[fb != j]]}), "applied_to_n": int((fb == j).sum()),
                                      "applied_sites": sorted({SS[s] for s in tss[P[fb == j]]})} for j in range(3)}}
                np.savez(os.path.join(out, "units", f"T1_k{key}_{arm}.npz"), P=P, fb=fb, t=t, oof_by_C=oof, coefs=coefs, intercepts=icp,
                         n_iter=nit, **prep_save)
                u = {"unit": f"T1_k{key}_{arm}", "fold": f, "key": key, "arm": arm, "seed_split3": seed, "C": float(C), "C_index": ci_sel,
                     "edge": bool(edge), "kind": kind, "xfit_auroc": float(xa), "selection_table_auroc": table, "gates": gates,
                     "n_logit_fits": len(fits), "n_prep_fits": len(preps), "lineage": lin, "nonconverged_fits": int((nit >= 5000).sum()),
                     "wall_s": round(time.time() - t0, 2)}
                dump(u, os.path.join(out, "units", f"T1_k{key}_{arm}.json"))
                T1[(key, arm)] = {"P": P, "fb": fb, "t": t, "oof": oof, "C_index": ci_sel, "C": float(C)}
                status["units_completed"].append(u["unit"]); save_status(n_logit_fits=rec["nfit"], n_prep_fits=rec["nprep"])
                print(f"fold {f} T1 key {key} {arm}: C={C:.3g} xfit={xa:.6f} pass={gates['pass']} ({u['wall_s']}s)", flush=True)
                if not gates["pass"]:
                    save_status(phase="reference_failed", failed_unit=u["unit"]); return 4
        save_status(phase="V2", reference_all_pass=True)
        # ---------------- phase V2: recipient-block-excluded LOSO selection (v2 procedure)
        rgw_core.logit_fit = orig["logit_fit"]; cv_core.logit_fit = orig["logit_fit"]; rgw_core.rna_fit = orig["rna_fit"]; cv_core.zfit = orig["zfit"]

        def prep_fit(arm, Xtr):
            check(); t0 = time.perf_counter()
            pr = orig["rna_fit"](Xtr) if arm == "B2" else dict(zip(("m", "s"), orig["zfit"](Xtr)))
            rec["nprep"] += 1
            return pr, round(time.perf_counter() - t0, 5)

        def lfit(X, yy, C, ctx):
            check(); t0 = time.perf_counter(); mdl = orig["logit_fit"](X, yy, C); rec["nfit"] += 1
            log(dict(ctx, kind="logit_fit", C=float(C), n_fit=int(len(yy)), n_pos=int(yy.sum()), n_iter=int(np.max(mdl.n_iter_)),
                     converged=bool(np.max(mdl.n_iter_) < 5000), wall_s=round(time.perf_counter() - t0, 5)))
            return mdl
        tol_final = CFG["tolerances"]["final_refit_vs_reference_atol"]
        for key in CFG["keys"]:
            for arm in CFG["arms"]:
                t0u = time.time(); X = DATA[arm]; U = T1[(key, arm)]; P, fb = U["P"], U["fb"]
                t2 = np.full(len(P), np.nan); save = {}; info = {"blocks": {}}; Cj = []; nonconv = 0
                for j in range(3):
                    A, bj = P[fb != j], P[fb == j]; setA, setb, sete = set(A.tolist()), set(bj.tolist()), set(te.tolist())
                    assert not (setA & setb) and not (set(tss[A].tolist()) & set(tss[bj].tolist())) and not ((setA | setb) & sete)
                    sites = sorted(set(tss[A].tolist()))
                    oof = np.full((G_, len(A)), np.nan); site_code = np.array([SS[s] for s in tss[A]])
                    coefs, icps, niters, folds = [], [], [], []
                    for s in sites:
                        hmask = tss[A] == s; trn, ho = A[~hmask], A[hmask]
                        assert not (set(trn.tolist()) & setb) and not (set(ho.tolist()) & setb) and not (set(trn.tolist()) & set(ho.tolist()))
                        assert s not in set(tss[trn].tolist())
                        ctx = {"phase": "V2_loso", "fold": f, "key": key, "arm": arm, "block": j, "heldout_site": SS[s], "fit_idx_sha1": sha_idx(trn)}
                        pr, pw = prep_fit(arm, X[trn]); log(dict(ctx, kind="rna_fit" if arm == "B2" else "zfit", n_fit=int(len(trn)), wall_s=pw))
                        for kk, vv in pr.items():
                            save[f"prep_b{j}_{SS[s]}_{kk}"] = vv
                        Xa, Xh = prep_apply(arm, pr, X[trn]), prep_apply(arm, pr, X[ho])
                        cc, ii, nn = [], [], []
                        for ci, Cc in enumerate(GRID):
                            mdl = lfit(Xa, y[trn], Cc, ctx); oof[ci, hmask] = mdl.decision_function(Xh)
                            cc.append(mdl.coef_.ravel().astype(np.float32)); ii.append(float(mdl.intercept_[0])); nn.append(int(np.max(mdl.n_iter_)))
                        coefs.append(np.stack(cc)); icps.append(ii); niters.append(nn)
                        folds.append({"heldout_site": SS[s], "n_heldout": int(len(ho)), "n_pos_heldout": int(y[ho].sum()), "n_train": int(len(trn)),
                                      "n_pos_train": int(y[trn].sum()), "train_sha1": sha_idx(trn)})
                    assert not np.isnan(oof).any()
                    tab = [float(auc(y[A], oof[ci])) for ci in range(G_)]
                    cj, best = first_max(tab); Cj.append(cj)
                    ctx = {"phase": "V2_final", "fold": f, "key": key, "arm": arm, "block": j, "fit_idx_sha1": sha_idx(A)}
                    pr, pw = prep_fit(arm, X[A]); log(dict(ctx, kind="rna_fit" if arm == "B2" else "zfit", n_fit=int(len(A)), wall_s=pw))
                    mdl = lfit(prep_apply(arm, pr, X[A]), y[A], GRID[cj], ctx)
                    tb = mdl.decision_function(prep_apply(arm, pr, X[bj])); t2[fb == j] = tb
                    dfin = float(np.max(np.abs(tb - U["oof"][cj, fb == j])))
                    niters = np.array(niters); nonconv += int((niters >= 5000).sum()) + int(np.max(mdl.n_iter_) >= 5000)
                    for kk, vv in pr.items():
                        save[f"final_prep_b{j}_{kk}"] = vv
                    save[f"final_coef_b{j}"] = mdl.coef_.ravel(); save[f"final_intercept_b{j}"] = float(mdl.intercept_[0])
                    save[f"loso_oof_b{j}"] = oof; save[f"loso_site_b{j}"] = site_code; save[f"loso_coefs_b{j}"] = np.stack(coefs)
                    save[f"loso_intercepts_b{j}"] = np.array(icps); save[f"loso_n_iter_b{j}"] = niters; save[f"A_b{j}"] = A
                    info["blocks"][j] = {"n_A": int(len(A)), "A_sha1": sha_idx(A), "n_sites_A": len(sites), "recipient_block_n": int(len(bj)),
                                         "recipient_block_sites": sorted({SS[s] for s in tss[bj]}), "loso_folds": folds,
                                         "selection_table_auroc": tab, "C_index": cj, "C": float(GRID[cj]), "selection_auroc": best,
                                         "edge": cj in (0, G_ - 1), "final_fit_n": int(len(A)),
                                         "final_vs_reference_block_model_at_same_C_max_abs": dfin, "final_matches_reference": dfin <= tol_final}
                    if dfin > tol_final:
                        np.savez(os.path.join(out, "units", f"V2_k{key}_{arm}_PARTIAL.npz"), **save)
                        save_status(phase="final_refit_incompatible", unit=f"V2_k{key}_{arm}", block=j, max_abs=dfin,
                                    n_logit_fits=rec["nfit"], n_prep_fits=rec["nprep"])
                        return 7
                np.savez(os.path.join(out, "units", f"V2_k{key}_{arm}.npz"), P=P, fb=fb, t=t2, C_index=np.array(Cj), **save)
                u = {"unit": f"V2_k{key}_{arm}", "fold": f, "key": key, "arm": arm, "C_index_by_block": Cj, "C_by_block": [float(GRID[c]) for c in Cj],
                     "C_reference": U["C"], "C_index_reference": U["C_index"], "nonconverged_fits": nonconv, "lineage": info,
                     "wall_s": round(time.time() - t0u, 2)}
                dump(u, os.path.join(out, "units", f"V2_k{key}_{arm}.json"))
                status["units_completed"].append(u["unit"]); save_status(n_logit_fits=rec["nfit"], n_prep_fits=rec["nprep"])
                print(f"fold {f} V2 key {key} {arm}: C_j={[f'{GRID[c]:.3g}' for c in Cj]} (ref C={U['C']:.3g}) ({u['wall_s']}s)", flush=True)
    except Budget as e:
        save_status(phase="budget_exceeded", error=str(e), n_logit_fits=rec["nfit"], n_prep_fits=rec["nprep"]); return 3
    save_status(phase="done", n_logit_fits=rec["nfit"], n_prep_fits=rec["nprep"], t_end=time.time())
    return 0


# ============================================================ analysis (no fitting)
def sig32(t, T):
    t = np.asarray(t, dtype=np.float32)
    return (1.0 / (1.0 + np.exp(-t / np.float32(T)))).astype(np.float64)


def summ_abs(d):
    a = np.abs(d)
    return {"median_abs": float(np.median(a)), "p90_abs": float(np.percentile(a, 90)), "max_abs": float(a.max()), "mean_abs": float(a.mean()),
            "mean_signed": float(np.mean(d)), "n_abs_gt_0.01": int((a > 0.01).sum()), "n_abs_gt_0.05": int((a > 0.05).sum())}


def fold_sources(out, f):
    """Paths of the T1 and V2 unit dirs for fold f, plus compatibility checks for reused fold-0 outputs."""
    if f != CFG["reused_fold"] or out != OUT_REAL:
        d = os.path.join(out, f"fold{f}", "units"); return d, d, {"source": "this extension"}
    chk = {}
    for nm, root in (("T1", F0["T1"]), ("V2", F0["V2"])):
        meta = json.load(open(os.path.join(root, "run_meta.json"))); oh = {k.replace("\\", "/"): v for k, v in meta["output_sha256"].items()}
        for key in CFG["keys"]:
            for arm in CFG["arms"]:
                for ext in ("npz", "json"):
                    fn = f"{nm}_k{key}_{arm}.{ext}"
                    chk[f"{fn}_sha_matches_run_meta"] = sha256_file(os.path.join(root, "units", fn)) == oh.get(f"units/{fn}")
        chk[f"{nm}_worker_done"] = meta["worker_status"]["phase"] in ("done", "strict_split_infeasible") and (
            nm == "V2" or meta["worker_status"].get("reference_all_pass", False))
    v2meta = json.load(open(os.path.join(F0["V2"], "run_meta.json")))
    chk["V2_freeze_verified"] = bool(v2meta.get("freeze_verified"))
    chk["V2_final_matches_v1_all_blocks"] = all(json.load(open(os.path.join(F0["V2"], "units", f"V2_k{k}_{a}.json")))["lineage"]["blocks"][str(j)]["final_matches_v1_block_model"]
                                                for k in CFG["keys"] for a in CFG["arms"] for j in range(3))
    chk["all_pass"] = all(chk.values())
    return os.path.join(F0["T1"], "units"), os.path.join(F0["V2"], "units"), {"source": "reused (v1 T1 + v2 LOSO)", "checks": chk}


def analyse(out, synthetic):
    from scipy.stats import spearmanr, kendalltau
    from rgw_core import auc, GRID_T
    from verify_b2w_independent import prod_lines, exec_perm, within_block
    D = load(synthetic, need_features=False) if not synthetic else load(True)
    y, tss = D["y"], D["tss"]; GRID = list(GRID_T)
    ST = CFG["student_transform"]; TS = ST["temperatures"]; KD = ST["kd_axis_alpha_T"]
    lines = prod_lines(os.path.join(PROD, "rna_guided_wsi_cv", "cv_core.py"), 130, 132)
    assert "RandomState(600000 + k)" in lines[0]
    saved = None if synthetic else {(o["r"], o["f"]): o for o in json.load(open(os.path.join(ROOTP, CFG["saved_reference"])))}
    folds = [CFG["reused_fold"]] + CFG["new_folds"]
    M = {"what": "repeat-0 teacher-only v2: LOSO-selection targets vs reconstructed pooled-selection reference; B2w structure; no fitting here",
         "folds": {}, "selection_rows": [], "target_rows": [], "b2w_rows": [], "unit_status": [], "per_patient": {}}
    pp = {}                                                     # (arm, metric) -> {patient: [values]}
    pp_b2w = {}
    for f in folds:
        d1, d2, src = fold_sources(out, f)
        fstat = {"source": src}
        if f != CFG["reused_fold"] or synthetic or out != OUT_REAL:
            ws = os.path.join(out, f"fold{f}", "worker_status.json")
            fstat["worker_status"] = json.load(open(ws)) if os.path.exists(ws) else {"phase": "not_started"}
        usable = src.get("checks", {}).get("all_pass", True)
        for key in CFG["keys"]:
            for arm in CFG["arms"]:
                for kind in ("T1", "V2"):
                    p = os.path.join(d1 if kind == "T1" else d2, f"{kind}_k{key}_{arm}.npz")
                    stt = "completed" if os.path.exists(p) else "missing"
                    if stt == "missing" and "worker_status" in fstat:
                        ph = fstat["worker_status"]["phase"]
                        stt = {"budget_exceeded": "timed_out", "preflight_failed": "infeasible_preflight", "reference_failed": "not_run_reference_failed",
                               "final_refit_incompatible": "failed_final_refit", "not_started": "not_started"}.get(ph, f"missing ({ph})")
                    M["unit_status"].append({"fold": f, "key": key, "arm": arm, "unit": kind, "status": stt})
                p1, p2 = os.path.join(d1, f"T1_k{key}_{arm}.npz"), os.path.join(d2, f"V2_k{key}_{arm}.npz")
                if not (usable and os.path.exists(p1) and os.path.exists(p2)):
                    continue
                a, b = np.load(p1), np.load(p2)
                u1 = json.load(open(p1[:-4] + ".json")); u2 = json.load(open(p2[:-4] + ".json"))
                P, fb = a["P"], a["fb"]; assert np.array_equal(P, b["P"]) and np.array_equal(fb, b["fb"])
                t1, t2 = a["t"], b["t"]; yP = y[P]; ci_ref = u1["C_index"]; tab1 = u1["selection_table_auroc"]
                others1 = [v for i, v in enumerate(tab1) if i != ci_ref]
                for j in range(3):
                    bl = u2["lineage"]["blocks"][str(j)]; tab = bl["selection_table_auroc"]; cj = bl["C_index"]
                    others = [v for i, v in enumerate(tab) if i != cj]
                    fin = bl.get("final_vs_reference_block_model_at_same_C_max_abs", bl.get("final_vs_v1_block_model_at_same_C_max_abs"))
                    M["selection_rows"].append({
                        "fold": f, "key": key, "arm": arm, "block": j, "C_reference": u1["C"], "C_index_reference": ci_ref,
                        "reference_edge": bool(u1["edge"]), "reference_margin_best_minus_runnerup": float(tab1[ci_ref] - max(others1)),
                        "C_v2": bl["C"], "C_index_v2": cj, "grid_steps": int(cj - ci_ref), "C_changed": cj != ci_ref, "v2_edge": bool(bl["edge"]),
                        "v2_edge_side": ("upper" if cj == G_ - 1 else "lower") if bl["edge"] else "",
                        "v2_selection_auroc": bl["selection_auroc"], "v2_auroc_at_reference_C": float(tab[ci_ref]),
                        "v2_margin_over_reference_C": float(bl["selection_auroc"] - tab[ci_ref]),
                        "v2_margin_best_minus_runnerup": float(bl["selection_auroc"] - max(others)),
                        "n_A": bl["n_A"], "n_loso_folds": bl["n_sites_A"], "n_recipient": bl["recipient_block_n"],
                        "final_vs_reference_max_abs": fin})
                dl = t2 - t1
                row = {"fold": f, "key": key, "arm": arm, "unit": "target instance (patient x key)", "n_instances": int(len(P)),
                       "n_blocks_C_changed": int(sum(c != ci_ref for c in u2["C_index_by_block"])),
                       "n_instances_target_changed": int((np.abs(dl) > 0).sum()), "logit": summ_abs(dl),
                       "spearman": 1.0 if np.abs(dl).max() == 0 else float(spearmanr(t1, t2)[0]),
                       "kendall_tau": 1.0 if np.abs(dl).max() == 0 else float(kendalltau(t1, t2)[0]),
                       "logit_sd_reference": float(t1.std()), "logit_sd_v2": float(t2.std()),
                       "auroc_reference_descriptive": float(auc(yP, t1)), "auroc_v2_descriptive": float(auc(yP, t2))}
                row["prob_T1"] = summ_abs(sig32(t2, 1.0) - sig32(t1, 1.0))
                for T in TS:
                    ds = sig32(t2, T) - sig32(t1, T); row[f"student_soft_T{T:g}"] = summ_abs(ds)
                    row[f"spearman_soft_T{T:g}"] = row["spearman"]          # monotone transform: ranks unchanged
                for al, T in KD:
                    ds = np.abs(sig32(t2, T) - sig32(t1, T)) * al * T
                    row[f"soft_term_grad_shift_a{al:g}_T{T:g}"] = {"median": float(np.median(ds)), "p90": float(np.percentile(ds, 90)), "max": float(ds.max())}
                M["target_rows"].append(row)
                for nm, vals in (("prob_T1", np.abs(sig32(t2, 1.0) - sig32(t1, 1.0))),
                                 *[(f"student_soft_T{T:g}", np.abs(sig32(t2, T) - sig32(t1, T))) for T in TS]):
                    for i, v in zip(P.tolist(), vals.tolist()):
                        pp.setdefault((arm, nm), {}).setdefault(i, []).append(v)
                # ------------- B2w structure (reference B2 logits; no fitting)
                if arm == "B2":
                    k = 1000 * CFG["repeat"] + 10 * f + key; tP = tss[P]; n = len(P); m_ = np.arange(n)
                    ns = {"np": np, "y": y, "idx": P, "k": k, "t_rna": t1.copy()}
                    exec(textwrap.dedent("\n".join(l.split("#")[0].rstrip() for l in lines if l.strip())), ns)
                    don = {"W0": exec_perm(lines, y, P, k, "cv_core"), "W1": within_block(yP, fb, k, False), "W1d": within_block(yP, fb, k, True)}
                    assert np.array_equal(ns["w"], t1[don["W0"]])
                    W = {v: t1[d_] for v, d_ in don.items()}
                    fitsets = {j: set(P[fb != j].tolist()) for j in range(3)}; fitsites = {j: set(tP[fb != j].tolist()) for j in range(3)}
                    br = {"fold": f, "key": key, "n_instances": n, "auroc_reference": float(auc(yP, t1))}
                    if saved is not None:
                        br["saved_rna_w_xfit_auroc"] = saved[(CFG["repeat"], f)]["teach"][str(key)]["rna_w_xfit_auroc"]
                    for v, d_ in don.items():
                        rin = np.array([int(P[i]) in fitsets[fb[d_[i]]] for i in m_]); sin = np.array([tP[i] in fitsites[fb[d_[i]]] for i in m_])
                        fixed = d_ == m_; same_site = (tP[d_] == tP) & ~fixed
                        assert np.array_equal(rin, fb[d_] != fb)
                        av = float(auc(yP, W[v]))
                        br[v] = {"recipient_in_donor_fit": int(rin.sum()), "recipient_site_in_donor_fit": int(sin.sum()), "self_donors": int(fixed.sum()),
                                 "same_site_donors_excl_self": int(same_site.sum()), "class_preserved_all": bool(np.all(yP[d_] == yP)),
                                 "auroc_abs_diff_vs_reference": abs(av - br["auroc_reference"]),
                                 "auroc_invariant": abs(av - br["auroc_reference"]) <= CFG["tolerances"]["auroc_invariance_abs"]}
                        if v == "W0" and saved is not None:
                            br[v]["auroc_abs_diff_vs_saved_rna_w"] = abs(av - br["saved_rna_w_xfit_auroc"])
                            br[v]["auroc_matches_saved_rna_w"] = br[v]["auroc_abs_diff_vs_saved_rna_w"] <= CFG["tolerances"]["b2w_auroc_vs_saved_abs"]
                        for nm, s_ in (("recipient_in_donor_fit", rin), ("self_donor", fixed), ("same_site_donor", same_site)):
                            for i in P[s_].tolist():
                                pp_b2w.setdefault((v, nm), set()).add(i)
                    for nm, (x1, x0) in (("W0_minus_reference", (W["W0"], t1)), ("W1_minus_W0", (W["W1"], W["W0"])), ("W1d_minus_W0", (W["W1d"], W["W0"]))):
                        br[nm] = {"prob_T1": summ_abs(sig32(x1, 1.0) - sig32(x0, 1.0))}
                        for T in TS:
                            br[nm][f"student_soft_T{T:g}"] = summ_abs(sig32(x1, T) - sig32(x0, T))
                    M["b2w_rows"].append(br)
        M["folds"][str(f)] = fstat
    allp = set()
    for (arm, nm), d in pp.items():
        mx = np.array([max(v) for v in d.values()]); nin = np.array([len(v) for v in d.values()]); allp |= set(d)
        M["per_patient"][f"{arm}|{nm}"] = {"unit": "unique patient: max |delta| over all of that patient's instances in repeat 0",
                                           "n_patients": int(len(mx)), "instances_per_patient_min_max": [int(nin.min()), int(nin.max())],
                                           "median_of_max": float(np.median(mx)), "p90_of_max": float(np.percentile(mx, 90)), "max": float(mx.max()),
                                           "n_max_gt_0.01": int((mx > 0.01).sum()), "n_max_gt_0.05": int((mx > 0.05).sum()), "n_any_change": int((mx > 0).sum())}
    M["n_unique_patients_with_targets"] = len(allp)
    M["b2w_unique_patients"] = {f"{v}|{nm}": len(s) for (v, nm), s in sorted(pp_b2w.items())}
    cnt = {}
    for f in CFG["new_folds"]:
        lp = os.path.join(out, f"fold{f}", "call_log.jsonl")
        if os.path.exists(lp):
            for l in open(lp):
                r_ = json.loads(l); kk = f"fold{f}|{r_['phase']}|{r_['kind']}"; cnt[kk] = cnt.get(kk, 0) + 1
    M["fit_counts_observed"] = cnt
    if not synthetic:
        M["fit_counts_planned"] = {f: v["counts"] for f, v in json.load(open(os.path.join(HERE, "plan_counts.json")))["folds"].items()}
    dump(M, os.path.join(out, "repeat0_metrics.json"))
    for nm, rows in (("repeat0_selection.csv", M["selection_rows"]), ("repeat0_unit_status.csv", M["unit_status"])):
        if rows:
            with open(os.path.join(out, nm), "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(out, "repeat0_targets.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["fold", "key", "arm", "n_instances", "n_blocks_C_changed", "n_target_changed", "median_abs_logit", "p90_abs_logit", "max_abs_logit",
                    "median_abs_p_T1", "p90_abs_p_T1", "max_abs_p_T1", "median_abs_soft_T2", "p90_abs_soft_T2", "max_abs_soft_T2",
                    "median_abs_soft_T4", "p90_abs_soft_T4", "max_abs_soft_T4", "spearman", "kendall_tau", "logit_sd_ref", "logit_sd_v2"])
        for r_ in M["target_rows"]:
            w.writerow([r_["fold"], r_["key"], r_["arm"], r_["n_instances"], r_["n_blocks_C_changed"], r_["n_instances_target_changed"],
                        r_["logit"]["median_abs"], r_["logit"]["p90_abs"], r_["logit"]["max_abs"], r_["prob_T1"]["median_abs"], r_["prob_T1"]["p90_abs"],
                        r_["prob_T1"]["max_abs"], r_["student_soft_T2"]["median_abs"], r_["student_soft_T2"]["p90_abs"], r_["student_soft_T2"]["max_abs"],
                        r_["student_soft_T4"]["median_abs"], r_["student_soft_T4"]["p90_abs"], r_["student_soft_T4"]["max_abs"], r_["spearman"],
                        r_["kendall_tau"], r_["logit_sd_reference"], r_["logit_sd_v2"]])
    with open(os.path.join(out, "repeat0_b2w.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["fold", "key", "n_instances", "variant", "recipient_in_donor_fit", "site_in_donor_fit", "self_donors", "same_site_excl_self",
                    "class_preserved", "auroc_abs_diff_vs_reference", "auroc_abs_diff_vs_saved_rna_w"])
        for r_ in M["b2w_rows"]:
            for v in ("W0", "W1", "W1d"):
                d_ = r_[v]
                w.writerow([r_["fold"], r_["key"], r_["n_instances"], v, d_["recipient_in_donor_fit"], d_["recipient_site_in_donor_fit"], d_["self_donors"],
                            d_["same_site_donors_excl_self"], d_["class_preserved_all"], d_["auroc_abs_diff_vs_reference"], d_.get("auroc_abs_diff_vs_saved_rna_w", "")])
    return M


# ============================================================ supervisor
def freeze_items():
    it = {f"ext/{fn}": os.path.join(HERE, fn) for fn in ("EXTENSION_PROTOCOL_v2.1.md", "ext_config.json", "ext_run.py", "plan_counts.json")}
    it["v2/PILOT_PROTOCOL_v2.md"] = os.path.join(C1, "teacher_only_pilot_v2", "PILOT_PROTOCOL_v2.md")
    it["v2/freeze.json"] = os.path.join(C1, "teacher_only_pilot_v2", "freeze.json")
    it["v1/freeze.json"] = os.path.join(C1, "teacher_only_pilot_v1", "freeze.json")
    for rel in CFG["frozen_modules"] + CFG["inputs"]:
        it[rel] = os.path.join(ROOTP, rel)
    for nm in ("T1", "V2"):
        root = F0[nm]; it[f"fold0/{nm}/run_meta.json"] = os.path.join(root, "run_meta.json")
        for key in CFG["keys"]:
            for arm in CFG["arms"]:
                for ext in ("npz", "json"):
                    it[f"fold0/{nm}/units/{nm}_k{key}_{arm}.{ext}"] = os.path.join(root, "units", f"{nm}_k{key}_{arm}.{ext}")
    return it


def run(synthetic, out):
    os.makedirs(out, exist_ok=True)
    meta = {"utc_start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "synthetic": synthetic, "python": platform.python_version(),
            "platform": platform.platform(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
            "thread_env": {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")}}
    import numpy, scipy, sklearn
    meta["versions"] = {"numpy": numpy.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__}
    try:
        from threadpoolctl import threadpool_info
        meta["threadpools"] = [{k: v for k, v in d.items() if k in ("user_api", "internal_api", "num_threads", "version")} for d in threadpool_info()]
    except Exception as e:                                   # pragma: no cover
        meta["threadpools"] = str(e)
    meta["pip_freeze_sha256"] = hashlib.sha256(subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout.encode()).hexdigest()
    if not synthetic:
        frz = json.load(open(os.path.join(HERE, "freeze.json")))["sha256"]
        bad = {k: (frz.get(k), sha256_file(p)) for k, p in freeze_items().items() if frz.get(k) != sha256_file(p)}
        meta["freeze_verified"] = not bad; meta["freeze_mismatch"] = bad; meta["freeze_sha256"] = sha256_file(os.path.join(HERE, "freeze.json"))
        if bad:
            dump(meta, os.path.join(out, "run_meta.json")); print("FREEZE MISMATCH", bad); return 2
    RS = CFG["resources"]; t_all = time.time(); total_deadline = t_all + RS["total_cap_s"]; meta["folds"] = {}
    # synthetic mode also runs fold 0, so the extension code can be checked against the v1/v2 synthetic outputs
    for f in (CFG["new_folds"] if not synthetic else [CFG["reused_fold"]] + CFG["new_folds"]):
        fo = os.path.join(out, f"fold{f}"); os.makedirs(fo, exist_ok=True)
        now = time.time()
        if now >= total_deadline:
            meta["folds"][str(f)] = {"worker_returncode": "not_started_total_cap"}; continue
        deadline = min(now + RS["per_fold_cap_s"], total_deadline)
        cmd = [sys.executable, "-B", os.path.abspath(__file__), "worker", str(f), fo, repr(deadline)] + (["--synthetic"] if synthetic else [])
        try:
            p = subprocess.run(cmd, timeout=deadline - now + 5, capture_output=True, text=True, env=dict(os.environ))
            rc, so, se = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:
            rc, so, se = "killed_by_timeout", (e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")), str(e)
        size = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fs in os.walk(fo) for fn in fs)
        meta["folds"][str(f)] = {"worker_returncode": rc, "wall_s": round(time.time() - now, 2), "cap_s": round(deadline - now, 1),
                                 "output_bytes": size, "disk_cap_ok": size <= RS["disk_cap_mb_per_fold"] * 2 ** 20}
        open(os.path.join(fo, "console.txt"), "w").write(so + "\n--- stderr ---\n" + se)
        print(so[-3000:]); print(se[-2000:], flush=True)
        dump(meta, os.path.join(out, "run_meta_partial.json"))
        if not meta["folds"][str(f)]["disk_cap_ok"]:
            print("disk cap exceeded; stopping extension"); break
    meta["extension_wall_s"] = round(time.time() - t_all, 2)
    M = analyse(out, synthetic)
    meta["utc_end"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tot = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fs in os.walk(out) for fn in fs)
    meta["output_bytes_total"] = tot; meta["disk_cap_total_ok"] = tot <= RS["disk_cap_mb_total"] * 2 ** 20
    meta["output_sha256"] = {os.path.relpath(os.path.join(dp, fn), out): sha256_file(os.path.join(dp, fn))
                             for dp, _, fs in os.walk(out) for fn in fs if fn not in ("run_meta.json", "run_meta_partial.json")}
    dump(meta, os.path.join(out, "run_meta.json"))
    print("extension wall", meta["extension_wall_s"], "fits", M["fit_counts_observed"], "bytes", tot)
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]; syn = "--synthetic" in sys.argv
    if cmd == "plan":
        plan()
    elif cmd == "synthetic":
        sys.exit(run(True, sys.argv[2]))
    elif cmd == "freeze":
        it = freeze_items()
        dump({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sha256": {k: sha256_file(p) for k, p in it.items()},
              "note": "run refuses to start if any of these differ"}, os.path.join(HERE, "freeze.json")); print("frozen", len(it))
    elif cmd == "run":
        sys.exit(run(False, OUT_REAL))
    elif cmd == "worker":
        sys.exit(worker(int(sys.argv[2]), sys.argv[3], float(sys.argv[4]), syn))
    elif cmd == "analyse":
        analyse(sys.argv[2], syn)
