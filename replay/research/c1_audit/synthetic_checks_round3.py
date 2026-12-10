"""C1 round 3 synthetic checks. Synthetic data only; no real patient data is read or fitted.

Builds on synthetic_dependency_checks.py, which is imported unmodified. Its teacher() is wrapped so that B2w can
be built two ways:
  partition     - production rule: one within-class permutation over the whole partition P (cv_core L130-133).
  within_block  - alternative: a within-class permutation inside each cross-fit block, declared as one pooled op
                  per block that reads only that block's labels and B2 targets.

Constructions, all on the same synthetic data and seeds:
  v2_analogue          stratified assignment, pooled selection, partition B2w (reproduces round 2)
  pooled_within_block  stratified assignment, pooled selection, within-block B2w
  nested_within_block  label-free assignment, nested (block-excluded) selection, within-block B2w

What is checked:
  - checks A, B, C (observed mode);
  - conditional C views (c1_lineage.label_paths), cross-validated against propagation;
  - modality reach;
  - perturbations:
      - recipient data and label replaced: does the generating model change? (B)
      - recipient label flipped: does its own target change? (C)
  - the independent donor counter (verify_b2w_independent.stats), applied to the synthetic donor maps.
Plus a CPU timing benchmark of the production L2-logistic fit (rgw_core.logit_fit), on synthetic Gaussian
matrices of the real shapes, used to plan the teacher-only experiment.

Output: verification_results_round3.json
"""
import os, sys, json, time, platform
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import synthetic_dependency_checks as S                       # noqa: E402  (unmodified)
from c1_lineage import label_paths, modality_reach, BLOCK_SETS, conditional_C   # noqa: E402
from verify_b2w_independent import stats as donor_stats       # noqa: E402
from rgw_core import logit_fit, GRID_T, rna_fit, rna_apply    # noqa: E402

_orig_teacher = S.teacher


def teacher3(L, cfg, key, P, part_op, frozen, rec):
    want = list(cfg["arms"]); mode = cfg.get("b2w", "partition")
    if "B2w" not in want or mode == "partition":
        return _orig_teacher(L, cfg, key, P, part_op, frozen, rec)
    cfg2 = dict(cfg); cfg2["arms"] = [a for a in want if a != "B2w"] + ([] if "B2" in want else ["B2"])
    out, models = _orig_teacher(L, cfg2, key, P, part_op, frozen, rec)
    f = rec[("tblock", key)]
    gen = {t["recipient"]: t["gen"] for t in L.targets if t["arm"] == "B2" and t["key"] == key}
    tvals = {}
    for tid in out["B2"]["ops"]:
        tvals.update(L.vals[tid])
    ops, src = [], {}
    rng = np.random.RandomState(610000 + key)
    for j in range(3):
        b = P[f == j]
        L.begin(f"T{key}:B2w:b{j}:permute", "target_construct", True)
        L.use(out["B2"]["ops"][j])                     # only block j's B2 targets
        yb = L.read("y", b); t = np.array([tvals[int(i)] for i in b]); w = t.copy(); s_ = np.arange(len(b))
        for c in (0, 1):
            ix = np.where(yb == c)[0]; pm = rng.permutation(ix); w[ix] = t[pm]; s_[ix] = pm
        pid = L.end(dict(zip(b.tolist(), w.tolist())), receives=b); ops.append(pid)
        for m, i in enumerate(b):
            s = int(b[s_[m]]); src[int(i)] = s; L.target("B2w", key, i, pid, gen[s], s)
    rec[("b2w_src", key)] = src
    out["B2w"] = {"ops": ops}
    if "B2" not in want:
        out.pop("B2")
    return out, models


S.teacher = teacher3                                           # S.run / S.teacher_only look the name up at call time

CONS = {
    "v2_analogue": dict(S.CONSTRUCTIONS["v2_analogue"], b2w="partition"),
    "pooled_within_block": {"desc": "v2 analogue with B2w permuted within (block, class) cells", "assign": "stratified",
                            "teacher_select": "pooled", "arms": ["ERM", "LS", "B2", "B2w", "A4", "A6"], "b2w": "within_block"},
    "nested_within_block": {"desc": "label-free assignment, nested block-excluded teacher selection, within-block B2w",
                            "assign": "label_free", "teacher_select": "nested", "arms": ["ERM", "LS", "B2", "B2w", "A6"],
                            "b2w": "within_block"},
}
EXPECT = {
    "v2_analogue": {"B": {"B2": True, "B2w": False, "A6": True}, "C_broad": {"B2": False, "B2w": False, "A6": False, "A4": False},
                    "C_fixed_sel_flagged": {"B2": False, "A6": False, "B2w": True, "A4": True}},
    "pooled_within_block": {"B": {"B2": True, "B2w": True, "A6": True}, "C_broad": {"B2": False, "B2w": False, "A6": False},
                            "C_fixed_sel_flagged": {"B2": False, "A6": False, "B2w": True, "A4": True},
                            "C_fixed_sel_pathways_B2w": ["target_construct"]},
    "nested_within_block": {"B": {"B2": True, "B2w": True, "A6": True}, "C_broad": {"B2": True, "A6": True, "B2w": False},
                            "C_broad_pathways_B2w": ["target_construct"]},
}


def path_vs_prop(L):
    mism = 0
    for t in L.targets:
        r = t["recipient"]; o = L.ops[t["op"]]
        prop = {c for c, s in o["inf"]["label"].items() if r in s}
        if not o["pooled"] and r in o["row"]["label"]:
            prop.add("own_label_direct")
        for v in ("broad", "fixed_partitions"):
            if {c for c in prop if c not in BLOCK_SETS[v]} != label_paths(L, t, BLOCK_SETS[v]):
                mism += 1
    return mism


def bench():
    """Production logit_fit timing at real shapes on synthetic Gaussian data (single process)."""
    rng = np.random.RandomState(7); out = []
    for nfeat, kind in ((2048, "RNA-HVG z"), (2560, "Virchow2 mean z")):
        for n_fit in (84, 126, 189):
            X = rng.normal(0, 1, (n_fit, nfeat)); w = rng.normal(0, 1, nfeat) / np.sqrt(nfeat) * 3
            y = (X @ w + rng.normal(0, 1, n_fit) > 0).astype(int)
            per = []
            for C in GRID_T:
                t = time.perf_counter(); logit_fit(X, y, C); per.append(time.perf_counter() - t)
            out.append({"features": nfeat, "kind": kind, "n_fit": n_fit, "sec_total_15C": round(sum(per), 3),
                        "sec_max_single": round(max(per), 3), "sec_per_C": [round(p, 4) for p in per]})
    # rna_fit cost at real width (~20k genes x 189 patients of synthetic counts)
    Cc = rng.poisson(5, (189, 20000)).astype(float)
    t = time.perf_counter(); P = rna_fit(Cc); rna_apply(P, Cc); t_rna = time.perf_counter() - t
    return {"logit_fit": out, "rna_fit_apply_sec_189x20000": round(t_rna, 3),
            "note": "synthetic matrices; lbfgs convergence time depends on data, so real fits may differ; "
                    "the plan uses a one-fold pilot on real data to measure before projecting"}


def main():
    t0 = time.time(); D = S.make_data(); res = {}
    ok_all = True
    for name, cfg in CONS.items():
        L, art, rec, te, tr, ev = S.run(cfg, D)
        A, B, C = S.check_A(L, te), S.check_B(L), S.check_C(L)
        cond = conditional_C(L)
        reach = {}
        memo = {}
        for t in L.targets:
            reach.setdefault(t["arm"], set()).update(modality_reach(L, t["op"], memo))
        # independent donor statistics on the synthetic donor map (key 9)
        P = tr; f = rec[("tblock", 9)]; src = rec[("b2w_src", 9)]; pos = {int(p): m for m, p in enumerate(P)}
        don = np.array([pos[src[int(i)]] for i in P])
        dstat = donor_stats(D["y"][P], D["tss"][P], f, "site", don)
        rng = np.random.RandomState(11); samp = rng.choice(tr, 30, replace=False)
        pdat = S.perturb_recipient_data(cfg, D, tr, rec, samp, np.random.RandomState(12))
        plab = S.perturb_recipient_label(cfg, D, tr, rec, samp)
        pvp = path_vs_prop(L)
        got = {"B": {a: B[a]["pass"] for a in B}, "C_broad": {a: C[a]["pass"] for a in C},
               "C_fixed_sel_flagged": {a: cond[a]["fixed_partitions_and_selection"]["n_flagged"] > 0 for a in cond}}
        exp = EXPECT[name]; ok = pvp == 0
        for k in ("B", "C_broad", "C_fixed_sel_flagged"):
            for a, v in exp.get(k, {}).items():
                ok &= got[k].get(a) == v
        if "C_fixed_sel_pathways_B2w" in exp:
            ok &= sorted(cond["B2w"]["fixed_partitions_and_selection"]["pathways"]) == exp["C_fixed_sel_pathways_B2w"]
        if "C_broad_pathways_B2w" in exp:
            ok &= sorted(C["B2w"]["recipients_by_pathway_category"]) == exp["C_broad_pathways_B2w"]
        if cfg.get("b2w") == "within_block":
            ok &= pdat["B2w"]["generator_changed"] == 0 and dstat["cross_block"] == 0
        ok_all &= bool(ok)
        res[name] = {"desc": cfg["desc"], "behaved_as_expected": bool(ok),
                     "A_within_run_pass": A["pass_within_run"],
                     "B": {a: {k: v for k, v in B[a].items() if k != "examples"} for a in B},
                     "C_broad": C, "C_conditional": cond,
                     "path_vs_propagation_mismatches": pvp,
                     "modality_reach_of_targets": {a: sorted(v) or ["labels-only"] for a, v in reach.items()},
                     "b2w_donor_stats_key9": dstat,
                     "perturb_recipient_data_and_label_generator": pdat,
                     "perturb_recipient_label_own_target": plab,
                     "teacher_selection": {str(k): v for k, v in art["teacher_selection"].items()}}
        print(name, "ok" if ok else "UNEXPECTED", "B2w B pass", B["B2w"]["pass"], "C B2w", C["B2w"]["recipients_by_pathway_category"],
              "| fixed+sel B2w", cond["B2w"]["fixed_partitions_and_selection"]["pathways"], "| donors", dstat,
              "| gen changed", pdat["B2w"]["generator_changed"], "/", pdat["B2w"]["n"],
              "| own-label flip changed B2w", plab["B2w"]["target_changed"], "/", plab["B2w"]["n"], "| pvp", pvp, flush=True)
    b = bench()
    for x in b["logit_fit"]:
        print("bench", x["kind"], x["n_fit"], x["sec_total_15C"], "max", x["sec_max_single"])
    print("rna_fit", b["rna_fit_apply_sec_189x20000"])
    out = {"what": "Round-3 synthetic checks (mechanism validation on synthetic data; not evidence about historical runs)",
           "all_constructions_behaved_as_expected": bool(ok_all), "constructions": res, "timing_benchmark": b,
           "env": {"python": platform.python_version(), "machine": platform.processor(), "cpu_count": os.cpu_count()},
           "code_sha256": {n: S.sha256_file(os.path.join(HERE, n)) for n in
                           ("synthetic_checks_round3.py", "synthetic_dependency_checks.py", "c1_lineage.py", "verify_b2w_independent.py")},
           "wall_s": round(time.time() - t0, 1)}
    json.dump(S.jsonable(out), open(os.path.join(HERE, "verification_results_round3.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
