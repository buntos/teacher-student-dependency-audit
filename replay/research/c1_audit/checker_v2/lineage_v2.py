"""Lineage-completeness annotation for the reconstructed real-data graphs (v2 / SB-1), and v2 graph builders.

The v1 builders in c1_lineage.py are called UNMODIFIED; they look up `Ledger` as a module global, so the v2 runner
substitutes Ledger2 (a subclass with identical propagation) for the duration of a build. After a build, every
operation receives an explicit lineage state from the rule table below. Each rule names its boundary and
justification. No rule infers completeness from an empty read set: every op gets a rule or the build fails.

BOUNDARIES
  BND-RUN-DECL-v1   In-run operations of the audited pipelines (v2 cv_01_run.py / cv_core.py / rgw_core.py; SB-1
                    sb_01_run.py / sb_core.py). Reads are DECLARED from the frozen code at the cited lines, not
                    observed. Within this boundary the declared reads are taken as complete. Excluded by the
                    boundary (not modelled): library-internal or global state, hidden reads, runtime deviations from
                    the code, and anything the historical runs did that the frozen code does not show.
  BND-UP-DECL-v1    Upstream nodes summarised as single operations whose reads are declared from saved artifacts
                    or code (status saved / code-derived). Excluded: the internal training data of external
                    pretrained encoders (Virchow2) and anything before the saved artifact.
  (declared_partial) Upstream nodes whose generating procedure or informing data are not documented.
Numerical VALUE availability (weights, logits, scores) is recorded separately from the v1 `status` field and never
changes structural completeness.
"""
import os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import c1_checker_v2 as V                                        # noqa: E402
import c1_lineage as CL                                          # noqa: E402  (v1, unmodified)

B_RUN = "BND-RUN-DECL-v1"; B_UP = "BND-UP-DECL-v1"
RUN_WHY = ("in-run op declared from frozen pipeline code ({src}); declared reads taken as complete within " + B_RUN)

UPSTREAM_RULES = {
    "U:stage28_split": ("declared_partial", None,
                        "saved development split; the procedure that generated it lies outside the audited code"),
    "U:qc_threshold_choice": ("declared_partial", None,
                              "tissue-threshold choice reconstructed from file timestamps (v1 status inferred-from-timestamps); "
                              "which patients and results informed it is documented only for the 10-patient audit set"),
    "U:tile_sampling": ("declared_complete", B_UP, "per-patient tile sampling, code-derived"),
    "U:virchow2_tiles": ("declared_complete", B_UP, "per-patient application of a fixed external encoder to saved tiles; "
                                                   "encoder pre-training data excluded by the boundary"),
    "U:virchow2_mean": ("declared_complete", B_UP, "per-patient mean of saved tile embeddings"),
    "U:rna_universe": ("declared_complete", B_UP, "saved per-patient RNA count rows"),
    "U:stage33_hvg_fit": ("declared_complete", B_UP, "code-derived stage-33 HVG fit on the stage-33 training rows"),
    "U:labels": ("declared_complete", B_UP, "per-patient TP53 label definition from GDC calls (tp53_common.tp53_calls)"),
    "U:cohort": ("declared_complete", B_UP, "cohort membership defined by tp53_common.load_cohort"),
}
KBAG = re.compile(r"^U:kbag:K\d+:d\d+$")

# in-run ops without a v1 `source` citation: cite the code block that produces them
NOSRC_RULES = [
    (re.compile(r"^(d\d:)?T\d:(B2):b\d:target$"), "rna_sel"),
    (re.compile(r"^(d\d:)?T\d:(A6):b\d:target$"), "a6_sel"),
    (re.compile(r"^(d\d:)?T\d:(A5|A7|C_K\d+):b\d:target$"), "a5_sel"),
    (re.compile(r"^S:K\d+s\d:.*:in\d:pred$"), "s_inner_sb"),
    (re.compile(r"^S:K\d+s\d:.*:predict_outer$"), "s_refit_sb"),
]
EVAL_SRC = {"v2": "cv_02_analysis.py (outer-test AUROC; declared reads: outer-test labels)",
            "sb1": "sb_02_analysis.py (outer-test AUROC; declared reads: outer-test labels)"}
A4_WHY = "constant own-label teacher: target = +/-log 4 by the recipient's label, no fitted model (cv_core.py L134)"


def _src_text(src):
    return f"{src[0]} L{src[1]}" if isinstance(src, (list, tuple)) else str(src)


def annotate(L, pipe):
    """Assign lineage + values to every op. Returns per-rule counts. Raises if any op is left unannotated."""
    used = {}
    for oid in L.order:
        o = L.ops[oid]; st = o["meta"].get("status")
        L.set_values(oid, st or "not_recorded")
        if o["scope"] == "upstream":
            if oid in UPSTREAM_RULES:
                state, bnd, why = UPSTREAM_RULES[oid]
            elif KBAG.match(oid):
                state, bnd, why = "declared_complete", B_UP, "per-patient K-bag index (sha256 permutation), label-free, code-derived"
            else:
                raise KeyError(f"no lineage rule for upstream op {oid}")
            L.set_lineage(oid, state, bnd, why); used[f"upstream:{oid if not KBAG.match(oid) else 'U:kbag:*'}"] = used.get(oid, 0) + 1
            continue
        src = o["meta"].get("source")
        if src is not None:
            why = RUN_WHY.format(src=_src_text(src)); rule = "run:source-cited"
        elif oid == "EVAL":
            why = RUN_WHY.format(src=EVAL_SRC[pipe]); rule = "run:eval"
        else:
            hit = [k for rx, k in NOSRC_RULES if rx.match(oid)]
            if not hit:
                raise KeyError(f"no lineage rule for in-run op {oid}")
            why = RUN_WHY.format(src=_src_text(CL.LINE[hit[0]]) + " (producing code block)"); rule = f"run:block:{hit[0]}"
        L.set_lineage(oid, "declared_complete", B_RUN, why); used[rule] = used.get(rule, 0) + 1
    unannotated = [o for o in L.order if V.lineage_of(L, o)["state"] == "unspecified"]
    assert not unannotated, unannotated[:5]
    return used


def build(ctx, pipe, r, f):
    """Run the unmodified v1 builder with Ledger2, then annotate lineage and generator status."""
    saved = CL.Ledger
    CL.Ledger = V.Ledger2
    try:
        L, meta = (CL.build_v2 if pipe == "v2" else CL.build_sb1)(ctx, r, f)
    finally:
        CL.Ledger = saved
    assert isinstance(L, V.Ledger2)
    rules = annotate(L, pipe)
    n_a4 = L.mark_no_generator("A4", A4_WHY) if any(t["arm"] == "A4" for t in L.targets) else 0
    return L, meta, rules, n_a4
