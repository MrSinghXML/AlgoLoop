import {useState} from 'react'
import {useGrid} from './grid'
import type {Config,Result,M} from './main'
import type {Tag} from './strategyTags'
import {CheckCircle2, XCircle} from 'lucide-react'

type Limits=M['GroupLimits']
export type Policy={sqoff?:string,limits?:Limits|null,blocked?:boolean}
export type User=Policy & {id:string,alias:string,enabled:boolean}
export const firstUser:User={id:'SIM1',alias:'Simulated1',enabled:true,sqoff:'23:55:00'}
export const userKey='algoloop.simulators.v1'
const empty:Limits={profit_paise:0,loss_paise:0,lock_at:0,lock_profit:0,every:0,trail_by:0}
const amounts=['Max Profit','Max Loss','If Profit Reaches','Lock Profit','Every Increase','Trail By']
const keys=Object.keys(empty) as (keyof Limits)[]
export function clockValue(s:string){
 if(!/^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/.test(s))throw Error('Enter a valid SqOff Time')
 return s.length===5?s+':00':s
}
export function validatePolicy(p:Policy):Policy{
 const sqoff=clockValue(p.sqoff??'00:00:00')
 const r=p.limits??empty
 if(keys.some(k=>!Number.isSafeInteger(r[k])||r[k]<0||r[k]>1e9))throw Error('Use nonnegative rupee amounts up to 10,000,000.')
 if(r.lock_profit>r.lock_at||r.lock_at&&r.lock_profit===r.lock_at)throw Error('Lock less than the profit activation amount.')
 if(!!r.every!==!!r.trail_by||r.trail_by>r.every||r.every&&!r.lock_at)throw Error('Set a profit lock, step and a trail amount within the step.')
 return {sqoff,blocked:p.blocked===true,limits:keys.some(k=>r[k])?Object.fromEntries(keys.map(k=>[k,r[k]])) as Limits:null}
}
export function validateUser(u:User):User{
 if(!/^SIM[1-9]\d{0,5}$/.test(u.id)||typeof u.alias!=='string'||!u.alias.trim()||u.alias.length>48||typeof u.enabled!=='boolean')throw Error('Provide a Simulator ID such as SIM2 and a User Alias.')
 return {id:u.id,alias:u.alias.trim(),enabled:u.enabled,...validatePolicy(u)}
}
export function forRun(c:Config,tags:Tag[],users:User[]):Config{
 const name=c.tick_settings?.strategy_tag?.toUpperCase()||'DEFAULT'
 const tag=tags.find(t=>t.name===name)
 if(!tag?.enabled)throw Error('Enable '+name+' in Strategies before running.')
 const id=tag.user??'SIM1'
 const user=users.find(u=>u.id===id)
 if(!user?.enabled)throw Error('Enable '+id+' in User Settings before running '+name+'.')
 if(user.blocked||tag.blocked)throw Error('Market Orders are disabled for '+(user.blocked?id:name)+'.')
 const cutoffs=[user.sqoff,tag.sqoff,c.square_off].filter((s):s is string=>!!s).map(clockValue).filter(s=>s!=='00:00:00').sort()
 const square_off=cutoffs[0]
 if(!square_off||square_off<=clockValue(c.entry))throw Error('User or strategy square-off precedes entry for '+name+'.')
 const o=c.tick_settings
 if(c.legs.some(l=>l.start_time&&clockValue(l.start_time)>=square_off)||[o?.underlying_range_breakout,o?.leg_range_breakout].some(r=>r&&clockValue(r.range_end_time)>=square_off))throw Error('A delayed leg or range starts too late for '+name+' under the selected square-off schedule.')
 return {...c,simulator_id:id,user_limits:user.limits??null,tag_limits:tag.limits??null,square_off,
 tick_settings:o?.end_time&&clockValue(o.end_time)>square_off?{...o,end_time:square_off}:o}
}
export function pnl(results:Result[]){
 if(results.some(r=>r.daily.some(d=>d.status==='incomplete')))return '—'
 return (results.reduce((n,r)=>n+r.trades.reduce((a,t)=>a+t.net_paise,0),0)/100).toFixed(2)
}
export const policyNames=['Market Orders','SqOff Time',...amounts]
export function policyValues(p:Policy){
 return [p.blocked?'Blocked':'Allowed',p.sqoff??'00:00:00',...keys.map(k=>String((p.limits?.[k]??0)/100))]
}
export function PolicyFields({value,name,change}:{value:Policy,name:string,change:(p:Policy)=>void}){
 const limits=value.limits??empty
 return [<select key="market" aria-label={name+' Market Orders'} value={value.blocked?'Blocked':'Allowed'} onChange={e=>change({blocked:e.target.value==='Blocked'})}><option>Allowed</option><option>Blocked</option></select>,
 <input key="clock" aria-label={name+' SqOff Time'} type="time" step={1} value={value.sqoff??'00:00:00'} onChange={e=>change({sqoff:e.target.value})}/>,
 ...keys.map((k,i)=><input key={k} aria-label={name+' '+amounts[i]} type="number" step="0.01" min="0" defaultValue={limits[k]/100} onChange={e=>change({limits:{...limits,[k]:Math.round(100*Number(e.target.value))}})}/>)]
}
const fields=['Enabled','Delete','Manual Square Off','LoggedIn','MTM (All)','Available Margin','Market Orders','User Alias','User ID','SqOff Time','Enable NRML SqOff','Broker',...amounts]
export function Users({users,tags,save,results}:{users:User[],tags:Tag[],save:(u:User[])=>void,results:Result[]|null}){
 const [draft,set]=useState<User|null>(null),[adding,add]=useState(false),[error,warn]=useState('')
 const tagged=(id:string)=>tags.some(t=>(t.user??'SIM1')===id)
 const rows=users.map(u=>{
  const v=policyValues(u)
  const selected=(results??[]).filter(r=>(r.config.simulator_id??'SIM1')===u.id)
  return {...u,values:[String(u.enabled),'','',String(u.enabled),pnl(selected),'10000000000000',v[0],u.alias,u.id,v[1],'Today','Simulator',...v.slice(2)]}
 })
 const grid=useGrid(rows,(row,k)=>row.values[fields.indexOf(k)]??'')
 function cancel(){set(null);add(false);warn('')}
 function fresh(){
  let n=1;while(users.some(x=>x.id==='SIM'+n))n++
  add(true);warn('');set({...firstUser,id:'SIM'+n,alias:'Simulated'+n})
 }
 function commit(){
  if(!draft)return
  try{
   const u=validateUser(draft)
   if(adding&&users.some(x=>x.id===u.id))throw Error('User ID already exists.')
   save(adding?[...users,u]:users.map(x=>x.id===u.id?u:x));cancel();grid.clear()
  }catch(e){warn((e as Error).message)}
 }
 function editor(u:User){
  const patch=(p:Partial<User>)=>set({...u,...p})
  const v=PolicyFields({value:u,name:u.id,change:patch})
  return <tr key="editing-user" className="newStrategy" onKeyDown={e=>{if(e.key==='Escape')cancel();if(e.key==='Enter'&&!(e.target instanceof HTMLButtonElement)){e.preventDefault();commit()}}}>
   <td><input type="checkbox" aria-label="Enable Simulator" checked={u.enabled} onChange={e=>patch({enabled:e.target.checked})}/></td>
   <td><button onClick={commit}>✔ Save</button></td><td><button onClick={cancel}>✖ Cancel</button></td><td/><td/><td/><td>{v[0]}</td>
   <td><input autoFocus aria-label="User Alias" value={u.alias} maxLength={48} onChange={e=>patch({alias:e.target.value})}/></td>
   <td><input aria-label="User ID" disabled={!adding} value={u.id} onChange={e=>patch({id:e.target.value.toUpperCase()})}/></td>
   <td>{v[1]}</td><td>Today</td><td><select aria-label="Broker"><option>Simulator</option></select></td>{v.slice(2).map((x,i)=><td key={i}>{x}</td>)}</tr>
 }
 return <div className="tagGrid userGrid">{error&&<div role="alert">{error}</div>}
 <table><thead><tr>{fields.map((k,i)=><th key={k} onClick={()=>grid.orderBy(k)}>{k}{![1,2,3].includes(i)&&grid.funnel(k)}</th>)}</tr></thead>
 <tbody>{grid.visible.map(u=>!adding&&u.id===draft?.id?editor(draft):<tr key={u.id} onDoubleClick={()=>{if(!draft){set(users.find(x=>x.id===u.id)!);warn('')}}}>
 <td><input aria-label={'Enable '+u.id} type="checkbox" checked={u.enabled} onChange={()=>save(users.map(x=>x.id===u.id?{...x,enabled:!x.enabled}:x))}/></td>
 <td><button disabled={tagged(u.id)||u.id==='SIM1'} title={tagged(u.id)?'Reassign linked strategies before deleting':'Delete '+u.id} onClick={()=>{if(confirm('Delete simulator '+u.id+'?'))save(users.filter(x=>x.id!==u.id))}}>❌</button></td>
 <td title="No live positions in historical replay">—</td><td>{u.enabled?<CheckCircle2 aria-label="Simulator enabled" color="#159143" size={20}/>:<XCircle aria-label="Simulator disabled" color="#b8292c" size={20}/>}</td>
 {u.values.slice(4).map((s,i)=><td key={i} className={i===0?'mtm':''}>{i===3?<button title={'Edit '+u.id} onClick={()=>{if(!draft)set(users.find(x=>x.id===u.id)!)}}>{s}</button>:s}</td>)}</tr>)}
 {draft&&adding&&editor(draft)}
 {!draft&&<tr className="newLine"><td colSpan={fields.length}><button onClick={fresh}>Click here to add new row</button></td></tr>}</tbody></table></div>
}
