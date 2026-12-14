"""Signed Black-Scholes Greeks and strike search at the decision second."""
from math import log,exp,sqrt,erfc,pi
from datetime import datetime,date

def greeks(s,k,years,rate,dividend,price,call):
    if min(s,k,years,price)<=0:return None
    f=s*exp(-dividend*years)
    b=k*exp(-rate*years)
    sign=1 if call else -1
    if not max(0,sign*(f-b))<price<(f if call else b):return None
    def cdf(x):return erfc(-x/sqrt(2))/2
    def terms(v):
        z=v*sqrt(years)
        d=log(f/b)/z+z/2
        return d,sign*cdf(sign*d),sign*cdf(sign*(d-z))
    lo,hi=1e-8,10.
    d,n1,n2=terms(hi)
    if f*n1-b*n2<price:return None
    for _ in range(54):
        vol=(lo+hi)/2
        d,n1,n2=terms(vol)
        if f*n1-b*n2<price:lo=vol
        else:hi=vol
    density=exp(-d*d/2)/sqrt(2*pi)
    return dict(delta=n1*f/s,iv=vol,theta=(-f*density*vol/(2*sqrt(years))+dividend*f*n1-rate*b*n2)/365,
        gamma=exp(-dividend*years)*density/(s*vol*sqrt(years)),vega=f*density*sqrt(years)/100)

def choose(chain,ticks,at,strikes,atm,side,price,stamp,exp_day,sel,rate,dividend):
    tokens={(r.strike,r.instrument_type.lower()):r.instrument_token for r in chain.itertuples()}
    def premium(index,right):
        series=ticks.get(tokens.get((strikes[index],right)),[])
        j=at(series,stamp)
        if j<0 or series[j][0].date()!=stamp.date() or series[j][1]<=0:return None
        return series[j][1]
    typ=sel['value_type']
    sign=1 if side=='ce' else -1
    target=sel.get('value_target')
    if typ in ('nearest_straddle_premium','width'):
        a,b=premium(atm,'ce'),premium(atm,'pe')
        if not a or not b:return None
        if typ=='width':
            x=strikes[atm]+target*(a+b)
            return min(range(len(strikes)),key=lambda j:(abs(x-strikes[j]),-j))
        target=(a+b)*target/100
    depth=sel.get('max_depth',len(strikes))
    direction=sel.get('depth_side','both')
    match=sel.get('match_condition','any')
    years=(datetime.fromisoformat(str(exp_day)+' 15:30:00')-stamp).total_seconds()/(365*86400)
    candidates=[]
    for i,k in enumerate(strikes):
        offset=sign*(i-atm)
        if abs(offset)>depth or direction=='itm' and offset>=0 or direction=='otm' and offset<=0:continue
        px=premium(i,side)
        if px is None:continue
        value=px
        if typ in ('delta','nearest_delta','theta','iv'):
            g=greeks(price,k,years,rate,dividend,px,side=='ce')
            if not g:continue
            value=g[typ.removeprefix('nearest_')]
        if target is None:
            if not sel['value_min']<=value<=sel['value_max']:continue
            err=0
        else:
            if match=='above_equal' and value<target or match=='below_equal' and value>target:continue
            if match=='gt' and value<=target or match=='lt' and value>=target:continue
            err=abs(value-target)
            if sel.get('tolerance') is not None and err>sel['tolerance']:continue
        candidates.append((err,abs(offset),abs(k-price),i))
    return min(candidates)[-1] if candidates else None
