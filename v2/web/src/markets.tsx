import indices from './instruments.json'
import type {Config,Dataset,Leg} from './main'

type Market=Pick<Dataset['partitions'][number],'symbol'|'venue'|'weekly'>
export function markets(engine:'tick'|'minute',dataset?:Dataset):Market[]{
 if(engine==='tick')return indices as Market[]
 const unique=new Map<string,Market>()
 for(const p of dataset?.partitions??[])unique.set(p.venue+'/'+p.symbol,p)
 return [...unique.values()].sort((a,b)=>Number(b.weekly)-Number(a.weekly)||a.symbol.localeCompare(b.symbol))
}
export function expiries(list:Market[],c:Config):Leg['expiry'][]{
 return list.find(m=>m.venue===c.venue&&m.symbol===c.symbol)?.weekly
  ?['weekly','next_weekly','next_next_weekly','monthly','next_monthly','next_next_monthly',...(c.default_expiry?['default' as const]:[])]
  :['monthly','next_monthly','next_next_monthly',...(c.default_expiry?['default' as const]:[])]
}
export function MarketFields({list,c,patch,step}:{list:Market[],c:Config,patch:(x:Partial<Config>)=>void,step?:(l:Leg)=>number|undefined}){
 const local=list.filter(x=>x.venue===c.venue)
 function change(m?:Market){
  if(!m)return
  const prev=local.find(x=>x.symbol===c.symbol)
  const legs=c.legs.map((l):Leg=>{
   const prefix=l.expiry.startsWith('next_next_')?'next_next_':l.expiry.startsWith('next_')?'next_':''
   const expiry:Leg['expiry']=m.weekly&&prev?.weekly&&l.expiry!=='default'?l.expiry:`${prefix}${m.weekly?'weekly':'monthly'}`
   const s=l.strike
   const base=c.strike_step??step?.(l)
   if(!l.value_selection&&s.mode==='fixed')return {...l,expiry,strike:{...s,value:0}}
   if(!l.value_selection&&s.mode==='points'&&base&&Number.isInteger(s.value/base))
    return {...l,expiry,strike:{...s,mode:'steps',value:s.value/base}}
   return {...l,expiry}
  })
  patch({venue:m.venue,symbol:m.symbol,legs,strike_step:null,default_expiry:null})
 }
 return <><label>Exchg<select aria-label="Exchg" value={c.venue} onChange={e=>change(list.find(p=>p.venue===e.target.value))}>
 {['NFO','BFO'].map(v=><option disabled={!list.some(x=>x.venue===v)} key={v}>{v}</option>)}</select></label>
 <label>Symbol<select aria-label="Symbol" value={c.symbol} onChange={e=>change(local.find(p=>p.symbol===e.target.value))}>
 {!local.some(x=>x.symbol===c.symbol)&&<option disabled value={c.symbol}>{c.symbol} unavailable</option>}
 {local.map(x=><option key={x.symbol}>{x.symbol}</option>)}</select></label></>
}
