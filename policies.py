from engine import ROOT,load,prepare,simulate
from verify_multi import read
from concurrent.futures import ProcessPoolExecutor
import csv
from collections import Counter
from fast import probes

def evaluate(day):
    d,t=load(day)
    hold=day<'2026-12-08'
    cases=read('holdout.json') if hold else probes()
    refs={p['portfolio_id']:p for suite in (['holdout'] if hold else ['risk','monitor','compare-premium']) for p in read(suite+'-ref.json')['portfolio_results']}
    rows=[]
    fields='entry_time entry_price exit_time exit_price exit_reason strike expiry action quantity pnl_gross'.split()
    for c in cases:
        name=c['new_portfolio_id']
        if name not in refs:continue
        spec=c['overrides']
        involved=any(l.get('target_lock_trail') or any(a.get('scope')=='current_portfolio' for k in ['on_sl','on_target'] for a in l.get(k,[])) for l in spec['legs'])
        if not involved:continue
        feed=prepare(day,spec,d,t)
        ref=[x for x in refs[name]['trades'] if x['date']==day]
        for mode in ['configured','observed_mcp_122']:
            trades,_=simulate(feed,dict(spec,replay_policy=mode))
            for leg in ('ce','pe'):
                a,= [x for x in trades if x['instrument_type']==leg]
                b,= [x for x in ref if x['instrument_type']==leg]
                diffs=[k for k in fields if a[k]!=b[k]]
                rows.append([day,name,leg,mode,a['exit_time'],b['exit_time'],a['exit_reason'],b['exit_reason'],a['pnl_gross'],b['pnl_gross'],','.join(diffs)])
    return rows
if __name__=='__main__':
    with ProcessPoolExecutor(2) as pool:
        rows=sum(pool.map(evaluate,[f'2026-12-{d:02d}' for d in [1,2,3,8,9,10]]),[])
    with (ROOT/'exit-policy.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Date','Portfolio','Leg','Policy','Local exit','Reference exit','Local reason','Reference reason','Local gross','Reference gross','Different fields'])
        writer.writerows(rows)
    print(Counter((r[3],r[0]<'2026-12-08',not r[-1]) for r in rows))
