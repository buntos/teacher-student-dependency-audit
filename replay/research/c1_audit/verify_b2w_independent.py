"""C1 round 3: independent verification of the B2w donor structure, without the Ledger.

How it works:
  - The donor map pi is obtained by EXECUTING the production permutation lines, read verbatim from the frozen
    cv_core.py (L130-133) and sb_01_run.py (L40-42) with exec(). The teacher-logit vector is replaced by position
    indices 0..n-1, so the permuted vector equals pi itself. A hand-written replica is asserted to agree.
  - Partitions come from the frozen generators site_folds and split3, called with the production seeds.
  - The B2 generating fit of a donor s is the block-model trained on P minus block(s) (rgw_core.teacher_xfit L84-88).
    So the recipient i is inside the fit that produced its target exactly when block(i) != block(pi(i)).
  - No model is fitted. Only labels, sites and fold indices are read.

The script also simulates two alternative constructions that were not used historically. Both keep the same
partitions and blocks:
  - within_block_perm: permutation inside (block, class) cells.
  - within_block_derangement: the same, but with no fixed points wherever a cell has at least 2 patients.

Outputs:
  - b2w_independent_check.json: counts and the example trace. Exported IDs are pseudonyms only.
"""
import os, sys, json, time, textwrap
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.normpath(os.path.join(HERE, "..", "research_direction_discovery_v1"))
for sub in ("tp53_pilot", "rna_guided_wsi", "rna_guided_wsi_cv"):
    sys.path.insert(0, os.path.join(PROD, sub))
from tp53_common import site_folds, load_cohort, sha256_file   # noqa: E402
from rgw_core import split3                                    # noqa: E402

CV_CORE = os.path.join(PROD, "rna_guided_wsi_cv", "cv_core.py")
SB_RUN = os.path.join(PROD, "rna_sparse_budget", "sb_01_run.py")


def prod_lines(path, a, b):
    return open(path, encoding="utf-8").read().splitlines()[a - 1:b]


def exec_perm(lines, y, idx, k, src_name):
    """Run the production lines; t_rna = positions, so w = donor positions."""
    code = textwrap.dedent("\n".join(l.split("#")[0].rstrip() for l in lines if l.strip()))
    ns = {"np": np, "y": y, "idx": idx, "k": k, "t_rna": np.arange(len(idx))}
    exec(code, ns)                                   # noqa: S102  (frozen local code, read-only)
    return ns["w"]


def replica(yP, k):
    t = np.arange(len(yP)); w = t.copy(); rng = np.random.RandomState(600000 + k)
    for c in (0, 1):
        ix = np.where(yP == c)[0]; w[ix] = t[rng.permutation(ix)]
    return w


def within_block(yP, fb, k, derange):
    """Alternative (not historical): permute inside (block, class) cells. Seed 610000+k."""
    w = np.arange(len(yP)); rng = np.random.RandomState(610000 + k)
    for j in np.unique(fb):
        for c in (0, 1):
            ix = np.where((fb == j) & (yP == c))[0]
            if len(ix) < 2:
                continue
            if derange:                              # random cyclic order: each patient receives its predecessor's logit
                order = rng.permutation(ix); w[order] = np.roll(order, 1)
            else:
                w[ix] = rng.permutation(ix)
    return w


def stats(yP, tssP, fb, kind, don):
    n = len(yP); m = np.arange(n)
    cross = fb != fb[don]                                      # recipient inside the donor's generating fit
    fixed = don == m
    same_site = (tssP[don] == tssP) & ~fixed
    # recipient's SITE inside the donor's generating fit (P minus block(donor)), computed from sets, not from 'cross'
    site_in_gen = np.array([np.any((fb != fb[don[i]]) & (tssP == tssP[i])) for i in range(n)])
    return {"n": n, "cross_block": int(cross.sum()), "fixed_points": int(fixed.sum()), "same_site_donor": int(same_site.sum()),
            "site_in_generator_fit": int(site_in_gen.sum()), "class_preserved": bool(np.all(yP[don] == yP)),
            "split_kind": kind}


def main():
    t0 = time.time()
    d = load_cohort(); ids, y, tss = d["ids"], d["y"], d["tss"]
    n_all = len(ids); assert n_all == 350 and int(y.sum()) == 170
    PS = {i: f"P{i + 1:03d}" for i in range(n_all)}
    SS = {s: f"S{k + 1:02d}" for k, s in enumerate(sorted(set(tss.tolist())))}
    L_cv = prod_lines(CV_CORE, 130, 133); L_sb = prod_lines(SB_RUN, 40, 42)
    assert "RandomState(600000 + k)" in L_cv[0] and "RandomState(600000 + k)" in L_sb[0], "production lines moved"
    # cv_core L130 starts "w = t_rna.copy(); rng = ..." ; L133 is "out['B2w'] = w; diag[...] = auc(...)" -> keep the 'w =' part only
    L_cv_exec = L_cv[:3]
    L_sb_exec = L_sb[:3]
    rows, ALL = [], np.arange(n_all)
    sb_equal_cv = True; repl_equal = True; trace = None
    for r in range(5):
        fo, _ = site_folds(tss, y, 5, seed=r)
        for f in range(5):
            te, tr = ALL[fo == f], ALL[fo != f]
            inner, _ = site_folds(tss[tr], y[tr], 3, seed=1000 + 10 * r + f, size_tol=(0.20, 0.47), prev_tol=0.20)
            parts = {j: tr[inner != j] for j in range(3)}; parts[9] = tr
            for key in (0, 1, 2, 9):
                P = parts[key]; k = 1000 * r + 10 * f + key
                fb, kind = split3(y[P], tss[P], 3000 + k)
                don = exec_perm(L_cv_exec, y, P, k, "cv_core")
                don_sb = exec_perm(L_sb_exec, y, P, k, "sb_01_run")
                sb_equal_cv &= bool(np.array_equal(don, don_sb)); repl_equal &= bool(np.array_equal(don, replica(y[P], k)))
                row = {"r": r, "f": f, "key": key, "historical": stats(y[P], tss[P], fb, kind, don)}
                for nm, dr in (("within_block_perm", False), ("within_block_derangement", True)):
                    row[nm] = stats(y[P], tss[P], fb, kind, within_block(y[P], fb, k, dr))
                cells = [int(((fb == j) & (y[P] == c)).sum()) for j in range(3) for c in (0, 1)]
                row["block_class_cell_sizes"] = cells
                rows.append(row)
                if r == 0 and f == 0 and key == 9:
                    m = int(np.where(fb != fb[don])[0][0]); i = int(P[m]); s = int(P[don[m]])
                    gen = P[fb != fb[don[m]]]
                    m2 = int(np.where((fb == fb[don]) & (don != np.arange(len(P))))[0][0]); i2 = int(P[m2]); s2 = int(P[don[m2]])
                    trace = {
                        "fold": "repeat 0, outer fold 0, partition key 9 (outer-train, n=%d, %d sites)" % (len(P), len(set(tss[P]))),
                        "cross_block_example": {
                            "recipient": PS[i], "recipient_site": SS[tss[i]], "recipient_class": int(y[i]), "recipient_block": int(fb[m]),
                            "donor": PS[s], "donor_site": SS[tss[s]], "donor_class": int(y[s]), "donor_block": int(fb[don[m]]),
                            "donor_teacher": f"B2 block-model fitted on P minus block {int(fb[don[m]])}",
                            "donor_teacher_training_patients": int(len(gen)), "donor_teacher_training_sites": int(len(set(tss[gen]))),
                            "recipient_in_donor_teacher_training": bool(i in set(gen.tolist())),
                            "recipient_site_in_donor_teacher_training": bool(tss[i] in set(tss[gen].tolist())),
                            "patient_scored_by_teacher": PS[s], "patient_receiving_the_score": PS[i],
                            "reading": (f"{PS[i]}'s B2w target is the out-of-block B2 logit of {PS[s]}: the block-{int(fb[don[m]])} "
                                        f"teacher scored {PS[s]}'s RNA, and that teacher was trained on {len(gen)} patients "
                                        f"that include {PS[i]} (RNA and label) and all of site {SS[tss[i]]}.")},
                        "same_block_example": {
                            "recipient": PS[i2], "recipient_block": int(fb[m2]), "donor": PS[s2], "donor_block": int(fb[don[m2]]),
                            "recipient_in_donor_teacher_training": bool(i2 in set(P[fb != fb[don[m2]]].tolist())),
                            "reading": "donor in the recipient's own block: the generating teacher excludes the recipient and its site"}}
    tot = {}
    for nm in ("historical", "within_block_perm", "within_block_derangement"):
        tot[nm] = {x: sum(rw[nm][x] for rw in rows) for x in ("n", "cross_block", "fixed_points", "same_site_donor", "site_in_generator_fit")}
        tot[nm]["class_preserved_all"] = all(rw[nm]["class_preserved"] for rw in rows)
    r0f0 = {nm: {x: sum(rw[nm][x] for rw in rows if rw["r"] == 0 and rw["f"] == 0)
                 for x in ("n", "cross_block", "fixed_points", "same_site_donor", "site_in_generator_fit")}
            for nm in ("historical", "within_block_perm", "within_block_derangement")}
    kinds = sorted({rw["historical"]["split_kind"] for rw in rows})
    out = {"what": "Independent B2w donor verification: production permutation lines executed on index vectors; "
                   "partitions from frozen generators. No Ledger code, no model fitted.",
           "units": "target instance = (recipient patient, partition key) within one outer fold; 4 keys per fold; "
                    "a patient appears under several keys and folds",
           "production_lines": {"cv_core.py L130-133": L_cv, "sb_01_run.py L40-42": L_sb},
           "assertions": {"sb_01_run_donors_equal_cv_core_donors_all_folds": sb_equal_cv,
                          "hand_replica_equals_production_exec_all_folds": repl_equal,
                          "split3_kinds_seen": kinds},
           "r0f0_totals": r0f0, "all_fold_totals": tot,
           "per_fold_key": rows, "example_trace": trace,
           "code_sha256": {"cv_core.py": sha256_file(CV_CORE), "sb_01_run.py": sha256_file(SB_RUN),
                           "verify_b2w_independent.py": sha256_file(os.path.abspath(__file__))},
           "wall_s": round(time.time() - t0, 2)}
    json.dump(out, open(os.path.join(HERE, "b2w_independent_check.json"), "w"), indent=1)
    print(json.dumps(out["assertions"]), "\nr0f0", json.dumps(r0f0), "\nall", json.dumps(tot))


if __name__ == "__main__":
    main()
