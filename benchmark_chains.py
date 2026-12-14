from time import perf_counter
from concurrent.futures import ProcessPoolExecutor
from verify_multi import read,ROOT
from fast import run
import json,statistics

if __name__=='__main__':
    tests=read('chains.json')
    baseline=read('replay-results.json')
    ref=read('chains-ref.json')
    assert {x['portfolio_id'] for x in ref['portfolio_results']}=={x['new_portfolio_id'] for x in tests}
    days=sorted(baseline)
    expected=[{x['new_portfolio_id']:baseline[day][x['new_portfolio_id']] for x in tests} for day in days]
    timings=[]
    for trial in range(3):
        start=perf_counter()
        with ProcessPoolExecutor(2) as pool:
            actual=list(pool.map(run,days,[tests]*len(days)))
        timings.append(perf_counter()-start)
        assert actual==expected
    profile=dict(portfolios=len(tests),days=days,workers=2,local_warm_seconds=timings,median=statistics.median(timings),reference_run=ref['run_id'],reference_reported_seconds=10,local_results_unchanged=True)
    print(profile)
    (ROOT/'chains-speed.json').write_text(json.dumps(profile,indent=2))
