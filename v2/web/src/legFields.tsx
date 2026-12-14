import {useState,useRef,useEffect} from 'react'
import type {Leg,Config,M} from './main'
import {Num,Select} from './main'
export type Ladder={expiry?:string,strikes:number[],step:number,lot:number}
type V=M['ValueStrike']
const types={premium:'Premium',nearest_premium:'NearestPremium',delta:'Delta',iv:'IV',theta:'Theta',nearest_delta:'NearestDelta',nearest_straddle_premium:'NearestStraddlePremium'}
export function valueRule(value_type:V['value_type'],right:Leg['right']):V{
 const nearest=value_type.startsWith('nearest')
 const delta=value_type.includes('delta'),put=right==='PE'
 const [a,b]=delta?(put?[-.33,-.27]:[.27,.33]):value_type==='iv'?[.1,.3]:value_type==='theta'?[-40,-1]:[99,101]
 return {value_type,value_min:nearest?null:a,value_max:nearest?null:b,value_target:nearest?(delta?(put?-.3:.3):value_type==='nearest_premium'?100:30):null,match_condition:'any',max_depth:5,depth_side:'both'}
}
type Change=(x:Partial<Leg>)=>void
export function Strike({l,set,ladder,mode,customStep,far}:{l:Leg,set:Change,ladder?:Ladder,mode:string,customStep:number|null,far:boolean}){
 const [pos,place]=useState<{left:number,top:number}|null>(null)
 const el=useRef<HTMLDivElement>(null)
 useEffect(()=>{
 if(!pos)return
 function hide(e:Event){if(!el.current?.contains(e.target as Node))place(null)}
 function esc(e:KeyboardEvent){if(e.key==='Escape')place(null)}
 document.addEventListener('pointerdown',hide);document.addEventListener('keydown',esc)
 return ()=>{document.removeEventListener('pointerdown',hide);document.removeEventListener('keydown',esc)}
 },[pos])
 const x=l.value_selection
 if(x){
 const edit=(v:Partial<V>)=>set({value_selection:{...x,...v}})
 return <div ref={el}><button aria-label={'Strike '+l.id} className="strikeBtn" onClick={e=>{const r=e.currentTarget.getBoundingClientRect();place(pos?null:{left:Math.min(window.innerWidth-345,r.left),top:Math.min(window.innerHeight-224,r.bottom)})}}><span>{types[x.value_type]}</span> ▾</button>
 {pos&&<div className="strikeBox" style={pos}>
 <label>Value Type<select aria-label="Value Type" value={x.value_type} onChange={e=>edit(valueRule(e.target.value as V['value_type'],l.right))}>{Object.entries(types).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
 {x.value_type.startsWith('nearest')?<><Num label="Value" value={x.value_target} set={value_target=>edit({value_target})}/><label>Condition<select value={x.match_condition} onChange={e=>edit({match_condition:e.target.value as V['match_condition']})}><option value="any">Any</option><option value="above_equal">AboveEqual</option><option value="below_equal">BelowEqual</option></select></label></>:<div className="couple"><Num label="Between" value={x.value_min} set={value_min=>edit({value_min})}/><Num label="and" value={x.value_max} set={value_max=>edit({value_max})}/></div>}
 <div className="couple"><Num label="Max Depth" value={x.max_depth} set={max_depth=>edit({max_depth})}/><Select label="Side" v={x.depth_side} items={['both','itm','otm']} set={depth_side=>edit({depth_side})}/></div>
 <small>Leg will be decided at portfolio execution.</small><button onClick={()=>place(null)}>OK</button></div>}</div>
 }
 const step=customStep||ladder?.step||0
 if(l.strike.mode==='steps'&&!step)return <select aria-label={'Strike '+l.id} disabled><option>{'ATM '+(l.strike.value>=0?'+':'')+l.strike.value+' steps'}</option></select>
 const offset=l.strike.mode==='steps'?Math.round(l.strike.value*step*100)/100:l.strike.value
 const key=l.strike.mode==='fixed'?'f'+offset:'r'+offset
 const opts=new Map<string,string>()
 if(mode!=='Normal'){
 const radius=step?(far?40:20):0
 for(let j=-radius;j<=radius;j++){const d=Math.round(j*step*100)/100;opts.set('r'+d,d?'ATM'+(d>0?'+':'')+d:'ATM')}
 }
 if(mode!=='Relative')for(const k of ladder?.strikes??[])if(!customStep||Math.round(k*100)%Math.round(customStep*100)===0)opts.set('f'+k,String(k))
 if(!opts.has(key))opts.set(key,l.strike.mode==='fixed'?(offset?String(offset):'Select…'):offset?'ATM'+(offset>0?'+':'')+offset:'ATM')
 return <select aria-label={'Strike '+l.id} value={key} onChange={e=>{const k=e.target.value,v=Number(k.slice(1));set({strike:{mode:k[0]==='f'?'fixed':v?'steps':'atm',value:k[0]==='f'||!v?v:Math.round(v/step),match:'nearest',tolerance:null}})}}>{[...opts].map(([k,v])=><option key={k} disabled={k==='f0'} value={k}>{v}</option>)}</select>
}
export function Action({l,set,c,stop}:{l:Leg,set:Change,c:Config,stop:boolean}){
 const key=stop?'on_stop':'on_target',extra=stop?'after_stop':'after_target'
 const re=l[key],action=l[extra],tag=stop?'On Stoploss':'On Target'
 const v=re?.mode??(action?action.action+(action.leg_id?':'+action.leg_id:''):'off')
 const count=re?.count??(action?.action==='re_execute_leg'?action.max_count:null)
 return <><td><select aria-label={tag+' '+l.id} value={v} onChange={e=>{
 const [mode,leg_id]=e.target.value.split(':')
 const normal=['immediate','cost','momentum'].includes(mode)
 set({[key]:normal?{mode,quantity:100,quantity_percent:true,opposite_position:false,delay_seconds:0,count:1,momentum_pct:mode==='momentum'?-5:0}:null,[extra]:mode==='off'||normal?null:{action:mode,quantity:100,quantity_percent:true,risk_on:0,opposite_position:false,delay_seconds:0,leg_id:leg_id||null,max_count:1}})
 }}>
 <option value="off">None</option><option value="sq_off_portfolio">SqOff_Current_Portfolio</option>
 {c.legs.map((d,i)=>d.id!==l.id&&<option key={d.id} value={'sq_off_leg:'+d.id}>SqOff_Leg{i+1}</option>)}
 {c.legs.map((d,i)=>d.id!==l.id&&<option disabled={!d.idle||!!d.start_time} key={d.id} value={'execute_leg:'+d.id}>Execute_Leg{i+1}</option>)}
 <option value="re_execute_leg">ReExecuteLeg</option><option value="cost">ReEntry</option>
 <option value="immediate">Immediate</option><option value="momentum">Momentum</option>
 </select></td><td><input aria-label={tag+' count '+l.id} type="number" min={1} disabled={count==null} value={count??''} onChange={e=>set(re?{[key]:{...re,count:+e.target.value}}:{[extra]:{...action,max_count:+e.target.value}})}/></td></>
}
export function Amount({label,value,percent,change,disabled=false,allowPercent=true}:{allowPercent?:boolean,label:string,value:number,percent:boolean,change:(v:number,pct:boolean)=>void,disabled?:boolean}){
 const display=value?String(value)+(percent?'%':''):''
 const [draft,write]=useState<string|null>(null)
 return <input aria-label={label} disabled={disabled} value={draft??display} onChange={e=>{const raw=e.target.value;if(!allowPercent&&raw.includes('%'))return;if(/^-?\d*\.?\d*%?$/.test(raw)){write(raw);const n=Number(raw.replace('%',''));if(Number.isFinite(n))change(n,raw.endsWith('%'))}}} onBlur={()=>write(null)}/>
}
