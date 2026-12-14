"""AlgoLoop historical LTP replay. All amounts in integer paise internally."""
from datetime import datetime, date, timedelta
from pathlib import Path
from itertools import groupby
from concurrent.futures import ProcessPoolExecutor
import json, argparse
from bisect import bisect_right, bisect_left
from datafeed import load
from strike_values import choose
from hedges import fixed_strike,premium_candidates,pair_candidates
import heapq

ROOT = Path(__file__).parent
EXPIRIES=('current_week','next_week','next_next_week','current_month','next_month','next_next_month')
WEEKDAYS=('monday','tuesday','wednesday','thursday','friday')

def quote_index(series,ts):
    """Use only the first print at the decision time, else the latest earlier one."""
    i=bisect_left(series,ts,key=lambda x:x[0])
    return i if i<len(series) and series[i][0]==ts else i-1

def cadence(ts, start, kind, value):
    """First eligible clock at or after a timestamp, with minute bars anchored at 09:15."""
    if kind=='realtime':return ts
    anchor=start.replace(hour=9,minute=15,second=0) if kind=='minute_close' else start
    span=timedelta(seconds=value*(60 if kind=='minute_close' else 1))
    if not span:raise ValueError('A monitoring cadence must be positive')
    n,rem=divmod(ts-anchor,span)
    return anchor+(n+int(bool(rem)))*span

def range_samples(stream,cutoff,end,minutes):
    if not minutes:
        for ts,px,*_ in stream:
            if ts>end:break
            if ts>=cutoff:yield ts,px
        return
    check=cadence(cutoff,cutoff,'minute_close',minutes)
    while check<=end:
        j=bisect_right(stream,check,key=lambda x:x[0])-1
        if j>=0 and stream[j][0]>=cutoff:yield check,stream[j][1]
        check+=timedelta(minutes=minutes)

def prepare(day, spec, instruments, ticks):
    symbol = spec['exchange_symbol']
    start, end = [datetime.fromisoformat(day+' '+spec[k]) for k in ('start_time','sqoff_time')]
    if spec.get('run_on_days') and (start.weekday()>=5 or WEEKDAYS[start.weekday()] not in spec['run_on_days']):
        return [],{'status':'filtered'}
    exchange=spec.get('exchange','bfo' if symbol in ('SENSEX','BANKEX') else 'nfo').upper()
    listed=instruments[instruments.exchange.eq(exchange)&instruments.name.eq(symbol)]
    options=listed[listed.instrument_type.isin(['CE','PE'])]
    if options.empty:return [],dict(status='unavailable',contract=f'{exchange} {symbol} has no listed options')
    weeks=sorted(x for x in options.expiry.unique() if str(x)>=day)
    months=sorted(x for x in listed[listed.instrument_type.eq('FUT')].expiry.unique() if str(x)>=day)
    resolved={}
    for leg in spec['legs']:
        key=leg['expiry_type']
        if key=='default':
            pinned=spec.get('default_expiry')
            if not pinned:return [],dict(status='unavailable',contract='No default expiry date')
            if day>pinned:return [],dict(status='filtered',contract='Default contract expired')
            chosen=next((e for e in weeks if str(e)==pinned),None)
            if chosen is None:return [],dict(status='unavailable',contract=symbol+' expiry '+pinned+' not listed')
            resolved[key]=chosen
            continue
        j=EXPIRIES.index(key)
        pool=weeks if j<3 else months
        if len(pool)<=j%3 or pool[j%3] not in weeks:return [],dict(status='unavailable',contract=symbol+' '+key)
        resolved[key]=pool[j%3]
    default_key=spec['legs'][0]['expiry_type']
    expiry=resolved[default_key]
    if spec.get('dte_selection') and (date.fromisoformat(str(expiry))-start.date()).days not in spec['dte_selection']:
        return [], {'status':'filtered'}
    chain = options[options.expiry==expiry]
    spot_name={'NIFTY':'NIFTY 50','SENSEX':'SENSEX','BANKNIFTY':'NIFTY BANK','FINNIFTY':'NIFTY FIN SERVICE','MIDCPNIFTY':'NIFTY MID SELECT'}.get(symbol,symbol)
    cash_exchange='BSE' if exchange=='BFO' else 'NSE'
    tokens=instruments[(instruments.tradingsymbol==spot_name)&instruments.exchange.eq(cash_exchange)].instrument_token.tolist()
    if not tokens or not ticks.get(tokens[0]):return [],dict(status='unavailable',contract=symbol+' spot')
    spot=ticks[tokens[0]]
    cash_spot=spot
    gap_pct=None
    if bounds:=spec.get('underlying_gap_conditions'):
        previous=spec.get('previous_close_paise')
        if not previous:return [],dict(status='unavailable',contract=spec.get('gap_error','Missing previous session closing print'))
        opening=start.replace(hour=9,minute=15,second=0)
        value=next((round(p*100) for t,p,*_ in spot if opening<=t<=start and t<opening+timedelta(minutes=1)),None)
        if not value:return [],dict(status='unavailable',contract='Missing 09:15 opening print')
        gap_pct=(value-previous)*100/previous
        if ((bounds.get('min_gap_up') and gap_pct<bounds['min_gap_up']) or
            (bounds.get('min_gap_down') and gap_pct>-bounds['min_gap_down']) or
            (bounds.get('max_gap_up') and gap_pct>bounds['max_gap_up']) or
            (bounds.get('max_gap_down') and gap_pct<-bounds['max_gap_down'])):
            return [],dict(status='filtered',opening_gap_pct=gap_pct,contract='Outside opening gap bounds')
    if spec.get('underlying_type')=='future':
        fut=listed[listed.instrument_type.eq('FUT')].sort_values('expiry')
        front=next((r for r in fut.itertuples() if str(r.expiry)>=day),None)
        if front is None or not ticks.get(front.instrument_token):
            return [],dict(status='unavailable',contract=symbol+' front future')
        spot=ticks[front.instrument_token]
    first=next((x[:2] for x in spot if start<=x[0]<=end),None)
    if not first:return [],dict(status='unavailable',contract='missing underlying at entry')
    stamp,price=first
    strategy_rule=spec.get('strategy_range_breakout')
    if strategy_rule:
        from strategy_range import trigger,asof
        last=spec.get('end_time')
        until=min(end,datetime.fromisoformat(day+' '+last)) if last and last!='00:00:00' else end
        stamp=trigger(start,until,strategy_rule,cash_spot,chain,listed,ticks)
        if stamp is None:return [],dict(status='no breakout')
        actual=asof(spot,stamp)
        if actual is None:return [],dict(status='unavailable',contract='No underlying at breakout')
        price=actual/100
    if spec.get('hedge_decision'):
        at=bisect_right(spot,start,key=lambda x:x[0])-1
        if at<0:return [],dict(status='unavailable',contract='Missing spot at hedge decision')
        stamp,price=start,spot[at][1]
    rb=spec.get('underlying_range_breakout')
    decisions={}
    directional=rb and rb.get('entry_at','').endswith('_on_low')
    if rb:
        cutoff=datetime.fromisoformat(day+' '+rb['range_end_time'])
        window=[p for t,p,*_ in spot if start<=t<cutoff]
        if not window:return [],dict(status='unavailable',contract='spot range')
        top,bottom=max(window),min(window)
        adj=rb.get('buffer',{})
        margin=adj.get('value',0)
        hi=top+margin*(top/100 if adj.get('is_percent') else 1)
        lo=bottom-margin*(bottom/100 if adj.get('is_percent') else 1)
        direction=rb.get('entry_at','any')
        for t,p in range_samples(spot,cutoff,end,rb.get('monitoring_minutes',0)):
            if not ((direction!='range_low' and p>hi) or (direction!='range_high' and p<lo)):continue
            if not decisions:stamp,price=t,p
            if not directional:break
            right='ce' if (p>hi)==direction.startswith('ce') else 'pe'
            decisions.setdefault(right,(t,p))
            if len(decisions)==2 or rb.get('one_side_entry_only'):break
        else:
            if not decisions:return [],dict(status='no breakout')
    if stamp.date()!=start.date() or stamp>end:
        raise ValueError('spot outside session')
    custom=round(spec.get('strike_step',0)*100)
    def ladder(rows):
        listed=sorted(rows.strike.unique())
        if not custom:return listed
        # Preserve holes. A missing contract must not shift the next relative strike.
        lo=round(listed[0]*100)//custom
        hi=(round(listed[-1]*100)+custom-1)//custom
        if hi-lo>100000:raise ValueError('Strike Step too small for this chain')
        return [i*custom/100 for i in range(lo,hi+1)]
    strikes=ladder(chain)
    if spec.get('order_execution_mode','start_time')!='start_time':
        from entry_modes import resolve
        last=spec.get('end_time')
        until=min(end,datetime.fromisoformat(day+' '+last)) if last and last!='00:00:00' else end
        entry=resolve(start,until,spec,spot,chain,ticks,strikes)
        if entry is None:return [],dict(status='no breakout')
        stamp,price=entry
    gap=spec.get('premium_gap',{})
    rolling_gap=gap.get('value',0)>0 and len(spec['legs'])>=2 and all(l['strike_selection']['method']=='relative' and l['expiry_type']==default_key for l in spec['legs'][:2])
    if rolling_gap:
        streams={(r.strike,r.instrument_type.lower()):ticks.get(r.instrument_token,[]) for r in chain.itertuples()}
        for ts,px,*_ in spot:
            if ts<stamp:continue
            if ts>end:break
            idx=bisect_left(strikes,px)
            if idx==len(strikes) or idx>0 and px-strikes[idx-1]<strikes[idx]-px:idx-=1
            quotes=[]
            for leg in spec['legs'][:2]:
                j=idx+leg['strike_selection']['atm_offset']
                if not 0<=j<len(strikes):break
                series=streams.get((strikes[j],leg['instrument_type']),[])
                at=quote_index(series,ts)
                if at<0:break
                quotes.append(round(series[at][1]*100))
            if len(quotes)==2 and abs(quotes[0]-quotes[1])<=gap['value']*(min(quotes)/100 if gap.get('is_percent') else 100):
                stamp,price=ts,px
                break
        else:return [],dict(status='gap not reached')
    atm = min(range(len(strikes)), key=lambda i:(abs(strikes[i]-price),-i))
    if spec.get('underlying_type')=='synthetic':
        opening=next((x[1] for x in spot if x[0].date()==start.date() and x[0]<=stamp),None)
        if opening is None:return [],dict(status='unavailable',contract='opening spot')
        k=min(strikes,key=lambda x:(abs(x-opening),-x))
        pair={}
        for r in chain[chain.strike==k].itertuples():
            stream=ticks.get(r.instrument_token,[])
            j=quote_index(stream,stamp)
            if j>=0 and stream[j][0].date()==start.date():pair[r.instrument_type]=stream[j][1]
        if not all(pair.get(x) for x in ['CE','PE']):return [],dict(status='unavailable',contract='implied ATM pair')
        price=k+pair['CE']-pair['PE']
        atm=min(range(len(strikes)),key=lambda j:(abs(strikes[j]-price),-j))
    states, events, trades = [], [], []
    audit = dict(status='ok',spot=price,spot_time=str(stamp),expiry=str(expiry))
    if gap_pct is not None:audit['opening_gap_pct']=gap_pct
    if rolling_gap:audit['gap_met']=True
    legs=list(spec['legs'])
    hedge=spec.get('dynamic_hedge_settings',{})
    candidates={}
    children={}
    sliced=spec.get('order_slicing',{}).get('type','not_reqd')!='not_reqd'
    stream_end=start.replace(hour=15,minute=30,second=0) if sliced else end
    chain_expiry=expiry
    for i, leg in enumerate(legs):
        if leg.get('defer_hedge'):
            states.append(dict(phase='idle',leg=leg,base=0,qty=0,direction=1,count=0))
            continue
        exp=resolved[leg['expiry_type']]
        if exp!=chain_expiry:
            chain_expiry=exp
            chain=options[options.expiry==exp]
            strikes=ladder(chain)
            atm=min(range(len(strikes)),key=lambda j:(abs(strikes[j]-price),-j))
        side = leg['instrument_type']
        if strategy_rule and strategy_rule['execute_actions'] not in ('portfolio',side+'_legs',leg['action']+'_legs'):
            states.append(dict(phase='cancelled',leg=leg,base=0,qty=0,direction=1 if leg['action']=='buy' else -1,count=0))
            continue
        begin=stamp
        leg_atm=atm
        basis=price
        if directional:
            if side not in decisions:
                states.append(dict(phase='cancelled',leg=leg,base=0,qty=0,direction=1 if leg['action']=='buy' else -1,count=0))
                continue
            begin,basis=decisions[side]
            leg_atm=min(range(len(strikes)),key=lambda j:(abs(strikes[j]-basis),-j))
        if leg.get('event_idle'):
            states.append(dict(phase='idle',leg=leg,base=0,qty=0,direction=1 if leg['action']=='buy' else -1,count=0))
            continue
        if leg.get('is_idle'):
            if not leg.get('start_time'):raise ValueError('Idle legs require a trigger time')
            when=max(stamp,datetime.fromisoformat(day+' '+leg['start_time']))
            update=next((x for x in spot if when<=x[0]<=end),None)
            if not update:return [],dict(status='unavailable',contract='delayed underlying')
            begin=update[0]
            basis=update[1]
            leg_atm=min(range(len(strikes)),key=lambda j:(abs(strikes[j]-update[1]),-j))
        sel=leg['strike_selection']
        if sel['method']=='value_based':
            index=choose(chain,ticks,quote_index,strikes,leg_atm,side,basis,begin,exp,sel,spec.get('rate_bps',0)/10000,spec.get('dividend_bps',0)/10000)
            if index is None:return [],dict(status='unavailable',contract=f"Leg {i+1} no eligible {sel['value_type']} at {begin}")
        elif sel['method']=='points':
            target=round(strikes[leg_atm]+sel['value'],2)
            if target not in strikes:return [],dict(status='unavailable',contract=str(target))
            index=strikes.index(target)
        else:index = strikes.index(sel['fixed_strike']) if sel['method']=='fixed' else leg_atm + sel['atm_offset']
        if not 0<=index<len(strikes):
            raise ValueError('strike unavailable')
        strike = float(strikes[index])
        if leg.get('is_dynamic_hedge_required'):
            if leg['action']!='sell':raise ValueError('Dynamic hedging requires a sell leg')
            child=dict(instrument_type=side,action='buy',lots=leg['lots'],parent=i,expiry_type=leg['expiry_type'])
            if hedge.get('hedge_type')=='fixed_distance':
                target=fixed_strike(strikes,index,side,hedge)
                if target is None:return [],dict(status='unavailable',contract='Fixed hedge outside the strike ladder')
                child['strike_selection']=dict(method='fixed',fixed_strike=target)
            elif hedge.get('hedge_type')=='premium_based':
                if leg.get('wait_and_trade',{}).get('value'):
                    child['defer_hedge']=True
                else:
                    choices=premium_candidates(chain,strikes,leg_atm,side,hedge,ticks,begin)
                    if not choices:
                        if hedge.get('fail_action')=='stop_portfolio':
                            return [],dict(status='hedge blocked',contract=f'No eligible {side.upper()} hedge at {begin}')
                        child=None
                    else:
                        candidates[i]=((begin,str(exp)),side,choices)
                        children[i]=child
                        for j,k in pair_candidates(candidates,hedge.get('max_ce_pe_spread',{})).items():
                            children[j]['strike_selection']=dict(method='fixed',fixed_strike=k)
            else:raise ValueError('Unsupported hedge basis')
            if child:legs.append(child)
        matches=chain[(chain.strike==strike)&(chain.instrument_type==side.upper())]
        if len(matches)!=1:return [],dict(status='unavailable',contract=f'{strike} {side}')
        row, = matches.itertuples()
        if not ticks.get(row.instrument_token):
            return [],dict(status='unavailable',contract=f'{row.tradingsymbol} is listed but has no tick stream',selection=dict(expiry=str(exp),strike=float(strike),right=side,lot=int(row.lot_size)))
        stream = ticks[row.instrument_token]
        seq = [(t, i, j, round(p*100)) for j,(t,p,*_) in enumerate(stream) if begin<=t<=stream_end]
        if not seq:
            return [],dict(status='unavailable',contract=f'{symbol} {strike:g} {side.upper()} has no ticks from {begin.time()} to {stream_end.time()}')
        if any(a[0]>b[0] for a,b in zip(seq,seq[1:])):
            raise ValueError((day,side,'unordered timestamps'))
        source=seq[0][0]
        if spec.get('entry_quote')=='as_of_start' and seq[0][0]>begin:
            # An intraday mark can seed the scheduled decision. Never backdate a later print.
            previous=next((x for x in reversed(stream[:seq[0][2]]) if start.replace(hour=9,minute=15,second=0)<=x[0]<begin),None)
            if previous:
                source=previous[0]
                seq.insert(0,(begin,i,-1,round(previous[1]*100)))
        audit[str(i)] = dict(side=side,updates=len(seq),seconds=len(set(x[0] for x in seq)),first=str(seq[0][0]),last=str(seq[-1][0]),max_gap=max((int((b[0]-a[0]).total_seconds()) for a,b in zip(seq,seq[1:])),default=0))
        if source!=seq[0][0]:audit[str(i)]['entry_quote_time']=str(source)
        if sliced:audit[str(i)]['decision']=str(begin)
        events.extend(seq)
        states.append(dict(phase='wait',expiry=str(exp),base=seq[0][-1],first_ts=seq[0][0],source_ts=source,direction=1 if leg['action']=='buy' else -1,
            lot_size=int(row.lot_size),qty=int(row.lot_size)*leg['lots'],strike=strike,leg=leg,count=0,
            tick_size=round(getattr(row,'tick_size',.05)*100),step=custom/100 or min((float(b-a) for a,b in zip(strikes,strikes[1:])),default=0)))
    if directional and not events:return [],dict(status='no breakout')
    if budget:=spec.get('qty_by_exposure'):
        if any(x['phase']!='wait' for x in states):raise ValueError('Exposure sizing requires simultaneous legs')
        decision=max(x['first_ts'] for x in states)
        # Synchronize at the last first quote, so earlier legs cannot use a future mark.
        events=[e for e in events if e[0]>=decision]
        for i,x in enumerate(states):
            if x['first_ts']<decision:
                series=ticks[next(r.instrument_token for r in options.itertuples() if str(r.expiry)==x['expiry'] and r.strike==x['strike'] and r.instrument_type.lower()==x['leg']['instrument_type'])]
                j=quote_index(series,decision)
                x.update(base=round(series[j][1]*100),source_ts=series[j][0],first_ts=decision)
                if series[j][0]<decision:events.append((decision,i,-1,x['base']))
                audit[str(i)]['first']=str(decision)
        unit_cost=abs(sum(x['base']*x['qty']*x['direction'] for x in states))
        if not unit_cost:return [],dict(status='unavailable',contract='Zero combined premium for exposure sizing')
        multiple=int(round(budget*100)//unit_cost)
        if not multiple:return [],dict(status='filtered',contract='Exposure below one basket')
        for x in states:
            old=x['leg']['lots']
            lots=min(old*multiple,spec.get('max_lots') or old*multiple)
            x.update(qty=x['qty']//old*lots,leg=dict(x['leg'],lots=lots))
    if any(l.get(k) in ('underlying','strike') for l in legs for k in ('sl_type','target_type')):
        series={}
        for t,px,*_ in spot:
            if t<start:continue
            if t>end:break
            series.setdefault(t,[]).append(round(px*100))
        if not series:return [],dict(status='unavailable',contract='No underlying marks in session')
        states[0]['underlying_marks']=series
    return (states,sorted(events)),audit

def confirmed(s,key,condition,ts,seconds):
    if not condition:
        s.pop(key,None)
        return False
    return not seconds or (ts-s.setdefault(key,ts)).total_seconds()>=seconds

def confirm_stop(state,hit,ts,delay,native):
    if not delay:return hit
    if native and not hit:
        state.pop('sl_since',None)
        return False
    if 'sl_since' not in state:
        if hit:state['sl_since']=ts
        return False
    elapsed=(ts-state['sl_since']).total_seconds()
    if elapsed<delay or native and elapsed==delay:return False
    state.pop('sl_since')
    return hit

def schedule(day,spec,events):
    start=datetime.fromisoformat(day+' '+spec['start_time'])
    end=datetime.fromisoformat(day+' '+spec['sqoff_time'])
    clocks={}
    for key in ('leg_sl','leg_target','leg_trail_sl','leg_trail_target','combined_sl','combined_target','reentry','wait','range'):
        cfg=spec.get(key+'_monitoring',{})
        if key=='range' and spec.get('leg_range_breakout',{}).get('monitoring_minutes'):
            cfg=dict(type='minute_close',value=spec['leg_range_breakout']['monitoring_minutes'])
        if key in ('reentry','wait'):
            settings=spec.get('reentry_settings' if key=='reentry' else 'wait_and_trade_settings',{})
            cfg=dict(type=settings.get('monitoring_type','realtime'),value=settings.get('monitoring_minutes',0))
        if cfg.get('type','realtime')=='realtime':continue
        minutes=cfg['type']=='minute_close'
        anchor=start.replace(hour=9,minute=15,second=0) if minutes else start
        step=timedelta(seconds=cfg['value']*(60 if minutes else 1))
        if step.total_seconds()<=0:raise ValueError('Invalid monitoring interval')
        t=anchor+step
        while t<=end:
            if t>start:clocks.setdefault(t,set()).add(key)
            t+=step
    return clocks

def simulate(prepared,spec,fast=True,market=None):
    payload,audit=prepared
    if not payload:
        return [],audit
    if spec.get('order_slicing',{}).get('type','not_reqd')!='not_reqd':
        from slicing import simulate_sliced
        return simulate_sliced(prepared,spec)
    template,events=payload
    audit=dict(audit)
    if not events:return [],dict(status='unavailable',contract='No active leg')
    observed=spec.get('replay_policy')=='observed_mcp_122'
    native_actions=spec.get('action_policy')=='mtquant_122'
    trades=[]
    legs=[s['leg'] for s in template] if spec.get('qty_by_exposure') else spec['legs']+[s['leg'] for s in template[len(spec['legs']):]]
    states=[dict(s,leg=l,qty=s['qty']//s['leg']['lots']*l['lots'],direction=1 if l['action']=='buy' else -1) for s,l in zip(template,legs)]
    if spec.get('max_lots'):
        for s in states:
            lots=s['leg']['lots']
            s['qty']=s['qty']//lots*min(lots,spec['max_lots'])
    gap=spec.get('premium_gap',{})
    gap_pending=gap.get('value',0)>0 and not audit.get('gap_met')
    if gap_pending and len(states)<2:raise ValueError('Premium gap requires two legs')
    day=events[0][0].date().isoformat()
    expiry=audit['expiry']
    combined=spec.get('combined_sl_type')=='combined_loss' or spec.get('combined_target_type')=='combined_profit'
    lrb=spec.get('leg_range_breakout')
    if lrb:
        cutoff=datetime.fromisoformat(day+' '+lrb['range_end_time'])
        if cutoff.second:cutoff=cutoff.replace(second=0)+timedelta(minutes=1)
        buf=lrb.get('buffer',{})
        def range_margin(bound):return round(buf.get('value',0)*(bound/100 if buf.get('is_percent') else 100))
        for i,s in enumerate(states):
            if i+1 in lrb.get('excluded_leg_ids',[]) or 'parent' in s['leg']:
                s['excluded']=True
                continue
            vals=[p for t,k,j,p in events if k==i and t<cutoff]
            if not vals:return [],dict(status='unavailable',contract='leg range')
            s.update(low=min(vals)-range_margin(min(vals)),high=max(vals)+range_margin(max(vals)))
    wait_all=spec.get('combined_wait_and_trade',{}).get('value',0) if not lrb and not spec.get('underlying_range_breakout') else 0
    start_premium=sum(s['base']*s['qty']*s['direction'] for s in states)
    caps={k:spec.get('all_'+k+'_legs_pnl_cap') for k in ('ce','pe')}
    caps={k:v for k,v in caps.items() if v}
    lock=spec.get('combined_target_lock_trail',{})
    floor=None
    peak=0
    guard={}
    compare=spec.get('premium_comparison_monitoring',{})
    combined=combined or bool(caps) or bool(lock) or compare.get('active',False)
    realized = 0
    def execution_price(s,px,sign):
        ticks=spec.get('slippage_ticks',0)
        bps=spec.get('slippage_bps',0)
        if not (ticks or bps):return px
        unit=s['tick_size']
        if unit<=0:raise ValueError('Missing exchange tick size')
        cost=(px*bps+unit*10000-1)//(unit*10000) if bps else ticks
        return max(unit,px+sign*cost*unit)
    def marked(s):
        return (s['last']-s['entry'])*s['direction']*s['qty']
    def close(s, ts, reason):
        nonlocal realized
        price=execution_price(s,s['last'],-s['direction'])
        pnl=(price-s['entry'])*s['direction']*s['qty']
        realized += pnl
        s['booked']=s.get('booked',0)+pnl
        trades.append(dict(date=day, instrument_type=s['leg']['instrument_type'],strike=s['strike'],expiry=s.get('expiry',str(expiry)),
            action=s['leg']['action'],quantity=s['qty'],entry_time=str(s['time']),entry_price=s['entry']/100,
            exit_time=str(ts),exit_price=price/100,exit_reason=reason,pnl_gross=pnl/100))
        if s.get('entry_source',s['time'])!=s['time']:trades[-1]['entry_quote_time']=str(s['entry_source'])
        if s.get('last_source',ts)!=ts:trades[-1]['exit_quote_time']=str(s['last_source'])
        if spec.get('record_ids'):
            if marks:trades[-1].update(underlying_at_entry=s.get('underlying_entry'),underlying_at_exit=level)
            trades[-1].update(lot_size=s.get('lot_size'),leg_index=next(i for i,v in enumerate(states) if v is s),cycle=s['count'],hedge='parent' in s['leg'],reexec=s.get('reexec',0))
            if 'parent' in s['leg']:trades[-1]['parent_index']=s['leg']['parent']
        s['phase']='done'
        if reason!='sq_off_portfolio_eod' and spec.get('dynamic_hedge_settings',{}).get('sq_off_on')=='leg_sq_off' and 'parent' not in s['leg']:
            for h in states:
                idx=h['leg'].get('parent')
                if idx is not None and states[idx] is s:
                    if h['phase']=='open':close(h,ts,'other')
                    else:h['phase']='done'
    clocks=schedule(day,spec,events)
    scheduled={k for k in ('leg_sl','leg_target','combined_sl','combined_target','leg_trail_sl','leg_trail_target') if spec.get(k+'_monitoring',{}).get('type','realtime')!='realtime'}
    marks=template[0].get('underlying_marks',{})
    level=None
    for t in marks:clocks.setdefault(t,set()).add('underlying')
    if clocks:
        events=sorted(events+[(t,len(states),0,None) for t in clocks])
    trail_all=spec.get('combined_sl_trail')
    re=spec.get('reentry_settings',{})
    re_delay=re.get('min_delay_seconds',0)
    rex=spec.get('reexecute_settings',{})
    wcfg=spec.get('wait_and_trade_settings',{})
    wait_clock=wcfg.get('monitoring_type','realtime')!='realtime'
    force_time=None
    force_price=wcfg.get('force_price_adjust',{})
    forced=wcfg.get('force_execute_other_legs_on_hit',False)
    trail_cost=spec.get('trail_sl_only_after_move_sl_to_cost',False)
    initial_legs=[i for i,l in enumerate(legs) if not l.get('is_idle') and 'parent' not in l]
    spacing=spec.get('delay_between_legs_seconds',0)
    if native_actions and spacing and spec.get('leg_execution','parallel')=='parallel':
        initial_legs.reverse()
    if spec.get('buy_trades_first'):initial_legs.sort(key=lambda i:legs[i]['action']!='buy')
    first_buy=any(legs[i]['action']=='buy' for i in initial_legs)
    for j,i in enumerate(initial_legs):
        lag=max(j*spacing,int(bool(spec.get('buy_trades_first') and first_buy and legs[i]['action']=='sell')))
        states[i]['earliest']=datetime.fromisoformat(audit['spot_time'])+timedelta(seconds=lag)
    def moment(t,default):
        return datetime.fromisoformat(day+' '+(t if t and t!='00:00:00' else default))
    carry=spec.get('carry')
    cutoff_entry=moment(spec.get('end_time'),'15:30:00' if carry else spec['sqoff_time'])
    re_start=moment(re.get('monitor_start_time'),'09:15:10')
    re_end=moment(re.get('monitor_end_time'),'15:25:00')
    if spec.get('reexecute_settings',{}).get('no_reentry_after_end_time',True):
        re_end=min(re_end,cutoff_entry)
    timed_re=re.get('monitoring_type','realtime')!='realtime'
    def arm(s,p):
        trigger=re.get('trigger_type','none')
        if trigger=='none':return True
        sign=s['direction']
        base=s['original'] if re.get('at_original_leg_price',True) else s['entry']
        threshold=base*100
        if trigger=='sl_price':
            typ=s['leg'].get('sl_type')
            sl=s['leg'].get('sl_value',{})
            if typ=='premium':threshold-=sign*sl['value']*(base if sl.get('is_percent') else 10000)
            if typ=='absolute_premium':threshold=10000*sl['value']
        buf=re.get('trigger_buffer',{})
        threshold-=sign*buf.get('value',0)*(base if buf.get('is_percent') else 10000)
        return (p*100-threshold)*sign<=0
    dynamic=any(a.get('action') in ('execute','re_execute') for l in legs for k in ('on_sl','on_target','on_start') for a in l.get(k,[]))
    any_sibling=any(a.get('scope')=='leg' and a.get('action')=='sq_off' for l in legs for k in ('on_sl','on_target','on_start') for a in l.get(k,[]))
    deferred={l['parent']:idx for idx,l in enumerate(legs) if l.get('defer_hedge')}
    from limit_orders import place,resolve
    entry_kind=spec.get('entry_order_type','market')
    timeout_action=spec.get('on_entry_wait_action','none')
    timers=bool(spec.get('entry_wait_seconds') or re.get('wait_seconds'))
    dynamic=dynamic or timers or forced or any_sibling or bool(deferred)
    queue=list(events) if dynamic else []
    def wake(ts,key):
        clocks.setdefault(ts,set()).add(key)
        heapq.heappush(queue,(ts,len(states),0,None))
    def batches():
        if not dynamic:
            yield from groupby(events,key=lambda x:x[0])
            return
        while queue:
            ts=queue[0][0]
            group=[]
            while queue and queue[0][0]==ts:
                update=heapq.heappop(queue)
                if update[1]==len(states) or (update[4] if len(update)>4 else 0)==states[update[1]].get('generation',0):
                    group.append(update[:4])
            if group:yield ts,group
    def action_units(state,action):
        original=state.setdefault('original_units',state['qty'])
        q=action.get('quantity')
        if not q:return original
        units=original*q['value']/100 if q.get('is_percent') else q['value']
        lot=state.setdefault('lot_units',state['qty']//min(state['leg']['lots'],spec.get('max_lots') or state['leg']['lots']))
        if units<=0 or units%lot:raise ValueError('Action quantity must resolve to whole lots')
        return min(int(units),lot*spec['max_lots']) if spec.get('max_lots') else int(units)
    def activate(idx,ts,action):
        delay=action.get('delay_seconds',0)
        old=states[idx]
        l=dict(old['leg'],event_idle=False,is_idle=False)
        repeat=old['phase']!='idle'
        if not repeat:delay+=rex.get('execute_reexecute_sqoff_leg_delay_seconds',0)
        if repeat:
            if old.get('cost') and rex.get('no_reexecute_if_moved_sl_to_cost'):return
            if (ts-old['time']).total_seconds()<rex.get('leg_reexecution_safety_seconds',0):return
            if action.get('risk_on'):
                step=old['step']*(1 if l['instrument_type']=='ce' else -1)
                l['strike_selection']=dict(method='fixed',fixed_strike=round(old['strike']+action['risk_on']*step,2))
            elif rex.get('no_strike_change_for_reexecute'):l['strike_selection']=dict(method='fixed',fixed_strike=old['strike'])
            if rex.get('no_wait_and_trade_for_reexecute'):l.pop('wait_and_trade',None)
            if action.get('opposite_position'):l['action']='sell' if old['direction']==1 else 'buy'
        when=ts+timedelta(seconds=max(delay,0 if native_actions else 1))
        if when.microsecond:when=when.replace(microsecond=0)+timedelta(seconds=1)
        if repeat:
            when=cadence(when,moment(spec['start_time'],'09:15:00'),rex.get('leg_reexecute_monitoring_type','realtime'),rex.get('leg_reexecute_monitoring_minutes',0))
        if (when>cutoff_entry and (not repeat or rex.get('no_reentry_after_end_time',True))) or when>=moment(spec['sqoff_time'],'15:25:00'):return
        if not market:raise ValueError('Leg activation requires tick market access')
        params=dict(spec,legs=[l],start_time=str(when.time()),dte_selection=[])
        for k in ['underlying_range_breakout','premium_gap','qty_by_exposure','underlying_gap_conditions','strategy_range_breakout','order_execution_mode']:params.pop(k,None)
        feed,info=market(params)
        if not feed:raise ValueError(str(info.get('contract',info['status'])))
        fresh,updates=feed
        state=dict(fresh[0],leg=l,booked=old.get('booked',0),reexec=old.get('reexec',0)+int(old['phase']!='idle'))
        if spec.get('max_lots'):state['qty']=state['qty']//l['lots']*min(l['lots'],spec['max_lots'])
        if repeat:
            state['qty']=action_units(old,action)
            state['original_units']=old['original_units']
            state['lot_units']=old.get('lot_units',fresh[0]['qty']//l['lots'])
        state.update(from_time=when,generation=old.get('generation',0)+1)
        if native_actions and when==ts and old['phase']!='idle' and state['strike']==old['strike'] and state['expiry']==old['expiry']:
            updates=[u for u in updates if u[0]>ts]
            updates.insert(0,(ts,0,0,old['last']))
            state['base']=old['last']
        states[idx]=state
        audit[str(idx)]=info['0']
        for time,_,j,px in updates:heapq.heappush(queue,(time,idx,j,px,state['generation']))
    def reverse(s,ts,p):
        s['underlying_entry']=level
        s['direction']*=-1
        s['leg']=dict(s['leg'],action='buy' if s['direction']==1 else 'sell')
        s.update(phase='open',entry=execution_price(s,p,s['direction']),time=ts,entry_source=s.get('last_source',ts),count=s['count']+1)
        for key in ('cost','trail_base','sl_since','best','peak'):s.pop(key,None)
        if s['leg'].get('on_start'):
            idx=next(i for i,x in enumerate(states) if x is s)
            dispatch(idx,ts,s['leg']['on_start'],batch,simultaneous)
    def add_hedge(idx,ts):
        child=deferred.pop(idx)
        parent=states[idx]
        l=dict(parent['leg'],strike_selection=dict(method='fixed',fixed_strike=parent['strike']))
        l.pop('wait_and_trade',None)
        params=dict(spec,legs=[l],start_time=str(ts.time()),dte_selection=[],hedge_decision=True)
        params.pop('underlying_range_breakout',None)
        params.pop('order_execution_mode',None)
        feed,info=market(params)
        if not feed:
            if info['status']=='hedge blocked':return False
            raise ValueError(info.get('contract',info['status']))
        fresh,updates=feed
        if len(fresh)==1:
            states[child]['phase']='cancelled'
            return True
        states[child]=dict(fresh[1],leg=dict(fresh[1]['leg'],parent=idx),qty=parent['qty'])
        audit[str(child)]=info['1']
        for t,j,k,px in updates:
            if j==1:heapq.heappush(queue,(t,child,k,px))
        return True
    def pending(s,action,ts,p,cross):
        delay=max(re_delay,action.get('delay_seconds',0))
        s['qty']=action_units(s,action)
        flip=action.get('opposite_position',False)
        s.update(phase='re',stop_time=ts,cross=cross,armed=not delay and re_start<=ts<=re_end and arm(s,p),
                 delay=delay,flip=flip,mode=action.get('mode','cost'),momentum=action.get('momentum_pct',0),exit_px=p)
        if flip and native_actions and s['armed'] and not timed_re and not (s.get('cost') and re.get('no_reentry_if_moved_sl_to_cost',True)):
            reverse(s,ts,p)
    def leg_exit(i,ts,closed_by,batch,simultaneous):
        s=states[i]
        leg,p=s['leg'],s['last']
        if closed_by=='on_sl':
            close(s,ts,'sl')
            s.pop('sl_since',None)
            s.pop('peak',None)
            s.pop('best',None)
            if spec.get('move_sl_to_cost'):
                for other in states:
                    if other['phase']=='open' and marked(other)>0:
                        if trail_cost and not other.get('cost'):
                            other['trail_base']=(other['last']-other['entry'])*other['direction']*100
                            other['peak']=0
                        other['cost']=True
            if leg.get('on_sl') and leg['on_sl'][0]['action']=='re_entry' and s.get('sl_used',0)<leg['on_sl'][0]['max_count']:
                action=leg['on_sl'][0]
                s['sl_used']=s.get('sl_used',0)+1
                pending(s,action,ts,p,1)
        else:
            closed_by='on_target'
            close(s,ts,'target')
            if leg.get('on_target') and leg['on_target'][0]['action']=='re_entry' and s.get('tgt_used',0)<leg['on_target'][0]['max_count']:
                action=leg['on_target'][0]
                s['tgt_used']=s.get('tgt_used',0)+1
                pending(s,action,ts,p,-1)
                s.pop('peak',None)
                s.pop('best',None)
        if s['phase']=='done':dispatch(i,ts,leg.get(closed_by,[]),batch,simultaneous)
    def dispatch(i,ts,actions,batch,simultaneous):
        s=states[i]
        for action in actions:
            if action.get('scope')!='leg':continue
            op=action['action']
            if op=='re_execute' and s.get('reexec',0)<action['max_count']:
                activate(i,ts,action)
                states[i]['skip_group']=batch
            if op in ('sq_off','execute'):
                dest=action['leg_id']-1
                other=states[dest]
                if op=='sq_off' and other['phase']=='open':
                    delay=action.get('delay_seconds',0)+rex.get('execute_reexecute_sqoff_leg_delay_seconds',0)
                    if delay:
                        deadline=ts+timedelta(seconds=delay)
                        if deadline.microsecond:deadline=deadline.replace(microsecond=0)+timedelta(seconds=1)
                        if deadline<=moment(spec['sqoff_time'],'15:25:00'):
                            other['close_at']=min(other.get('close_at',deadline),deadline)
                            wake(deadline,'close')
                        continue
                    if dest>i and dest in simultaneous:other.update(last=simultaneous[dest],last_source=ts)
                    close(other,ts,'sq_off_other_portfolio')
                if op=='execute' and other['phase']=='idle':activate(dest,ts,action)
        if not (observed or native_actions) and any(x.get('scope')=='current_portfolio' and x.get('action')=='sq_off' for x in actions):
            for sibling in states:
                if sibling['phase']=='open':close(sibling,ts,'other')
                sibling['phase']='done'
    def order_note(i,ts,note):
        audit.setdefault('order_events',[]).append(f'L{i+1} {ts.time()} {note}')
    def entry_fill(i,s,ts,p,again,quote=True):
        side=s['direction']
        kind=re.get('order_type','market') if again else entry_kind
        candidate=execution_price(s,p,side) if quote else None
        if kind=='market' or s.get('converted'):
            if candidate is not None:s.pop('converted',None)
            return candidate
        if 'pending_order' not in s:
            adjust=re.get('limit_price_adjust',{}) if again else spec.get('entry_limit_adjust',{})
            seconds=re.get('wait_seconds',0) if again else spec.get('entry_wait_seconds',0)
            reference=s.pop('order_reference',p)
            order=place(ts,reference,side,s['tick_size'],kind,adjust,seconds)
            if order['price']<=0:
                order_note(i,ts,'Rejected nonpositive limit')
                s['phase']='cancelled'
                if spec.get('fail_leg_action','exit_placed_legs')=='exit_placed_legs':
                    for x in states:
                        if x['phase']=='open':close(x,ts,'other')
                        x['phase']='cancelled'
                return None
            s['pending_order']=order
            s['again']=again
            if order['timeout'] and timeout_action!='none' and order['timeout']<=moment(spec['sqoff_time'],'15:25:00'):
                wake(order['timeout'],'order')
        status=resolve(s['pending_order'],ts,candidate,side,timeout_action)
        if status=='pending':
            s['phase']='pending_order'
            return None
        s.pop('pending_order')
        if status=='cancel_order':
            s['phase']='cancelled'
            order_note(i,ts,'Unfilled limit cancelled')
            return None
        if status=='convert_to_market':
            order_note(i,ts,'Converted to market')
            if candidate is None:
                s['converted']=True
                s['phase']='pending_order'
        return candidate
    def accept(i,s,ts,price,again,batch,simultaneous):
        s.update(phase='open',entry=price,underlying_entry=level,time=ts,entry_source=s.get('last_source',ts))
        if again:
            s['count']+=1
            for key in ('sl_since','peak','best','cost','trail_base'):s.pop(key,None)
        else:s['original']=price
        leg=s['leg']
        if leg.get('on_start'):dispatch(i,ts,leg['on_start'],batch,simultaneous)
        if not again and spec.get('if_one_side_activated_cancel_other_side') and (leg.get('wait_and_trade',{}).get('value') or lrb):
            for other in states:
                if other['phase'] in ('wait','pending_order') and other['leg']['instrument_type']!=leg['instrument_type']:
                    other['phase']='cancelled'
    def underlying_hit(s,k):
        leg=s['leg']
        rule=leg[k+'_value']
        if level is None or s.get('underlying_entry') is None:raise ValueError('Missing underlying at entry')
        base=round(s['strike']*100) if leg[k+'_type']=='strike' else s['underlying_entry']
        direction=s['direction']*(1 if leg['instrument_type']=='ce' else -1)*(1 if k=='target' else -1)
        if leg.get(k+'_absolute'):return (level-round(rule['value']*100))*direction>=0
        distance=round(rule['value']*10000)*(base if rule.get('is_percent') else 10000)
        return (level-base)*direction*1000000>=distance
    def marked_batches():
        for t,updates in batches():
            # The underlying and options have no shared sub-second sequence.
            # Use the first mark for the options batch, then all later marks in file order.
            values=marks.get(t)
            yield t,updates,values[0] if values else None,False
            if values:
                for v in values[1:]:
                    yield t,(),v,True
    for ts,batch,mark,spot_only in marked_batches():
        if carry:
            if ts.date()!=re_start.date():
                re_start=datetime.fromisoformat(f"{ts.date()} {re.get('monitor_start_time') or '09:15:10'}")
                re_end=datetime.fromisoformat(f"{ts.date()} {re.get('monitor_end_time') or '15:25:00'}")
            clock=str(ts.time())
            overnight=ts.date().isoformat()!=day
            sl_active=overnight and carry['sl_start']<=clock<=carry['sl_end']
            target_active=overnight and carry['target_start']<=clock<=carry['target_end']
        if mark is not None:level=mark
        due=('underlying',) if spot_only else clocks.get(ts,())
        if spot_only and not any(x['phase']=='open' for x in states):continue
        simultaneous={}
        if native_actions and any_sibling:
            batch=list(batch)
            for _,idx,_,px in batch:
                if px is not None:simultaneous.setdefault(idx,px)
        if due:
            batch=[x for x in batch if x[3] is not None]
            seen={x[1] for x in batch}
            batch.extend((ts,i,-2,s['last']) for i,s in enumerate(states) if 'last' in s and i not in seen and (
                s['phase']=='pending_order' and 'order' in due or
                s['phase']=='open' and (any(k not in ('order','underlying') for k in due) or 'underlying' in due and any(s['leg'].get(k) in ('underlying','strike') for k in ('sl_type','target_type'))) or s['phase']=='re' and 'reentry' in due or
                s['phase']=='wait' and any(k in due for k in ('wait','range','force'))))
        if gap_pending or wait_all:
            for _,i,_,p in batch:states[i]['last']=p
            if any('last' not in s for s in states):continue
            if gap_pending:
                p1,p2=states[0]['last'],states[1]['last']
                threshold=gap['value']*(min(p1,p2)/100 if gap.get('is_percent') else 100)
                if abs(p1-p2)>threshold:continue
                gap_pending=False
                start_premium=sum(s['last']*s['qty']*s['direction'] for s in states)
            value=sum(s['last']*s['qty']*s['direction'] for s in states)
            if ((value-start_premium)*100-abs(start_premium)*wait_all)*wait_all<0:continue
            wait_all=0
            batch=[(ts,i,0,s['last']) for i,s in enumerate(states)]
            for s in states:s['base']=s['last']
        for _, i, seq_no, p in batch:
            s = states[i]
            if s['phase'] in ('done','cancelled','idle') or s.get('from_time',ts)>ts or s.get('skip_group') is batch:continue
            s['last'] = p
            if seq_no!=-2:s['last_source']=s.get('source_ts',ts) if seq_no==-1 else ts
            leg = s['leg']
            if s['phase']=='open' and s.get('close_at') and ts>=s['close_at']:
                close(s,ts,'sq_off_other_portfolio')
                continue
            if s['phase']=='pending_order':
                again=s['again']
                if ts>(re_end if again else cutoff_entry):
                    s['phase']='cancelled'
                    order_note(i,ts,'Entry window closed')
                    continue
                price=entry_fill(i,s,ts,p,again,seq_no!=-2)
                if price is not None:accept(i,s,ts,price,again,batch,simultaneous)
                continue
            if s['phase']=='wait':
                if ts>s.get('scheduled_cutoff',cutoff_entry) and (not s.get('reexec') or rex.get('no_reentry_after_end_time',True)):
                    s['phase']='cancelled'
                    continue
                if 'parent' in leg and states[leg['parent']]['phase']!='open':continue
                if ts<s.get('earliest',ts):continue
                if spec.get('leg_execution')=='sequential' and i in initial_legs:
                    j=initial_legs.index(i)
                    if j and 'time' not in states[initial_legs[j-1]] and ts<s['earliest']+timedelta(seconds=2*j):continue
                if lrb and 'from_time' not in s:
                    if ts<cutoff:continue
                    if not s.get('excluded'):
                        if lrb.get('monitoring_minutes') and 'range' not in due:continue
                        if s['direction']==1 and p<=s['high'] or s['direction']==-1 and p>=s['low']:continue
                wt=leg.get('wait_and_trade',{})
                wait=wt.get('value',0)
                if wait:s.setdefault('wait_base',s['base'])
                force_now=False
                if wait and force_time is not None:
                    adjust=force_price.get('value',0)
                    base=s['wait_base']
                    level=base*100+adjust*(base if force_price.get('is_percent') else 10000)
                    timeout=wcfg.get('force_execute_time',0)
                    force_now=(timeout and ts>=force_time+timedelta(seconds=timeout)) or (adjust and (p*100-level)*s['direction']>=0)
                if wait and wait_clock and 'wait' not in due and not force_now:continue
                if spec.get('trail_wait') and wait:s['base']=(max if wait<0 else min)(s['base'],p)
                threshold=s['base']*100+wait*(s['base'] if wt.get('is_percent',True) else 10000)
                if wait and (p*100-threshold)*wait<0 and not force_now:continue
                if wait and forced and force_time is None:
                    force_time=ts
                    timeout=wcfg.get('force_execute_time',0)
                    if timeout and ts+timedelta(seconds=timeout)<=cutoff_entry:wake(ts+timedelta(seconds=timeout),'force')
                if i in deferred and not add_hedge(i,ts):
                    for other in states:
                        if other['phase']=='open':close(other,ts,'other')
                    return trades,dict(audit,hedge_failure=str(ts))
                # mtQuant waits for the observed premium to cross, then rests a
                # limit at the scheduled Wait & Trade level rather than the gap price.
                if native_actions and wait and not force_now and entry_kind!='market':
                    s['order_reference']=threshold/100
                price=entry_fill(i,s,ts,p,False)
                if price is not None:accept(i,s,ts,price,False,batch,simultaneous)
            elif s['phase']=='re':
                if carry and carry.get('only_on_execution_day') and ts.date()!=s['time'].date():
                    s['phase']='done'
                    continue
                if carry and ts>re_end:continue
                if ts>re_end or (s.get('cost') and re.get('no_reentry_if_moved_sl_to_cost',True)):
                    s['phase']='done'
                    continue
                if ts<re_start or (timed_re and 'reentry' not in due):continue
                if ts<=s['stop_time'] or (ts-s['stop_time']).total_seconds()<s['delay']:
                    continue
                if not s['armed']:
                    s['armed']=arm(s,p)
                    if not s['armed']:continue
                if s.get('flip'):
                    reverse(s,ts,p)
                    continue
                base=s['original'] if re.get('at_original_leg_price',True) else s['entry']
                mode=s.get('mode','cost')
                trigger=s.get('momentum',0)
                eligible=(p-base)*s['direction']*s.get('cross',1)>=0
                if mode=='immediate':eligible=True
                if mode=='momentum':eligible=(p*100-s['exit_px']*(100+trigger))*trigger>=0
                if eligible:
                    price=entry_fill(i,s,ts,p,True)
                    if price is not None:accept(i,s,ts,price,True,batch,simultaneous)
            elif s['phase']=='open':
                if carry and not (sl_active or target_active):
                    s.pop('sl_since',None)
                    continue
                move=(p-s['entry'])*s['direction']*100
                sl=leg.get('sl_value',{})
                limit=-sl.get('value',0)*(s['entry'] if sl.get('is_percent') else 10000)
                if (not carry or sl_active) and leg.get('sl_trail') and (not trail_cost or s.get('cost')):
                    trail=leg['sl_trail']
                    if 'leg_trail_sl' not in scheduled or 'leg_trail_sl' in due:
                        s['peak']=max(s.get('peak',0),move-s.get('trail_base',0))
                    if trail_cost:limit=0
                    step=round(trail['trail_every']['value']*10000)*(s['entry'] if trail['trail_every'].get('is_percent',False) else 10000)
                    inc=round(trail['trail_by']['value']*10000)*(s['entry'] if trail['trail_by'].get('is_percent',False) else 10000)
                    limit=(round(limit*10000)+(s.get('peak',0)*10000//step)*inc)/10000
                if s.get('cost'):
                    limit=max(limit,-s['entry']*0.05)
                hit=leg.get('sl_type')=='premium' and move<=limit
                if leg.get('sl_type')=='absolute_premium':
                    hit=(p-100*sl['value'])*s['direction']<=0
                target=leg.get('target_value',{})
                target_hit=leg.get('target_type')=='premium' and move>=target.get('value',0)*(s['entry'] if target.get('is_percent') else 10000)
                if leg.get('target_type')=='absolute_premium':
                    target_hit=(p-100*target['value'])*s['direction']>=0
                if leg.get('sl_type') in ('underlying','strike'):
                    hit=underlying_hit(s,'sl')
                    if s.get('cost'):hit|=move<=0
                if leg.get('target_type') in ('underlying','strike'):target_hit=underlying_hit(s,'target')
                protection=leg.get('target_lock_trail')
                if observed and leg.get('target_type','none')=='none':
                    protection=None
                if protection and (not carry or target_active):
                    if 'leg_trail_target' not in scheduled or 'leg_trail_target' in due:
                        s['best']=max(s.get('best',0),marked(s))
                    s.setdefault('best',0)
                    arm_level=100*protection['profit_reaches']
                    if s['best']>=arm_level and (arm_level or s['best']>=100*protection.get('increase_in_profit',0)>0):
                        step=100*protection.get('increase_in_profit',0)
                        count=(s['best']-arm_level)//step if step else 0
                        target_hit |= marked(s)<=100*(protection['lock_at']+count*protection.get('trail_by',0))
                if lrb and lrb.get('opposite_side_sl') and 'low' in s:
                    hit=p<=s['low'] if s['direction']==1 else p>=s['high']
                if carry and not sl_active:s.pop('sl_since',None)
                if (not carry or sl_active) and (not spot_only or leg.get('sl_type') in ('underlying','strike')) and ('leg_sl' not in scheduled or 'leg_sl' in due) and confirm_stop(s,hit,ts,0 if spec.get('leg_sl_monitoring',{}).get('type')=='minute_close' else leg.get('sl_wait_seconds',0),native_actions):
                    leg_exit(i,ts,'on_sl',batch,simultaneous)
                elif (not carry or target_active) and (not spot_only or leg.get('target_type') in ('underlying','strike')) and ('leg_target' not in scheduled or 'leg_target' in due) and target_hit:
                    leg_exit(i,ts,'on_target',batch,simultaneous)
        if carry and (not overnight or any(x['phase']=='open' and x['last_source'].date()!=ts.date() for x in states)):continue
        if fast and not combined:
            if not due and s['phase']=='done' and all(x['phase'] in ('done','cancelled') for x in states):break
            continue
        if compare.get('active'):
            pair=[next((s for s in states if s['phase']=='open' and s['leg']['instrument_type']==side),None) for side in ('ce','pe')]
            if all(pair):
                low,high=sorted(pair,key=lambda s:s['last'])
                diff=high['last']-low['last']
                threshold=max(compare.get('min_points',0)*100,low['last']*compare['difference_percent']/100)
                hold=compare.get('min_hold_seconds',0)
                if confirmed(guard,'spread',diff>=threshold,ts,hold+int(bool(native_actions and hold))):
                    victim=high if compare['leg_sq_off']=='high_premium' else low
                    rule=compare.get('action','none')
                    if rule=='none':close(victim,ts,'other')
                    else:leg_exit(next(i for i,x in enumerate(states) if x is victim),ts,rule,batch,{})
                    guard.pop('spread',None)
            else:guard.pop('spread',None)
        for side,cap in caps.items():
            group=[s for s in states if s['leg']['instrument_type']==side]
            value=sum(s.get('booked',0)+(marked(s) if s['phase']=='open' else 0) for s in group)
            gain=cap.get('max_profit',{}).get('value',0)
            loss=cap.get('max_loss',{}).get('value',0)
            if (gain and value>=gain*100) or (loss and value<=-loss*100):
                for s in group:
                    if s['phase']=='open':close(s,ts,'other')
                    s['phase']='done'
        active=[s for s in states if s['phase']=='open']
        total=realized+sum(map(marked,active))
        reason=None
        peak=max(peak,total)
        if lock and peak>=100*lock['profit_reaches']:
            step=100*lock.get('increase_in_profit',0)
            increments=(peak-100*lock['profit_reaches'])//step if step else 0
            floor=100*(lock['lock_at']+increments*lock.get('trail_by',0))
        if floor is not None and total<=floor:reason='target'
        adjustment=0
        if trail_all:
            adjustment=peak//(100*trail_all['trail_every']['value'])*100*trail_all['trail_by']['value']
        breach=(not carry or sl_active) and spec.get('combined_sl_type')=='combined_loss' and total<=adjustment-100*spec['combined_sl_value']['value']
        if ('combined_sl' not in scheduled or 'combined_sl' in due) and confirmed(guard,'breach',breach,ts,spec.get('combined_sl_wait_seconds',0)):
            reason='sl'
            if spec.get('sqoff_only_loss_making_legs'):
                for s in active:
                    if marked(s)<0:close(s,ts,'other')
                continue
        if (not carry or target_active) and ('combined_target' not in scheduled or 'combined_target' in due) and spec.get('combined_target_type')=='combined_profit' and total>=100*spec['combined_target_value']['value']:
            reason='target'
        if reason:
            for s in active:
                if s['phase']=='open':close(s,ts,reason)
            if spec.get('on_combined_'+reason):
                audit=dict(audit,combined_exit=reason,combined_time=str(ts))
            break
        if all(s['phase'] in ('done','cancelled') for s in states):break
    for i,s in enumerate(states):
        if s['phase']=='pending_order':order_note(i,moment(spec['sqoff_time'],'15:25:00'),'Unfilled at square-off')
        if s['phase']=='open':
            source=datetime.fromisoformat(audit[str(i)]['last'])
            deadline=datetime.fromisoformat(spec['carry_exit']+' '+spec['sqoff_time']) if carry else moment(spec['sqoff_time'],'15:25:00')
            if source>deadline:
                raise ValueError('Closing quote is after scheduled square-off')
            close(s,deadline if native_actions else source,'sq_off_portfolio_eod')
            trades[-1]['exit_quote_time']=str(source)
    return trades,audit

def has_chain(spec):
    return any(spec.get('on_combined_'+k) for k in ('sl','target'))

def replay(day,spec,instruments,ticks,fast=False,initial=None,market=None):
    current=spec
    settings=spec.get('reexecute_settings',{})
    total=settings.get('portfolio_max_reexecute_count',1)
    remaining={k:settings.get('portfolio_on_'+k+'_reexecute_count',total) for k in ('sl','target')}
    trades=[]
    cycles=[]
    for cycle in range(total+1):
        if cycle==0 and initial is not None:feed=initial
        elif market:feed=market(current)
        else:feed=prepare(day,current,instruments,ticks)
        fills,info=simulate(feed,current,fast,market or (lambda params:prepare(day,params,instruments,ticks)))
        if not cycle:audit=dict(info)
        else:
            cycles.append(info)
            audit['reexecutions']=cycles
            if info['status']!='ok':
                audit.update(status=info['status'],contract=info.get('contract','Re-execution unavailable'))
        if cycle and spec.get('record_ids'):
            for fill in fills:fill['reexec']=fill.get('reexec',0)+cycle
        trades.extend(fills)
        reason=info.get('combined_exit')
        if not reason or not remaining[reason] or cycle>=total:break
        if spec['on_combined_'+reason][0]['action']!='re_execute':raise ValueError('Unsupported combined exit action')
        ts=datetime.fromisoformat(info['combined_time'])
        if (ts-datetime.fromisoformat(day+' '+current['start_time'])).total_seconds()<settings.get('portfolio_reexecution_safety_seconds',5):break
        next_start=ts+timedelta(seconds=settings.get('execute_reexecute_portfolio_delay_seconds',0))
        if next_start.microsecond:next_start=next_start.replace(microsecond=0)+timedelta(seconds=1)
        cutoff=spec.get('end_time')
        if not settings.get('no_reentry_after_end_time',True):cutoff=None
        if next_start>=datetime.fromisoformat(day+' '+spec['sqoff_time']):break
        if cutoff and cutoff!='00:00:00' and next_start>datetime.fromisoformat(day+' '+cutoff):break
        remaining[reason]-=1
        current=dict(spec,start_time=str(next_start.time()),end_time=cutoff)
    return trades,audit

def session(day):
    d,t=load(day)
    results={}
    for case in json.loads((ROOT/'cases.json').read_text())+json.loads((ROOT/'extended.json').read_text()):
        trades,audit=replay(day,case['overrides'],d,t)
        results[case['new_portfolio_id']]=dict(trades=trades,audit=audit)
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(prog='AlgoLoop')
    parser.add_argument('days',nargs='*',default=['2026-12-08','2026-12-09','2026-12-10'])
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        result=dict(zip(args.days,pool.map(session,args.days)))
    (ROOT/'local.json').write_text(json.dumps(result,indent=1))
    print('AlgoLoop',len(result),'days')
