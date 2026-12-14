from engine import ROOT,load,replay
from verify_multi import read
from concurrent.futures import ProcessPoolExecutor
import json,csv

def test(day):
    d,t=load(day)
    result={}
    for c in read('holdout.json'):
        trades,audit=replay(day,c['overrides'],d,t)
        result[c['new_portfolio_id']]=dict(trades=trades,audit=audit)
    return result

if __name__=='__main__':
    days=['2026-12-01','2026-12-02','2026-12-03']
    with ProcessPoolExecutor(2) as pool:
        result=dict(zip(days,pool.map(test,days)))
    (ROOT/'holdout-local.json').write_text(json.dumps(result,indent=1))
    ref=read('holdout-ref.json')
    with (ROOT/'holdout.csv').open('w',newline='') as file:
        w=csv.writer(file)
        w.writerow(['date','portfolio','leg','local exit','reference exit','local reason','reference reason','local gross','reference gross','differences'])
        for day in days:
            for p in ref['portfolio_results']:
                name=p['portfolio_id']
                for leg in ['ce','pe']:
                    a=next((t for t in result[day][name]['trades'] if t['instrument_type']==leg),{})
                    b=next((t for t in p['trades'] if t['date']==day and t['instrument_type']==leg),{})
                    diff=[k for k in ['entry_time','entry_price','expiry','quantity','strike','action','exit_time','exit_price','exit_reason','pnl_gross'] if a.get(k)!=b.get(k)]
                    w.writerow([day,name,leg,a.get('exit_time'),b.get('exit_time'),a.get('exit_reason'),b.get('exit_reason'),a.get('pnl_gross'),b.get('pnl_gross'),','.join(diff) if a and b else 'missing'])
