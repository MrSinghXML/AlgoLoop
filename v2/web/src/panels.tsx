import {CarryMonitoring} from './carry'
import type {Config,Dataset,M} from './main'
import {Num,Select,Toggle} from './main'
export type Settings=M['TickSettings']
export const defaults:Settings={
 carry:null,entry_order_type:'market',entry_limit_adjust:0,entry_limit_percent:false,entry_wait_seconds:0,reentry_wait_seconds:0,on_entry_wait_action:'none',fail_leg_action:'exit_placed_legs',
 order_execution_mode:'start_time',execution_based_on:'none',entry_target_value:null,execution_adjust_price:0,execution_percent:false,execution_rounding:0,
 strategy_range_breakout:null,qty_by_exposure:0,underlying_gap_conditions:null,premium_hedge:null,hedge_round:0,leg_trail_sl:null,leg_trail_target:null,trail_after_cost:false,wait_monitor:null,force_wait:false,force_seconds:0,force_adjust:0,force_percent:false,
 reentry_start:'09:15:10',reentry_end:'15:25:00',trigger_type:'none',trigger_buffer:0,trigger_percent:false,reentry_order:'limit',limit_adjust:0,limit_percent:false,
 leg_reexecute_delay:0,leg_safety:3,leg_reexecute:null,no_reexecute_on_cost:false,reuse_strike:false,skip_wait:false,portfolio_max:0,
 entry_quote:'first_tick',action_policy:'mtquant_122',hedge_distance:5,hedge_exit:'leg_sq_off',product:'NRML',strategy_tag:'DEFAULT',buy_first:true,sequential:false,leg_delay:0,per_lot:false,broker_sl:false,broker_target:false,slice_lots:0,slice_seconds:1,slice_exit:false,comparison:null,width:0,reexecute_sl:0,reexecute_target:0,reexecute_delay:0,safety_seconds:5,end_time:null,max_lots:0,premium_gap:0,underlying_range_breakout:null,leg_range_breakout:null,combined_wait_pct:0,cancel_other:false,ce_profit:0,ce_loss:0,pe_profit:0,pe_loss:0,combined_sl_wait_seconds:0,sqoff_only_loss_making_legs:false,leg_sl:null,leg_target:null,combined_sl:null,combined_target:null,reentry:null,delay_seconds:0,at_original:true,no_reentry_after_end:true,no_reentry_on_cost:true,trail_wait:false}
export function Panels({tab,c,patch,ds}:{tab:number,c:Config,patch:(v:Partial<Config>)=>void,ds:Dataset[]}){
 const o={...defaults,...c.tick_settings}
 const set=(x:Partial<Settings>)=>patch({tick_settings:{...o,...x}})
 const num=(k:keyof Settings,label:string)=><Num label={label} value={o[k] as number||null} set={x=>set({[k]:x})}/>
 const check=(k:keyof Settings,label:string)=><Toggle label={label} v={!!o[k]} set={x=>set({[k]:x})}/>
 function monitor(k:'leg_sl'|'leg_target'|'combined_sl'|'combined_target'|'reentry'|'leg_trail_sl'|'leg_trail_target'|'leg_reexecute'|'wait_monitor',label:string){
 const m=o[k];return <div className="couple"><Select label={label} v={m?.type??'realtime'} items={['realtime','interval','minute_close']} set={type=>set({[k]:type==='realtime'?null:{type,value:1}})}/>{m&&<Num label={m.type==='interval'?'Seconds':'Minutes'} value={m.value} set={value=>set({[k]:{...m,value}})}/>}</div>
 }
 const br=o.strategy_range_breakout
 const setBreakout=(v:Partial<NonNullable<Settings['strategy_range_breakout']>>)=>{if(br)set({strategy_range_breakout:{...br,...v}})}
 const gap=o.underlying_gap_conditions
 const comp=o.comparison
 const h=o.premium_hedge
 const adjustHedge=(delta:Partial<NonNullable<Settings['premium_hedge']>>)=>{if(h)set({premium_hedge:{...h,...delta}})}
 const action=(k:'reexecute_sl'|'reexecute_target',label:string)=><div className="couple"><Select label={label} v={o[k]?'ReExecute':'None'} items={['None','ReExecute']} set={x=>set({[k]:x==='None'?0:1})}/>{o[k]>0&&num(k,'Count')}</div>
 return <div className="nativePanels">
 {tab===1&&(['underlying_range_breakout','leg_range_breakout'] as const).map((k,i)=>{
 const r=o[k],name=i?'Leg Range Breakout':'Underlying Breakout'
 return <fieldset key={k}><legend>{i?'Legs':'Underlying'} Range Breakout</legend><Toggle label={name} v={!!r} set={b=>set({[k]:b?{range_end_time:'09:30:00',buffer:0,entry_at:'any',opposite_side_sl:false,monitoring_minutes:0,one_side_entry_only:false,buffer_percent:false,excluded_leg_ids:[]}:null})}/>
 {r&&<><div className="couple"><label>Start Time<b>{c.entry}</b></label><label>Range End Time<input type="time" step={1} value={r.range_end_time} onChange={e=>set({[k]:{...r,range_end_time:e.target.value}})}/></label><Num label="Range Buffer" value={r.buffer} set={buffer=>set({[k]:{...r,buffer}})}/></div>
 <div className="couple"><Toggle label="Buffer in %" v={!!r.buffer_percent} set={buffer_percent=>set({[k]:{...r,buffer_percent}})}/>
 <Num label="Candle Close Minutes (0 = Realtime)" value={r.monitoring_minutes??0} set={monitoring_minutes=>set({[k]:{...r,monitoring_minutes}})}/></div>
 {i?<><Toggle label="Opposite Side SL" v={r.opposite_side_sl} set={opposite_side_sl=>set({[k]:{...r,opposite_side_sl}})}/>
 <fieldset><legend>Enter at Range End without Breakout</legend><div className="couple">{c.legs.map((l,j)=>{
 const ids=r.excluded_leg_ids??[]
 return <Toggle key={l.id} label={l.id+' '+l.right} v={ids.includes(j+1)} set={b=>set({leg_range_breakout:{...r,excluded_leg_ids:b?[...ids,j+1]:ids.filter(id=>id!==j+1)}})}/>
 })}</div></fieldset></>:<><Select label="Entry At" v={r.entry_at} items={['any','range_low','range_high','ce_on_high_pe_on_low','pe_on_high_ce_on_low']} set={entry_at=>set({[k]:{...r,entry_at,one_side_entry_only:false}})}/>
 {r.entry_at.endsWith('_on_low')&&<Toggle label="One Side Entry Only" v={!!r.one_side_entry_only} set={one_side_entry_only=>set({underlying_range_breakout:{...r,one_side_entry_only}})}/>}</>}</>}</fieldset>})}
 {tab===1&&<fieldset><legend><Toggle label="Strategy Range Breakout" v={!!br} set={b=>set({strategy_range_breakout:b?{strategy_for_breakout:'long_straddle',underlying:'spot',monitoring:'rolling',based_on:'start',breakout_minutes:0,range_end_time:null,value:5,is_percent:true,execute_actions:'portfolio'}:null})}/></legend>
 {br&&<>
 <div className="couple"><Select label="Strategy" v={br.strategy_for_breakout} items={['long_straddle','short_straddle','long_strangle','short_strangle','long_call','short_call','long_put','short_put']} set={strategy_for_breakout=>setBreakout({strategy_for_breakout})}/>
 <Select label="Underlying" v={br.underlying} items={['spot','future','implied']} set={underlying=>setBreakout({underlying})}/></div>
 <div className="couple"><label>Start Time<b>{c.entry}</b></label><label>Range End Time<input disabled={!!br.breakout_minutes} type="time" step="1" value={br.range_end_time??''} onChange={e=>setBreakout({range_end_time:e.target.value||null})}/></label><Num label="Breakout Minutes" value={br.breakout_minutes||null} set={breakout_minutes=>setBreakout({breakout_minutes})}/></div>
 <div className="couple"><Select label="Based On" v={br.based_on} items={['start','high','low','average']} set={based_on=>setBreakout({based_on})}/><Select label="Monitoring" v={br.monitoring} items={['rolling','static']} set={monitoring=>setBreakout({monitoring})}/></div>
 <div className="couple"><Num label="Breakout Value" value={br.value} set={value=>setBreakout({value})}/><Toggle label="%" v={br.is_percent} set={is_percent=>setBreakout({is_percent})}/><Select label="Execute Action" v={br.execute_actions} items={['portfolio','ce_legs','pe_legs','buy_legs','sell_legs']} set={execute_actions=>setBreakout({execute_actions})}/></div>
 <small>Signed premium · 5-second checks · Orders become eligible one second later.</small></>}</fieldset>}
 {tab===2&&<>
 <fieldset><legend><Toggle label="Underlying Gap-Up / Gap-Down Conditions" v={!!gap} set={b=>set({underlying_gap_conditions:b?{min_gap_up:0,max_gap_up:0,min_gap_down:0,max_gap_down:0}:null})}/></legend>
 {gap&&<>{(['up','down'] as const).map(side=><div className="couple" key={side}>{(['min','max'] as const).map(bound=>{
 const k=(bound+'_gap_'+side) as keyof typeof gap
 return <Num key={k} label={(bound==='min'?'Min':'Max')+' Gap-'+(side==='up'?'Up':'Down')+' %'} value={gap[k]||null} set={x=>set({underlying_gap_conditions:{...gap,[k]:x}})}/>
 })}</div>)}<small>Spot open vs previous closing print. Missing previous weekday data marks the session incomplete.</small></>}</fieldset>
 <fieldset><legend>Combined Wait & Trade Settings</legend>{num('combined_wait_pct','Wait & Trade Value %')}<p>Both legs must have a quote.</p></fieldset>
 <fieldset><legend>Leg’s Settings</legend><p>Wait & Trade accepts points or a signed percentage.</p>{check('cancel_other','If One Side Activated, then Cancel Other Side.')}</fieldset>
 <fieldset><legend>Wait & Trade Settings</legend>{check('trail_wait','Trail Wait & Trade')}{num('premium_gap','Premium Gap')}{monitor('wait_monitor','Wait & Trade Monitoring')}
 <Toggle label="Force Execute Other Legs On Hit" v={o.force_wait} set={v=>set({force_wait:v,cancel_other:v?false:o.cancel_other})}/>
 {o.force_wait&&<><div className="couple">{num('force_seconds','Force Execute Time (Sec.)')}{num('force_adjust','Force Price Adjust')}{check('force_percent','%')}</div><small>First time or price condition wins. Price uses the original reference.</small></>}</fieldset>
 <div>{(['ce','pe'] as const).map(d=><fieldset key={d}><legend>All {d.toUpperCase()} Legs Combined P&L (Rupees Only)</legend><div className="couple">{num((d+'_profit') as keyof Settings,'Max Profit')}{num((d+'_loss') as keyof Settings,'Max Loss')}</div></fieldset>)}</div></>}
 {tab===3&&<>
 <div>{check('trail_wait','Trail Wait & Trade')}{num('width','Straddle Width Multiplier')}{num('leg_delay','Delay Between Legs in Sec.')}</div>
 <div><fieldset><legend>Order Slicing Settings</legend><Select label="Slicing Type" v={o.slice_lots?'TimeSliced':'NotReqd'} items={['NotReqd','TimeSliced']} set={v=>set({slice_lots:v==='TimeSliced'?1:0,slice_exit:false})}/>
 {!!o.slice_lots&&<div className="couple">{num('slice_lots','Lots Per Order')}{num('slice_seconds','Wait in Seconds')}</div>}<small>Use scheduled gross market orders for slicing.</small></fieldset>{check('cancel_other','If One Side Activated, then Cancel Other Side.')}</div>
 <fieldset><legend><Toggle label="Premium Comparison Monitoring" v={!!comp} set={b=>set({comparison:b?{action:'none',difference_percent:20,min_points:0,min_hold_seconds:5,leg_sq_off:'high_premium'}:null})}/></legend>
 <p>Compare the first active CE and PE legs.</p>
 {comp&&<><div className="couple">{(['difference_percent','min_points','min_hold_seconds'] as const).map((k,i)=><Num key={k} label={['Difference Percentage','Min Points','Min Hold for Seconds'][i]} value={comp[k]} set={x=>set({comparison:{...comp,[k]:x}})}/>)}</div><Select label="Which Leg to SqOff" v={comp.leg_sq_off} items={['high_premium','low_premium']} set={leg_sq_off=>set({comparison:{...comp,leg_sq_off}})}/><Select label="Action" items={['none','on_sl','on_target']} v={comp.action??'none'} set={action=>set({comparison:{...comp,action}})}/></>}</fieldset></>}
 {tab===4&&<>
 <div><label>Leg action behaviour<select value={o.action_policy} onChange={e=>set({action_policy:e.target.value as Settings['action_policy']})}><option value="mtquant_122">mtQuant 1.0.2.122 (observed)</option><option value="guide">Guide</option></select></label><p>{o.action_policy==='guide'?'Current portfolio closes all legs. Leg re-execution waits for a later second.':'Current portfolio leaves siblings open in the observed run. To close a sibling, use SqOff_Leg. Same-second leg re-execution is allowed.'}</p>{check('no_reentry_after_end','NO ReEntry / ReExecute after Portfolio End Time.')}<fieldset><legend>Execute / ReExecute Delays for Portfolio</legend>{num('reexecute_delay','In Seconds')}{num('safety_seconds','Portfolio ReExecution Safety Seconds')}</fieldset></div>
 <fieldset><legend>Portfolio ReExecute Counts</legend>{num('reexecute_sl','OnSL ReExecute Count')}{num('reexecute_target','OnTarget ReExecute Count')}{num('portfolio_max','Max ReExecute Count (0 = no overall cap)')}</fieldset>
 <fieldset><legend>Leg ReExecute Settings</legend>
 <div className="couple">{num('leg_reexecute_delay','Other Leg Delay (Sec.)')}{num('leg_safety','Safety Seconds')}</div>
 {monitor('leg_reexecute','Leg ReExecute Monitoring')}
 {check('reuse_strike','No Strike Change for ReExecute')}{check('skip_wait','No Wait & Trade for ReExecute')}{check('no_reexecute_on_cost','No ReExecute if Moved SL to Cost')}</fieldset>
 <fieldset><legend>ReEntry Settings</legend><div className="couple">{monitor('reentry','ReEntry Monitoring')}{num('delay_seconds','Min Delay In ReEntry (Sec.)')}</div>{o.carry&&<Toggle label="Only on Execution Day" v={o.carry.only_on_execution_day} set={only_on_execution_day=>set({carry:{...o.carry!,only_on_execution_day}})}/>}{check('at_original','ReEntry at Original Entry Price')}{check('no_reentry_on_cost','NO ReEntry if Moved SL to Cost')}
 <div className="couple"><label>Monitor Start Time<input type="time" step={1} value={o.reentry_start} onChange={e=>set({reentry_start:e.target.value})}/></label><label>Monitor End Time<input type="time" step={1} value={o.reentry_end} onChange={e=>set({reentry_end:e.target.value})}/></label></div>
 <div className="couple"><Select label="Trigger Type" v={o.trigger_type} items={['none','entry_price','sl_price']} set={trigger_type=>set({trigger_type,trigger_buffer:0})}/>
 {o.trigger_type!=='none'&&<>{num('trigger_buffer','Trigger Buffer')}{check('trigger_percent','Buffer %')}</>}</div>
 <div className="couple"><Select label="ReEntry Order Type" v={o.reentry_order} items={['market','limit','sl_limit']} set={reentry_order=>set({reentry_order,limit_adjust:0,reentry_wait_seconds:0,...(!o.entry_wait_seconds?{on_entry_wait_action:"none"}:{})})}/>
 {o.reentry_order!=='market'&&<>{num('limit_adjust','Limit Price Adjust')}{check('limit_percent','Adjust %')}</>}</div>
 {o.reentry_order==='sl_limit'&&<div className="couple"><Num label="Wait Seconds" value={o.reentry_wait_seconds||null} set={reentry_wait_seconds=>set({reentry_wait_seconds,...(!reentry_wait_seconds&&!o.entry_wait_seconds?{on_entry_wait_action:'none'}:{})})}/><WaitAction o={o} set={set}/></div>}
 <small>Simulated at eligible LTP. No order-book queue simulation.</small></fieldset>
 <fieldset><legend>Leg Actions</legend>{c.legs.map((l,i)=>(['after_stop','after_target','on_stop','on_target'] as const).map(k=>{
 const a=l[k]
 if(!a||'action' in a&&a.action==='sq_off_portfolio')return null
 const change=(v:Partial<typeof a>)=>patch({legs:c.legs.map((leg,j)=>i!==j?leg:{...leg,[k]:{...a,...v}})})
 const title=l.id+' '+(k.endsWith('stop')?'On Stoploss':'On Target')
 return <div className="couple" key={l.id+k}><Num label={title+' Delay (Sec.)'} value={a.delay_seconds??0} set={delay_seconds=>change({delay_seconds})}/>
 {(!('action' in a)||a.action==='re_execute_leg')&&<Toggle label={title+' Opposite Position'} v={!!a.opposite_position} set={opposite_position=>change({opposite_position})}/>}
 {(!('action' in a)||a.action==='re_execute_leg')&&<><Num label="Quantity" value={a.quantity??100} set={quantity=>change({quantity})}/><Toggle label="% of original" v={a.quantity_percent??true} set={quantity_percent=>change({quantity_percent})}/></>}
 {'action' in a&&a.action==='re_execute_leg'&&<Num label="Risk On (steps)" value={a.risk_on??0} set={risk_on=>change({risk_on})}/>}</div>
 }))}</fieldset></>}
 {tab===5&&<>{o.carry&&<CarryMonitoring rule={o.carry} change={carry=>set({carry})}/>}<div><fieldset><legend>Leg Target Monitoring</legend>{monitor('leg_target','Target')}{monitor('leg_trail_target','Trail Target')}</fieldset><fieldset><legend>Leg Stoploss Monitoring</legend>{monitor('leg_sl','SL')}{monitor('leg_trail_sl','Trail SL')}</fieldset></div><fieldset><legend>Combined Target & SL Monitoring</legend>{monitor('combined_target','Target Monitoring')}{monitor('combined_sl','SL Monitoring')}</fieldset><fieldset><legend>ReEntry Settings</legend>{monitor('reentry','ReEntry Monitoring')}</fieldset></>}
 {tab===6&&<>
 <fieldset><legend>Dynamic Hedge Settings</legend>
 <Select label="Hedge Type" items={['Fixed Distance','Premium Based']} v={h?'Premium Based':'Fixed Distance'} set={v=>set({hedge_round:0,premium_hedge:v==='Fixed Distance'?null:{min_distance:5,max_distance:20,min_premium:0,max_premium:0,strike_step:0,max_ce_pe_spread:0,spread_percent:false,fail_action:'stop_portfolio'}})}/>
 {!h?<div className="couple">{num('hedge_distance','Fixed Distance')}{num('hedge_round','Strike Round')}</div>:<>
 <div className="couple"><Num label="Minimum Hedge Distance" value={h.min_distance} set={min_distance=>adjustHedge({min_distance})}/><Num label="Maximum Hedge Distance" value={h.max_distance} set={max_distance=>adjustHedge({max_distance})}/></div>
 <div className="couple"><Num label="Minimum Premium" value={h.min_premium} set={min_premium=>adjustHedge({min_premium})}/><Num label="Maximum Premium" value={h.max_premium} set={max_premium=>adjustHedge({max_premium})}/></div>
 <Select label="Unsatisfied Condition Action" v={h.fail_action} items={['stop_portfolio','ignore_field']} set={fail_action=>adjustHedge({fail_action})}/></>}
 </fieldset>
 {h&&<fieldset><legend>Optional Fields</legend>
 <div className="couple"><Num label="Max CE / PE Spread" value={h.max_ce_pe_spread} set={max_ce_pe_spread=>adjustHedge({max_ce_pe_spread})}/><Toggle label="%" v={h.spread_percent} set={spread_percent=>adjustHedge({spread_percent})}/></div>
 <label title="The tick archive contains last trades only">Max Bid / Ask Spread<input disabled value="Unavailable on LTP" readOnly/></label>
 <Num label="Strike Step" value={h.strike_step} set={strike_step=>adjustHedge({strike_step})}/><Toggle label="Select Only 500 Strikes" v={h.strike_step===500} set={b=>adjustHedge({strike_step:b?500:0})}/>
 </fieldset>}
 <fieldset><legend>Hedge Leg SqOff</legend><Select label="SqOff On" v={o.hedge_exit} items={['leg_sq_off','portfolio_sq_off']} set={hedge_exit=>set({hedge_exit})}/><p>Tick Hedge Req on the sell leg. {h?'Distance is from ATM.':'Distance is from the sold strike.'}</p></fieldset></>}
 {tab===7&&<>
 <div><Select label="Target Type" items={['None','CombinedProfit']} v={c.profit_paise?'CombinedProfit':'None'} set={x=>patch({profit_paise:x==='None'?null:250000})}/>
 {c.profit_paise!==null&&<Num label="Combined Profit" value={c.profit_paise} scale={100} set={profit_paise=>patch({profit_paise})}/>}{action('reexecute_target','On Target')}</div>
 <fieldset><legend>Portfolio Profit Protection</legend><Toggle label="Lock & Trail" v={!!c.lock} set={b=>patch({lock:b?{reaches_paise:250000,floor_paise:100000,step_paise:null,increment_paise:null}:null})}/>
 {c.lock&&<div className="quad">{(['reaches_paise','floor_paise','step_paise','increment_paise'] as const).map((k,i)=><Num key={k} label={['If Profit Reaches','Lock Minimum Profit At','For Every Increase In Profit By','Trail Profit By'][i]} value={c.lock![k]} scale={100} set={x=>patch({lock:{...c.lock!,[k]:i>1?x||null:x}})}/>)}</div>}</fieldset></>}
 {tab===8&&<>
 <div><Select label="Stoploss Type" items={['None','CombinedLoss']} v={c.loss_paise!==null?'CombinedLoss':'None'} set={x=>patch(x==='None'?{loss_paise:null,trail_paise:null,tick_settings:{...o,combined_sl_wait_seconds:0,sqoff_only_loss_making_legs:false,reexecute_sl:0}}:{loss_paise:250000})}/>
 {c.loss_paise!==null&&<Num label="Combined Loss" value={c.loss_paise} scale={100} set={loss_paise=>patch({loss_paise})}/>}{action('reexecute_sl','On Stoploss')}</div>
 <div>{check('sqoff_only_loss_making_legs','On SL SqOff only Loss Making Legs.')}{num('combined_sl_wait_seconds','SL Wait Seconds')}<Toggle label="Move SL to Cost" v={c.move_to_cost} set={move_to_cost=>patch({move_to_cost,tick_settings:{...o,trail_after_cost:move_to_cost&&o.trail_after_cost}})}/>{c.move_to_cost&&check('trail_after_cost','Trail SL Only After Move SL to Cost')}</div>
 <fieldset><legend>Portfolio SL Trailing</legend><Toggle label="Trail SL" v={!!c.trail_paise} set={b=>patch({trail_paise:b?{every:100000,by:50000}:null})}/>
 {c.trail_paise&&<div className="couple">{(['every','by'] as const).map((k,i)=><Num key={k} label={i?'Trail SL By':'For Every Increase In Profit By'} value={c.trail_paise![k]} scale={100} set={x=>patch({trail_paise:{...c.trail_paise!,[k]:x}})}/>)}</div>}</fieldset></>}
 {tab===9&&<><div><label>Exit Order Type<select><option>MARKET</option></select></label><label>SqOff Time<input type="time" step={1} value={c.square_off} onChange={e=>patch({square_off:e.target.value})}/></label>{!!o.slice_lots&&check('slice_exit','Slice Exit Orders as Entry Orders')}</div><fieldset><legend>Portfolio End Time</legend><label>Last Entry<input type="time" step={1} value={o.end_time??c.square_off} onChange={e=>set({end_time:e.target.value||null})}/></label>{check('no_reentry_after_end','NO ReEntry after End Time')}</fieldset></>}
 {tab===10&&<><fieldset><legend>At Broker</legend>{check('broker_sl','Place Leg Stoploss at Broker')}{check('broker_target','Place Leg Target at Broker')}<p>Recorded in historical reports. Broker resting orders are not simulated.</p></fieldset><fieldset><legend>Historical Slippage</legend><div className="couple"><Num label="Ticks" value={c.slippage_ticks||null} set={slippage_ticks=>patch({slippage_ticks,slippage_bps:0})}/><Num label="Basis points" value={c.slippage_bps||null} set={slippage_bps=>patch({slippage_ticks:0,slippage_bps})}/></div><p>Adverse on entry and exit. Basis points round up to the next tick. 100 bps = 1%.</p></fieldset><fieldset><legend>Charges</legend><Select label="Fee schedule" v={c.fee_schedule} items={ds.find(x=>x.id===c.dataset)?.schedules??['gross']} set={fee_schedule=>patch({fee_schedule})}/><Num label="Capital ₹" scale={100} value={c.capital_paise} set={capital_paise=>patch({capital_paise})}/></fieldset></>}
 </div>
}
export function WaitAction({o,set}:{o:Settings,set:(p:Partial<Settings>)=>void}){
 return <label title="Applies to timed SL_LIMIT orders. An unfilled order can remain open, be cancelled or convert to market at the next available price.">On Wait Seconds<select disabled={!o.entry_wait_seconds&&!o.reentry_wait_seconds} value={o.on_entry_wait_action} onChange={e=>set({on_entry_wait_action:e.target.value as Settings['on_entry_wait_action']})}><option value="none">None</option><option value="cancel_order">CancelOrder</option><option value="convert_to_market">ConvertToMarket</option></select></label>
}
