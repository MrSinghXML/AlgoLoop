import {useState,useRef,useLayoutEffect} from 'react'
import {createPortal} from 'react-dom'
import {Funnel,ArrowDownAZ,ArrowUpZA,ListFilter,ListChecks,ListX} from 'lucide-react'
import './grid.css'
type Rule={op:string,value:string}
type Filter={values:string[]}|{first:Rule,second:Rule,or:boolean}
const compare=(a:string,b:string)=>{
 const number=(v:string)=>Number(v.replace(/[₹,\s%]/g,''))
 return a&&b&&Number.isFinite(number(a))&&Number.isFinite(number(b))?number(a)-number(b):a.localeCompare(b,'en',{sensitivity:'base',numeric:true})
}
function test(raw:string,r:Rule){
 const a=raw.toLowerCase(),b=r.value.toLowerCase(),d=compare(a,b)
 switch(r.op){
  case 'Equals':return d===0
  case 'Does Not Equal':return d!==0
  case 'Contains':return a.includes(b)
  case 'Does Not Contain':return !a.includes(b)
  case 'Begins With':return a.startsWith(b)
  case 'Ends With':return a.endsWith(b)
  case 'Greater Than':return d>0
  case 'Greater Than Or Equal':return d>=0
  case 'Less Than':return d<0
  case 'Less Than Or Equal':return d<=0
  default:return true
 }
}
function match(v:string,f:Filter){
 if('values' in f)return f.values.includes(v)
 const a=test(v,f.first)
 return !f.second.value?a:f.or?a||test(v,f.second):a&&test(v,f.second)
}
export function useGrid<T>(rows:T[],read:(row:T,column:string)=>string,group=''){
 const [filters,setFilters]=useState<Record<string,Filter>>({})
 const [sort,order]=useState({name:'',desc:false})
 const [menu,show]=useState<{name:string,anchor:HTMLButtonElement}|null>(null)
 function update(name:string,value?:Filter){
  const next={...filters}
  if(value)next[name]=value
  else delete next[name]
  setFilters(next);show(null)
 }
 function orderBy(name:string,desc=sort.name===name&&!sort.desc){order({name,desc});show(null)}
 function accepted(row:T,skip=''){return Object.entries(filters).every(([k,f])=>k===skip||match(read(row,k),f))}
 const visible=rows.filter(x=>accepted(x))
 if(sort.name||group)visible.sort((a,b)=>(group?compare(read(a,group),read(b,group)):0)||(sort.name?compare(read(a,sort.name),read(b,sort.name))*(sort.desc?-1:1):0))
 function funnel(name:string){
  const active=!!filters[name]
  return <>{name===sort.name&&(sort.desc?' ▼':' ▲')}<button type="button" className="filter" aria-label={'Filter '+name} title={'Filter '+name} aria-expanded={menu?.name===name}
    onClick={e=>{e.stopPropagation();show(menu?.name===name?null:{name,anchor:e.currentTarget})}}>
    <Funnel size={15} fill={active?'#0078d7':'none'}/></button>
    {menu?.name===name&&createPortal(<FilterPanel name={name} anchor={menu.anchor}
      items={[...new Set(rows.filter(x=>accepted(x,name)).map(x=>read(x,name)))].sort(compare)}
      applied={filters[name]} commit={v=>update(name,v)} close={()=>show(null)} sort={desc=>orderBy(name,desc)}/>,document.body)}</>
 }
 return {visible,funnel,orderBy,active:Object.keys(filters),remove:update,only:(key:string,value:string)=>setFilters({[key]:{values:[value]}}),clear:()=>{setFilters({});order({name:'',desc:false});show(null)}}
}
function FilterPanel({name,anchor,items,applied,commit,close,sort}:{name:string,anchor:HTMLButtonElement,items:string[],applied?:Filter,commit:(v?:Filter)=>void,close:()=>void,sort:(desc:boolean)=>void}){
 const current=applied&&'first' in applied?applied:null
 const [advanced,toggle]=useState(!!current),[query,search]=useState('')
 const [checked,set]=useState(()=>new Set(applied&&'values' in applied?applied.values:items))
 const [first,one]=useState(current?.first??{op:'Equals',value:''}),[second,two]=useState(current?.second??{op:'Equals',value:''}),[or,join]=useState(current?.or??false)
 const panel=useRef<HTMLDivElement>(null)
 const hits=items.filter(x=>x.toLowerCase().includes(query.toLowerCase()))
 const all=hits.length>0&&hits.every(x=>checked.has(x))
 const selected=hits.filter(x=>checked.has(x))
 function apply(){
  if(advanced){if(first.value.trim())commit({first,second,or});return}
  if(selected.length)commit(selected.length===items.length?undefined:{values:selected})
 }
 useLayoutEffect(()=>{
  const el=panel.current!
  const position=()=>{
   const r=anchor.getBoundingClientRect()
   el.style.left=Math.max(4,Math.min(r.right-el.offsetWidth,innerWidth-el.offsetWidth-5))+'px'
   el.style.top=Math.max(4,Math.min(r.bottom+5,innerHeight-el.offsetHeight-6))+'px'
  }
  const outside=(e:Event)=>{if(!el.contains(e.target as Node)&&!anchor.contains(e.target as Node))close()}
  const escape=(e:KeyboardEvent)=>{if(e.key==='Escape'){close();anchor.focus()}}
  position();const obs=new ResizeObserver(position);obs.observe(el)
  document.addEventListener('pointerdown',outside,true);document.addEventListener('keydown',escape)
  window.addEventListener('resize',position);window.addEventListener('scroll',position,true)
  return ()=>{obs.disconnect();document.removeEventListener('pointerdown',outside,true);document.removeEventListener('keydown',escape);window.removeEventListener('resize',position);window.removeEventListener('scroll',position,true)}
 },[anchor])
 const rule=(r:Rule,change:(r:Rule)=>void,n:number)=><div className="rulePair">
  <select aria-label={'Operator '+n} value={r.op} onChange={e=>change({...r,op:e.target.value})}>{['Equals','Does Not Equal','Contains','Does Not Contain','Begins With','Ends With','Greater Than','Greater Than Or Equal','Less Than','Less Than Or Equal'].map(x=><option key={x}>{x}</option>)}</select>
  <input aria-label={'Condition '+n} list="gridOptions" value={r.value} onChange={e=>change({...r,value:e.target.value})}/></div>
 return <div className="columnPanel" ref={panel} role="dialog" aria-label={name+' filter'} onClick={e=>e.stopPropagation()} onKeyDown={e=>{if(e.key==='Enter'&&e.target instanceof HTMLInputElement){e.preventDefault();apply()}}}>
  <button onClick={()=>sort(false)}><ArrowDownAZ/>Sort Ascending</button>
  <button onClick={()=>sort(true)}><ArrowUpZA/>Sort Descending</button>
  <button disabled={!applied} onClick={()=>commit()}><ListX/>Clear Filter From “{name}”</button>
  <button onClick={()=>toggle(!advanced)}>{advanced?<ListChecks/>:<ListFilter/>}{advanced?'Checkbox Filter':'Advanced Filter'}</button>
  {advanced?<div className="advancedFields">Select Row Where
   <datalist id="gridOptions">{items.map(x=><option key={x} value={x}/>)}</datalist>
   {rule(first,one,1)}
   <label><input type="radio" checked={!or} onChange={()=>join(false)}/>And</label><label><input type="radio" checked={or} onChange={()=>join(true)}/>Or</label>
   {rule(second,two,2)}
  </div>:<>
   <input type="search" aria-label={'Search '+name} autoFocus placeholder="Search" value={query} onChange={e=>{search(e.target.value);set(new Set(items))}}/>
   <div className="valueChecks"><label><input type="checkbox" ref={el=>{if(el)el.indeterminate=!!selected.length&&!all}} checked={all} onChange={()=>set(all?new Set():new Set(hits))}/>(Select All)</label>
   {hits.map(x=><label key={x}><input type="checkbox" checked={checked.has(x)} onChange={()=>{const next=new Set(checked);if(next.has(x))next.delete(x);else next.add(x);set(next)}}/>{x||'(Blanks)'}</label>)}
   {!hits.length&&<span>No Items</span>}</div></>}
  <div className="filterButtons"><button disabled={advanced?!first.value.trim():!selected.length} onClick={apply}>OK</button><button onClick={close}>Cancel</button></div>
 </div>
}
