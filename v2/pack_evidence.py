"""Package saved historical comparisons and portable inputs with file hashes."""
from pathlib import Path
import csv,hashlib,json,zipfile
from collections import Counter

BASE=Path(__file__).resolve().parent/'evidence'
SUITES=('hedge-verified','hedge-holdout','start-json','breakout-json','breakout-holdout','entry-json','order-json','limit-json','series-json','levels-json','carry-json')
PRIOR=('delayed-json','expiry-json','expiry-asof','monitor-json','monitor-mis')
FILES=('verification.html','action-summary.csv','action-comparison.csv','fields.csv','all-runs.csv','JSON-tests.md')

def read(name):
    with (BASE/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def pack():
    path=BASE/'AlgoLoop-JSON-verification.zip'
    stage=path.with_suffix('.building')
    rows=read('action-comparison.csv')
    summaries=read('action-summary.csv')
    assert len(summaries)==len(SUITES)
    assert len({(r['Run'],r['Portfolio'],r['Date']) for r in rows})==len(rows)
    for suite,summary in zip(SUITES,summaries,strict=True):
        run=json.loads((BASE/suite/'mtquant.json').read_text())['run_id']
        assert run==summary['mtQuant run']
        paired=[r for r in rows if r['Run']==run]
        counts=Counter(r['Status'] for r in paired)
        for k,label in [('exact','Exact'),('different','Different'),('no trades','Both flat'),('no reference','No reference'),('incomplete','Incomplete'),('settings differ','Settings differ')]:
            assert counts[k]==int(summary[label]),(suite,k)
        assert len(paired)==len(read(suite+'/comparison.csv'))
        assert all(r['Local trades']==r['mtQuant trades'] and int(r['Local trades'])>0 and float(r['AlgoLoop gross INR'])==float(r['mtQuant gross INR']) for r in paired if r['Status']=='exact')
    files=[BASE/f for f in FILES]
    for suite in SUITES+PRIOR:
        files.extend(sorted(p for p in (BASE/suite).iterdir() if p.suffix in ('.json','.csv')))
    manifest={}
    with zipfile.ZipFile(stage,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for f in files:
            data=f.read_bytes()
            name=f.relative_to(BASE).as_posix()
            if f.suffix=='.json':json.loads(data)
            manifest[name]=hashlib.sha256(data).hexdigest()
            z.writestr(name,data)
        z.writestr('SHA256SUMS.txt',''.join(f'{v}  {k}\n' for k,v in manifest.items()))
    with zipfile.ZipFile(stage) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(manifest)+1
        for name,sha in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==sha
    stage.replace(path)
    print(path,len(files)+1,'files',len(rows),'portfolio-days',sum(r['Local status']=='Open' for r in read('fields.csv')),'open fields')
if __name__=='__main__':pack()
