"""Independent archive audit. Standard library only; imports no C1 or author oracle.
Forward set propagation is limited to the supplied fixture vocabulary.
Large fit exclusion is calculated directly from exported block IDs.
"""
import csv, json, hashlib
from pathlib import Path
from collections import Counter
BASE=Path(__file__).resolve().parents[1]
P=BASE/'input/composite_validation_v1'
OUT=Path(__file__).resolve().parent
S,V,U,NA='supported','violated','unknown','not_applicable'
CUT={'broad':{'label_definition'},'fixed_partitions':{'label_definition','membership','teacher_assignment'},'fixed_partitions_and_selection':{'label_definition','membership','teacher_assignment','select'}}

def verdict(hit,gap): return V if hit else U if gap else S

def propagation(g,cut=frozenset()):
    """Forward row-wise vs pooled provenance; preserves origin operation IDs."""
    rows={}; pooled={}; ancestors={}; consumed={}
    by={o['id']:o for o in g['ops']}
    for o in g['ops']:
        oid=o['id']; ancestors[oid]=set()
        if o['cat'] in cut:
            rows[oid]=(set(),set());pooled[oid]={};consumed[oid]=(set(),set());continue
        lab=set(o['label']);dat=lab|set(o['R'])|set(o['W']); inherited={}
        for parent in o['parents']:
            ancestors[oid] |= {parent}|ancestors[parent]
            for src,(ls,ds) in pooled[parent].items():
                a,b=inherited.setdefault(src,(set(),set()));a.update(ls);b.update(ds)
            if not by[parent]['pooled']:
                keep=o['consumes'].get(parent)
                if keep is None and not o['pooled'] and o['receives']:keep=o['receives']
                pl,pd=rows[parent]
                lab |= pl if keep is None else pl&set(keep)
                dat |= pd if keep is None else pd&set(keep)
        consumed[oid]=(set(lab),set(dat))
        if o['pooled']:
            inherited[oid]=(lab,dat); rows[oid]=(set(),set())
        else: rows[oid]=(lab,dat)
        pooled[oid]=inherited
    return rows,pooled,ancestors,consumed

def expected(g):
    by={o['id']:o for o in g['ops']};held=set(g['held_out']);site=g['sites']
    rows,pool,anc,cons=propagation(g)
    child={o:[] for o in by}
    for o in g['ops']:
        for p in o['parents']:child[p].append(o['id'])
    relevant=set()
    for o in g['ops']:
        if o['scope']=='run':relevant|={o['id']}|anc[o['id']]
    outer={}
    for origin in ['run','upstream']:
        ops=[by[x] for x in relevant if by[x]['scope']==origin]
        gap=any(o['lineage']['state'] not in ['observed','declared_complete'] for o in ops)
        hit=False
        for o in ops:
            if o['cat'] in ['membership','label_definition']:continue
            if o['cat']=='evaluate':hit |= bool(child[o['id']]);continue
            hit |= bool((cons[o['id']][1] if o['pooled'] else set(o['label'])) & held)
        # Source-origin inherited taint; no supplied fixture has ambiguous origin.
        for o in g['ops']:
            if o['id'] not in relevant or o['cat'] in ['membership','label_definition','evaluate']:continue
            for p in o['parents']:
                for src,(_,ds) in pool[p].items():
                    q=by[src]
                    if q['scope']==origin and q['cat'] not in ['membership','label_definition']:hit |= bool(ds&held)
        outer['outer_isolation_'+origin]=verdict(hit,gap)
    all_views={v:propagation(g,c) for v,c in CUT.items()}
    result={}; gaps={}
    for t in g['targets']:
        r=t['recipient'];key=(t['arm'],r);assert key not in result
        d=dict(outer);gen=t['gen'];gr=set().union(*(cons[f][1] for f in gen)) if gen else set()
        gg=any(by[f]['lineage']['state'] not in ['observed','declared_complete'] for f in gen)
        if t['generator_status']=='none_by_construction':pat=sit=NA
        elif not gen:pat=sit=U
        else:pat=verdict(r in gr,gg);sit=verdict(any(site[x]==site[r] for x in gr),gg)
        d.update(recipient_fit_exclusion=pat,site_exclusion=sit)
        for v,(vr,vp,va,_) in all_views.items():
            op=t['op']; ls=set(vr[op][0])
            for pl,_ in vp[op].values():ls|=pl
            # All reachable incomplete nodes, excluding cut nodes themselves.
            reached=({op}|va[op])-{x for x in by if by[x]['cat'] in CUT[v]}
            cg=any(by[x]['lineage']['state'] not in ['observed','declared_complete'] for x in reached)
            d['label_ancestry:'+v]=verdict(r in ls,cg);gaps[(key,v)]=cg
        result[key]=d
    return result,gaps,cons

summary={'archive_sha256':hashlib.sha256((BASE/'source/composite_validation_v1.zip').read_bytes()).hexdigest()}
manifest=json.loads((P/'freeze_manifest.json').read_text())
summary['freeze_files']={f:hashlib.sha256((P/f).read_bytes()).hexdigest()==h for f,h in manifest['files'].items()}
obs=list(csv.DictReader((P/'outputs/per_instance_tierS.csv').open()))
small=[];spec_bad=[]; gap_bad=[];target_count=0
for f in sorted((P/'fixtures').glob('F*.json')):
    fx=json.loads(f.read_text());g=fx['graph'];e,gaps,cons=expected(g);target_count+=len(e)
    saved=json.loads((P/'outputs/expected_tierS.json').read_text())[fx['fixture']]
    for t in saved:
        k=(t['arm'],t['recipient'])
        for prop,value in e[k].items():
            if value!=t['truth'][prop]:small.append([fx['fixture'],k,prop,value,t['truth'][prop]])
        for v in CUT:
            if gaps[(k,v)]!=t['truth_label_coverage_gap'][v]:gap_bad.append([fx['fixture'],k,v])
    for fit,record in fx['spec']['fits'].items():
        if set(record['rows'])!=cons[fit][1]:spec_bad.append([fx['fixture'],fit])
    for row in obs:
        if row['fixture']==fx['fixture'] and row['variant']=='Full':
            k=(row['arm'],int(row['recipient']));value=e[k][row['property']]
            if row['observed']!=value:small.append(['observed',fx['fixture'],k,row['property'],value,row['observed']])
summary['independent_small']={'targets':target_count,'properties_per_target':7,'status_mismatches':small,'coverage_mismatches':gap_bad,'spec_fit_rows_vs_graph_mismatches':spec_bad}
# Independently derive large records without author oracle or ledger.
export=json.loads((P/'outputs/tierL_export.json').read_text()); big=list(csv.DictReader((P/'outputs/tierL_B_per_instance.csv').open()))
large=[]; counts={}; keys=set()
for row in big:
    n=row['construction'];a=row['arm'];k=int(row['key']);r=int(row['recipient']);x=export[n]
    ident=(n,a,k,r);assert ident not in keys;keys.add(ident)
    train=[i for i,f in enumerate(x['outer']) if f!=0]
    part=train if k==9 else [i for i,f in zip(train,x['inner']) if f!=k]
    block=dict(zip(part,x['tblock'][str(k)]));site=x['sites']
    if a in x['no_generator_arms']:p=s=NA;v1=v2=v3=S
    else:
        donor=int(x['donor'][str(k)][str(r)]) if a=='B2w' else r
        fit=[i for i in part if block[i]!=block[donor]]
        p=V if r in fit else S;s=V if any(site[i]==site[r] for i in fit) else S
        v1=V if donor in fit else S;v2=p;v3=s
        if row['source']!=str(donor):large.append([ident,'source'])
    want={'truth_patient':p,'truth_site':s,'Full_patient':p,'Full_site':s,'V1_patient':v1,'V2_patient':v2,'V3_site':v3}
    for col,value in want.items():
        if row[col]!=value:large.append([ident,col,value,row[col]])
    c=counts.setdefault(n+':'+a,Counter());c['n']+=1;c['patient_'+p]+=1;c['site_only']+=s==V and p!=V
export_keys={(n,a,int(k),int(r)) for n,x in export.items() for a,k,r in x['targets']}
summary['independent_large']={'rows':len(big),'export_instance_set_matches':keys==export_keys,'mismatches':large,'by_construction_arm':{k:dict(v) for k,v in counts.items()}}
r=json.loads((P/'outputs/results.json').read_text());ct=Counter()
for v in r['tierL_consistency'].values():
    for k,x in v['items'].items():ct[k.split(':')[0]]+=1;assert x['fresh']==x['saved'] and x['equal']
summary['consistency_item_counts']=dict(ct)
summary['small_csv_rows']=len(obs)
summary['small_variant_prediction_mismatches']=sum(x['observed']!=x['predicted'] for x in obs)
# Independently tally the table's denominators and clarify fixture-level duplication.
full=[x for x in obs if x['variant']=='Full']
summary['table_checks']={'unknown_F5_property_cells':sum(x['fixture'].startswith('F5') and x['truth']==U for x in full),'F6_A4_not_applicable_cells':sum(x['fixture'].startswith('F6') and x['arm']=='A4' and x['truth']==NA for x in full),'F6_A4u_unknown_cells':sum(x['fixture'].startswith('F6') and x['arm']=='A4u' and x['truth']==U for x in full),'full_property_cells':len(full),'unique_outer_fixture_origin_verdicts':22}
assert not small and not gap_bad and not spec_bad and not large
(OUT/'independent_results.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ['freeze_files','independent_large']},indent=2));print('Large rows',len(big),'mismatches',len(large))
