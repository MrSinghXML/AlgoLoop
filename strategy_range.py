"""Historical sampling of static and rolling option baskets, using paise and exchange time."""
from collections import deque
from bisect import bisect_right,bisect_left
from datetime import timedelta,datetime

def asof(seq,ts):
    i=bisect_right(seq,ts,key=lambda x:x[0])-1
    if i<0 or seq[i][0].date()!=ts.date() or seq[i][1]<=0:return None
    return round(seq[i][1]*100)

def nearest(strikes,px):
    i=bisect_left(strikes,px)
    return i-1 if i and (i==len(strikes) or px-strikes[i-1]<strikes[i]-px) else i

def premium_trigger(samples,rule,cutoff,interval):
    window=deque()
    highs,lows=deque(),deque()
    total=0
    basis=rule['based_on']
    val=rule['breakout_value']
    for stamp,price in samples:
        if interval:
            while window and window[0][0]<stamp-interval:
                item=window.popleft()
                total-=item[1]
                if highs[0]==item:highs.popleft()
                if lows[0]==item:lows.popleft()
        if window and (cutoff is None or stamp>cutoff):
            reference={'start':window[0][1],'high':highs[0][1],'low':lows[0][1],'average':total/len(window)}[basis]
            change=val['value']*(reference/100 if val.get('is_percent') else 100)
            if change and (price-reference-change)*change>=0:return stamp
        if cutoff is None or stamp<=cutoff:
            item=stamp,price
            while highs and highs[-1][1]<=price:highs.pop()
            while lows and lows[-1][1]>=price:lows.pop()
            highs.append(item)
            lows.append(item)
            window.append(item)
            total+=price
    return None

def trigger(start,end,rule,spot,chain,listed,ticks):
    shape=rule['strategy_for_breakout']
    kind=rule['underlying']
    if kind=='future':
        front=next((r for r in listed[listed.instrument_type.eq('FUT')].sort_values('expiry').itertuples() if r.expiry>=start.date()),None)
        if not front or not ticks.get(front.instrument_token):raise ValueError('Missing front future for strategy breakout')
        spot=ticks[front.instrument_token]
    strikes=sorted({round(v*100) for v in chain.strike})
    rows={(round(r.strike*100),r.instrument_type):ticks.get(r.instrument_token,[]) for r in chain.itertuples()}
    side,pattern=shape.split('_')
    signs={'long':1,'short':-1}
    parts={'call':[(0,'CE')],'put':[(0,'PE')],'straddle':[(0,'CE'),(0,'PE')],'strangle':[(1,'CE'),(-1,'PE')]}[pattern]
    def samples():
        anchor=None
        stamp=start
        while stamp<end:
            t=stamp
            stamp+=timedelta(seconds=5)
            px=asof(spot,t)
            if px is None:continue
            idx=nearest(strikes,px)
            if kind=='implied':
                atm=strikes[idx]
                ce=asof(rows.get((atm,'CE'),[]),t)
                pe=asof(rows.get((atm,'PE'),[]),t)
                if ce is None or pe is None:continue
                idx=nearest(strikes,atm+ce-pe)
            if anchor is None:anchor=idx
            if rule['monitoring']=='static':idx=anchor
            value=0
            for n,right in parts:
                if idx+n<0 or idx+n>=len(strikes):break
                mark=asof(rows.get((strikes[idx+n],right),[]),t)
                if mark is None:break
                value+=mark
            else:yield t,value*signs[side]
    mins=rule.get('breakout_minutes',0)
    cutoff=None if mins or not rule.get('range_end_time') else datetime.fromisoformat(str(start.date())+' '+rule['range_end_time'])
    data=iter(samples())
    first=next(data,None)
    if first is None or first[0]!=start:raise ValueError('No complete strategy reference at start')
    from itertools import chain as concat
    hit=premium_trigger(concat([first],data),rule,cutoff,timedelta(minutes=mins))
    return hit+timedelta(seconds=1) if hit and hit+timedelta(seconds=1)<=end else None
