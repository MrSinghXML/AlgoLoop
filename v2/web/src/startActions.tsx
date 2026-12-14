import type {Config} from './main'
import {useState,useRef} from 'react'
type Leg=Config['legs'][number]
type Start=Leg['on_start'][number]
export function StartActions({leg,legs,save}:{leg:Leg,legs:Leg[],save:(actions:Start[])=>void}){
 const dialog=useRef<HTMLDialogElement>(null)
 const [rows,set]=useState<Start[]>([])
 const other=legs.filter(l=>l.id!==leg.id)
 const targets=(action:Start['action'])=>other.filter(l=>action==='sq_off_leg'||l.idle&&!l.start_time)
 const change=(i:number,v:Partial<Start>)=>set(rows.map((a,j)=>i===j?{...a,...v}:a))
 const invalid=rows.some(a=>!targets(a.action).some(l=>l.id===a.leg_id)||a.delay_seconds<0||a.delay_seconds>22500)
 return <><button type="button" aria-label={'On Start Action '+leg.id} onClick={()=>{set(leg.on_start??[]);dialog.current?.showModal()}}>
 {leg.on_start?.length?leg.on_start.map(a=>(a.action==='execute_leg'?'Execute':'SqOff')+' '+a.leg_id).join(', '):'None'} ▾</button>
 <dialog ref={dialog} className="startActions">
 <fieldset><legend>On Start Action · {leg.id}</legend>
 {rows.map((a,i)=><div className="couple" key={i}>
 <label>Action<select value={a.action} onChange={e=>{const action=e.target.value as Start['action'];change(i,{action,leg_id:targets(action)[0]?.id??null})}}>
 <option value="execute_leg">Execute Leg</option><option value="sq_off_leg">SqOff Leg</option></select></label>
 <label>Leg<select value={a.leg_id??''} onChange={e=>change(i,{leg_id:e.target.value})}>
 <option value="" disabled>Select Leg</option>{targets(a.action).map(l=><option key={l.id} value={l.id}>{l.id} · {l.right}</option>)}</select></label>
 <label>Delay (Sec.)<input type="number" min="0" step="0.1" max="22500" value={a.delay_seconds} onChange={e=>change(i,{delay_seconds:+e.target.value})}/></label>
 <button aria-label={'Remove action '+(i+1)} onClick={()=>set(rows.filter((_,j)=>j!==i))}>❌</button></div>)}
 <p>Execute Leg starts an idle leg. Actions run in the order shown.</p>
 <div className="couple"><button disabled={!other.length||rows.length>=24} onClick={()=>{
 const action=targets('execute_leg').length?'execute_leg':'sq_off_leg'
 set([...rows,{action,leg_id:targets(action)[0].id,delay_seconds:0,opposite_position:false,max_count:1,quantity:100,quantity_percent:true,risk_on:0}])}}>➕ Add Action</button>
 <button disabled={invalid} onClick={()=>{save(rows);dialog.current?.close()}}>✔ OK</button>
 <button onClick={()=>dialog.current?.close()}>❌ Cancel</button></div>
 </fieldset></dialog></>
}
