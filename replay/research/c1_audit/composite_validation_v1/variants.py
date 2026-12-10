"""Full C1 (frozen checker v2) and reduced variants V0-V5 (CV1-PROTOCOL v1.0, section 4).

All variants read the SAME Ledger2 graph and call the SAME frozen C1 primitives; reduced variants drop rules only.
These are our defined baselines, NOT implementations of published methods.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = os.path.normpath(os.path.join(HERE, "..", "checker_v2"))
sys.path.insert(0, CHECKER)
import c1_checker_v2 as C                                     # noqa: E402  (frozen, unmodified)

S, V, U, NA, NI = "supported", "violated", "unknown", "not_applicable", "not_implemented"
VIEWS = list(C.VIEWS)
PROPS = (["outer_isolation_run", "outer_isolation_upstream", "recipient_fit_exclusion", "site_exclusion"]
         + [f"label_ancestry:{v}" for v in VIEWS])
VARIANTS = ["V0", "V1", "V2", "V3", "V4", "V5", "Full"]
FIELDS = {
    "V0": {"uses": ["op.cat", "op.pooled", "op.scope", "op.reads", "op.parents", "op.consumes", "op.receives", "held_out"],
           "ignores": ["targets", "generator", "site_map", "lineage", "generator_status"]},
    "V1": {"uses": ["target.source", "target.generator", "op.reads", "op.parents", "op.consumes", "op.receives"],
           "ignores": ["target.recipient", "site_map", "lineage", "generator_status", "held_out"]},
    "V2": {"uses": ["target.recipient", "target.generator", "op.reads", "op.parents", "op.consumes", "op.receives"],
           "ignores": ["target.source", "site_map", "lineage", "generator_status", "held_out"]},
    "V3": {"uses": ["target.recipient", "target.generator", "op.reads", "op.parents", "op.consumes", "op.receives", "site_map"],
           "ignores": ["target.source", "lineage", "generator_status", "held_out"]},
    "V4": {"uses": ["V3 fields", "op.reads.label (all ops)", "op.cat", "target.op"],
           "ignores": ["target.source", "lineage", "generator_status", "held_out"]},
    "V5": {"uses": ["V4 fields", "op.scope", "held_out"], "ignores": ["target.source", "lineage", "generator_status"]},
    "Full": {"uses": ["all fields"], "ignores": ["target.source (not used by C1 checks)"]},
}


def build_ledger(graph):
    L = C.Ledger2(tss=graph["sites"])
    for o in graph["ops"]:
        L.declare(o["id"], o["cat"], o["pooled"], parents=o["parents"], label=o["label"], R=o["R"], W=o["W"],
                  receives=o["receives"], scope=o["scope"], consumes=o["consumes"] or None, lineage=o["lineage"])
    for t in graph["targets"]:
        L.target(t["arm"], t["key"], t["recipient"], t["op"], t["gen"], t["source"], generator_status=t["generator_status"])
    return L


def _rows(L, gens):
    rows = set()
    for g in gens:
        rows |= C.consumed_rows(L, g)[1]
    return rows


def _binary(st):
    return V if st == V else S          # lineage / applicability ignored: anything not violated is "supported"


def full_B_components(L, t):
    st, info = C.b_instance(L, t)
    if st == NA:
        return st, NA, NA, info
    if not t["gen"]:
        return st, U, U, info
    gap = bool(info["coverage_gap_ops"])
    p = V if info["patient_in_generator_fit"] else (U if gap else S)
    s = V if info["site_in_generator_fit"] else (U if gap else S)
    return st, p, s, info


def evaluate_ledger(L, held_out, outer=True):
    """Returns per-target {variant: {prop: status}} plus Full extras, and fixture-level outer results."""
    A = C.check_A_v2(L, held_out) if outer else None
    a_full = {"outer_isolation_run": A["run"]["status"], "outer_isolation_upstream": A["upstream"]["status"]} if outer else {}
    a_bin = {k: _binary(v) for k, v in a_full.items()}
    rows_out = []
    for t in L.targets:
        r = t["recipient"]
        st, p_full, s_full, info = full_B_components(L, t)
        rows = _rows(L, t["gen"])                                   # binary variants: lineage ignored
        site_hit = L.tss[r] in {L.tss[i] for i in rows}
        v1 = V if t["source"] in rows else S
        v2 = V if r in rows else S
        v3s = V if site_hit else S
        c_full, c_bin, c_gap = {}, {}, {}
        for v, blk in C.VIEWS.items():
            ci = C.c_instance(L, t, blk)
            c_full[v] = ci["status"]
            c_bin[v] = V if (ci["hits_run"] or ci["hits_upstream"]) else S
            c_gap[v] = bool(ci["incomplete_run"] or ci["incomplete_upstream"])
        out = {var: {p: NI for p in PROPS} for var in VARIANTS}
        out["V0"].update(a_bin)
        out["V1"]["recipient_fit_exclusion"] = v1
        out["V2"]["recipient_fit_exclusion"] = v2
        for var in ("V3", "V4", "V5"):
            out[var]["recipient_fit_exclusion"] = v2; out[var]["site_exclusion"] = v3s
        for var in ("V4", "V5"):
            out[var].update({f"label_ancestry:{v}": c_bin[v] for v in VIEWS})
        out["V5"].update(a_bin)
        out["Full"].update(a_full)
        out["Full"]["recipient_fit_exclusion"] = p_full; out["Full"]["site_exclusion"] = s_full
        out["Full"].update({f"label_ancestry:{v}": c_full[v] for v in VIEWS})
        rows_out.append({"arm": t["arm"], "key": t["key"], "recipient": r, "source": t["source"], "observed": out,
                         "full_combined_B": st, "full_label_coverage_gap": c_gap,
                         "full_B_coverage_gap_ops": info.get("coverage_gap_ops", [])})
    return rows_out, A


def evaluate_B_only(L):
    """Tier L(B): fit and site exclusion per instance for Full, V1, V2, V3 (no C, no A)."""
    out = []
    for t in L.targets:
        r = t["recipient"]; st, p_full, s_full, info = full_B_components(L, t)
        rows = _rows(L, t["gen"])
        out.append({"arm": t["arm"], "key": int(t["key"]), "recipient": int(r), "source": int(t["source"]),
                    "Full_patient": p_full, "Full_site": s_full, "Full_combined": st,
                    "V1_patient": V if t["source"] in rows else S, "V2_patient": V if r in rows else S,
                    "V3_site": V if L.tss[r] in {L.tss[i] for i in rows} else S})
    return out
