from verify_multi import read,ROOT
from fast import jobs,run
from concurrent.futures import ProcessPoolExecutor
import json,time,hashlib
def test_day(day):
    from fast import probes
    cases=jobs()+probes()
    return run(day,cases)

if __name__=='__main__':
    baseline=read('local.json')
    timings=[]
    previous=None
    for i in range(2):
        start=time.perf_counter()
        with ProcessPoolExecutor(2) as pool:
            result=dict(zip(baseline,pool.map(test_day,baseline)))
        timings.append(time.perf_counter()-start)
        for day,group in result.items():
            assert len(group)==152
            for n,x in group.items():
                assert x['audit']['status']!='Error',(day,n,x)
                if '_TIMED_' in n:
                    assert x==group[n.replace('_TIMED_','_BASE_')],(day,n)
                elif n in baseline[day]:assert x==baseline[day][n],(day,n)
        if previous is not None:assert previous==result
        previous=result
        print(i,timings[-1],flush=True)
    blob=json.dumps(result,sort_keys=True).encode()
    (ROOT/'replay-profile.json').write_text(json.dumps(dict(seconds=timings,workers=2,days=3,portfolios=len(group),sha256=hashlib.sha256(blob).hexdigest()),indent=2))
    (ROOT/'replay-results.json').write_bytes(blob)
