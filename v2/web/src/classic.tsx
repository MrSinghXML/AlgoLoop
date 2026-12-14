import {CarryFields,overnight} from './carry'
import {EntryMode} from './entryMode'
import {StartActions} from './startActions'
import {MarketFields,markets,expiries} from './markets'
import {Panels,defaults,WaitAction} from './panels'
import {Strike,Action,Amount,valueRule} from './legFields'
import type {Ladder} from './legFields'
import {useState,useEffect,useRef} from 'react'
import {TagSelect,tagName} from './strategyTags'
import type {Tag} from './strategyTags'
import {Trailing} from './Trailing'
import {initial,leg,Select,Num,Toggle,days,money} from './main'
import type {Config,Leg,Dataset,Result} from './main'
import {Infinity as Logo, RefreshCw} from 'lucide-react'
export function Title({title,close}:{title:string,close?:()=>void}){
 return <div className="caption"><Logo color="#56cacf" size={30}/><b><span>Algo</span>Loop</b><strong>{title}</strong><i/><button title="Help" onClick={()=>window.open('/guide','_blank')}>?</button>{close&&<button title="Close" onClick={close}>×</button>}</div>
}
const tabs=['Execution Parameters','Range Breakout','Extra Conditions','Other Settings','ReExecute','Monitoring','Dynamic Hedge','Target Settings','Stoploss Settings','Exit Settings','At Broker','Security']
const headings=['ID','','LTP','Idle','B/S','CE/PE','Lots','Expiry','Strike','Hedge Req $','Wait & Trade','Target','TGT Value','Trail TGT','Stoploss','SL Value','Trail SL','SL Wait','On Target','Tgt Portfolio Name / Count','On Stoploss','SL Portfolio Name / Count','On Start Action $','Day From Start','Start Time','Spread Limit']
export function Classic({tags,createTag,v2,engine,cfg,title,ds,done,close,advanced,payoff,remarks}:{tags:Tag[],createTag:(s:string)=>string,v2:boolean,engine:'tick'|'minute',cfg:Config,title:string,ds:Dataset[],done:(n:string,c:Config,note:string)=>void,close:()=>void,advanced:(n:string,c:Config)=>void,payoff:(c:Config)=>void,remarks:string}){
 const [c,set]=useState(cfg),[name,rename]=useState(title),[note,remark]=useState(remarks)
 const tick=engine==='tick'
 const startColumn=v2||c.legs.some(l=>l.on_start?.length)
 const [premium,togglePremium]=useState(false)
 const [strikeMode,strikeType]=useState(c.legs.some(l=>l.strike.mode==='fixed')?'Both':'Relative')
 const [ladder,chain]=useState<Record<string,Ladder>>({})
 const [byDte,useDte]=useState(!!cfg.dte.length)
 useEffect(()=>{chain({})
 const abort=new AbortController()
 const [h,m]=c.entry.split(':').map(Number)
 const query=new URLSearchParams({day:c.start_date,symbol:c.symbol,engine,venue:c.venue,dataset:c.dataset,entry_min:String(h*60+m)})
 fetch('/ladder?'+query,{signal:abort.signal}).then(async r=>{const data=r.ok?await r.json():{};if(!abort.signal.aborted)chain(data)}).catch(()=>{if(!abort.signal.aborted)chain({})})
 return ()=>abort.abort()},[engine,c.start_date,c.symbol,c.venue,c.dataset,c.entry])
 const o={...defaults,...c.tick_settings}
 const [idx,focus]=useState(0),[tab,select]=useState(0),[lots,size]=useState(1),[preset,choose]=useState('Custom')
 const [dte,setDte]=useState(c.dte.join(',')),[dayList,toggle]=useState(false)
 const [spot,quote]=useState<{spot:number,lot:number,step:number,strikes?:number[],rights?:string[],prices:(number|null)[],value:number|null}|null>(null)
 const version=useRef(0)
 const patch=(x:Partial<Config>)=>{
  version.current++;quote(null)
  if(x.symbol||x.venue||x.dataset||x.entry||x.start_date)chain({})
  set({...c,...x})
 }
 const update=(i:number,x:Partial<Leg>)=>patch({legs:c.legs.map((l,j)=>i===j?{...l,...x}:l)})
 const active=c.legs[idx]??c.legs[0]
 const setOpt=(x:Partial<typeof defaults>)=>patch({tick_settings:{...o,...x}})
 const config=()=>({...c,dte:byDte&&dte.trim()?dte.split(',').map(Number):[]})
 const fixedDates=Array.from(new Set([...Object.values(ladder).map(x=>x.expiry),c.default_expiry].filter((x):x is string=>!!x))).sort()
 const ladderFor=(l:Leg)=>l.expiry==='default'?Object.values(ladder).find(x=>x.expiry===c.default_expiry):ladder[l.expiry]
 const nativeStep=ladderFor(active)?.step
 function setStep(step:number|null){
  const next=step??nativeStep
  patch({strike_step:step,legs:c.legs.map(l=>{
   if(l.value_selection||!next)return l
   const v=l.strike
   if(v.mode==='fixed'&&Math.abs(v.value/next-Math.round(v.value/next))>1e-7)return {...l,strike:{...v,value:0}}
   const old=c.strike_step??ladderFor(l)?.step
   if(v.mode==='points'&&old&&Number.isInteger(v.value/old))return {...l,strike:{...v,mode:'steps',value:v.value/old}}
   return l
  })})
 }
 const listing=markets(engine,ds.find(x=>x.id===c.dataset))
 const available=listing.some(x=>x.venue===c.venue&&x.symbol===c.symbol)
 const dates=expiries(listing,c)
 const add=()=>{const id=Array.from({length:24},(_,i)=>'L'+(i+1)).find(x=>!c.legs.some(l=>l.id===x));if(id){patch({legs:[...c.legs,{...leg(id,'CE'),lots,expiry:active.expiry,strike:{mode:!premium&&strikeMode==='Normal'?'fixed':'atm',value:0,match:'nearest',tolerance:null},value_selection:premium?valueRule('premium','CE'):null,side:'buy',wait_pct:0,stop:null,on_stop:null}]});focus(c.legs.length)}}
 async function refresh(){
 const id=++version.current
 try{
 const res=await fetch('/preview?engine='+engine,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(config())})
 const x=await res.json();if(id!==version.current)return
 if(!res.ok){quote(null);alert(typeof x.detail==="string"?x.detail:JSON.stringify(x.detail))}else quote(x)
 }catch(e){if(id===version.current){quote(null);alert(String(e))}}
 }
 const setPreset=(s:string)=>{
 choose(s)
 if(s==='Custom')return
 const spread=s.includes('Spread')
 const legs:Leg[]=[0,1].map(i=>({...leg('L'+(i+1),spread?(s.startsWith('Bull')?'CE':'PE'):i?'PE':'CE'),side:spread?(i?'sell':'buy'):s.startsWith('Long')?'buy':'sell',lots,expiry:active.expiry,stop:null,on_stop:null,wait_pct:0,
 strike:{mode:s.includes('Strangle')||spread?'steps':'atm',value:s.includes('Strangle')?(i?-1:1):spread?i*(s.startsWith('Bull')?1:-1):0,match:'nearest',tolerance:null}}))
 focus(0);patch({legs})
 }
 function risk(l:Leg,i:number,key:'target'|'stop'){
 const x=l[key],k=key==='target'?'on_target':'on_stop'
 const selected=x?.unit==='percent'?'points':x?.unit==='spot_percent'?'spot_points':x?.unit==='strike_percent'?'strike_points':x?.unit??'none'
 const title=selected==='strike_points'?'Track movement from the selected strike. Buy CE and Sell PE gain on an increase. Sell CE and Buy PE gain on a decrease.':selected==='spot_points'?'Track points or % from the underlying price at entry. Choose Underlying Level for a fixed price.':selected==='absolute_premium'?'Enter the option price at which to exit.':'Enter points or append % to use a percentage.'
 return <><td><select title={title} aria-label={(key==='target'?'Target ':'Stoploss ')+l.id} value={selected} onChange={e=>{
 const unit=e.target.value
 if(unit==='none')update(i,{[key]:null,[k]:null,[key==='target'?'after_target':'after_stop']:null,...(key==='stop'?{sl_wait_seconds:0,trail_points:null}:{})})
 else update(i,{[key]:{unit,value:x?.value??25},...(key==='stop'&&unit!=='points'?{trail_points:null}:{})})
 }}><option value="none">None</option><option value="points">Premium</option>
 {tick&&<option value="absolute_premium">AbsolutePremium</option>}
 {(tick||key==='stop')&&<option value="spot_points">Underlying</option>}
 {tick&&<><option value="spot_level">Underlying Level</option><option value="strike_points">Strike</option></>}</select></td>
 <td title={title}><Amount label={key+' value '+l.id} value={x?.value??0} percent={!!x?.unit.endsWith('percent')} disabled={!x} allowPercent={selected!=='spot_level'&&selected!=='absolute_premium'} change={(value,pct)=>update(i,{[key]:{value,unit:pct?selected.replace('points','percent'):selected}})}/></td></>
 }
 return <div className="shade"><div className="classic">
 <Title title={' - Create Options Portfolio'+(v2?' V2':'')} close={close}/>
 <div className="classicBody">
 <div className="classicTop">
 <div><div className="info">Default Portfolio Settings <a href="/guide" target="_blank">Help</a><b>{c.symbol} {spot?money(spot.spot):''}</b>{spot?.value!=null&&<b style={{color:'green'}}>{spot.value>=0?'Receive':'Pay'} Premium {money(Math.abs(spot.value))}</b>}<b>Lot Size {spot?.lot??ladderFor(active)?.lot??'—'}</b></div>
 <div className="inlineFields">
 <MarketFields c={c} list={listing} patch={patch} step={l=>ladderFor(l)?.step}/>
 <label title="Use a rolling expiry or select a listed date. Legs set to Default keep that date until it expires.">Expiry<select aria-label="Expiry" value={active.expiry==='default'?c.default_expiry??'':active.expiry} onChange={e=>{
 const selected=e.target.value
 const pinned=fixedDates.includes(selected)
 const expiry:Leg['expiry']=pinned?'default':selected as Leg['expiry']
 patch({default_expiry:pinned?selected:null,legs:c.legs.map(l=>({...l,expiry}))})
 }}>{dates.filter(x=>x!=='default').map(x=><option value={x} key={x}>{x.split('_').map(y=>y[0].toUpperCase()+y.slice(1)).join(' ')}</option>)}{fixedDates.map(x=><option key={x} value={x}>{x}</option>)}</select></label>
 <Num label="Default Lots" value={lots} set={size}/>
 <Select label="Predefined Strategies" v={preset} items={['Custom','Short Straddle','Long Straddle','Short Strangle','Long Strangle','Bull Call Spread','Bear Put Spread']} set={setPreset}/>
 <Select label="Strike Selection" v={strikeMode} items={['Normal','Relative','Both']} set={mode=>{strikeType(mode);patch({legs:c.legs.map(l=>{if(l.value_selection||mode==='Both')return l
 
 if(mode==='Normal'&&l.strike.mode!=='fixed')return {...l,strike:{mode:'fixed',value:0,match:'nearest',tolerance:null}}
 if(mode==='Relative'&&l.strike.mode==='fixed')return {...l,strike:{mode:'atm',value:0,match:'nearest',tolerance:null}}
 return l})})}}/>
 <Select label="Underlying" v={c.underlying} items={['spot','future','synthetic']} set={underlying=>patch({underlying})}/>
 <label>Price Type<select><option>LTP</option></select></label><label>Strike Step<input className="stepEdit" aria-label="Strike Step" type="number" min="0.01" step="0.01" max="1000000" placeholder={String(nativeStep??'')} value={c.strike_step??''} title="Clear to use the exchange strike step" onChange={e=>setStep(e.target.value===''?null:Number(e.target.value))}/></label></div></div>
 <div className="flags"><label title="Carry NRML positions overnight. Set the days under Timings. Set monitoring windows under Monitoring."><input type="checkbox" checked={!!o.carry} disabled={!tick} onChange={e=>setOpt({carry:e.target.checked?overnight:null,product:e.target.checked?'NRML':o.product,end_time:null})}/>Positional Portfolio</label><Toggle label="Buy Trades First" v={o.buy_first} set={buy_first=>setOpt({buy_first})}/><Toggle label="Allow Far Strikes" v={!!c.allow_far_strikes} set={allow_far_strikes=>patch({allow_far_strikes})}/><Toggle label="Implied Futures" v={c.underlying==='synthetic'} set={v=>patch({underlying:v?'synthetic':'spot'})}/><Toggle label="Tgt / SL / Entry on Per Lot Basis" v={o.per_lot} set={per_lot=>setOpt({per_lot})}/></div>
 <div className="valuations"><label>VALUE ALL LOTS<output>{spot?.value!=null?money(spot.value):'—'}</output></label><label>VALUE PER LOT<output>{spot?.value!=null&&c.legs.every(l=>l.lots===active.lots)?money(spot.value/active.lots):'—'}</output></label></div>
 <button title={tick?"Refresh first available tick":"Refresh at decision close"} className="refreshQuote" disabled={!available} onClick={refresh}>Refresh<RefreshCw size={31} strokeWidth={4}/></button>
 <div><div className="premiumHelp"><Toggle label="Premium / Greek Leg" v={premium} set={togglePremium}/><div role="tooltip"><strong>Premium / Greek Leg</strong><p>Tick this box, then click Add Leg. Existing legs keep their own strike rules.</p><b>Value Type</b><p>Use Premium, Delta, IV or Theta for an inclusive range. NearestPremium and NearestDelta select the closest eligible quote. PE delta is negative.</p><b>NearestStraddlePremium</b><p>30 means 30% of the ATM call and put premium at execution.</p><b>Max Depth and Side</b><p>Search up to 20 strike intervals, or 40 with Allow Far Strikes. Choose Both, ITM or OTM. A missing match is reported as incomplete.</p></div></div><button className="dk" onClick={add} disabled={c.legs.length>=24}><b style={{color:"#84c826",fontSize:20}}>✚</b> Add Leg</button></div>
 </div>
 {!available&&<p role="alert">No {engine} data for {c.venue} {c.symbol}. Choose another symbol or data source.</p>}
 <div className="legpane"><table><thead><tr>{headings.map((x,i)=><th key={i} hidden={!startColumn&&i===22}>{x}</th>)}</tr></thead><tbody>{c.legs.map((l,i)=><tr key={l.id} onFocus={()=>focus(i)}>
 <td>{i+1}.{v2&&<button title="Duplicate leg" disabled={c.legs.length>=24} onClick={()=>{const id=Array.from({length:24},(_,j)=>'L'+(j+1)).find(x=>!c.legs.some(d=>d.id===x));if(id){patch({legs:[...c.legs,{...l,id}]});focus(c.legs.length)}}}>⧉</button>}</td><td><button disabled={c.legs.length===1} onClick={()=>{focus(0);patch({legs:c.legs.filter((_,j)=>i!==j)})}}>❌</button></td>
 <td>{spot?.prices[i]?spot.prices[i]!/100:'—'}</td><td><input type="checkbox" aria-label={'Idle '+l.id} checked={!!l.idle} onChange={e=>update(i,{idle:e.target.checked,start_time:null,day_from_start:0,hedge:false})}/></td>
 <td><button className={l.side} onClick={()=>update(i,{side:l.side==='sell'?'buy':'sell',hedge:false})}>{l.side.toUpperCase()}</button></td>
 <td><button className={l.right} onClick={()=>update(i,{right:l.right==='CE'?'PE':'CE',value_selection:l.value_selection&&l.value_selection.value_type.includes('delta')?valueRule(l.value_selection.value_type,l.right==='CE'?'PE':'CE'):l.value_selection})}>{l.right}</button></td>
 <td><input type="number" min="1" value={l.lots} onChange={e=>update(i,{lots:+e.target.value})}/></td>
 <td><Select label="" v={l.expiry} items={dates} set={expiry=>update(i,{expiry})}/></td>
 <td><Strike l={l} customStep={c.strike_step} far={c.allow_far_strikes} mode={strikeMode} set={x=>update(i,x)} ladder={ladderFor(l)}/></td>
 <td><input type="checkbox" aria-label={'Hedge Req '+l.id} disabled={!tick||l.side!=='sell'||l.idle} checked={!!l.hedge} onChange={e=>update(i,{hedge:e.target.checked})}/></td><td><Amount label={'Wait and Trade '+l.id} value={l.wait_pct||l.wait_points||0} percent={!!l.wait_pct} change={(n,p)=>update(i,{wait_points:p?0:n,wait_pct:p?n:0})}/></td>
 {risk(l,i,'target')}<td><Trailing leg={l} stop={false} disabled={!tick} update={x=>update(i,x)}/></td>{risk(l,i,'stop')}<td><Trailing leg={l} stop disabled={!l.stop||!['points','percent'].includes(l.stop.unit)} update={x=>update(i,x)}/></td><td><input type="number" aria-label={'SL Wait '+l.id} disabled={!l.stop} value={l.sl_wait_seconds||''} onChange={e=>update(i,{sl_wait_seconds:+e.target.value})}/></td>
 <Action l={l} set={x=>update(i,x)} c={c} stop={false}/><Action l={l} set={x=>update(i,x)} c={c} stop/><td hidden={!startColumn}><StartActions leg={l} legs={c.legs} save={on_start=>update(i,{on_start})}/></td><td>{o.carry&&<input type="number" min={0} max={365} style={{width:48}} aria-label={'Day From Start '+l.id} title="Calendar days after the entry date. Set a start time for this leg." value={l.day_from_start||''} onChange={e=>update(i,{day_from_start:+e.target.value,idle:!!e.target.value||!!l.start_time,start_time:+e.target.value?l.start_time||'09:15:00':l.start_time})}/>}</td><td><input aria-label={'Start Time '+l.id} type="time" step="1" value={l.start_time??'00:00:00'} onChange={e=>{const t=e.target.value;const b=!!t&&!t.startsWith('00:00');update(i,{idle:b,start_time:b?t:null,day_from_start:b?l.day_from_start:0})}}/></td><td><input disabled/></td></tr>)}</tbody></table></div>
 <div className="ctabs">{tabs.map((x,i)=><button key={x} className={tab===i?'picked':''} disabled={!tick&&[1,6].includes(i)} onClick={()=>select(i)}><span>{x}</span></button>)}</div>
 <div className="cpanel">
 {tick&&tab===6&&<fieldset><legend>Suggested Legs</legend><button className="refreshQuote" onClick={refresh} disabled={!available||!c.legs.some(l=>l.hedge)}>Suggested Legs</button>
 {spot?.strikes?.slice(c.legs.length).map((k,j)=>{const n=c.legs.length+j;return <p key={n}>BUY {k/100} {spot.rights?.[n]} · ₹{((spot.prices[n]??0)/100).toFixed(2)}</p>})}
 <small>Preview at the selected start time. Wait &amp; Trade can change the hedge on entry.</small></fieldset>}
 {tick&&<Panels tab={tab} c={c} ds={ds} patch={patch}/>}
 {tab===0&&<div className="timing"><div><fieldset><legend>Execution Settings</legend><div className="inlineFields">
 <Select label="Product" v={o.product} items={o.carry?['NRML']:['NRML','MIS']} set={product=>setOpt({product})}/><TagSelect value={tagName(c)} tags={tags} create={createTag} change={strategy_tag=>setOpt({strategy_tag})}/>
 {tick?<label title="After a rejected order, keep other legs running or exit all placed legs and cancel pending ones. A missing dataset still invalidates the session.">If One or More Leg Fails<select value={o.fail_leg_action} onChange={e=>setOpt({fail_leg_action:e.target.value as typeof o.fail_leg_action})}><option value="keep_placed_legs">KeepPlacedLegs</option><option value="exit_placed_legs">ExitPlacedLegs</option></select></label>:<label>If One or More Leg Fails<select disabled><option>InvalidateDay</option></select></label>}
 <Select label="Legs Execution" v={o.sequential?'Sequential':'Parallel'} items={['Parallel','Sequential']} set={x=>setOpt({sequential:x==='Sequential'})}/>
 <Num label="Qty By Exposure" value={o.qty_by_exposure||null} set={qty_by_exposure=>setOpt({qty_by_exposure})}/><Num label="Max Lots" value={o.max_lots||null} set={max_lots=>setOpt({max_lots})}/><Num label="Premium Gap" value={o.premium_gap||null} set={premium_gap=>setOpt({premium_gap})}/></div></fieldset>
 <div className="inlineFields"><fieldset><legend>Execution Settings</legend>{tick?<EntryMode o={o} set={setOpt}/>:<label>Portfolio Execution Mode<select><option>{c.signal?'Condition':'StartTime'}</option></select></label>}{tick?<div className="entryMode"><label title="LIMIT uses an adjusted LTP. SL_LIMIT can also cancel or convert an unfilled order after a delay.">Entry Order Type<select value={o.entry_order_type} onChange={e=>setOpt({entry_order_type:e.target.value as typeof o.entry_order_type,entry_limit_adjust:0,entry_limit_percent:false,entry_wait_seconds:0,...(!o.reentry_wait_seconds?{on_entry_wait_action:'none'}:{})})}><option value="market">MARKET</option><option value="limit">LIMIT</option><option value="sl_limit">SL_LIMIT</option></select></label>
 {o.entry_order_type!=='market'&&<><div title="Use positive values to allow a higher buy price or lower sell price. Negative values require improvement."><Num label="Limit Price Adjust" value={o.entry_limit_adjust||null} set={entry_limit_adjust=>setOpt({entry_limit_adjust})}/></div><Toggle label="%" v={!!o.entry_limit_percent} set={entry_limit_percent=>setOpt({entry_limit_percent})}/></>}
 {o.entry_order_type==='sl_limit'&&<><Num label="Wait Seconds" value={o.entry_wait_seconds||null} set={entry_wait_seconds=>setOpt({entry_wait_seconds,...(!entry_wait_seconds&&!o.reentry_wait_seconds?{on_entry_wait_action:'none'}:{})})}/><WaitAction o={o} set={setOpt}/></>}</div>:<label>Entry Order Type<select disabled><option>MARKET</option></select></label>}</fieldset>
 <fieldset>{tick?<label title="First Tick waits for the first eligible quote. As Of Start can use an earlier regular-session quote when no tick arrives at the start second.">Use LTP To Calculate<select aria-label="Use LTP To Calculate" value={o.entry_quote} onChange={e=>setOpt({entry_quote:e.target.value as typeof o.entry_quote})}><option value="first_tick">First Tick</option><option value="as_of_start">As Of Start</option></select></label>:<Select label="Use LTP To Calculate" v={c.wait_reference} items={['scheduled_open','decision_close']} set={wait_reference=>patch({wait_reference})}/>}</fieldset></div></div>
 <fieldset><legend>Timings</legend><div className="inlineFields"><div><div className="couple"><label className="check"><input type="radio" checked={!byDte} onChange={()=>useDte(false)}/>Run On Days</label><label className="check"><input type="radio" checked={byDte} onChange={()=>{useDte(true);toggle(false);if(!dte)setDte('0')}}/>DTE</label></div>{!byDte?<button onClick={()=>toggle(!dayList)}>{c.weekdays.map(x=>days[x]).join(', ')} ▾</button>:<input aria-label="DTE" value={dte} onChange={e=>setDte(e.target.value)}/>}</div>
 <label>Start Time<input type="time" step="1" value={c.entry} onChange={e=>patch({entry:e.target.value})}/></label>
 <label>End Time<input type="time" step="1" disabled={!tick} value={o.end_time??(o.carry?'15:30:00':c.square_off)} onChange={e=>setOpt({end_time:e.target.value||null})}/></label>
 <label>SqOff Time<input type="time" step="1" value={c.square_off} onChange={e=>patch({square_off:e.target.value})}/></label></div>
 {tick&&o.carry&&<CarryFields rule={o.carry} change={carry=>setOpt({carry})}/>}
 {dayList&&<div className="inlineFields">{days.slice(0,5).map((d,i)=><Toggle key={d} label={d} v={c.weekdays.includes(i)} set={v=>patch({weekdays:v?[...c.weekdays,i].sort():c.weekdays.filter(x=>x!==i)})}/>)}</div>}</fieldset></div>}
 {!tick&&tab===2&&<div className="row"><Select label="Entry filter" v={c.signal?.series??'off'} items={['off','spot','sma','rsi']} set={series=>patch({signal:series==='off'?null:{series,period:series==='spot'?1:3,op:'gt',threshold:0}})}/>{c.signal&&<><Num label="Period" value={c.signal.period} set={period=>patch({signal:{...c.signal!,period}})}/><Select label="Condition" v={c.signal.op} items={['gt','lt']} set={op=>patch({signal:{...c.signal!,op}})}/><Num label="Level" value={c.signal.threshold} set={threshold=>patch({signal:{...c.signal!,threshold}})}/></>}</div>}
 {!tick&&tab===3&&<div className="row"><Num label="Capital ₹" scale={100} value={c.capital_paise} set={capital_paise=>patch({capital_paise})}/><Num label="Interest bps" value={c.rate_bps} set={rate_bps=>patch({rate_bps})}/><Num label="Dividend bps" value={c.dividend_bps} set={dividend_bps=>patch({dividend_bps})}/></div>}
 {!tick&&tab===4&&<p>Set ReEntry and the count in the On Stoploss or On Target columns. Minute mode checks the close and enters on the next open.</p>}
 {!tick&&tab===5&&<div className="inlineFields">{['Leg Target Monitoring','Leg Stoploss Monitoring','Combined Target & SL Monitoring','ReEntry Monitoring'].map(s=><fieldset key={s}><legend>{s}</legend>Minute Close · 1 minute</fieldset>)}</div>}
 {!tick&&tab===7&&<div className="row"><Num label="Combined Target ₹" value={c.profit_paise} scale={100} set={x=>patch({profit_paise:x||null})}/><Toggle label="Lock & Trail" v={!!c.lock} set={b=>patch({lock:b?{reaches_paise:250000,floor_paise:100000,step_paise:null,increment_paise:null}:null})}/>{c.lock&&(['reaches_paise','floor_paise','step_paise','increment_paise'] as const).map(k=><Num key={k} label={k.split('_')[0]+' ₹'} value={c.lock![k]} scale={100} set={x=>patch({lock:{...c.lock!,[k]:k==='step_paise'||k==='increment_paise'?x||null:x}})}/>)}</div>}
 {!tick&&tab===8&&<div className="row"><Num label="Combined SL ₹" value={c.loss_paise} scale={100} set={x=>patch({loss_paise:x||null})}/><Toggle label="Move SL to Cost" v={c.move_to_cost} set={move_to_cost=>patch({move_to_cost})}/><Toggle label="Trail SL" v={!!c.trail_paise} set={b=>patch({trail_paise:b?{every:100000,by:50000}:null})}/>{c.trail_paise&&(['every','by'] as const).map(k=><Num key={k} label={k+' ₹'} value={c.trail_paise![k]} scale={100} set={x=>patch({trail_paise:{...c.trail_paise!,[k]:x}})}/>)}</div>}
 {!tick&&tab===9&&<label>SqOff Time<input type="time" value={c.square_off} onChange={e=>patch({square_off:e.target.value})}/></label>}
 {!tick&&tab===10&&<div className="row"><Select label="Fee schedule" v={c.fee_schedule} items={ds.find(x=>x.id===c.dataset)?.schedules??[]} set={fee_schedule=>patch({fee_schedule})}/><Num label="Slippage ticks" value={c.slippage_ticks} set={slippage_ticks=>patch({slippage_ticks,slippage_bps:0})}/><Num label="Slippage bps" value={c.slippage_bps} set={slippage_bps=>patch({slippage_bps,slippage_ticks:0})}/></div>}
 {tab===11&&<div className="row"><p>Local workspace. Portfolio password protection is unavailable.</p><Select label="Historical data" v={c.dataset} items={ds.map(x=>x.id)} set={dataset=>patch({dataset,fee_schedule:'gross'})}/>{ds.find(x=>x.id===c.dataset)?.assumptions}</div>}
 </div>
 <div className="cfoot"><label>Option Portfolio Name<input value={name} onChange={e=>rename(e.target.value)}/></label><label className="grow">Remarks<input value={note} onChange={e=>remark(e.target.value)}/></label>
 <button disabled={!available} onClick={()=>done(name,config(),note)}>✔ SAVE PORTFOLIO</button><button disabled={!available} onClick={()=>payoff(config())}>♟ OPEN PAYOFF</button>
 <button onClick={()=>{version.current++;set(cfg);quote(null);strikeType(cfg.legs.some(l=>l.strike.mode==='fixed')?'Both':'Relative');togglePremium(false);useDte(!!cfg.dte.length);focus(0);setDte(cfg.dte.join(','));remark(remarks);rename(title)}}>🔄 LOAD</button><button onClick={()=>{version.current++;strikeType("Relative");set({...initial,start_date:cfg.start_date,end_date:cfg.end_date});quote(null);togglePremium(false);useDte(false);focus(0);setDte('');choose('Custom')}}>↺ RESET</button></div>
 {tick&&o.action_policy==='mtquant_122'&&c.legs.some(l=>[l.after_target,l.after_stop].some(a=>a?.action==='sq_off_portfolio'))&&<p role="alert" className="warn">Observed mtQuant behaviour leaves sibling legs open on this action. Choose Guide under ReExecute to close the portfolio.</p>}
 <div className="notes"><button onClick={()=>advanced(name,config())}>Analysis</button>{tick?'Historical replay uses tick data.':'Historical replay uses completed one-minute bars.'} Grey controls are unavailable in this engine.<br/><span>Target and SL use the selected unit. Wait & Trade uses signed percentages. Use On Stoploss or On Target for re-entry. Clear both Trail SL fields and apply to remove trailing.</span><br/><em>Refresh uses the first selected day’s {tick?o.entry_quote==='as_of_start'?'last known session price or first eligible tick':'first eligible quote':'decision close'}. Missing quotes remain unavailable.</em></div>
 </div></div></div>
}
