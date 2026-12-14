"""Portfolio entry rules evaluated on observable ticks, using integer paise."""
from datetime import timedelta
from strategy_range import nearest,asof

def adjusted(base,settings):
    multiple=round(settings.get('execution_rounding',0)*100)
    if multiple:
        magnitude=(2*abs(base)+multiple)//(2*multiple)*multiple
        base=-magnitude if base<0 else magnitude
    change=settings.get('execution_adjust_price',{})
    return base+round(change.get('value',0)*(base/100 if change.get('is_percent') else 100))

def first_match(stream,mode,target,reference):
    old=None
    for ts,px,mark in stream:
        if mark is None:continue
        if mode=='combined_premium':
            hit=mark<=target
        elif mode=='rolling_straddle_breakout':
            hit=mark>=target if target>reference else mark<=target
        else:
            hit=old is not None and (old<target<=mark or old>target>=mark)
        if hit:return ts,px
        old=mark
    return None

def resolve(start,end,spec,spot,chain,ticks,strikes):
    mode=spec['order_execution_mode']
    basis=spec.get('execution_based_on','none')
    grid=[round(k*100) for k in strikes]
    legs=spec['legs']
    if mode=='rolling_straddle_breakout':
        parts=[('CE',0,1),('PE',0,1)]
    elif mode=='underlying_level':
        parts=[]
    else:
        parts=[(leg['instrument_type'].upper(),leg['strike_selection']['atm_offset'],
                (1 if leg['action']=='buy' else -1)*leg['lots']) for leg in legs]
    rows={(round(r.strike*100),r.instrument_type):ticks.get(r.instrument_token,[]) for r in chain.itertuples()}
    def value(ts,price):
        if not parts:return price
        idx=nearest(grid,price)
        net=0
        for right,offset,weight in parts:
            if not 0<=idx+offset<len(grid):return None
            seq=rows.get((grid[idx+offset],right),[])
            price=asof(seq,ts)
            if price is None:return None
            net+=price*weight
        return net
    opening=start.replace(hour=9,minute=15,second=0)
    reference=0
    ready=start
    if basis=='none':
        target=round(spec['entry_target_value']*100)
    else:
        origin=opening if basis=='day_open' else start
        match=next(((t,v) for t,p,*_ in spot if origin<=t<=end and t<origin+timedelta(minutes=1)
                   and (v:=value(t,round(p*100))) is not None),None)
        if match is None:raise ValueError('No complete price for the selected execution reference')
        when,mark=match
        ready=max(start,when)
        reference=mark
        target=adjusted(mark,spec)
    def observations():
        for stamp,price,*_ in spot:
            if stamp<ready:continue
            if stamp>end:return
            yield stamp,price,value(stamp,round(price*100))
    return first_match(observations(),mode,target,reference)
