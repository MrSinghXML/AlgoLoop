import {useLayoutEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {Check,X} from 'lucide-react'
import type {Leg} from './main'
import './trailing.css'

type Props={leg:Leg,stop:boolean,disabled:boolean,update:(patch:Partial<Leg>)=>void}
const stopFields=['For Every Increase In Profit By','Trail SL By']
const targetFields=['If Profit Reaches','Lock Minimum Profit At','For Every Increase In Profit By','Trail Profit By']
function values(leg:Leg,stop:boolean){
 const t=leg.trail_points,k=leg.target_lock
 if(stop)return t?[t.every+(t.every_percent?'%':''),t.by+(t.by_percent?'%':'')]:['','']
 return k?[k.reaches_paise?String(k.reaches_paise/100):'',k.reaches_paise?String(k.floor_paise/100):'',
   k.step_paise?String(k.step_paise/100):'',k.increment_paise?String(k.increment_paise/100):'']:['','','','']
}
function parse(fields:string[],stop:boolean):Partial<Leg>{
 const a=fields.map(x=>x.trim())
 if(!a.some(Boolean))return stop?{trail_points:null}:{target_lock:null}
 const read=(raw:string,zero=false)=>{
  const pct=stop&&raw.endsWith('%')
  const digits=pct?raw.slice(0,-1):raw
  const n=Number(digits)
  if(!/^(?:\d+\.?\d*|\.\d+)$/.test(digits)||n>(stop?1000000:10000000)||(!zero&&n<=0)||
    (digits.split('.')[1]?.length??0)>(pct?4:2))throw Error(stop?'Enter two positive values in points or %.':'Enter rupees with up to two decimals.')
  return {n,pct}
 }
 if(stop){
  const first=read(a[0]),second=read(a[1])
  if(first.pct===second.pct&&second.n>first.n)throw Error('Trail SL By cannot exceed the profit step.')
  return {trail_points:{every:first.n,by:second.n,every_percent:first.pct,by_percent:second.pct}}
 }
 if(!!a[0]!==!!a[1]||!!a[2]!==!!a[3])throw Error('Complete each pair or clear both fields.')
 const [r,f,s,i]=a.map((x,j)=>x?Math.round(read(x,j===1).n*100):0)
 if(r&&f>=r)throw Error('Lock minimum profit below the profit trigger.')
 if(i>s)throw Error('Trail Profit By cannot exceed the profit step.')
 return {target_lock:{reaches_paise:r,floor_paise:f,step_paise:s||null,increment_paise:i||null}}
}
export function Trailing({leg,stop,disabled,update}:Props){
 const button=useRef<HTMLButtonElement>(null),box=useRef<HTMLDivElement>(null)
 const [draft,setDraft]=useState<string[]|null>(null),[error,showError]=useState('')
 const label=(stop?'Trail SL ':'Trail TGT ')+leg.id
 const open=draft!==null
 const close=()=>{setDraft(null);button.current?.focus({preventScroll:true})}
 useLayoutEffect(()=>{
  if(!open)return
  const anchor=button.current!,panel=box.current!
  const align=()=>{
   const r=anchor.getBoundingClientRect()
   const host=anchor.closest('.legpane')?.getBoundingClientRect()
   if(host&&(r.bottom<host.top||r.top>host.bottom||r.right<host.left||r.left>host.right)){setDraft(null);return}
   panel.style.left=Math.max(3,Math.min(r.left,window.innerWidth-panel.offsetWidth-4))+'px'
   const y=r.bottom+panel.offsetHeight<=window.innerHeight-4?r.bottom:r.top-panel.offsetHeight
   panel.style.top=Math.max(3,y)+'px'
  }
  const outside=(e:Event)=>{if(!panel.contains(e.target as Node)&&!anchor.contains(e.target as Node))setDraft(null)}
  const escape=(e:KeyboardEvent)=>{if(e.key==='Escape'){e.preventDefault();close()}}
  align()
  const observer=new ResizeObserver(align)
  observer.observe(panel)
  panel.querySelector('input')?.select()
  document.addEventListener('pointerdown',outside,true)
  document.addEventListener('focusin',outside,true)
  document.addEventListener('keydown',escape,true)
  window.addEventListener('resize',align)
  window.addEventListener('scroll',align,true)
  return ()=>{
   observer.disconnect()
   document.removeEventListener('pointerdown',outside,true)
   document.removeEventListener('focusin',outside,true)
   document.removeEventListener('keydown',escape,true)
   window.removeEventListener('resize',align)
   window.removeEventListener('scroll',align,true)
  }
 },[open])
 const save=()=>{
  if(!draft)return
  try{update(parse(draft,stop));close()}catch(e){showError((e as Error).message)}
 }
 const summary=values(leg,stop).filter(Boolean).join('*')
 const title=stop?'SL Trailing':'Target Locking and Trailing'
 return <><button ref={button} type="button" className="trailSelect" disabled={disabled} aria-label={label}
  aria-haspopup="dialog" aria-expanded={open} title={disabled?(stop?'Select a Premium stoploss first':'Target locking requires Tick mode'):summary||title}
  onClick={()=>{showError('');setDraft(open?null:values(leg,stop))}}><span>{summary}</span><i/></button>
 {draft&&createPortal(<div ref={box} role="dialog" aria-label={title+' '+leg.id} className="algoTrail"
  onKeyDown={e=>{if(e.key==='Enter'&&e.target instanceof HTMLInputElement){e.preventDefault();save()}}}>
  <fieldset><legend>{title}</legend><div className="trailInputs">
  {(stop?stopFields:targetFields).map((field,j)=><label key={field}>{field===stopFields[0]?<>For Every Increase<br/>In Profit By</>:field}
    <input aria-label={field} autoComplete="off" spellCheck={false} value={draft[j]}
      onChange={e=>{showError('');setDraft(draft.map((v,i)=>i===j?e.target.value:v))}}/>
  </label>)}</div></fieldset>
  {error&&<div role="alert">{error}</div>}
  <div className="trailActions"><span>{stop?'VALUES CAN BE IN POINTS OR IN PERCENTAGE.':'VALUES CAN BE IN RUPEES ONLY.'}</span>
   <button type="button" title="Apply" aria-label={'Apply '+label} onClick={save}><Check size={24} strokeWidth={4}/></button>
   <button type="button" title="Cancel" aria-label={'Cancel '+label} onClick={close}><X size={22} strokeWidth={5}/></button>
  </div></div>,document.body)}</>
}
