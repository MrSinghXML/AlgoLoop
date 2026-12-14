"""Replay the exact input configurations and reconcile each trade with saved mtQuant MCP results."""
import csv,json,sys
from pathlib import Path
from datetime import datetime
from algoloop.ticks import batch
from algoloop.models import StrategyConfig
from engine import load
from bisect import bisect_left,bisect_right

def configs(root):
    path=root/'input.json'
    if path.exists():return json.loads(path.read_text())
    return {item['new_portfolio_id']:json.loads((root.parent/(item['new_portfolio_id'].replace('TICK_02','MINUTE_01')+'.json')).read_text())['config'] for item in json.loads((root/'cases.json').read_text())}

def compare(root):
    data=configs(root)
    inputs=[StrategyConfig.model_validate_json(json.dumps(v)) for v in data.values()]
    results=batch(inputs)
    ref=json.loads((root/'mtquant.json').read_text())
    portfolios={p['portfolio_id']:p for p in ref['portfolio_results']}
    assert set(portfolios)<=set(data)
    rows=[]
    overnight={}
    trade_days={t['entry_time'][:10] for p in portfolios.values() for t in p['trades'] if t['entry_time'][:10]!=t['date']}
    for day in sorted(trade_days):
        master,ticks=load(day)
        symbols={x.symbol for x in inputs}
        for r in master[master.name.isin(symbols)&master.instrument_type.isin(['CE','PE'])].itertuples():
            overnight[day,r.name,str(r.expiry),r.strike,r.instrument_type.lower()]=ticks.get(r.instrument_token,[])
        del master,ticks
    for name,result in zip(data,results):
        (root/(name+'.json')).write_text(result.model_dump_json(indent=1))
    for day in sorted(set(str(d.session) for r in results for d in r.daily)):
        master,ticks=load(day)
        options=master[master.instrument_type.isin(['CE','PE'])]
        tokens={(r.name,str(r.expiry),r.strike,r.instrument_type.lower()):r.instrument_token for r in options.itertuples()}
        for name,r in zip(data,results):
            session=next((x for x in r.daily if str(x.session)==day),None)
            if not session:continue
            local=[t for t in r.trades if str(t.session)==day]
            if name not in portfolios:
                rows.append([name,day,'no reference',len(local),'',sum(t.gross_paise for t in local)/100 if session.net_paise is not None else '','','Portfolio absent from MCP results',''])
                continue
            remote=[t for t in portfolios[name]['trades'] if t['date']==day]
            by_id={t['mapping_id']:t for t in remote}
            def original(t):
                seen=set()
                if t['is_hedge_leg']:
                    match=[i for i,l in enumerate(r.config.legs,1) if l.hedge and l.right.lower()==t['instrument_type']]
                    if len(match)!=1:raise ValueError('Ambiguous hedge parent')
                    return match[0]
                while t['trade_origin'] in ('re_entry','re_execute'):
                    if t['mapping_id'] in seen:raise ValueError('Cycle in reference trade links')
                    seen.add(t['mapping_id'])
                    t=by_id[t['linked_mapping_id']]
                return t['leg_serial_number']
            changes=[]; absent=[]
            for t in remote:
                stream=ticks.get(tokens.get((r.config.symbol,t['expiry'],t['strike'],t['instrument_type'])),[])
                for phase in ('entry','exit'):
                    ts=datetime.fromisoformat(t[phase+'_time'])
                    source=stream if str(ts.date())==day else overnight.get((str(ts.date()),r.config.symbol,t['expiry'],t['strike'],t['instrument_type']),[])
                    a=bisect_left(source,ts,key=lambda x:x[0])
                    b=bisect_right(source,ts,key=lambda x:x[0])
                    px=t[phase+'_price']
                    if not any(round(x[1]*100)==round(px*100) for x in source[a:b]):
                        absent.append(f"{t['instrument_type']} {phase} {ts.time()} {px} ({'other prices' if b>a else 'no tick'})")
            for n,leg in enumerate(r.config.legs,1):
                left=sorted([t for t in local if t.leg_id==leg.id],key=lambda x:(x.hedge,x.entry_time))
                right=sorted([t for t in remote if original(t)==n],key=lambda x:(x['is_hedge_leg'],x['entry_time']))
                if len(left)!=len(right):changes.append(f'{leg.id} count {len(left)} vs {len(right)}')
                for i,(x,y) in enumerate(zip(left,right)):
                    fields=dict(instrument_type=x.right.lower(),strike=x.strike_paise/100,expiry=str(x.expiry),quantity=x.quantity,action=x.side,entry_time=x.entry_time,exit_time=x.exit_time,entry_price=x.entry_paise/100,exit_price=x.exit_paise/100,pnl_gross=x.gross_paise/100,exit_reason=x.reason)
                    fields.update(is_hedge_leg=x.hedge,trade_origin='re_entry' if x.cycle else 're_execute' if x.reexecution else 'original')
                    changes.extend(f'{leg.id} #{i+1} {k} {v} vs {y[k]}' for k,v in fields.items() if v!=y[k])
            if any(original(t) not in range(1,len(r.config.legs)+1) for t in remote):changes.append('Additional reference legs')
            status='incomplete' if session.net_paise is None else 'different' if changes else 'exact' if local else 'no trades'
            rows.append([name,day,status,len(local),len(remote),sum(t.gross_paise for t in local)/100 if session.net_paise is not None else '',round(sum(t['pnl_gross'] for t in remote),2),' | '.join(filter(None,[session.detail,*changes])),' | '.join(absent)])
        del master,ticks
    with (root/'comparison.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['Portfolio','Date','Result','Local trades','Reference trades','Local gross INR','Reference gross INR','Differences','Reference fills absent from local ticks'])
        w.writerows(rows)
    print(ref['run_id'],'Exact',sum(r[2]=='exact' for r in rows),'of',len(rows),'rows with absent ticks',sum(bool(r[-1]) for r in rows))
if __name__=='__main__':compare(Path(__file__).resolve().parent/'evidence'/(sys.argv[1] if len(sys.argv)>1 else 'tick'))
