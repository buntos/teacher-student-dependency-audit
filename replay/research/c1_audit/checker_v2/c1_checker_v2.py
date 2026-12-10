"""C1 dependency checker, version 2 (2026-12-06). Addresses independent review findings R1-R3.

The v1 modules (synthetic_dependency_checks.py, c1_lineage.py) are imported unmodified. Influence propagation
(Ledger._finalize) is unchanged, so v1 and v2 operate on identical graphs; only the checks and the metadata differ.

CHANGES RELATIVE TO v1
  R1  check_A_v2 / check_isolation_v2 test the rows a POOLED operation consumes from per-patient parents (after the
      `consumes` restriction), not only its direct reads and its parents' pooled influence. A terminal pooled fit that
      takes outer-test rows through a per-row parent is therefore flagged at that fit, with or without a downstream
      consumer. Per-patient application to held-out features is still allowed; membership/label_definition ops are
      still exempt; rows excluded by `consumes` are not counted; origin is the scope of the consuming op.
  R2  Every operation carries an explicit structural-lineage state:
          observed            reads recorded through Ledger.read at run time (synthetic, instrumented)
          declared_complete   reads declared from code, complete WITHIN a documented boundary (boundary id + why)
          declared_partial    some reads declared, completeness not established (reason)
          missing             the operation's lineage is not known (reason)
          unspecified         default for declare() without a lineage argument; treated as incomplete
      Only observed / declared_complete count as complete. Completeness is never inferred from an empty read set
      or from the absence of violations. Availability of numerical VALUES (weights, logits) is a separate field
      (`values`) and never changes a structural verdict.
  R3  Verdicts are one of: supported | violated | unknown | not_applicable.
          check B: target explicitly marked as having no fitted generator by construction -> not_applicable;
                   generator expected but not identified, or identified generator with incomplete lineage -> unknown
                   (unless a violation is already established, which is retained and the gap reported separately).
      Aggregates count the four statuses separately. Boolean compatibility field `pass` is True only for
      supported, False only for violated, and None for unknown / not_applicable / mixed-without-violation.

AGGREGATION RULE (per arm, per check): violated if any instance violated; else unknown if any unknown; else
supported if any supported; else not_applicable.
"""
import os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
C1 = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, C1)
import synthetic_dependency_checks as S                       # noqa: E402  (v1, unmodified)
from synthetic_dependency_checks import Ledger, A_EXEMPT, PARTITION_CATS, FIT_CATS   # noqa: E402

STATUSES = ("supported", "violated", "unknown", "not_applicable")
COMPLETE = {"observed", "declared_complete"}
LINEAGE_STATES = {"observed", "declared_complete", "declared_partial", "missing", "unspecified"}
VIEWS = {"broad": {"label_definition"},
         "fixed_partitions": {"label_definition"} | PARTITION_CATS,
         "fixed_partitions_and_selection": {"label_definition", "select"} | PARTITION_CATS}
CHECKER_VERSION = "c1_checker_v2 2026-12-06"


def tri(status):
    """Boolean compatibility: never maps unknown / not_applicable to success."""
    return True if status == "supported" else (False if status == "violated" else None)


def aggregate(counts):
    if counts.get("violated"):
        return "violated"
    if counts.get("unknown"):
        return "unknown"
    if counts.get("supported"):
        return "supported"
    return "not_applicable"


# =============================================================== ledger with lineage metadata
class Ledger2(Ledger):
    """v1 Ledger plus explicit lineage completeness, value availability and generator status."""

    def begin(self, oid, cat, pooled, scope="run", **meta):
        super().begin(oid, cat, pooled, scope=scope, **meta)
        self.cur["lineage"] = {"state": "observed", "boundary": "BND-SYN-OBS",
                               "why": "reads recorded through Ledger.read / Ledger.use while the op executed"}
        self.cur["values"] = "recorded"

    def declare(self, oid, cat, pooled, parents=(), label=(), R=(), W=(), receives=(), scope="run", consumes=None,
                lineage=None, values=None, **meta):
        oid = super().declare(oid, cat, pooled, parents=parents, label=label, R=R, W=W, receives=receives, scope=scope,
                              consumes=consumes, **meta)
        self.ops[oid]["lineage"] = _norm_lineage(lineage)
        self.ops[oid]["values"] = values or "unspecified"
        return oid

    def set_lineage(self, oid, state, boundary=None, why=None):
        self.ops[oid]["lineage"] = _norm_lineage({"state": state, "boundary": boundary, "why": why})

    def set_values(self, oid, values):
        self.ops[oid]["values"] = values

    def target(self, arm, key, recipient, op, generator_fits, source, generator_status=None):
        super().target(arm, key, recipient, op, generator_fits, source)
        gs = generator_status or ("identified" if generator_fits else "unspecified")
        assert gs in ("identified", "unspecified", "expected_unidentified", "none_by_construction"), gs
        assert not (gs == "none_by_construction" and generator_fits), "a target with generator fits cannot be generator-free"
        self.targets[-1]["generator_status"] = gs

    def mark_no_generator(self, arm, why):
        """Explicit, justified declaration that `arm` has no fitted generator by construction."""
        n = 0
        for t in self.targets:
            if t["arm"] == arm:
                if t["gen"]:
                    raise ValueError(f"{arm}: target has generator fits; cannot mark generator-free")
                t["generator_status"] = "none_by_construction"; t["generator_why"] = why; n += 1
        return n


def _norm_lineage(lin):
    if lin is None:
        return {"state": "unspecified", "boundary": None, "why": "lineage completeness not declared"}
    if isinstance(lin, str):
        lin = {"state": lin}
    st = lin.get("state")
    assert st in LINEAGE_STATES, st
    if st == "declared_complete":
        assert lin.get("boundary") and lin.get("why"), "declared_complete requires a boundary id and a justification"
    if st in ("declared_partial", "missing"):
        assert lin.get("why"), f"{st} requires a reason"
    return {"state": st, "boundary": lin.get("boundary"), "why": lin.get("why")}


def lineage_of(L, oid):
    o = L.ops[oid]
    if "lineage" in o:
        return o["lineage"]
    st = o["meta"].get("status")
    return {"state": "unspecified", "boundary": None,
            "why": "v1 ledger op without lineage metadata" + (f" (v1 status '{st}')" if st else "")}


def is_complete(L, oid):
    return lineage_of(L, oid)["state"] in COMPLETE


def values_of(L, oid):
    return L.ops[oid].get("values", "unspecified")


# =============================================================== consumed rows (shared by A, isolation, B)
def consumed_rows(L, oid):
    """Patient rows whose labels / data enter op `oid`: its own reads plus the rows it takes from per-patient
    parents. Restriction rules are those of Ledger._finalize: consumes[p] if declared; otherwise, for a per-patient
    consumer with receives, its receives; otherwise all rows of the parent. Pooled parents contribute through `inf`,
    not here. Returns (label_rows, data_rows, rows_via_per_row_parents); data rows include label rows."""
    o = L.ops[oid]; cons = o.get("consumes", {})
    lab = set(o["reads"]["label"]); dat = set(lab) | o["reads"]["R"] | o["reads"]["W"]
    via = set()
    for p in o["parents"]:
        P = L.ops[p]
        if P["pooled"]:
            continue
        keep = cons[p] if p in cons else (o["receives"] if (not o["pooled"] and o["receives"]) else None)
        rl, rd = set(P["row"]["label"]), set(P["row"]["data"])
        if keep is not None:
            rl &= keep; rd &= keep
        lab |= rl; dat |= rd | rl; via |= rd | rl
    return frozenset(lab), frozenset(dat), frozenset(via)


def _children(L):
    ch = {o: [] for o in L.order}
    for o in L.order:
        for p in L.ops[o]["parents"]:
            ch[p].append(o)
    return ch


def _coverage(L, ops):
    inc = [o for o in ops if not is_complete(L, o)]
    by_state, by_boundary = {}, {}
    for o in ops:
        lin = lineage_of(L, o); by_state[lin["state"]] = by_state.get(lin["state"], 0) + 1
        if lin["boundary"]:
            by_boundary[lin["boundary"]] = by_boundary.get(lin["boundary"], 0) + 1
    return {"n_ops_in_scope": len(ops), "n_complete": len(ops) - len(inc), "n_incomplete": len(inc),
            "lineage_states": dict(sorted(by_state.items())), "boundaries": dict(sorted(by_boundary.items())),
            "incomplete_examples": [{"op": o, **lineage_of(L, o)} for o in inc[:8]]}


# =============================================================== check A (outer-test isolation)
def _isolation_scan(L, held, scope_ops):
    """Shared by check_A_v2 and check_isolation_v2. Returns direct and inherited findings."""
    held = frozenset(int(i) for i in held); ch = _children(L)
    direct, inherited = [], []
    for oid in scope_ops:
        o = L.ops[oid]; cat = o["cat"]
        if cat in A_EXEMPT:
            continue
        org = "upstream" if o["scope"] == "upstream" else "run"
        if cat == "evaluate":
            if ch[oid]:
                direct.append({"op": oid, "origin": org, "why": "evaluation output consumed downstream"})
            continue
        if o["pooled"]:
            lab, dat, via = consumed_rows(L, oid)
            own = (o["reads"]["label"] | o["reads"]["R"] | o["reads"]["W"]) & held
            hit_l, hit_d = lab & held, dat & held
            if hit_l or hit_d:
                direct.append({"op": oid, "cat": cat, "origin": org, "n_held_labels": len(hit_l), "n_held_rows": len(hit_d),
                               "n_held_rows_via_per_row_parents": len((via & held) - own),
                               "why": "pooled fit/selection consumes held-out " + ("labels" if hit_l else "data")
                                      + ("" if not ((via & held) - own) else " (through a per-row parent)")})
        elif o["reads"]["label"] & held:
            direct.append({"op": oid, "cat": cat, "origin": org, "n_held_labels": len(o["reads"]["label"] & held),
                           "why": "per-patient application reads held-out labels"})
        inh = {"run": {"label": set(), "data": set()}, "upstream": {"label": set(), "data": set()}}
        for p in o["parents"]:
            for kind in ("label", "data"):
                for c, s in L.ops[p]["inf"][kind].items():
                    if c not in A_EXEMPT and (s & held):
                        inh["upstream" if c.startswith("upstream") else "run"][kind] |= s & held
        for origin in ("run", "upstream"):
            if inh[origin]["label"] or inh[origin]["data"]:
                inherited.append({"op": oid, "cat": cat, "origin": origin, "n_held_labels": len(inh[origin]["label"]),
                                  "n_held_rows": len(inh[origin]["data"]),
                                  "outer_prediction": o["meta"].get("role") == "outer_prediction"})
    return direct, inherited


def _isolation_result(L, direct, inherited, scope_ops):
    res = {}
    for origin in ("run", "upstream"):
        d = [x for x in direct if x["origin"] == origin]; i = [x for x in inherited if x["origin"] == origin]
        ops = [o for o in scope_ops if (L.ops[o]["scope"] == "upstream") == (origin == "upstream")]
        cov = _coverage(L, ops)
        st = "violated" if (d or i) else ("unknown" if cov["n_incomplete"] else "supported")
        res[origin] = {"status": st, "pass": tri(st), "n_direct": len(d), "n_inherited": len(i),
                       "n_direct_via_per_row_parent": sum(1 for x in d if x.get("n_held_rows_via_per_row_parents")),
                       "outer_predictions_tainted": sum(x.get("outer_prediction", False) for x in i),
                       "violation_with_coverage_gap": bool((d or i) and cov["n_incomplete"]),
                       "coverage": cov, "direct": d[:12], "inherited_examples": i[:6]}
    return res


def check_A_v2(L, te):
    run_ops = [o for o in L.order if L.ops[o]["scope"] == "run"]
    relevant = set(run_ops)
    for o in run_ops:
        relevant |= L.ancestors(o)
    scope = [o for o in L.order if o in relevant]
    d, i = _isolation_scan(L, te, scope)
    res = _isolation_result(L, d, i, scope)
    res["status_within_run"] = res["run"]["status"]; res["pass_within_run"] = res["run"]["pass"]
    res["status_upstream"] = res["upstream"]["status"]
    return res


def check_isolation_v2(L, held, sinks):
    scope = set(sinks)
    for s in sinks:
        scope |= L.ancestors(s)
    scope = [o for o in L.order if o in scope]
    d, i = _isolation_scan(L, held, scope)
    res = _isolation_result(L, d, i, scope)
    res["status_run_origin"] = res["run"]["status"]; res["pass_run_origin"] = res["run"]["pass"]
    return res


# =============================================================== check B (generator exclusion)
def b_instance(L, t):
    """Per-target B verdict. Returns (status, info)."""
    r = t["recipient"]; gs = t.get("generator_status", "identified" if t["gen"] else "unspecified")
    if gs == "none_by_construction":
        return "not_applicable", {"reason": "no fitted generator by construction"}
    if not t["gen"]:
        return "unknown", {"reason": f"generating fit not identified ({gs})"}
    rows = set()
    for g in t["gen"]:
        rows |= consumed_rows(L, g)[1]
    p_ = r in rows; s_ = L.tss[r] in {L.tss[i] for i in rows}
    gap = [g for g in t["gen"] if not is_complete(L, g)]
    vals = sorted({values_of(L, g) for g in t["gen"]})
    info = {"patient_in_generator_fit": p_, "site_in_generator_fit": s_, "coverage_gap_ops": gap, "values": vals}
    if p_ or s_:
        return "violated", info
    return ("unknown", info | {"reason": "generator lineage incomplete"}) if gap else ("supported", info)


def check_B_v2(L):
    res = {}
    for t in L.targets:
        a = t["arm"]
        d = res.setdefault(a, {"n_targets": 0, "counts": {s: 0 for s in STATUSES}, "n_patient_in_generator_fit": 0,
                               "n_site_in_generator_fit": 0, "n_violated_with_coverage_gap": 0,
                               "n_unknown_generator_unidentified": 0, "n_unknown_generator_lineage_incomplete": 0,
                               "n_generator_values_unavailable": 0, "examples": []})
        st, info = b_instance(L, t)
        d["n_targets"] += 1; d["counts"][st] += 1
        d["n_patient_in_generator_fit"] += bool(info.get("patient_in_generator_fit"))
        d["n_site_in_generator_fit"] += bool(info.get("site_in_generator_fit"))
        if st == "violated" and info["coverage_gap_ops"]:
            d["n_violated_with_coverage_gap"] += 1
        if st == "unknown":
            d["n_unknown_generator_unidentified" if not t["gen"] else "n_unknown_generator_lineage_incomplete"] += 1
        if any(v in ("unavailable", "unknown-values") for v in info.get("values", [])):
            d["n_generator_values_unavailable"] += 1
        if st in ("violated", "unknown") and len(d["examples"]) < 4:
            d["examples"].append({"key": t["key"], "recipient": t["recipient"], "source": t["source"], "status": st, **info})
    for a, d in res.items():
        d["status"] = aggregate(d["counts"]); d["pass"] = tri(d["status"])
        d["denominator_assessable"] = d["counts"]["supported"] + d["counts"]["violated"]
    return res


# =============================================================== check C (recipient-label ancestry, by view)
def label_search(L, t, blocked):
    """Same traversal as c1_lineage.label_paths (independently written there), additionally returning the scope of
    each hit and every op traversed (for completeness). Returns (hits_run, hits_upstream, traversed_ops)."""
    r = t["recipient"]; seen, st = set(), [(t["op"], True)]
    hits_run, hits_up, trav = set(), set(), set()
    while st:
        oid, rel = st.pop()
        if (oid, rel) in seen:
            continue
        seen.add((oid, rel)); o = L.ops[oid]
        if o["cat"] in blocked:
            continue
        trav.add(oid)
        if r in o["reads"]["label"] and (o["pooled"] or rel):
            c = "own_label_direct" if (not o["pooled"] and oid == t["op"]) else o["cat"]
            (hits_up if o["scope"] == "upstream" else hits_run).add(c)
        cons = o.get("consumes", {})
        for p in o["parents"]:
            if L.ops[p]["pooled"]:
                st.append((p, False)); continue
            keep = cons[p] if p in cons else (o["receives"] if (not o["pooled"] and o["receives"]) else None)
            st.append((p, (keep is None or r in keep) and (o["pooled"] or rel)))
    return hits_run, hits_up, trav


def c_instance(L, t, blocked, memo=None):
    hr, hu, trav = label_search(L, t, blocked)
    inc_run = sorted(o for o in trav if L.ops[o]["scope"] != "upstream" and not is_complete(L, o))
    inc_up = sorted(o for o in trav if L.ops[o]["scope"] == "upstream" and not is_complete(L, o))
    s_run = "violated" if hr else ("unknown" if inc_run else "supported")
    s_up = "violated" if hu else ("unknown" if inc_up else "supported")
    s_all = "violated" if (hr or hu) else ("unknown" if (inc_run or inc_up) else "supported")
    return {"status": s_all, "status_in_run": s_run, "status_upstream": s_up, "hits_run": hr, "hits_upstream": hu,
            "incomplete_run": inc_run, "incomplete_upstream": inc_up}


def check_C_v2(L, views=VIEWS):
    res = {}
    for t in L.targets:
        a = t["arm"]
        d = res.setdefault(a, {"n_targets": 0} | {v: {k: {s: 0 for s in STATUSES} for k in ("status", "status_in_run", "status_upstream")}
                                                  | {"pathways": {}, "n_violated_with_coverage_gap": 0, "incomplete_ops": {}}
                                                  for v in views})
        d["n_targets"] += 1
        for v, blk in views.items():
            c = c_instance(L, t, blk); dv = d[v]
            for k in ("status", "status_in_run", "status_upstream"):
                dv[k][c[k]] += 1
            for h in c["hits_run"] | c["hits_upstream"]:
                dv["pathways"][h] = dv["pathways"].get(h, 0) + 1
            if c["status"] == "violated" and (c["incomplete_run"] or c["incomplete_upstream"]):
                dv["n_violated_with_coverage_gap"] += 1
            for o in c["incomplete_run"] + c["incomplete_upstream"]:
                dv["incomplete_ops"][o] = dv["incomplete_ops"].get(o, 0) + 1
    for a, d in res.items():
        for v in views:
            dv = d[v]
            dv["aggregate"] = {k: aggregate(dv[k]) for k in ("status", "status_in_run", "status_upstream")}
            dv["pass"] = tri(dv["aggregate"]["status"]); dv["n_flagged"] = dv["status"]["violated"]
            dv["pathways"] = dict(sorted(dv["pathways"].items()))
            dv["incomplete_ops"] = dict(sorted(dv["incomplete_ops"].items(), key=lambda kv: -kv[1])[:8])
    return res


def lineage_summary(L):
    st = {}
    for o in L.order:
        lin = lineage_of(L, o); k = (L.ops[o]["scope"], lin["state"], lin["boundary"])
        st[k] = st.get(k, 0) + 1
    return [{"scope": k[0], "state": k[1], "boundary": k[2], "n_ops": v} for k, v in sorted(st.items(), key=str)]
