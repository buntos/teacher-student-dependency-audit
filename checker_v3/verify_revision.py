"""No-fitting regression checks, saved-fixture replay, witness validation and cost.
Usage: python -B checker_v3/verify_revision.py [output_json]
"""
from pathlib import Path
import json, sys, time, statistics, tracemalloc, platform
import c1_checker_v3 as C

ROOT = Path(__file__).resolve().parents[1]
CV = ROOT / 'replay/research/c1_audit/composite_validation_v1'
COMPLETE = {'state': 'declared_complete', 'boundary': 'REVISION-SYNTHETIC',
            'why': 'Explicit complete metadata of a constructed graph; no models fitted'}
checks = []

def no_fit(*a, **kw):
    raise RuntimeError('Fitting prohibited in this verification')
for name in ('rna_fit', 'zfit', 'logit_fit'):
    setattr(C.V2.S, name, no_fit)

def check(name, actual, expected):
    checks.append({'name': name, 'actual': actual, 'expected': expected, 'pass': actual == expected})

def add(L, oid, cat, pooled, **kw):
    L.declare(oid, cat, pooled, lineage=COMPLETE, **kw)

def prediction_case(mode):
    L = C.Ledger2(tss=['train', 'test'])
    add(L, 'label-source', 'label_definition', False, label=[1], receives=[1])
    add(L, 'fit', 'model_fit', True, label=[0], W=[0])
    parents = ['fit']
    if mode in ('indirect', 'empty', 'receive_train', 'chain'):
        parents.append('label-source')
    if mode == 'chain':
        add(L, 'label-copy', 'label_definition', False, parents=['label-source'], receives=[1])
        parents[-1] = 'label-copy'
    add(L, 'prediction', 'predict', False, parents=parents, W=[1],
        label=[1] if mode == 'direct' else [], receives=[0] if mode == 'receive_train' else [1],
        consumes={'label-source': []} if mode == 'empty' else None, role='outer_prediction')
    return L

for mode in ('features_only', 'direct', 'indirect', 'chain', 'empty', 'receive_train'):
    result = C.check_A_v3(prediction_case(mode), [1])
    check('A row ' + mode, result['run']['status'],
          'violated' if mode in ('direct', 'indirect', 'chain') else 'supported')
    check('A upstream ' + mode, result['upstream']['status'], 'supported')

for scope in ('run', 'upstream'):
    for cat in ('model_fit', 'upstream_model_fit'):
        L = C.Ledger2(tss=['train', 'test'])
        add(L, 'source', cat, True, W=[1], scope=scope)
        add(L, 'prediction', 'predict', False, parents=['source'], W=[1], receives=[1])
        a = C.check_A_v3(L, [1])
        check('A explicit scope ' + scope + '/' + cat,
              [a['run']['status'], a['upstream']['status']],
              ['violated', 'supported'] if scope == 'run' else ['supported', 'violated'])
        check('A source ID ' + scope + '/' + cat,
              a[scope]['inherited_examples'][0]['source_op'], 'source')

L = C.Ledger2(tss=['train','test'])
add(L, 'membership', 'membership', True, label=[1], scope='upstream')
add(L, 'prediction', 'predict', False, parents=['membership'], W=[1], receives=[1])
check('A membership exemption uses exact category', C.check_A_v3(L,[1])['upstream']['status'], 'supported')
L.ops['membership']['scope'] = 'typo'
try:
    C.check_A_v3(L,[1]); rejected = False
except ValueError:
    rejected = True
check('A rejects invalid scope', rejected, True)

L = prediction_case('features_only')
add(L, 'evaluation', 'evaluate', True, parents=['prediction'], label=[1])
check('A terminal evaluation allowed', C.check_A_v3(L,[1])['run']['status'], 'supported')
add(L, 'later', 'select', True, parents=['evaluation'])
check('A evaluation downstream prohibited', C.check_A_v3(L,[1])['run']['status'], 'violated')

L = C.Ledger2(tss=['train','test'])
for src in ('source1','source2'):
    add(L,src,'model_fit',True,W=[1],scope='upstream')
add(L,'prediction','predict',False,parents=['source1','source2'],W=[1],receives=[1],role='outer_prediction')
check('A tainted predictions counted once across sources',
      C.check_A_v3(L,[1])['upstream']['outer_predictions_tainted'],1)

L = C.Ledger2(tss=['same','same','other','test'])
add(L, 'fit', 'model_fit', True, label=[2], R=[2])
add(L, 'selection-other-member', 'select', True, label=[1])
add(L, 'prediction', 'predict', False, parents=['fit','selection-other-member'], R=[0], receives=[0])
L.target('group-boundary',0,0,'prediction',['fit'],0)
group_result = {'A':C.check_A_v3(L,[3])['run']['status'], 'B':C.b_instance(L,L.targets[0])[0],
                'C':{v:C.c_instance(L,L.targets[0],b)['status'] for v,b in C.VIEWS.items()},
                'whole_site_excluded_from_selection':False,
                'expert_verdict_for_whole_site_guarantee':'unknown: outside the A/B/C profile'}
check('C own-label does not certify site exclusion', list(group_result['C'].values()), ['supported']*3)

def verify_witness(L, t, blocked, w):
    nodes, edges = w['nodes'], w['edges']
    assert nodes[0]['op'] == w['label_source_op']
    assert nodes[-1]['op'] == t['op'] and nodes[-1]['rel'] is True
    assert len(edges) == len(nodes)-1
    source = L.ops[nodes[0]['op']]
    assert t['recipient'] in source['reads']['label']
    assert source['pooled'] or nodes[0]['rel']
    assert source['scope'] == w['origin']
    for n in nodes:
        assert L.ops[n['op']]['cat'] not in blocked
    for j,e in enumerate(edges):
        parent, consumer = nodes[j],nodes[j+1]
        assert e['parent']==parent['op'] and e['consumer']==consumer['op']
        assert parent['op'] in L.ops[consumer['op']]['parents']
        flag, restriction = C._transition(L,consumer['op'],parent['op'],consumer['rel'],t['recipient'])
        assert flag == parent['rel']
        assert restriction['rule']==e['rule'] and restriction['rows']==e['rows']

L = C.Ledger2(tss=['a','b'])
add(L,'fit','model_fit',True,label=[1])
add(L,'selection-with-own-label','select',True,label=[0])
add(L,'prediction','predict',False,parents=['fit','selection-with-own-label'],R=[0],receives=[0])
L.target('witness',0,0,'prediction',['fit'],0)
witness_example=C.c_instance(L,L.targets[0],C.VIEWS['fixed_partitions'])
check('C witness source ID',witness_example['witnesses'][0]['label_source_op'],'selection-with-own-label')
check('C witness node sequence',[n['op'] for n in witness_example['witnesses'][0]['nodes']],
      ['selection-with-own-label','prediction'])
check('C selection cut removes witness',C.c_instance(L,L.targets[0],C.VIEWS['fixed_partitions_and_selection'])['witnesses'],[])

fixtures=[json.loads(p.read_text()) for p in sorted((CV/'fixtures').glob('*.json'))]
expected=json.loads((CV/'outputs/expected_tierS.json').read_text())
mismatches=[]; cells=0; targets=0; nw=0
def suite(check_expected=False):
    global cells,targets,nw
    for f in fixtures:
        L=C.build_ledger(f['graph']); a=C.check_A_v3(L,f['graph']['held_out'])
        for t in L.targets:
            b,info=C.b_instance(L,t)
            if b in ('unknown','not_applicable') and not t['gen']:
                bp=bs=b
            else:
                bp='violated' if info['patient_in_generator_fit'] else ('unknown' if info['coverage_gap_ops'] else 'supported')
                bs='violated' if info['site_in_generator_fit'] else ('unknown' if info['coverage_gap_ops'] else 'supported')
            actual={'outer_isolation_run':a['run']['status'],'outer_isolation_upstream':a['upstream']['status'],
                    'recipient_fit_exclusion':bp,'site_exclusion':bs}
            for v,blocked in C.VIEWS.items():
                c=C.c_instance(L,t,blocked);actual['label_ancestry:'+v]=c['status']
                if check_expected:
                    assert (c['status']=='violated') == bool(c['witnesses'])
                    for w in c['witnesses']:
                        verify_witness(L,t,blocked,w);nw+=1
            if check_expected:
                targets+=1
                ex=[x for x in expected[f['fixture']] if x['arm']==t['arm'] and x['recipient']==t['recipient']]
                assert len(ex)==1
                for prop,value in actual.items():
                    cells+=1
                    if value!=ex[0]['truth'][prop]:
                        mismatches.append([f['fixture'],t['arm'],t['recipient'],prop,value,ex[0]['truth'][prop]])

suite(True)
check('Saved Tier S cells replayed',cells,945)
check('Saved Tier S mismatches',len(mismatches),0)
check('All witness paths validated',nw>0,True)
times=[]
for _ in range(7):
    start=time.perf_counter();suite();times.append(time.perf_counter()-start)
tracemalloc.start();suite();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
cost={'boundary':'build 11 ledgers, validate references, A once per fixture, B and three C views per target; includes witness construction, excludes file I/O, imports, JSON export and assertion checks',
      'fixtures':len(fixtures),'targets':targets,
      'nodes':sum(len(f['graph']['ops']) for f in fixtures),
      'edges':sum(len(o['parents']) for f in fixtures for o in f['graph']['ops']),
      'repetitions':7,'seconds':times,'median_seconds':statistics.median(times),
      'python_tracemalloc_peak_bytes_separate_pass':peak,
      'memory_limit':'Python-traced allocations only; not total process RSS or a scalability result',
      'python':platform.python_version(),'platform':platform.platform(),'processor':platform.processor()}
result={'checker_version':C.CHECKER_VERSION,'scope':'metadata only; no training or medical rerun',
        'checks':checks,'all_passed':all(x['pass'] for x in checks),
        'tierS':{'fixtures':len(fixtures),'targets':targets,'cells':cells,'unique_A_decisions':22,
                 'A_cells':270,'B_C_cells':675,'mismatches':mismatches,'validated_witness_paths':nw},
        'group_boundary':group_result,'witness_example':witness_example,'cost':cost}
out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'revision_evidence/checker_v3_validation.json'
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=lambda x:sorted(x) if isinstance(x,(set,frozenset)) else str(x)))
print(json.dumps({'all_passed':result['all_passed'],'checks':len(checks),'tierS':result['tierS'],'cost':cost},indent=2))
sys.exit(0 if result['all_passed'] else 1)
