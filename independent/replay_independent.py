"""Run the exact historical independent checker in a temporary layout. No fits.
The original script and result are never overwritten. This wrapper is new.
"""
from pathlib import Path
import tempfile, shutil, zipfile, subprocess, sys, json, hashlib
R=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='c1-independent-') as td:
    d=Path(td)
    for rel in ['review/independent_checks.py','source/composite_validation_v1.zip']:
        q=d/rel;q.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(R/'original'/rel,q)
    with zipfile.ZipFile(d/'source/composite_validation_v1.zip') as z:
        for n in z.namelist():
            p=Path(n)
            if p.is_absolute() or '..' in p.parts:
                raise ValueError('Unsafe archive member')
        z.extractall(d/'input')
    subprocess.run([sys.executable,'-B',str(d/'review/independent_checks.py')],check=True,capture_output=True,text=True)
    fresh=(d/'review/independent_results.json').read_bytes()
    old=(R/'original/review/independent_results.json').read_bytes()
    result={'historical_script_unmodified':True,'exact_result_bytes_match':fresh==old,
            'historical_result_sha256':hashlib.sha256(old).hexdigest(),
            'recomputed_result_sha256':hashlib.sha256(fresh).hexdigest(),
            'scope':'Historical fixture verification only, not independent validation of checker v3 or a medical rerun'}
    assert fresh==old,result
    out=Path(sys.argv[1]) if len(sys.argv)>1 else R.parent/'revision_evidence/independent_replay.json'
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
