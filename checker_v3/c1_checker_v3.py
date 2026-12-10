"""C1 checker v3, 2026-12-09. Metadata only; no training or medical input loading.

The frozen v2 ledger and B predicate are reused unchanged. A checks consumed
labels in row operations and carries pooled influence by source ID/scope.
C keeps the v2 own-label predicate and emits replayable source-to-target paths.
Group/block-wide exclusion from selection is NOT certified by this API.
"""
from pathlib import Path
from collections import deque
import sys

FROZEN = Path(__file__).resolve().parents[1] / 'replay/research/c1_audit/checker_v2'
sys.path.insert(0, str(FROZEN))
import c1_checker_v2 as V2

Ledger2 = V2.Ledger2
VIEWS = V2.VIEWS
STATUSES = V2.STATUSES
consumed_rows = V2.consumed_rows
b_instance = V2.b_instance
check_B_v3 = V2.check_B_v2
CHECKER_VERSION = 'c1_checker_v3 2026-12-09'


def validate_ledger(L):
    """Reject invalid graph references, scopes and patient-index declarations."""
    if len(L.order) != len(set(L.order)) or set(L.order) != set(L.ops):
        raise ValueError('Operation IDs/order inconsistent')
    seen = set()
    def rows_ok(rows):
        return all(isinstance(i, int) and 0 <= i < len(L.tss) for i in rows)
    for oid in L.order:
        o = L.ops[oid]
        if o['scope'] not in ('run', 'upstream'):
            raise ValueError(f'{oid}: scope must be run or upstream')
        if any(p not in seen for p in o['parents']):
            raise ValueError(f'{oid}: missing parent or non-topological order')
        if not set(o.get('consumes', {})) <= set(o['parents']):
            raise ValueError(f'{oid}: consumes refers to a non-parent')
        sets = list(o['reads'].values()) + [o['receives']] + list(o.get('consumes', {}).values())
        if not all(rows_ok(r) for r in sets):
            raise ValueError(f'{oid}: invalid patient index')
        seen.add(oid)
    for t in L.targets:
        if t['op'] not in seen or any(g not in seen for g in t['gen']):
            raise ValueError('Target references an unknown operation')
        if not rows_ok([t['recipient'], t['source']]):
            raise ValueError('Target has an invalid patient index')
    return True


def pooled_sources(L):
    """Maps operation -> pooled source ID -> consumed label/data rows.

    Every source keeps its original scope and category in L.ops[source].
    Consumers inherit pooled influence without row filtering, as in v2.
    """
    out = {}
    for oid in L.order:
        o = L.ops[oid]
        inherited = {}
        for p in o['parents']:
            inherited.update(out[p])
        if o['pooled']:
            labels, data, _ = consumed_rows(L, oid)
            if labels or data:
                inherited[oid] = (labels, data)
        out[oid] = inherited
    return out


def _scan(L, held, scope):
    held = frozenset(int(i) for i in held)
    children = V2._children(L)
    influence = pooled_sources(L)
    direct, inherited = [], []
    for oid in scope:
        o = L.ops[oid]
        cat, origin = o['cat'], o['scope']
        if cat in V2.A_EXEMPT:
            continue
        if cat == 'evaluate':
            if children[oid]:
                direct.append({'op': oid, 'origin': origin,
                               'why': 'evaluation output consumed downstream'})
            continue
        lab, dat, via = consumed_rows(L, oid)
        hit_l, hit_d = lab & held, dat & held
        # Row applications may read held-out features, but not held-out labels,
        # including labels received through exempt label-definition ancestors.
        if hit_l or (o['pooled'] and hit_d):
            own = (o['reads']['label'] | o['reads']['R'] | o['reads']['W']) & held
            direct.append({'op': oid, 'cat': cat, 'origin': origin,
                           'n_held_labels': len(hit_l), 'n_held_rows': len(hit_d),
                           'held_label_rows': sorted(hit_l),
                           'n_held_rows_via_per_row_parents': len((via & held) - own),
                           'why': 'pooled operation consumes held-out rows' if o['pooled']
                                  else 'row operation consumes held-out labels'})
        sources = {}
        for p in o['parents']:
            sources.update(influence[p])
        for src, (sl, sd) in sources.items():
            source = L.ops[src]
            if source['cat'] in V2.A_EXEMPT:
                continue
            if (sl | sd) & held:
                inherited.append({'op': oid, 'cat': cat, 'origin': source['scope'],
                                  'source_op': src, 'source_cat': source['cat'],
                                  'n_held_labels': len(sl & held), 'n_held_rows': len(sd & held),
                                  'outer_prediction': o['meta'].get('role') == 'outer_prediction'})
    return direct, inherited


def check_isolation_v3(L, held, sinks):
    validate_ledger(L)
    relevant = set(sinks)
    for s in sinks:
        relevant |= L.ancestors(s)
    scope = [o for o in L.order if o in relevant]
    d, i = _scan(L, held, scope)
    result = V2._isolation_result(L, d, i, scope)
    # v3 has one inherited record per source, so a prediction with several
    # sources must still count as one tainted prediction in each origin scope.
    for origin in ('run', 'upstream'):
        result[origin]['outer_predictions_tainted'] = len({
            x['op'] for x in i if x['origin'] == origin and x.get('outer_prediction')
        })
    result['status_run_origin'] = result['run']['status']
    result['pass_run_origin'] = result['run']['pass']
    return result


def check_A_v3(L, held):
    r = check_isolation_v3(L, held, [o for o in L.order if L.ops[o]['scope'] == 'run'])
    r.update(status_within_run=r['run']['status'], pass_within_run=r['run']['pass'],
             status_upstream=r['upstream']['status'])
    return r


def _transition(L, consumer, parent, rel, recipient):
    o, p = L.ops[consumer], L.ops[parent]
    if p['pooled']:
        return False, {'rule': 'pooled influence; no row filtering', 'rows': None}
    cons = o.get('consumes', {})
    if parent in cons:
        keep, rule = cons[parent], 'explicit consumes'
    elif not o['pooled'] and o['receives']:
        keep, rule = o['receives'], 'consumer receives'
    else:
        keep, rule = None, 'all parent rows'
    return ((keep is None or recipient in keep) and (o['pooled'] or rel),
            {'rule': rule, 'rows': None if keep is None else sorted(keep)})


def label_search(L, t, blocked):
    """v2 state semantics with deterministic paths, one per reached label source.

    Paths list nodes/edges in information-flow order, source -> target. rel is
    the backward-search state at each node; blocked categories are never read.
    """
    r = t['recipient']
    start = (t['op'], True)
    todo, predecessor = deque([start]), {start: None}
    hr, hu, traversed, witnesses, recorded = set(), set(), set(), [], set()
    while todo:
        state = todo.popleft()
        oid, rel = state
        o = L.ops[oid]
        if o['cat'] in blocked:
            continue
        traversed.add(oid)
        if r in o['reads']['label'] and (o['pooled'] or rel):
            cat = 'own_label_direct' if not o['pooled'] and oid == t['op'] else o['cat']
            (hu if o['scope'] == 'upstream' else hr).add(cat)
            if oid not in recorded:
                recorded.add(oid)
                chain, edges, cur = [], [], state
                while cur is not None:
                    node, flag = cur
                    chain.append({'op': node, 'rel': flag, 'scope': L.ops[node]['scope'],
                                  'cat': L.ops[node]['cat'], 'pooled': L.ops[node]['pooled']})
                    nxt = predecessor[cur]
                    if nxt is not None:
                        _, restriction = _transition(L, nxt[0], node, nxt[1], r)
                        edges.append({'parent': node, 'consumer': nxt[0], **restriction})
                    cur = nxt
                witnesses.append({'recipient': r, 'target_op': t['op'], 'label_source_op': oid,
                                  'origin': o['scope'], 'hit_category': cat,
                                  'blocked_categories': sorted(blocked), 'nodes': chain, 'edges': edges})
        for p in o['parents']:
            flag, _ = _transition(L, oid, p, rel, r)
            state_p = (p, flag)
            if state_p not in predecessor:
                predecessor[state_p] = state
                todo.append(state_p)
    return hr, hu, traversed, witnesses


def c_instance(L, t, blocked):
    hr, hu, trav, witnesses = label_search(L, t, blocked)
    ir = sorted(o for o in trav if L.ops[o]['scope'] == 'run' and not V2.is_complete(L, o))
    iu = sorted(o for o in trav if L.ops[o]['scope'] == 'upstream' and not V2.is_complete(L, o))
    def status(hits, gaps):
        return 'violated' if hits else ('unknown' if gaps else 'supported')
    return {'status': status(hr | hu, ir + iu), 'status_in_run': status(hr, ir),
            'status_upstream': status(hu, iu), 'hits_run': hr, 'hits_upstream': hu,
            'incomplete_run': ir, 'incomplete_upstream': iu, 'witnesses': witnesses}


def check_C_v3(L, views=VIEWS):
    """Per-target results retain witnesses; summary is deliberately separate."""
    validate_ledger(L)
    instances, summary = [], {}
    for t in L.targets:
        record = {k: t[k] for k in ('arm', 'key', 'recipient', 'source', 'op')}
        record['views'] = {}
        for name, blocked in views.items():
            c = c_instance(L, t, blocked)
            record['views'][name] = c
            counts = summary.setdefault(t['arm'], {}).setdefault(name, {s: 0 for s in STATUSES})
            counts[c['status']] += 1
        instances.append(record)
    return {'checker_version': CHECKER_VERSION, 'instances': instances, 'summary': summary,
            'coverage_limit': 'C checks the recipient label only, not all labels in its site/block'}


def build_ledger(graph):
    L = Ledger2(tss=graph['sites'])
    for o in graph['ops']:
        L.declare(o['id'], o['cat'], o['pooled'], parents=o['parents'], label=o['label'],
                  R=o['R'], W=o['W'], receives=o['receives'], scope=o['scope'],
                  consumes=o['consumes'], lineage=o['lineage'])
    for t in graph['targets']:
        L.target(t['arm'], t['key'], t['recipient'], t['op'], t['gen'], t['source'],
                 generator_status=t['generator_status'])
    validate_ledger(L)
    return L


if __name__ == '__main__':
    import json
    graph = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    graph = graph.get('graph', graph)
    ledger = build_ledger(graph)
    result = {'A': check_A_v3(ledger, graph['held_out']), 'B': check_B_v3(ledger), 'C': check_C_v3(ledger)}
    print(json.dumps(result, ensure_ascii=False, indent=2, default=lambda v: sorted(v) if isinstance(v, (set, frozenset)) else str(v)))
