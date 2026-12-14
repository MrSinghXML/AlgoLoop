import {MarketFields,markets,expiries} from './markets'
import {useState,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity,Plus,Copy,Trash2,Save,Play,Download,RefreshCw,Infinity as Mark,AlertCircle} from 'lucide-react'
import type {components} from './contract'
import './style.css'
type M=components['schemas']
type Config=M['StrategyConfig']
type Leg=M['LegConfig']
type Result=M['BacktestResult']|M['TickResult']
type Dataset={id:string,sha256:string,assumptions:string,schedules:string[],partitions:{venue:Config['venue'],symbol:string,day:string,weekly:boolean}[]}
const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
const money=(p:number|null)=>p===null?'—':(p/100).toLocaleString('en-IN',{style:'currency',currency:'INR'})
const clock=(m:number)=>[Math.floor(m/60),m%60].map(x=>String(x).padStart(2,'0')).join(':')
const fmt=(x:number|null)=>x===null?'—':Number(x.toFixed(3)).toLocaleString('en-IN')
const text=(s:string)=>({weekly:'Weekly',monthly:'Monthly',next_weekly:'Next Weekly',next_monthly:'Next Monthly',next_next_weekly:'Next Next Weekly',next_next_monthly:'Next Next Monthly',default:'Default'} as Record<string,string>)[s]??s.replaceAll('_',' ')
function leg(id:string,right:Leg['right']):Leg{
 return {id,right,day_from_start:0,on_start:[],hedge:false,target_lock:null,sl_wait_seconds:0,wait_points:0,value_selection:null,idle:false,start_time:null,after_target:null,after_stop:null,side:'sell',lots:1,expiry:'weekly',strike:{mode:'atm',value:0,match:'nearest',tolerance:null},wait_pct:-5,stop:{unit:'percent',value:25},target:null,trail_points:null,on_stop:{quantity:100,quantity_percent:true,opposite_position:false,delay_seconds:0,mode:'cost',count:1,momentum_pct:0},on_target:null}
}
const initial:Config={default_expiry:null,simulator_id:"SIM1",tag_limits:null,user_limits:null,strike_step:null,allow_far_strikes:false,tick_settings:null,version:'1',symbol:'NIFTY',venue:'NFO',start_date:'2026-12-08',end_date:'2026-12-10',entry:'09:20',square_off:'15:25',weekdays:[0,1,2,3,4],dte:[],underlying:'spot',wait_reference:'scheduled_open',signal:null,rate_bps:0,dividend_bps:0,legs:[leg('L1','CE'),leg('L2','PE')],move_to_cost:false,loss_paise:250000,profit_paise:null,trail_paise:null,lock:null,slippage_ticks:0,slippage_bps:0,fee_schedule:'gross',capital_paise:10000000,dataset:'dec26_costs'}
function Num({label,value,set,scale=1}:{label:string,value:number|null,set:(x:number)=>void,scale?:number}){
 return <label>{label}<input aria-label={label} type="number" step="any" value={value==null?'':value/scale} onChange={e=>set(scale===1?Number(e.target.value):Math.round(Number(e.target.value)*scale))}/></label>
}
function Select<T extends string>({label,v,items,set}:{label:string,v:T,items:readonly T[],set:(v:T)=>void}){
 return <label>{label}<select aria-label={label} value={v} onChange={e=>set(e.target.value as T)}>{items.map(i=><option key={i} value={i}>{text(i)}</option>)}</select></label>
}
function Toggle({v,set,label}:{v:boolean,set:(v:boolean)=>void,label:string}){
 return <label className="check"><input type="checkbox" checked={v} onChange={e=>set(e.target.checked)}/>{label}</label>
}
function Rules({l,update}:{l:Leg,update:(x:Partial<Leg>)=>void}){
 return <div className="flex flex-wrap items-start gap-4">{(['stop','target'] as const).map(key=>{
 const limit=l[key],k=key==='stop'?'on_stop':'on_target',r=l[k]
 return <fieldset key={key}><legend>{key==='stop'?'Stoploss':'Target'} · {l.id}</legend><div className="row">
 <Toggle label="Enabled" v={!!limit} set={b=>update(b?{[key]:{unit:'percent',value:25}}:{[key]:null,[k]:null,...(key==='stop'?{trail_points:null}:{})})}/>
 {limit&&<><Select label="Unit" v={limit.unit} items={['percent','points','spot_points','spot_percent','spot_level','strike_points','strike_percent','absolute_premium']} set={unit=>update({[key]:{...limit,unit},...(key==='stop'&&!['points','percent'].includes(unit)?{trail_points:null}:{})})}/>
 <Num label="Value" value={limit.value} set={value=>update({[key]:{...limit,value}})}/>
 <Select label="Re-entry" v={r?.mode??'off'} items={['off','immediate','cost','momentum']} set={mode=>update({[k]:mode==='off'?null:{mode,count:1,momentum_pct:mode==='momentum'?-5:0}})}/>
 {r&&<Num label="Max count" value={r.count} set={count=>update({[k]:{...r,count}})}/>}
 {r?.mode==='momentum'&&<Num label="Momentum %" value={r.momentum_pct} set={momentum_pct=>update({[k]:{...r,momentum_pct}})}/>}</>}</div>
 {key==='stop'&&limit&&['points','percent'].includes(limit.unit)&&<div className="row"><Toggle label="Trail stop" v={!!l.trail_points} set={b=>update({trail_points:b?{every:10,by:5,every_percent:false,by_percent:false}:null})}/>{l.trail_points&&(['every','by'] as const).map(a=><Num key={a} label={a+(l.trail_points![a==='by'?'by_percent':'every_percent']?' %':' points')} value={l.trail_points![a]} set={x=>update({trail_points:{...l.trail_points!,[a]:x}})}/>)}</div>}</fieldset>
 })}</div>
}
function Curve({values,loss}:{values:number[],loss:boolean}){
 const max=Math.max(0,...values),min=Math.min(0,...values),y=(v:number)=>18+125*(max-v)/(max-min||1)
 const points=values.map((v,i)=>[i*600/(values.length-1||1),y(v)].join(',')).join(' ')
 const color=loss?'#bc4453':'#087979'
 return <section className="curve"><strong>{loss?'Underwater drawdown':'Cumulative P&L'}</strong><b style={{color}}>{money(loss?min:values.at(-1)!)}</b><svg viewBox="0 0 600 160" role="img" aria-label={loss?'Drawdown':'Cumulative P&L'}>
 {[0,1,2,3,4].map(i=><path key={i} d={'M0 '+(18+i*31.25)+' H600'} stroke="#dbe4e9"/>)}
 <polygon points={'0,'+y(0)+' '+points+' 600,'+y(0)} fill={color} opacity=".09"/>
 <polyline points={points} fill="none" stroke={color} strokeWidth="2.8"/>
 {values.length<80&&values.map((v,i)=><circle key={i} cx={i*600/(values.length-1||1)} cy={y(v)} r="4" fill={color}><title>{money(v)}</title></circle>)}</svg></section>
}
function Analysis({result:r}:{result:Result}){
 const m=r.metrics
 const [by,group]=useState('Daily')
 const sums=new Map<string,number>()
 let total=0,peak=0
 const equity=[0],under=[0]
 for(const d of r.daily){
 if(d.net_paise===null||d.status==='filtered')continue
 const key=by==='Weekday'?days[(new Date(d.session).getUTCDay()+6)%7]:d.session.slice(0,by==='Daily'?10:by==='Monthly'?7:4)
 sums.set(key,(sums.get(key)??0)+d.net_paise)
 total+=d.net_paise;peak=Math.max(peak,total);equity.push(total);under.push(total-peak)
 }
 const max=Math.max(1,...Array.from(sums.values(),Math.abs))
 return <>{m?<><div className="metrics">{Object.entries(m).map(([k,v])=><div key={k}>{text(k.replace('_paise','').replace('_pct',' %'))}<b>{k.endsWith('paise')?money(v):fmt(v)}</b></div>)}</div>
 <div className="grid md:grid-cols-2 gap-4"><Curve values={equity} loss={false}/><Curve values={under} loss/></div>
 <div className="row"><b>Performance</b>{['Daily','Monthly','Yearly','Weekday'].map(x=><button className={by===x?'active':''} key={x} onClick={()=>group(x)}>{x}</button>)}</div>
 <div className="flex flex-wrap gap-1 my-3">{[...sums].sort((a,b)=>by==='Weekday'?days.indexOf(a[0])-days.indexOf(b[0]):a[0].localeCompare(b[0])).map(([k,v])=><div className="heat" key={k} style={{background:'rgba('+(v<0?'193,55,62':'20,151,110')+','+(.05+.22*Math.abs(v)/max)+')'}}>{k}<b>{money(v)}</b></div>)}</div></>:<p className="warn">Incomplete sessions prevent an aggregate tear sheet. Review the missing observations below.</p>}
 <table><thead><tr><th>Session</th><th>Status</th><th>P&L</th><th>Details</th></tr></thead><tbody>{r.daily.map(x=><tr key={x.session}><td>{x.session}</td><td>{text(x.status)}</td><td>{money(x.net_paise)}</td><td>{x.detail}</td></tr>)}</tbody></table></>
}
function Trades({result:r}:{result:Result}){
 return <div className="overflow-auto"><table><thead><tr>{['Date','Leg','Cycle','Contract','Expiry','Side','Qty','Signal','Entry','Price','Exit','Price','Reason','Gross','Charges','Net'].map((h,i)=><th key={i}>{h}</th>)}</tr></thead>
 <tbody>{r.trades.map((t,i)=><tr key={i}>{[t.session,t.leg_id,t.cycle,t.contract_id,t.expiry,t.side,t.quantity,'entry_signal_min' in t?clock(t.entry_signal_min):'—','entry_time' in t?t.entry_time.slice(11):clock(t.entry_min),money(t.entry_paise),'exit_time' in t?t.exit_time.slice(11):clock(t.exit_min),money(t.exit_paise),text(t.reason),money(t.gross_paise),money(t.gross_paise-t.net_paise),money(t.net_paise)].map((x,j)=><td key={j}>{x}</td>)}</tr>)}</tbody></table>{!r.trades.length&&<p>No completed trades. Check session details in Backtest Results.</p>}</div>
}
export function App({start,title,done,close,engine,resolve}:{resolve:(c:Config)=>Config,engine:'tick'|'minute',start:Config,title:string,done:(n:string,c:Config)=>void,close:()=>void}){
 const [datasets,setDatasets]=useState<Dataset[]>([])
 const [c,set]=useState<Config>(start)
 const [r,show]=useState<Result|null>(null)
 const [saved,save]=useState<Record<string,Config>>(()=>JSON.parse(localStorage.getItem('algoloop.v1')||'{}'))
 const [name,rename]=useState(title)
 const [idx,focus]=useState(0),[page,go]=useState('Multi-Leg'),[tab,select]=useState('Execution Parameters')
 const [err,error]=useState(''),[busy,wait]=useState(false),[note,log]=useState('Ready')
 useEffect(()=>{fetch('/datasets').then(x=>x.json()).then(setDatasets).catch(e=>error(String(e)))},[])
 const ds=datasets.find(d=>d.id===c.dataset)
 const listing=markets(engine,ds)
 const patch=(x:Partial<Config>)=>{set({...c,...x});log('Configuration changed');error('')}
 const update=(i:number,x:Partial<Leg>)=>patch({legs:c.legs.map((l,j)=>i===j?{...l,...x}:l)})
 const add=(copy?:Leg)=>{
 const id=Array.from({length:24},(_,i)=>'L'+(i+1)).find(id=>!c.legs.some(l=>l.id===id))
 if(!id)return
 const l=copy?{...copy,id}:{...leg(id,'CE'),expiry:c.legs[0].expiry}
 patch({legs:[...c.legs,l]});focus(c.legs.length)
 }
 const submit=async(csv=false)=>{
 wait(true);error('')
 try{
 const response=await fetch((csv?'/trades.csv':'/backtests')+'?engine='+engine,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(csv?r?.config:resolve(c))})
 if(!response.ok){
 const detail=(await response.json()).detail
 throw Error(Array.isArray(detail)?detail.map(v=>v.loc.join('.')+' '+v.msg).join(' • '):String(detail))
 }
 if(csv){
 if(response.headers.get('X-Run-ID')!==r?.run_id)throw Error('Run changed. Repeat the backtest before exporting.')
 const url=URL.createObjectURL(await response.blob()),a=document.createElement('a')
 a.href=url;a.download='AlgoLoop-'+r.config.symbol+'-'+r.run_id.slice(0,8)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
 }else{
 const result:Result=await response.json();show(result);go('Backtest Results');log(result.trades.length+' completed trades')
 }
 }catch(e){error(String(e))}finally{wait(false)}
 }
 const weekday=(i:number)=>patch({weekdays:c.weekdays.includes(i)?c.weekdays.filter(d=>d!==i):[...c.weekdays,i].sort()})
 const chosen=c.legs[idx]
 const cost=c.fee_schedule==='gross'
 return <>
 <header><Mark size={32} color="#53d5cd"/><b>AlgoLoop</b><span>Options Portfolio Execution V2</span><small>Historical · {engine==='tick'?'Tick':'1 min'} · IST</small><button onClick={close}>Close</button></header>
 <nav>{['Multi-Leg','Portfolios','Trade Log','Backtest Results'].map(x=><button key={x} disabled={!r&&['Trade Log','Backtest Results'].includes(x)} onClick={()=>go(x)} className={page===x?'current':''}>{x}</button>)}</nav>
 <main>
 {err&&<div className="warn" role="alert"><AlertCircle size={18}/>{err}</div>}
 {page==='Multi-Leg'?<>
 <div className="heading"><h1>Options Portfolio Execution</h1><button onClick={()=>{set(initial);rename('ATM short straddle');focus(0);log('Defaults restored')}}><RefreshCw size={14}/> Reset</button>
 <button className="green" disabled={busy||!ds} onClick={()=>submit()}><Play size={16}/>{busy?'Running…':'Run Backtest'}</button></div>
 <div className="row master">
 <Select label="Data source" v={c.dataset} items={datasets.map(d=>d.id)} set={dataset=>{const a=datasets.find(x=>x.id===dataset)!;patch({dataset,fee_schedule:a.schedules[0]})}}/>
 <MarketFields c={c} patch={patch} list={listing}/>
 <Select label="Underlying" v={c.underlying} items={['spot','future','synthetic']} set={underlying=>patch({underlying})}/>
 {(['start_date','end_date'] as const).map(k=><label key={k}>{k==='start_date'?'From date':'To date'}<input type="date" value={c[k]} onChange={e=>patch({[k]:e.target.value})}/></label>)}
 <Num label="Capital ₹" value={c.capital_paise} scale={100} set={capital_paise=>patch({capital_paise})}/>
 <button className="green" disabled={c.legs.length>=24} onClick={()=>add()}><Plus size={16}/>Add Leg</button></div>
 <div className="overflow-auto gridbox"><table className="legs"><thead><tr>{['ID','B/S','CE/PE','Lots','Expiry','Strike Selection','Offset / Value','Wait %','Stoploss','Target','On Stop','On Target','Actions'].map(x=><th key={x}>{x}</th>)}</tr></thead>
 <tbody>{c.legs.map((l,i)=><tr key={l.id} className={i===idx?'selected':''} onFocus={()=>focus(i)} onClick={()=>focus(i)}>
 <td><button onClick={()=>select('Leg Settings')}>{l.id}</button></td>
 <td className={l.side}><Select label="Side" v={l.side} items={['sell','buy']} set={side=>update(i,{side})}/></td>
 <td><Select label="Option" v={l.right} items={['CE','PE']} set={right=>update(i,{right})}/></td>
 <td><Num label="Lots" value={l.lots} set={lots=>update(i,{lots})}/></td>
 <td><Select label="Expiry" v={l.expiry} items={expiries(listing,c)} set={expiry=>update(i,{expiry})}/></td>
 <td><Select label="Strike" v={l.strike.mode} items={['atm','steps','points','premium','delta','width']} set={mode=>{update(i,{strike:{mode,value:mode==='premium'?150:mode==='delta'?.25:0,match:'nearest',tolerance:null}});select('Leg Settings')}}/></td>
 <td>{l.strike.mode==='atm'?'ATM':<Num label="Offset" value={l.strike.value} set={value=>update(i,{strike:{...l.strike,value}})}/>}</td>
 <td><Num label="Wait %" value={l.wait_pct} set={wait_pct=>update(i,{wait_pct})}/></td>
 {([l.stop,l.target] as const).map((x,j)=><td key={j}><button onClick={()=>select('Leg Settings')}>{x?x.value+(x.unit==='percent'?'%':' pt'):'Off'}</button></td>)}
 {[l.on_stop,l.on_target].map((x,j)=><td key={j}><button onClick={()=>select('Leg Settings')}>{x?x.mode+' ×'+x.count:'Off'}</button></td>)}
 <td><div className="flex gap-1"><button title="Duplicate leg" disabled={c.legs.length===24} onClick={e=>{e.stopPropagation();add(l)}}><Copy size={15}/></button><button title="Remove leg" disabled={c.legs.length===1} onClick={e=>{e.stopPropagation();patch({legs:c.legs.filter((_,j)=>j!==i)});focus(0)}}><Trash2 size={15}/></button></div></td>
 </tr>)}</tbody></table></div>
 <div className="tabs">{['Execution Parameters','Leg Settings','Portfolio Risk','Costs & Slippage','Data'].map(t=><button key={t} className={t===tab?'active':''} onClick={()=>select(t)}>{t}</button>)}</div>
 <section className="panel">
 {tab==='Execution Parameters'&&<div className="flex flex-wrap gap-5">
 <fieldset><legend>Timings</legend><div className="row">{(['entry','square_off'] as const).map(k=><label key={k}>{k==='entry'?'Start time':'SqOff time'}<input type="time" value={c[k]} onChange={e=>patch({[k]:e.target.value})}/></label>)}
 <label>DTE · blank for all<input key={name+c.dataset} defaultValue={c.dte.join(',')} onBlur={e=>patch({dte:e.target.value.trim()?e.target.value.split(',').map(Number):[]})}/></label></div>
 <div className="row">{days.slice(0,5).map((d,i)=><button key={d} className={c.weekdays.includes(i)?'active':''} onClick={()=>weekday(i)}>{d}</button>)}</div></fieldset>
 <fieldset><legend>Entry filter</legend><div className="row">
 <Select label="Wait & Trade reference" v={c.wait_reference} items={['scheduled_open','decision_close']} set={wait_reference=>patch({wait_reference})}/>
 <Select label="Series" v={c.signal?.series??'off'} items={['off','spot','sma','rsi']} set={series=>patch({signal:series==='off'?null:{series,period:series==='spot'?1:3,op:'gt',threshold:series==='rsi'?50:0}})}/>
 {c.signal&&<>
 {c.signal.series!=='spot'&&<Num label="Period" value={c.signal.period} set={period=>patch({signal:{...c.signal!,period}})}/>}
 <Select label="Compare" v={c.signal.op} items={['gt','lt']} set={op=>patch({signal:{...c.signal!,op}})}/>
 <Num label="Threshold" value={c.signal.threshold} set={threshold=>patch({signal:{...c.signal!,threshold}})}/></>}</div>
 <p>{engine==='tick'?'First eligible tick. Candle filters require Minute mode.':'Decisions use completed bars. Orders fill at the next minute’s open.'}</p></fieldset></div>}
 {tab==='Leg Settings'&&<><div className="row"><Select label="Edit leg" v={chosen.id} items={c.legs.map(x=>x.id)} set={v=>focus(c.legs.findIndex(x=>x.id===v))}/>
 {chosen.strike.mode==='premium'&&<Select label="Premium match" v={chosen.strike.match} items={['nearest','lt','gt']} set={match=>update(idx,{strike:{...chosen.strike,match}})}/>}
 {['premium','delta'].includes(chosen.strike.mode)&&<label>Tolerance<input type="number" value={chosen.strike.tolerance??''} onChange={e=>update(idx,{strike:{...chosen.strike,tolerance:e.target.value===''?null:+e.target.value}})}/></label>}
 <Num label="Rate bps" value={c.rate_bps} set={rate_bps=>patch({rate_bps})}/><Num label="Dividend bps" value={c.dividend_bps} set={dividend_bps=>patch({dividend_bps})}/></div><Rules l={chosen} update={x=>update(idx,x)}/></>}
 {tab==='Portfolio Risk'&&<><div className="row">{(['loss_paise','profit_paise'] as const).map(k=><Num key={k} label={k==='loss_paise'?'Combined SL ₹':'Combined target ₹'} value={c[k]} scale={100} set={x=>patch({[k]:x||null})}/>)}
 <Toggle label="Move SL to cost" v={c.move_to_cost} set={move_to_cost=>patch({move_to_cost})}/>
 <Toggle label="Trail SL" v={!!c.trail_paise} set={b=>patch({trail_paise:b?{every:100000,by:50000}:null})}/>
 {c.trail_paise&&(['every','by'] as const).map(k=><Num key={k} label={k+' ₹'} value={c.trail_paise![k]} scale={100} set={x=>patch({trail_paise:{...c.trail_paise!,[k]:x}})}/>)}</div>
 <div className="row"><Toggle label="Lock & trail profit" v={!!c.lock} set={b=>patch({lock:b?{reaches_paise:200000,floor_paise:100000,step_paise:null,increment_paise:null}:null})}/>
 {c.lock&&(['reaches_paise','floor_paise','step_paise','increment_paise'] as const).map(k=><Num key={k} label={k.split('_')[0]+' ₹'} value={c.lock![k]} scale={100} set={x=>patch({lock:{...c.lock!,[k]:k==='step_paise'||k==='increment_paise'?x||null:x}})}/>)}</div></>}
 {tab==='Costs & Slippage'&&<><div className="row"><Select label="Fee schedule" v={c.fee_schedule} items={ds?.schedules??[]} set={fee_schedule=>patch({fee_schedule})}/>
 <Num label="Slippage ticks" value={c.slippage_ticks} set={slippage_ticks=>patch({slippage_ticks,slippage_bps:0})}/>
 <Num label="Slippage bps" value={c.slippage_bps} set={slippage_bps=>patch({slippage_bps,slippage_ticks:0})}/></div>
 <p>{cost?'Gross only. Brokerage and taxes are excluded.':'Fees use the selected dated tariff.'} Slippage is adverse on each fill. 100 basis points = 1%.</p></>}
 {tab==='Data'&&<><p>{ds?.assumptions}</p><p>{ds?.partitions.filter(x=>x.symbol===c.symbol).map(x=>x.day).join(' · ')}</p><p className="break-all">SHA-256 {ds?.sha256}</p></>}
 </section>
 <div className="row actions"><label>Portfolio name<input value={name} onChange={e=>rename(e.target.value)}/></label>
 <button disabled={!name.trim()} onClick={()=>done(name,c)}><Save size={16}/>Save Portfolio</button>
 <span className="grow">{cost?'Gross before charges':c.fee_schedule}</span>
 </div>
 </>:page==='Portfolios'?<><h1>Saved portfolios</h1>{!Object.keys(saved).length&&<p>Save a Multi-Leg configuration to reopen it here.</p>}{Object.entries(saved).map(([n,v])=><div className="row saved" key={n}><b>{n}</b>{v.symbol} · {v.legs.length} legs · {v.start_date} – {v.end_date}<button onClick={()=>{set({...initial,...v});rename(n);focus(0);go('Multi-Leg')}}>Open</button></div>)}</>:r&&<>
 <div className="heading"><h1>{r.config.symbol} · {r.config.start_date} – {r.config.end_date}</h1><span>{r.config.fee_schedule==='gross'?'Gross before charges':r.config.fee_schedule}</span><button onClick={()=>submit(true)} disabled={busy||!r.trades.length}><Download size={16}/>Trade CSV</button></div>
 {page==='Trade Log'?<Trades result={r}/>:<Analysis result={r}/>}
 <details><summary>Run configuration · {r.run_id.slice(0,12)}</summary><pre>{JSON.stringify(r.config,null,2)}</pre></details></>}
 </main><footer><Activity size={16}/>{note}<span className="ml-auto">Local · {c.venue} · {c.symbol}</span></footer></>
}
export {initial,leg,clock,money,Select,Num,Toggle,Rules,Analysis,Trades,days}
export type {M,Config,Result,Leg,Dataset}
