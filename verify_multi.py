from engine import ROOT,load,replay
import json,csv
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from datetime import datetime
from bisect import bisect_left,bisect_right

def read(name):return json.loads((ROOT/name).read_text())
def check(day,extra=None):
    d,t=load(day)
    cached=read('replay-results.json')[day] if not extra and (ROOT/'replay-results.json').exists() else None
    from fast import SUITES
    suites=list(SUITES)
    refs={p['portfolio_id']:p for suite in suites for p in read(suite+'-ref.json')['portfolio_results']}
    refs.update({p['portfolio_id']:p for suite in ['reference','reference2'] for p in read(suite+'.json')['portfolio_results']})
    if extra:
        refs={p['portfolio_id']:p for p in read(extra+'-ref.json')['portfolio_results']}
        suites=['calendar-cases'] if extra=='october' else [extra]
    else:suites+=['cases','extended']
    options=d[d.name.isin(['NIFTY','SENSEX']) & d.instrument_type.isin(['CE','PE'])]
    tokens={(r.name,str(r.expiry),r.strike,r.instrument_type.lower()):r.instrument_token for r in options.itertuples()}
    rows=[]
    for case in [c for suite in suites for c in read(suite+'.json')]:
        n=case['new_portfolio_id']
        a,audit=replay(day,case['overrides'],d,t)
        if cached is not None and cached[n]!=dict(trades=a,audit=audit):
            raise RuntimeError((day,n,'cached and uncached results differ'))
        b=[x for x in refs.get(n,{}).get('trades',[]) if x['date']==day]
        diffs=[]
        gaps=[]
        for trade in b:
            tok=tokens.get((case['overrides']['exchange_symbol'],trade['expiry'],trade['strike'],trade['instrument_type']))
            ticks=t.get(tok,[])
            for phase in ('entry','exit'):
                if case['overrides'].get('order_slicing') and (phase=='entry' or case['overrides'].get('exit_settings',{}).get('slice_exit_orders')):continue
                ts=datetime.fromisoformat(trade[phase+'_time'])
                price=trade[phase+'_price']
                lo=bisect_left(ticks,ts,key=lambda p:p[0])
                hi=bisect_right(ticks,ts,key=lambda p:p[0])
                if all(p[1]!=price for p in ticks[lo:hi]):
                    gaps.append(f"{trade['instrument_type']} {phase} {ts.time()} {price} "+('other prices' if hi>lo else 'no tick'))
        for side in ('ce','pe'):
            left=[x for x in a if x['instrument_type']==side]
            right=[x for x in b if x['instrument_type']==side]
            if len(left)!=len(right):diffs.append(side+' count')
            def order(x):return (x['action'],x['entry_time'])
            for x,y in zip(sorted(left,key=order),sorted(right,key=order)):
                if 'orders_count' in x and x['orders_count']!=y['orders_count']:diffs.append(side+' order count')
                for k in ('strike','expiry','quantity','action','entry_time','entry_price','exit_time','exit_price','exit_reason','pnl_gross'):
                    if x[k]!=y[k]:diffs.append(f'{side} {k} {x[k]} vs {y[k]}')
        status='no reference' if n not in refs else 'missing data' if audit['status']=='unavailable' else 'different' if diffs else 'exact' if a else 'no trades'
        if status=='no reference':diffs=['mtQuant did not return this portfolio']
        if status=='missing data':diffs=[audit.get('contract','Unavailable')]
        if status=='no trades' and audit['status']=='filtered':status='filtered'
        rows.append([n,day,status,sum(x['pnl_gross'] for x in a) if status not in ('missing data','filtered') else '',sum(x['pnl_gross'] for x in b) if n in refs and status!='filtered' else '',audit['status'],' | '.join(diffs),' | '.join(gaps)])
    return rows

if __name__=='__main__':
    with ProcessPoolExecutor(2) as pool:
        rows=sum(pool.map(check,['2026-12-08','2026-12-09','2026-12-10']),[])
    with (ROOT/'multi-comparison.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Portfolio','Date','Status','AlgoLoop','mtQuant','Local status','Differences','Reference fills absent from local ticks'])
        writer.writerows(rows)
    print(Counter(r[2] for r in rows))
