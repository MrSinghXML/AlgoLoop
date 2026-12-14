"""Historical tick replay gateway. No minute-bar fallback."""
from pathlib import Path
import sys,hashlib,json
from datetime import date,timedelta,datetime
from concurrent.futures import ProcessPoolExecutor
from .models import Contract,StrategyConfig,Fees,Daily,Metrics
from .data import Dataset,Gap,sha,TICKS
from .analytics import metrics
from .execution import charges
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fast import run as tick_run
from engine import load,prepare
from .native import TickSettings

class TickTrade(Contract):
    hedge:bool=False
    session:date
    leg_id:str
    cycle:int
    reexecution:int=0
    contract_id:str
    expiry:date
    strike_paise:int
    right:str
    side:str
    quantity:int
    lot_size:int|None=None
    underlying_entry_paise:int|None=None
    underlying_exit_paise:int|None=None
    entry_time:str
    entry_quote_time:str|None=None
    exit_time:str
    exit_quote_time:str|None=None
    entry_min:int
    exit_min:int
    entry_paise:int
    exit_paise:int
    reason:str
    gross_paise:int
    fees:Fees
    net_paise:int

class TickResult(Contract):
    run_id:str
    manifest_sha256:str
    config:StrategyConfig
    trades:tuple[TickTrade,...]
    daily:tuple[Daily,...]
    metrics:Metrics|None
    engine:str='tick'

def translate(c):
    if c.signal:
        raise ValueError('Candle filters require Minute mode. No mode was changed.')
    o=c.tick_settings or TickSettings()
    s=dict(exchange_symbol=c.symbol,exchange=c.venue.lower(),start_time=str(c.entry),sqoff_time=str(c.square_off),
        rate_bps=c.rate_bps,dividend_bps=c.dividend_bps,slippage_ticks=c.slippage_ticks,slippage_bps=c.slippage_bps,
        underlying_type=c.underlying,record_ids=True,move_sl_to_cost=c.move_to_cost,dte_selection=list(c.dte),legs=[])
    if o.entry_order_type!='market':
        s.update(entry_order_type=o.entry_order_type,entry_limit_adjust=dict(value=o.entry_limit_adjust,is_percent=o.entry_limit_percent),
            entry_wait_seconds=o.entry_wait_seconds)
    s.update(fail_leg_action=o.fail_leg_action,on_entry_wait_action=o.on_entry_wait_action)
    if o.carry:s.update(carry=o.carry.model_dump(mode='json'),last_test_day=str(c.end_date))
    if c.default_expiry:s['default_expiry']=str(c.default_expiry)
    if c.strike_step:s['strike_step']=c.strike_step
    if o.order_execution_mode!='start_time':
        if c.underlying=='synthetic' or any(l.idle or l.start_time for l in c.legs):
            raise ValueError('Execution triggers require spot or futures with active legs')
        if o.order_execution_mode.startswith('combined_premium') and any(l.value_selection or l.strike.mode not in ('atm','steps') or o.width or l.expiry!=c.legs[0].expiry for l in c.legs):
            raise ValueError('Combined entry requires relative strikes on the same expiry')
        s.update(order_execution_mode=o.order_execution_mode,execution_based_on=o.execution_based_on)
        if o.execution_based_on=='none':s['entry_target_value']=o.entry_target_value
        else:s.update(execution_adjust_price=dict(value=o.execution_adjust_price,is_percent=o.execution_percent),execution_rounding=o.execution_rounding)
    if br:=o.strategy_range_breakout:
        if o.leg_range_breakout or o.underlying_range_breakout or o.premium_gap or o.combined_wait_pct or o.slice_lots or o.qty_by_exposure:
            raise ValueError('Use strategy range separately from other ranges, basket triggers, slicing and exposure sizing')
        if any(l.hedge or l.idle or l.start_time or l.on_start for l in c.legs):
            raise ValueError('Strategy range requires active unhedged legs')
        if br.range_end_time and not br.breakout_minutes and not c.entry<br.range_end_time<c.square_off:
            raise ValueError('Strategy range end must fall between entry and square-off')
        if not any(br.execute_actions in ('portfolio',l.side+'_legs',l.right.lower()+'_legs') for l in c.legs):
            raise ValueError('Breakout action has no eligible legs')
        s['strategy_range_breakout']=dict(**br.model_dump(mode='json',exclude={'value','is_percent'},exclude_none=True),
            breakout_value=dict(value=br.value,is_percent=br.is_percent))
    s.update(allow_far_strikes=c.allow_far_strikes,strategy_tag=o.strategy_tag)
    if o.entry_quote=='as_of_start':
        if o.slice_lots:raise ValueError('Sliced orders require First Tick')
        s['entry_quote']=o.entry_quote
    if o.action_policy=='mtquant_122':s['action_policy']='mtquant_122'
    if o.end_time:s['end_time']=str(o.end_time)
    if any(l.hedge for l in c.legs):
        if len(c.legs)+sum(l.hedge for l in c.legs)>24:raise ValueError('Hedges count towards 24 legs')
        if any(l.on_stop or l.on_target or l.after_stop or l.after_target for l in c.legs) or o.leg_range_breakout or o.combined_wait_pct or o.premium_gap:
            raise ValueError('Hedges require separate tests from chained actions, ranges and combined wait conditions')
        s['dynamic_hedge_settings']=dict(hedge_type='fixed_distance',fixed_distance=o.hedge_distance,sq_off_on=o.hedge_exit)
        if o.hedge_round:s['dynamic_hedge_settings']['strike_round']=o.hedge_round
        if h:=o.premium_hedge:
            if o.slice_lots:raise ValueError('Premium hedges require unsliced orders')
            s['dynamic_hedge_settings']=dict(hedge_type='premium_based',sq_off_on=o.hedge_exit,
                **h.model_dump(exclude={'max_ce_pe_spread','spread_percent'}),
                max_ce_pe_spread=dict(value=h.max_ce_pe_spread,is_percent=h.spread_percent))
    s.update(buy_trades_first=o.buy_first,leg_execution='sequential' if o.sequential else 'parallel',delay_between_legs_seconds=o.leg_delay)
    if o.slice_lots:
        if c.slippage_ticks or c.slippage_bps:raise ValueError('Slicing requires zero slippage')
        if c.fee_schedule!='gross' or o.leg_delay or o.sequential:raise ValueError('Slicing requires gross accounting and parallel orders without an additional leg delay')
        s['order_slicing']=dict(type='time_sliced',lots_per_order=o.slice_lots,wait_in_seconds=o.slice_seconds)
        s['exit_settings']=dict(slice_exit_orders=o.slice_exit)
    if o.max_lots:s['max_lots']=o.max_lots
    if any(l.on_start for l in c.legs) and o.slice_lots:raise ValueError('On Start actions require unsliced entry')
    if o.qty_by_exposure:s['qty_by_exposure']=o.qty_by_exposure
    if o.underlying_gap_conditions:s['underlying_gap_conditions']=o.underlying_gap_conditions.model_dump(exclude_defaults=True)
    if any(l.hedge for l in c.legs) and o.entry_order_type!='market':
        raise ValueError('Dynamic hedges require market entry')
    if o.comparison:s['premium_comparison_monitoring']=dict(active=True,**o.comparison.model_dump())
    if o.premium_gap:s['premium_gap']=dict(value=o.premium_gap,is_percent=False)
    if o.combined_wait_pct:s['combined_wait_and_trade']=dict(value=o.combined_wait_pct,is_percent=True)
    if o.cancel_other:s['if_one_side_activated_cancel_other_side']=True
    if o.trail_wait:s['trail_wait']=True
    s['wait_and_trade_settings']=dict(monitoring_type=o.wait_monitor.type if o.wait_monitor else 'realtime',
        monitoring_minutes=o.wait_monitor.value if o.wait_monitor else 0,force_execute_other_legs_on_hit=o.force_wait,
        force_execute_time=o.force_seconds,force_price_adjust=dict(value=o.force_adjust,is_percent=o.force_percent))
    s['trail_sl_only_after_move_sl_to_cost']=o.trail_after_cost
    for k in ['leg_target','leg_sl','combined_sl','combined_target','leg_trail_sl','leg_trail_target']:
        if w:=getattr(o,k):s[k+'_monitoring']=w.model_dump()
    for k in ['underlying_range_breakout','leg_range_breakout']:
        if rule:=getattr(o,k):
            s[k]=dict(range_end_time=str(rule.range_end_time),buffer=dict(value=rule.buffer,is_percent=rule.buffer_percent),monitoring_minutes=rule.monitoring_minutes,
                **(dict(entry_at=rule.entry_at,one_side_entry_only=rule.one_side_entry_only) if k.startswith('underlying') else dict(opposite_side_sl=rule.opposite_side_sl,excluded_leg_ids=list(rule.excluded_leg_ids))))
    for side in ['ce','pe']:
        gain,loss=getattr(o,side+'_profit'),getattr(o,side+'_loss')
        if gain or loss:s['all_'+side+'_legs_pnl_cap']=dict(max_profit=dict(value=gain),max_loss=dict(value=loss))
    s['reentry_settings']=dict(at_original_leg_price=o.at_original,no_reentry_if_moved_sl_to_cost=o.no_reentry_on_cost,
        monitor_start_time=str(o.reentry_start),monitor_end_time=str(o.reentry_end),trigger_type=o.trigger_type,
        trigger_buffer=dict(value=o.trigger_buffer,is_percent=o.trigger_percent),order_type=o.reentry_order,
        limit_price_adjust=dict(value=o.limit_adjust,is_percent=o.limit_percent),min_delay_seconds=o.delay_seconds,monitoring_type=o.reentry.type if o.reentry else 'realtime',monitoring_minutes=o.reentry.value if o.reentry else 0)
    s['reexecute_settings']=dict(no_reentry_after_end_time=o.no_reentry_after_end,portfolio_max_reexecute_count=o.portfolio_max or o.reexecute_sl+o.reexecute_target,
        leg_reexecution_safety_seconds=o.leg_safety,no_reexecute_if_moved_sl_to_cost=o.no_reexecute_on_cost,
        no_wait_and_trade_for_reexecute=o.skip_wait,no_strike_change_for_reexecute=o.reuse_strike,
        execute_reexecute_sqoff_leg_delay_seconds=o.leg_reexecute_delay,
        leg_reexecute_monitoring_type=o.leg_reexecute.type if o.leg_reexecute else 'realtime',
        leg_reexecute_monitoring_minutes=o.leg_reexecute.value if o.leg_reexecute else 0,
        portfolio_on_sl_reexecute_count=o.reexecute_sl,portfolio_on_target_reexecute_count=o.reexecute_target,
        portfolio_reexecution_safety_seconds=o.safety_seconds,execute_reexecute_portfolio_delay_seconds=o.reexecute_delay)
    if o.reexecute_sl:
        if not c.loss_paise or o.sqoff_only_loss_making_legs:raise ValueError('ReExecute on SL needs a full portfolio SL')
        s['on_combined_sl']=[dict(action='re_execute')]
    if o.reexecute_target:
        if not c.profit_paise and not c.lock:raise ValueError('ReExecute on Target needs a target')
        s['on_combined_target']=[dict(action='re_execute')]
    s.update(combined_sl_wait_seconds=o.combined_sl_wait_seconds,sqoff_only_loss_making_legs=o.sqoff_only_loss_making_legs)
    if c.loss_paise:s.update(combined_sl_type='combined_loss',combined_sl_value=dict(value=c.loss_paise/100))
    if c.profit_paise:s.update(combined_target_type='combined_profit',combined_target_value=dict(value=c.profit_paise/100))
    if c.lock:s['combined_target_lock_trail']=dict(profit_reaches=c.lock.reaches_paise/100,lock_at=c.lock.floor_paise/100,
        increase_in_profit=(c.lock.step_paise or 0)/100,trail_by=(c.lock.increment_paise or 0)/100)
    if c.trail_paise:s['combined_sl_trail']=dict(trail_every=dict(value=c.trail_paise.every/100),trail_by=dict(value=c.trail_paise.by/100))
    for i,l in enumerate(c.legs):
        v=l.strike
        if l.value_selection:
            strike=dict(method='value_based',**l.value_selection.model_dump(exclude_none=True))
            strike['max_depth']=min(strike['max_depth'],40 if c.allow_far_strikes else 20)
        elif v.mode=='fixed':strike=dict(method='fixed',fixed_strike=v.value)
        elif o.width or v.mode=='width':strike=dict(method='value_based',value_type='width',value_target=o.width or v.value)
        elif v.mode in ('atm','steps'):strike=dict(method='relative',atm_offset=int(v.value))
        elif v.mode=='points':strike=dict(method='points',value=v.value)
        elif v.mode in ('premium','delta'):strike=dict(method='value_based',value_type='nearest_'+v.mode,value_target=-v.value if v.mode=='delta' and l.right=='PE' else v.value,match_condition=v.match,tolerance=v.tolerance)
        else:raise ValueError('Unsupported strike selector')
        x=dict(leg_sno=i+1,instrument_type=l.right.lower(),action=l.side,lots=l.lots,expiry_type=dict(weekly='current_week',next_weekly='next_week',monthly='current_month',next_monthly='next_month',next_next_weekly='next_next_week',next_next_monthly='next_next_month',default='default')[l.expiry],
               strike_selection=strike,sl_wait_seconds=l.sl_wait_seconds,wait_and_trade=dict(value=l.wait_points or l.wait_pct,is_percent=not l.wait_points))
        if l.day_from_start:x['day_from_start']=l.day_from_start
        if l.start_time:x.update(is_idle=True,start_time=str(l.start_time))
        elif l.idle:x.update(is_idle=True,event_idle=True)
        if l.hedge:x['is_dynamic_hedge_required']=True
        if l.on_start:
            x['on_start']=[dict(scope='leg',action='execute' if a.action=='execute_leg' else 'sq_off',
                leg_id=next(n for n,v in enumerate(c.legs,1) if v.id==a.leg_id),delay_seconds=a.delay_seconds) for a in l.on_start]
        if lock:=l.target_lock:
            m=(min(l.lots,o.max_lots or l.lots) if o.per_lot else 1)/100
            x['target_lock_trail']=dict(profit_reaches=lock.reaches_paise*m,lock_at=lock.floor_paise*m,
                increase_in_profit=(lock.step_paise or 0)*m,trail_by=(lock.increment_paise or 0)*m)
        for key,action in [('on_sl',l.after_stop),('on_target',l.after_target)]:
            if action:
                act=dict(scope='current_portfolio' if action.action=='sq_off_portfolio' else 'leg',
                         action={'sq_off_portfolio':'sq_off','sq_off_leg':'sq_off','execute_leg':'execute','re_execute_leg':'re_execute'}[action.action],max_count=action.max_count,opposite_position=action.opposite_position,delay_seconds=action.delay_seconds)
                if action.leg_id:act['leg_id']=next(j for j,leg in enumerate(c.legs,1) if leg.id==action.leg_id)
                if action.risk_on:act['risk_on']=action.risk_on
                if action.quantity!=100 or not action.quantity_percent:act['quantity']=dict(value=action.quantity,is_percent=action.quantity_percent)
                x[key]=[act]
        for k,r,a in [('sl',l.stop,l.on_stop),('target',l.target,l.on_target)]:
            if r:
                basis='strike' if r.unit.startswith('strike_') else 'underlying' if r.unit.startswith('spot_') else 'absolute_premium' if r.unit=='absolute_premium' else 'premium'
                if basis in ('underlying','strike') and (c.underlying=='synthetic' or o.slice_lots):
                    raise ValueError('Underlying risk requires unsliced spot or future prices')
                x[k+'_type']=basis
                x[k+'_value']=dict(value=r.value,is_percent=r.unit.endswith('percent'))
                if r.unit=='spot_level':x[k+'_absolute']=True
            if a:x['on_'+k]=[dict(action='re_entry',mode=a.mode,max_count=a.count,momentum_pct=a.momentum_pct,opposite_position=a.opposite_position,delay_seconds=a.delay_seconds)]
            if a and (a.quantity!=100 or not a.quantity_percent):x['on_'+k][0]['quantity']=dict(value=a.quantity,is_percent=a.quantity_percent)
        if t:=l.trail_points:
            x['sl_trail']=dict(trail_every=dict(value=t.every,is_percent=t.every_percent),
                               trail_by=dict(value=t.by,is_percent=t.by_percent))
        s['legs'].append(x)
    if o.per_lot:
        lots={min(l.lots,o.max_lots or l.lots) for l in c.legs}
        if len(lots)!=1:raise ValueError('Per-lot rupee risk requires equal lots across legs')
        multiple=lots.pop()
        for k in ('combined_sl_value','combined_target_value'):
            if k in s:s[k]['value']*=multiple
        for v in s.get('combined_sl_trail',{}).values():v['value']*=multiple
        for k in s.get('combined_target_lock_trail',{}):s['combined_target_lock_trail'][k]*=multiple
    if o.slice_lots:
        from slicing import validate
        validate(s)
    if any(l.idle or l.start_time or l.after_stop or l.after_target for l in c.legs) and (o.combined_wait_pct or o.premium_gap or o.leg_range_breakout):
        raise ValueError('Test delayed or action-driven legs separately from combined wait, premium gap and leg breakout')
    if o.reentry_wait_seconds:s['reentry_settings']['wait_seconds']=o.reentry_wait_seconds
    return s

def preview(c):
    spec=translate(c)
    if spec.get('dynamic_hedge_settings',{}).get('hedge_type')=='premium_based':
        for leg in spec['legs']:leg.pop('wait_and_trade',None)
    day=str(c.start_date)
    if c.start_date.weekday() not in c.weekdays:raise Gap('First date excluded by weekday')
    from .opening import attach
    attach(day,[dict(overrides=spec)],load)
    if 'carry' in spec:spec=dict(spec,sqoff_time='15:30:00')
    try:feed,audit=prepare(day,spec,*load(day))
    except FileNotFoundError as exc:raise Gap('Tick ZIP missing. No minute substitution.') from exc
    if not feed:raise Gap(audit.get('contract',audit['status']))
    states,_=feed
    if any(l.idle or l.start_time for l in c.legs):raise Gap('Delayed legs have no common preview time')
    if any(x['phase']=='cancelled' for x in states):raise Gap('Breakout only activated some legs. View their fills in the backtest.')
    if spec.get('underlying_range_breakout',{}).get('entry_at','').endswith('_on_low'):
        raise Gap('Directional breakout resolves CE and PE independently. See the backtest for entry times.')
    prices=[x['base'] for x in states]
    qty=[-x['direction']*x['qty'] if spec.get('qty_by_exposure') else -x['direction']*(x['qty']//x['leg']['lots'])*min(x['leg']['lots'],spec.get('max_lots',x['leg']['lots'])) for x in states]
    return dict(engine='tick',spot=round(audit['spot']*100),lot=states[0]['qty']//states[0]['leg']['lots'],step=round(states[0]['step']*100),
        prices=prices,value=sum(p*q for p,q in zip(prices,qty)),qty=qty,strikes=[round(x['strike']*100) for x in states],
        rights=[x['leg']['instrument_type'].upper() for x in states],expiries=[x['expiry'] for x in states],times=[audit[str(i)]['first'] for i in range(len(states))])

def one_day(task):
    day,jobs=task
    path=TICKS/(day+'_tick_data.zip')
    if not path.is_file():return day,'',{}
    from .opening import attach
    prior=attach(day,jobs,load)
    daily=[j for j in jobs if not j['overrides'].get('carry')]
    results=tick_run(day,daily) if daily else {}
    if len(jobs)!=len(daily):
        from .carry import replay_carry
        overnight=[j for j in jobs if j['overrides'].get('carry')]
        held,hashes=replay_carry(day,overnight)
        results.update(held)
        prior+=hashes
    if any(j.get('limits') for j in jobs):
        from .group_risk import apply_limits
        apply_limits(jobs,results,*load(day))
    return day,sha(path)+prior,results

def batch(configs):
    tasks={}
    policies={}
    for i,c in enumerate(configs):
        s=translate(c)
        limits={}
        for group,policy in [(('user',c.simulator_id),c.user_limits),(('strategy',c.simulator_id,s['strategy_tag']),c.tag_limits)]:
            if policies.setdefault(group,policy)!=policy:
                raise ValueError('Conflicting risk limits for '+' / '.join(group))
            if policy:
                if (c.tick_settings or TickSettings()).slice_lots:
                    raise ValueError('Group risk monitoring does not support sliced orders')
                limits[group]=policy
        days=(c.end_date-c.start_date).days+1
        if days>3660:raise ValueError('Maximum interval is 3660 days')
        for j in range(days):
            d=c.start_date+timedelta(days=j)
            if d.weekday() in c.weekdays:tasks.setdefault(str(d),[]).append(dict(new_portfolio_id=str(i),overrides=s,limits=limits))
    if not tasks:raise ValueError('No selected sessions')
    with ProcessPoolExecutor(max_workers=min(2,len(tasks))) as pool:
        outputs={day:(digest,result) for day,digest,result in pool.map(one_day,sorted(tasks.items()))}
    runs=[]
    for i,c in enumerate(configs):
        ds=Dataset(c.dataset) if c.fee_schedule!='gross' else None
        fills=[]
        ledger=[]
        held_until=None
        digest=hashlib.sha256()
        if c.user_limits or c.tag_limits:
            digest.update(json.dumps([x.model_dump(mode='json') for x in configs],sort_keys=True).encode())
        if ds:digest.update(ds.digest.encode())
        try:
            for day,(source,results) in outputs.items():
                d=date.fromisoformat(day)
                if not c.start_date<=d<=c.end_date or d.weekday() not in c.weekdays:continue
                if held_until and datetime.combine(d,c.entry)<=held_until:continue
                digest.update((day+source).encode())
                try:
                    if not source:raise Gap('Tick ZIP missing. No minute substitution.')
                    row=results[str(i)]
                    state=row['audit']['status']
                    if state not in ('ok','filtered','no breakout','gap not reached','hedge blocked'):raise Gap(str(row['audit'].get('contract',state)))
                    if c.tick_settings and c.tick_settings.carry:
                        if state=='filtered':continue
                        if row['trades']:
                            held_until=max(datetime.fromisoformat(t['exit_time']) for t in row['trades'])
                            d=held_until.date()
                    tariff=ds.fee(c,d) if ds else None
                    day_net=0
                    for x in sorted(row['trades'],key=lambda t:(t['exit_time'],t['leg_index'])):
                        leg=c.legs[x.get('parent_index',x['leg_index'])]
                        entry,exit=round(x['entry_price']*100),round(x['exit_price']*100)
                        buy,sell=(entry,exit) if x['action']=='buy' else (exit,entry)
                        qty=x['quantity']
                        fees=charges(buy*qty,sell*qty,tariff) if tariff else Fees(brokerage=0,exchange=0,stt=0,gst=0,sebi=0,stamp=0)
                        gross=(sell-buy)*qty
                        if 'orders' in x:
                            gross=sum(round(j['price']*100)*j['quantity']*(1 if (j['phase']=='entry')==(x['action']=='sell') else -1) for j in x['orders'])
                        if gross!=round(x['pnl_gross']*100):raise ValueError('Tick fill reconciliation failed')
                        def minute(t):
                            a=datetime.fromisoformat(t)
                            return a.hour*60+a.minute
                        fills.append(TickTrade(session=d,leg_id=leg.id,cycle=x['cycle'],reexecution=x.get('reexec',0),contract_id=f"{c.symbol} {x['expiry']} {x['strike']:g} {leg.right}",
                            expiry=date.fromisoformat(x['expiry']),strike_paise=round(x['strike']*100),right=leg.right,side=x['action'],quantity=qty,lot_size=x.get('lot_size'),hedge=x.get('hedge',False),
                            underlying_entry_paise=x.get('underlying_at_entry'),underlying_exit_paise=x.get('underlying_at_exit'),
                            entry_time=x['entry_time'],entry_quote_time=x.get('entry_quote_time'),exit_time=x['exit_time'],exit_quote_time=x.get('exit_quote_time'),entry_min=minute(x['entry_time']),exit_min=minute(x['exit_time']),
                            entry_paise=entry,exit_paise=exit,reason=x['exit_reason'],gross_paise=gross,fees=fees,net_paise=gross-fees.total))
                        day_net+=gross-fees.total
                    detail=row['audit'].get('contract','') if state in ('hedge blocked','filtered') else ''
                    if 'opening_gap_pct' in row['audit']:detail=f"Opening gap {row['audit']['opening_gap_pct']:+.4f}% "+detail
                    if 'hedge_failure' in row['audit']:detail='Hedge unavailable at '+row['audit']['hedge_failure']
                    if row['audit'].get('order_events'):detail=(detail+' '+' | '.join(row['audit']['order_events'])).strip()
                    ledger.append(Daily(session=d,status='filtered' if state=='filtered' else 'ok' if row['trades'] else 'no_signal',net_paise=day_net,detail=detail))
                except Gap as exc:ledger.append(Daily(session=d,status='incomplete',net_paise=None,detail=str(exc)))
        finally:
            if ds:ds.close()
        if c.tick_settings and c.tick_settings.carry:
            ledger=sorted(ledger,key=lambda x:x.session)
            if not ledger:ledger.append(Daily(session=c.start_date,status='filtered',net_paise=0,detail='No complete holding window'))
        if not ledger:raise ValueError('No eligible weekdays')
        uid=hashlib.sha256(('tick'+digest.hexdigest()+c.model_dump_json()).encode()).hexdigest()
        runs.append(TickResult(run_id=uid,manifest_sha256=digest.hexdigest(),config=c,trades=tuple(fills),daily=tuple(ledger),metrics=metrics(c,fills,ledger)))
    return runs
