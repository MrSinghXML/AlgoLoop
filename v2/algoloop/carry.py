"""Historical NRML replay. Join daily token masters by full contract identity."""
from datetime import date,datetime,timedelta
from pathlib import Path
from .data import sha,Gap,TICKS
from engine import prepare,simulate,load

def sessions(start,expiry,rule,end):
    if rule['mode']=='positional':
        if (expiry-start).days!=rule['start_day']:return []
        last=expiry-timedelta(days=rule['sqoff_day'])
        if last.weekday()>4:raise Gap('SqOff falls on a weekend. No holiday adjustment was chosen.')
    else:
        last=start
        for _ in range(rule['gap_day']):
            last+=timedelta(days=1)
            while last.weekday()>4:last+=timedelta(days=1)
    if last>end:return []
    if last>expiry:raise Gap('Holding period extends beyond the first expiry. Rollover required.')
    return [start+timedelta(days=i) for i in range(1,(last-start).days+1) if (start.weekday()+i)%7<5]

def extend(feed,spec,df,ticks,current,final):
    (states,events),audit=feed
    close=datetime.fromisoformat(str(current)+' '+(spec['sqoff_time'] if final else '15:30:00'))
    begin=close.replace(hour=9,minute=15,second=0)
    contracts=df[df.exchange.eq(spec['exchange'].upper())&df.name.eq(spec['exchange_symbol'])]
    for i,state in enumerate(states):
        leg=spec['legs'][i]
        if leg.get('day_from_start'):
            scheduled=date.fromisoformat(audit['spot_time'][:10])+timedelta(days=leg['day_from_start'])
            if current<scheduled:continue
            if current==scheduled:
                when=datetime.fromisoformat(f"{current} {leg['start_time']}")
                if when>=close:raise Gap(f'Leg {i+1} start must precede square-off')
                fresh=dict(leg,is_idle=False)
                for k in ('start_time','day_from_start','event_idle'):fresh.pop(k,None)
                params=dict(spec,legs=[fresh],start_time=leg['start_time'],sqoff_time=str(close.time()),dte_selection=[])
                for key in ('underlying_gap_conditions','run_on_days','end_time'):params.pop(key,None)
                resolved,details=prepare(str(current),params,df,ticks)
                if not resolved:raise Gap(str(details.get('contract','Cannot select scheduled leg')))
                item=resolved[0][0]
                states[i]=dict(item,leg=leg,scheduled_cutoff=close)
                audit[str(i)]=details['0']
                events.extend((t,i,j,px) for t,_,j,px in resolved[1])
                continue
        matches=contracts[contracts.instrument_type.eq(state['leg']['instrument_type'].upper())&
            contracts.strike.eq(state['strike'])&contracts.expiry.astype(str).eq(state['expiry'])]
        if len(matches)!=1:raise Gap(f'{current} leg {i+1} contract not listed')
        row,=matches.itertuples()
        if int(row.lot_size)!=state['lot_size']:raise Gap(f'{current} lot size changed for an open contract')
        quotes=[(t,i,j,round(px*100)) for j,(t,px,*_) in enumerate(ticks.get(row.instrument_token,())) if begin<=t<=close]
        if not quotes:raise Gap(f'{current} missing ticks for {row.tradingsymbol}')
        if any(a[0]>b[0] for a,b in zip(quotes,quotes[1:])):raise Gap(f'{current} unordered tick stream')
        events.extend(quotes)
        audit[str(i)]['last']=str(quotes[-1][0])

def replay_carry(day,jobs):
    out={}
    pending={}
    start=date.fromisoformat(day)
    master,ticks=load(day)
    def skip(key,reason,status='filtered'):
        out[key]=dict(trades=[],audit=dict(status=status,contract=reason))
    for job in jobs:
        key=job['new_portfolio_id']
        s=job['overrides']
        try:
            legs=[dict(l,event_idle=True) if l.get('day_from_start') else l for l in s['legs']]
            raw,info=prepare(day,dict(s,legs=legs,sqoff_time='15:30:00'),master,ticks)
            if not raw:
                out[key]=dict(trades=[],audit=info)
                continue
            expiry=min(date.fromisoformat(x['expiry']) for x in raw[0] if x.get('expiry'))
            dates=sessions(start,expiry,s['carry'],date.fromisoformat(s['last_test_day']))
            if not dates:
                skip(key,'Outside holding window')
                continue
            if any(l.get('day_from_start') and start+timedelta(days=l['day_from_start']) not in dates for l in legs):
                raise Gap('Scheduled leg lies outside holding sessions')
            pending[key]=(s,(raw,info),dates)
        except ValueError as err:skip(key,str(err),'unavailable')
    del master,ticks
    hashes=[]
    for current in sorted({d for _,_,days in pending.values() for d in days}):
        keys=[k for k,(_,_,dates) in pending.items() if current in dates]
        if not keys:continue
        path=TICKS/f'{current}_tick_data.zip'
        if not path.is_file():
            for k in keys:
                skip(k,f'Missing session {current}. No automatic holiday assumption.','unavailable')
                pending.pop(k)
            continue
        hashes.append(sha(path))
        df,ticks=load(str(current))
        for k in keys:
            spec,feed,dates=pending[k]
            try:extend(feed,spec,df,ticks,current,current==dates[-1])
            except ValueError as err:
                skip(k,str(err),'unavailable')
                pending.pop(k)
        del df,ticks
    for key,(s,feed,dates) in pending.items():
        feed[0][1].sort()
        try:
            trades,audit=simulate(feed,dict(s,carry_exit=str(dates[-1])))
            out[key]=dict(trades=trades,audit=audit)
        except ValueError as err:skip(key,str(err),'unavailable')
    return out,''.join(hashes)
