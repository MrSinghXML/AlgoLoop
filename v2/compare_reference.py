"""Compare actual reported market fills against the minute engine without rounding timestamps."""
from algoloop.models import StrategyConfig
from algoloop.simulation import run
from pathlib import Path
from time import perf_counter
from datetime import datetime
import json,csv

ROOT=Path(__file__).resolve().parent/'evidence'
def clock(day,t):
    return f'{day} {t//60:02d}:{t%60:02d}:00'

def compare():
    refs=json.loads((ROOT/'mtquant.json').read_text())['portfolio_results']
    rows=[]
    for p in refs:
        name=p['portfolio_id']
        _,symbol,kind,*_=name.split('_')
        legs=[]
        for side in ('CE','PE'):
            leg=dict(id=side,side='sell',right=side,lots=1,wait_pct=0 if kind=='BASE' else -5)
            if kind=='FULL':leg.update(stop=dict(unit='percent',value=25),on_stop=dict(mode='cost',count=1))
            legs.append(leg)
        cfg=StrategyConfig.model_validate_json(json.dumps(dict(symbol=symbol,venue='NFO' if symbol=='NIFTY' else 'BFO',
            start_date='2026-12-08',end_date='2026-12-10',entry='09:20',square_off='15:25',legs=legs,
            loss_paise=250000 if kind=='FULL' else None,capital_paise=10000000,fee_schedule='gross',dataset='dec26')))
        started=perf_counter()
        local=run(cfg)
        print(name,len(local.trades),local.metrics.net_paise/100 if local.metrics else None,p['summary']['total_pnl'],round(perf_counter()-started,4))
        (ROOT/(name+'.json')).write_text(local.model_dump_json(indent=2))
        for day in local.daily:
            date=str(day.session)
            a=[x for x in local.trades if x.session==day.session]
            b=[x for x in p['trades'] if x['date']==date]
            diffs=[]
            for side in ('CE','PE'):
                left=sorted([x for x in a if x.right==side],key=lambda x:x.entry_min)
                right=sorted([x for x in b if x['instrument_type']==side.lower()],key=lambda x:x['entry_time'])
                if len(left)!=len(right):diffs.append(f'{side} count {len(left)} vs {len(right)}')
                for i,(x,y) in enumerate(zip(left,right)):
                    fields=dict(strike=x.strike_paise/100,expiry=str(x.expiry),quantity=x.quantity,action=x.side,entry_time=clock(date,x.entry_min),exit_time=clock(date,x.exit_min),entry_price=x.entry_paise/100,exit_price=x.exit_paise/100,pnl_gross=x.gross_paise/100,exit_reason={'clock':'sq_off_portfolio_eod','stop':'sl','basket_loss':'sl'}.get(x.reason,x.reason))
                    diffs.extend(f'{side} #{i+1} {k} {v} vs {y[k]}' for k,v in fields.items() if v!=y[k])
            status='incomplete' if day.net_paise is None else 'different' if diffs else 'exact' if a else 'no trades'
            rows.append([name,date,status,len(a),len(b),day.net_paise/100 if day.net_paise!=None else '',sum(t['pnl_gross'] for t in b),day.detail or ' | '.join(diffs)])
    with (ROOT/'comparison.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['Portfolio','Date','Result','Local trades','Reference trades','Local gross INR','Reference gross INR','Differences'])
        w.writerows(rows)
    print('Exact',sum(r[2]=='exact' for r in rows),'of',len(rows))
if __name__=='__main__':compare()
