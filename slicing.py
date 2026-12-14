"""Time-sliced market entries and scheduled square-offs using actual LTP observations."""
from datetime import datetime,timedelta
from bisect import bisect_left
from collections import defaultdict
from math import isfinite

def validate(spec):
    config=spec.get('order_slicing',{})
    if config.get('type','not_reqd')=='not_reqd':return
    if config['type']!='time_sliced':raise ValueError('Only time-sliced market orders are available')
    count=config['lots_per_order']
    delay=config['wait_in_seconds']
    if not isinstance(count,int) or count<1 or not isfinite(delay) or delay<=0:
        raise ValueError('Set positive lots per order and a positive delay')
    if spec.get('combined_sl_type','none')!='none' or spec.get('combined_target_type','none')!='none' or any(spec.get(k) for k in ('leg_range_breakout','combined_target_lock_trail','all_ce_legs_pnl_cap','all_pe_legs_pnl_cap','dynamic_hedge_settings')) or spec.get('premium_comparison_monitoring',{}).get('active') or spec.get('combined_wait_and_trade',{}).get('value'):
        raise ValueError('Time slicing supports scheduled market exits only. Remove portfolio risk, leg ranges and hedges.')
    for leg in spec['legs']:
        if leg.get('sl_type','none')!='none' or leg.get('target_type','none')!='none' or leg.get('target_lock_trail') or leg.get('wait_and_trade',{}).get('value') or leg.get('is_dynamic_hedge_required'):
            raise ValueError('Time slicing supports scheduled legs without wait, stops, targets or hedges')

def simulate_sliced(prepared,spec):
    validate(spec)
    (states,events),audit=prepared
    sched=spec['order_slicing']
    series=defaultdict(list)
    for ts,i,_,p in events:series[i].append((ts,p))
    day=events[0][0].date().isoformat()
    end=datetime.fromisoformat(day+' '+spec['sqoff_time'])
    cutoff=spec.get('end_time')
    last_entry=datetime.fromisoformat(day+' '+cutoff) if cutoff and cutoff!='00:00:00' else end
    trades=[]
    for i,(s,leg) in enumerate(zip(states,spec['legs'])):
        stream=series[i]
        size=s['qty']//s['leg']['lots']
        lots=min(leg['lots'],spec.get('max_lots') or leg['lots'])
        total=size*lots
        orders=[]
        start=datetime.fromisoformat(audit[str(i)]['decision'])
        if start>last_entry:continue
        for phase,anchor in [('entry',start),('exit',end)]:
            chunk=sched['lots_per_order'] if phase=='entry' or spec.get('exit_settings',{}).get('slice_exit_orders') else lots
            for j,offset in enumerate(range(0,lots,chunk)):
                desired=anchor+timedelta(seconds=j*sched['wait_in_seconds'])
                pos=bisect_left(stream,(desired,))
                if pos==len(stream) or (phase=='entry' and (stream[pos][0]>last_entry or stream[pos][0]>=end)):
                    return [],dict(status='unavailable',contract=f'{phase} slice at {desired.time()}')
                ts,p=stream[pos]
                qty=size*min(chunk,lots-offset)
                orders.append(dict(time=str(ts),price=p/100,quantity=qty,phase=phase))
        def value(phase):
            return sum(round(x['price']*100)*x['quantity'] for x in orders if x['phase']==phase)
        gross=(value('exit')-value('entry'))*(1 if leg['action']=='buy' else -1)
        trades.append(dict(date=day,instrument_type=leg['instrument_type'],strike=s['strike'],expiry=s['expiry'],
            action=leg['action'],quantity=total,entry_time=max(x['time'] for x in orders if x['phase']=='entry'),
            entry_price=round(value('entry')/(100*total),2),exit_time=orders[-1]['time'],exit_price=round(value('exit')/(100*total),2),
            exit_reason='sq_off_portfolio_eod',pnl_gross=gross/100,orders=orders,orders_count=len(orders)))
        if spec.get('record_ids'):trades[-1].update(leg_index=i,cycle=0,lot_size=size)
    return trades,audit
