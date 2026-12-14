"""Daily gross MTM across strategy tags and simulator accounts, in integer paise."""
from datetime import datetime
from bisect import bisect_left
from itertools import groupby
from heapq import merge

def breach(limit,peak,mtm):
    if limit.loss_paise and mtm<=-limit.loss_paise:return 'sl'
    if limit.profit_paise and mtm>=limit.profit_paise:return 'target'
    if limit.lock_at and peak>=limit.lock_at:
        steps=(peak-limit.lock_at)//limit.every if limit.every else 0
        if mtm<=limit.lock_profit+steps*limit.trail_by:return 'lock'
    return None

def updates(i,t,series):
    start=datetime.fromisoformat(t['entry_time'])
    end=datetime.fromisoformat(t['exit_time'])
    source=datetime.fromisoformat(t.get('entry_quote_time') or t['entry_time'])
    mark=round(t['entry_price']*100)
    if source<start:
        idx=bisect_left(series,source,key=lambda r:r[0])
        while idx<len(series) and series[idx][0]==source:
            mark=round(series[idx][1]*100)
            idx+=1
    yield start,i,0,mark
    for j in range(bisect_left(series,start,key=lambda r:r[0]),len(series)):
        ts,px,*_=series[j]
        if ts>=end:break
        yield ts,i,1,round(px*100)
    yield end,i,2,round(t['exit_price']*100)

def apply_limits(jobs,results,master,ticks):
    """One evaluation per recorded second. A user exit takes priority over a tag exit."""
    scopes={}
    for job in jobs:
        for key in job['limits']:
            scopes.setdefault(key,[]).append(job['new_portfolio_id'])
    contracts={(r.exchange,r.name,str(r.expiry),r.strike,r.instrument_type.lower()):
               (r.instrument_token,round(getattr(r,'tick_size',.05)*100))
               for r in master[master.instrument_type.isin(['CE','PE'])].itertuples()}
    legs=[]
    streams=[]
    def incomplete(pid,why):
        results[pid].update(trades=[],audit=dict(status='unavailable',contract=why))
    for job in jobs:
        if not job['limits']:continue
        pid=job['new_portfolio_id']
        spec=job['overrides']
        for t in results[pid]['trades']:
            key=(spec['exchange'].upper(),spec['exchange_symbol'],t['expiry'],t['strike'],t['instrument_type'])
            token,step=contracts.get(key,(None,0))
            if token not in ticks or not len(ticks[token]) or step<=0:
                incomplete(pid,'Missing group quote stream')
                break
            streams.append(updates(len(legs),t,ticks[token]))
            legs.append((job,pid,t,step,t['quantity']*(1 if t['action']=='buy' else -1)))
    valid={'ok','filtered','no breakout','gap not reached'}
    for scope in sorted(scopes,key=len):
        names=scopes[scope]
        if any(results[n]['audit']['status'] not in valid for n in names):
            for n in names:incomplete(n,'Incomplete group data for '+' / '.join(scope))
    last={}
    realized=dict.fromkeys(scopes,0)
    peak=dict.fromkeys(scopes,0)
    stopped=set()
    policies={scope:r for j in jobs for scope,r in j['limits'].items()}
    for stamp,group in groupby(merge(*streams),key=lambda row:row[0]):
        for _,i,event,price in group:
            job,pid,t,step,qty=legs[i]
            if pid in stopped or results[pid]['audit']['status'] not in valid:continue
            if event==2:
                last.pop(i,None)
                for key in job['limits']:realized[key]+=round(t['pnl_gross']*100)
            elif event==0:
                source=datetime.fromisoformat(t.get('entry_quote_time') or t['entry_time'])
                if source>stamp:raise ValueError('Entry quote is later than its execution')
                last[i]=(price,source)
            else:last[i]=(price,stamp)
        for key in sorted(scopes,key=len):
            ids=scopes[key]
            if all(n in stopped for n in ids):continue
            active=[i for i in last if legs[i][1] in ids]
            mtm=realized[key]+sum((last[i][0]-round(legs[i][2]['entry_price']*100))*legs[i][4] for i in active)
            peak[key]=max(peak[key],mtm)
            reason=breach(policies[key],peak[key],mtm)
            if not reason:continue
            for i in active:
                job,pid,t,step,qty=legs[i]
                px,source=last.pop(i)
                spec=job['overrides']
                bps=spec.get('slippage_bps',0)
                cost=(px*bps+step*10000-1)//(step*10000) if bps else spec.get('slippage_ticks',0)
                price=max(step,px+(-1 if qty>0 else 1)*cost*step) if cost else px
                pnl=(price-round(t['entry_price']*100))*qty
                t.update(exit_time=str(stamp),exit_quote_time=str(source),exit_price=price/100,
                         pnl_gross=pnl/100,exit_reason=key[0]+'_'+reason)
                for group_key in job['limits']:realized[group_key]+=pnl
            for pid in ids:
                row=results[pid]
                row['trades']=[t for t in row['trades'] if datetime.fromisoformat(t['entry_time'])<=stamp]
                stopped.add(pid)
            if len(stopped)==len(jobs):return
