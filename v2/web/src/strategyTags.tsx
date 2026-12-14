import {PolicyFields,policyValues,validatePolicy,pnl} from './simulators'
import type {User,Policy} from './simulators'
import {useState} from 'react'
import type {Config,Result} from './main'
import {useGrid} from './grid'
import {defaults} from './panels'

export type Tag=Policy & {name:string,enabled:boolean,user?:string}
export const tagName=(c?:Config)=>c?.tick_settings?.strategy_tag?.trim().toUpperCase()||'DEFAULT'
export const assigned=(c:Config,name:string):Config=>({...c,tick_settings:{...defaults,...c.tick_settings,strategy_tag:name}})
export function cleanTag(raw:string){
 const name=raw.trim().toUpperCase()
 if(!/^[A-Z0-9_ .()-]{1,60}$/.test(name))throw Error('Use 1–60 letters, digits, spaces, underscores, periods, brackets or hyphens.')
 return name
}
export function mergeTags(list:Tag[],portfolios:Record<string,Config>){
 const all=new Map<string,Tag>()
 const order=['DEFAULT','NIFTY-BS2','NIFTYRB-BUY','NIFTY-BUY','SENSEX-4','SENSEX-XP','NIFTY50-SPT']
 const rank=(name:string)=>order.includes(name)?order.indexOf(name):order.length
 for(const t of list)all.set(t.name,t)
 for(const name of ['DEFAULT',...Object.values(portfolios).map(tagName)])if(!all.has(name))all.set(name,{name,enabled:true})
 return [...all.values()].sort((a,b)=>rank(a.name)-rank(b.name)).map(t=>({...t,user:t.user??'SIM1',sqoff:t.sqoff??(t.name==='DEFAULT'?'23:55:00':'00:00:00')}))
}
export function TagSelect({value,tags,create,change}:{value:string,tags:Tag[],create:(s:string)=>string,change:(s:string)=>void}){
 const [adding,add]=useState(false),[draft,type]=useState(''),[error,warn]=useState('')
 const cancel=()=>{add(false);type('');warn('')}
 function save(){try{change(create(draft));cancel()}catch(e){warn((e as Error).message)}}
 return <div className="tagSelect"><label>Strategy Tag<select aria-label="Strategy Tag" value={value} onChange={e=>e.target.value?change(e.target.value):add(true)}>
 {tags.map(t=><option key={t.name} value={t.name}>{t.name}{t.enabled?'':' (Disabled)'}</option>)}<option value="">+ Add Strategy Tag</option></select></label>
 <button type="button" title="Add Strategy Tag" aria-label="Add Strategy Tag" onClick={()=>add(true)}>+</button>
 {adding&&<div className="tagCreate" role="dialog" aria-label="Add Strategy Tag" onKeyDown={e=>{if(e.key==='Escape')cancel();if(e.key==='Enter'&&e.target instanceof HTMLInputElement)save()}}>
 <label>Strategy Tag<input autoFocus aria-label="New Strategy Tag" maxLength={60} value={draft} onChange={e=>type(e.target.value)}/></label>
 {error&&<p role="alert">{error}</p>}<button onClick={save}>Save</button> <button onClick={cancel}>Cancel</button></div>}</div>
}
const fields=['Enabled','Delete','Manual Square Off','Strategy Tag','PNL','Trade Value *','Market Orders','SqOff Time','User Account','Max Profit','Max Loss','If Profit Reaches','Lock Profit','Every Increase','Trail By','Portfolios']
export function Strategies({users,tags,portfolios,save,rename,open,results}:{users:User[],tags:Tag[],portfolios:Record<string,Config>,save:(v:Tag[])=>void,rename:(old:string,next:Tag)=>void,open:(n:string)=>void,results:Result[]|null}){
 const [draft,set]=useState<Tag|null>(null),[error,warn]=useState(''),[editing,edit]=useState('')
 const rows=tags.map(t=>{
  const count=Object.values(portfolios).filter(c=>tagName(c)===t.name).length
  const selected=results?.filter(r=>tagName(r.config)===t.name)??[]
  const trades=selected.flatMap<Result['trades'][number]>(r=>r.trades)
  const net=pnl(selected)
  const turnover=net==='—'?'—':(trades.reduce((n,t)=>n+(t.entry_paise+t.exit_paise)*t.quantity,0)/100).toFixed(2)
  const policy=policyValues(t)
  return {...t,count,values:[String(t.enabled),'','',t.name,net,turnover,policy[0],policy[1],t.user??'SIM1',...policy.slice(2),String(count)]}
 })
 const grid=useGrid(rows,(row,k)=>row.values[fields.indexOf(k)]??'')
 function cancel(){set(null);edit('');warn('')}
 function start(t?:Tag){
  if(draft)return
  edit(t?.name??'');warn('');set(t??{name:'',enabled:true,user:'SIM1',sqoff:'00:00:00'})
 }
 function commit(){
  if(!draft)return
  try{
   const next={...draft,name:cleanTag(draft.name),...validatePolicy(draft)}
   if(!users.some(u=>u.id===next.user))throw Error('Select a Simulator from User Settings.')
   if(editing)rename(editing,next)
   else{
    if(tags.some(t=>t.name===next.name))throw Error('Strategy Tag already exists.')
    save([...tags,next])
   }
   cancel();grid.clear()
  }catch(e){warn((e as Error).message)}
 }
 function userList(t:Tag,update:(user:string)=>void){
  return <select aria-label={'User Account '+(t.name||'new strategy')} value={t.user??'SIM1'} onChange={e=>update(e.target.value)}>
  {users.map(u=><option key={u.id} value={u.id}>{u.id}{u.enabled?'':' (Disabled)'}</option>)}</select>
 }
 function editor(t:Tag){
  const patch=(p:Partial<Tag>)=>set({...t,...p})
  const v=PolicyFields({value:t,name:t.name||'New tag',change:patch})
  return <tr key="editing-tag" className="newStrategy" onKeyDown={e=>{if(e.key==='Escape')cancel();if(e.key==='Enter'&&!(e.target instanceof HTMLButtonElement)){e.preventDefault();commit()}}}>
  <td><input aria-label="Enable strategy" type="checkbox" checked={t.enabled} onChange={e=>patch({enabled:e.target.checked})}/></td>
  <td><button onClick={commit}>✔ Save</button></td><td><button onClick={cancel}>✖ Cancel</button></td>
  <td><input aria-label={editing?'Edit Strategy Tag':'New Strategy Tag'} readOnly={editing==='DEFAULT'} autoFocus maxLength={60} value={t.name} onChange={e=>patch({name:e.target.value})}/></td><td/><td/>
  <td>{v[0]}</td><td>{v[1]}</td><td>{userList(t,user=>patch({user}))}</td>{v.slice(2).map((x,i)=><td key={i}>{x}</td>)}<td/></tr>
 }
 return <div className="tagGrid">{error&&<div role="alert">{error}</div>}
 <table><thead><tr>{fields.map((k,i)=><th key={k} onClick={()=>grid.orderBy(k)}>{k}{![1,2].includes(i)&&grid.funnel(k)}</th>)}</tr></thead>
 <tbody>{grid.visible.map(t=>draft&&t.name===editing?editor(draft):<tr key={t.name} onDoubleClick={()=>start(tags.find(x=>x.name===t.name))}>
 <td><input type="checkbox" aria-label={'Enable tag '+t.name} checked={t.enabled} onChange={()=>save(tags.map(x=>x.name===t.name?{...x,enabled:!t.enabled}:x))}/></td>
 <td><button disabled={t.name==='DEFAULT'||!!t.count} title={t.count?'Reassign portfolios before deleting':'Delete '+t.name} onClick={()=>{if(confirm('Delete strategy '+t.name+'?'))save(tags.filter(x=>x.name!==t.name))}}>❌</button></td>
 <td title="No live positions in historical replay">—</td>
 <td><button title={'Edit '+t.name} onClick={()=>start(tags.find(x=>x.name===t.name))}>{t.name}</button></td>
 {t.values.slice(4,-1).map((v,i)=><td key={i} className={i===0?'mtm':''}>{i===4?userList(t,user=>save(tags.map(x=>x.name===t.name?{...x,user}:x))):v}</td>)}
 <td><button disabled={!t.count} title={'View portfolios for '+t.name} onClick={()=>open(t.name)}>{t.count}</button></td></tr>)}
 {draft&&!editing&&editor(draft)}
 {!draft&&<tr className="newLine"><td colSpan={fields.length}><button aria-label="Add Strategy Tag" onClick={()=>start()}>Click here to add new row</button></td></tr>}</tbody></table></div>
}

