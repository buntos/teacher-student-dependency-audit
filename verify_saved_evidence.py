"""Read-only archive/evidence checks. Standard library only. No model code imports or fitting."""
from pathlib import Path
import csv, json, hashlib, collections, statistics, sys
R = Path(__file__).resolve().parent

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def rows(name):
    with (R / 'evidence' / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))

report = {}
m = R / 'manifest_sha256.json'
if m.exists():
    data = json.loads(m.read_text(encoding='utf-8'))['files']
    bad = [rel for rel, expected in data.items() if not (R / rel).is_file() or sha(R / rel) != expected]
    assert not bad, f'Archive manifest mismatch: {bad}'
    report['archive_files_verified'] = len(data)
else:
    if '--authoring' not in sys.argv:
        raise SystemExit('Missing archive manifest; not a verified release')
    report['archive_manifest'] = 'not assembled yet (authoring only)'

root = R / 'replay/research'
inv = json.loads((root / 'c1_audit/composite_validation_v1_1/dependency_inventory.json').read_text(encoding='utf-8'))
for rel, d in inv['files'].items():
    assert sha(root / rel) == d['sha256'], rel
report['pinned_project_files_verified'] = len(inv['files'])

expected = json.loads((root / 'c1_audit/composite_validation_v1/outputs/expected_tierS.json').read_text(encoding='utf-8'))
coverage = rows('synthetic_coverage.csv')
assert len(expected) == 11 and sum(len(v) for v in expected.values()) == 135
assert len(coverage) == 77 and sum(int(x['targets']) for x in coverage) == 945
for c in coverage:
    rr = expected[c['fixture']]; prop = c['property']
    assert len(rr) == int(c['targets'])
    cnt = collections.Counter(x['truth'][prop] for x in rr)
    assert all(cnt[k] == int(c[k]) for k in ['supported', 'violated', 'unknown', 'not_applicable'])
    assert sum(x['truth'][prop] != x['predicted']['Full'][prop] for x in rr) == int(c['Full_mismatches']) == 0
report['small_coverage'] = {'scenarios': 11, 'targets': 135, 'property_cells': 945, 'Full_mismatches': 0}

rr = rows('repeat0_b2w.csv'); sums = {}
for v, expected_counts in [('W0', [4200, 2768, 36, 509]), ('W1', [4200, 0, 138, 1449]), ('W1d', [4200, 0, 0, 1458])]:
    r = [x for x in rr if x['variant'] == v]
    c = [sum(int(x[k]) for x in r) for k in ['n_instances', 'recipient_in_donor_fit', 'self_donors', 'same_site_excl_self']]
    assert len(r) == 20 and c == expected_counts
    assert all(float(x['auroc_abs_diff_vs_reference']) == 0 for x in r)
    sums[v] = dict(zip(['instances', 'recipient_in_fit', 'self_donors', 'same_site_excl_self'], c))
report['repeat0_donors'] = sums

rr = rows('structural_v2_per_fold.csv'); totals = {}
for pipe in ['v2', 'sb1']:
    groups = collections.defaultdict(list)
    for x in rr:
        if x['pipeline'] == pipe: groups[x['arm']].append(x)
    assert groups, pipe
    totals[pipe] = {}
    for arm, r in groups.items():
        n = sum(int(x['n_targets']) for x in r)
        assert len(r) == 25
        assert n == (63000 if arm.startswith('C_K') else 21000), (pipe, arm, n)
        assert all(x['A_run_status'] == 'supported' for x in r)
        totals[pipe][arm] = n
    assert 'C_K64' not in groups
    r = groups['B2']; counts = collections.Counter(x['A_upstream_status'] for x in r)
    assert counts == {'violated': 9, 'unknown': 16}
    assert sum(int(x['B_patient_in_generator_fit']) for x in groups['B2w']) == 13756
report['target_denominators'] = totals
hits = [(int(x['repeat']), int(x['fold'])) for x in rr if x['pipeline'] == 'v2' and x['arm'] == 'B2' and x['A_upstream_status'] == 'violated']
assert hits == [(0,3),(1,1),(1,4),(2,2),(2,4),(3,3),(3,4),(4,1),(4,3)]
assert hits == [(int(x['repeat']), int(x['fold'])) for x in rows('upstream_flagged_folds.csv')]
report['conditional_upstream_flagged_folds'] = hits

rr = rows('diag_targets.csv'); out = {}
for arm, comp, target in [('B2','loso_vs_ref',[.039,.021,.956,41]),('B2','diag_vs_ref',[.018,.010,.984,31]),('A6','loso_vs_ref',[.066,.044,.889,52]),('A6','diag_vs_ref',[.034,.021,.944,43])]:
    r = [x for x in rr if x['arm'] == arm and x['comparison'] == comp]
    vals = [round(statistics.median(float(x[k]) for x in r),3) for k in ['median_abs_soft_T2','median_abs_soft_T4','spearman']]
    changes = sum(int(x['n_blocks_C_changed']) for x in r)
    assert len(r) == 20 and sum(int(x['n_instances']) for x in r) == 4200
    assert vals + [changes] == target
    out[arm+'/'+comp] = {'units':20,'instances':4200,'T2':vals[0],'T4':vals[1],'rho':vals[2],'C_changes':changes}
report['saved_target_aggregates'] = out
report['all_consistent'] = True
report['scope'] = 'Saved evidence, file identity and arithmetic only; no model code executed'
print(json.dumps(report, ensure_ascii=False, indent=2))
