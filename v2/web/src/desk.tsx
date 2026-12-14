import {Users,firstUser,userKey,validateUser,validatePolicy,forRun} from './simulators'
import type {User} from './simulators'
import {useState,useEffect,useRef,Fragment} from 'react'
import {createRoot} from 'react-dom/client'
import {useGrid} from './grid'
import {Strategies,mergeTags,cleanTag,tagName,assigned} from './strategyTags'
import type {Tag} from './strategyTags'
import {App,initial,money,clock,Analysis,Select} from './main'
import type {Config,Dataset,Result} from './main'
import {Classic,Title} from './classic'
import './desk.css'
import './native.css'
import './dimensions.css'
type Engine='tick'|'minute'
type Group=Record<string,Config>
type Report={id:string,names:string[],created:string,start:string,end:string,days:number,engine:Engine,complete:boolean,html:boolean,profit:number|null,slippage:string[]}
type Editor={analysis?:boolean,name:string,from?:string,c:Config,v2:boolean}
type LogRow={user:string,strategy:string,time:string,type:string,name:string,message:string}
const pages=['MULTI-LEG','USER SETTINGS','STRATEGIES','POSITIONS','ORDER BOOK','BACKTEST RESULTS']
const labels=['','Enabled','Portfolio Name','symbol','Strategy Tag','Execute / SqOff','Edit','Make Copy','Clone','Delete','Mark As Completed','Reset','PayOff','Chart','ReExecute','Part Entry / Exit','PNL','Current Value','Start Time','SqOff Time']
const format=(d:string)=>new Date(d.slice(0,10)+'T12:00:00').toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric'}).replaceAll(' ','-')
const get=<T,>(key:string,def:T):T=>{try{return JSON.parse(localStorage.getItem(key)??'null')??def}catch{return def}}
function download(file:string,body:string){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([body]));a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
async function request(path:string,body?:unknown,method?:string){
 const res=await fetch(path,{method:method||(body?'POST':'GET'),headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined})
 if(!res.ok){const msg=await res.text();throw Error(msg.slice(0,450))}
 return res.json()
}
function Header({fields,grid}:{fields:string[],grid:{orderBy:(name:string)=>void,funnel:(name:string)=>React.ReactNode}}){
 return <thead><tr>{fields.map((x,i)=><th key={i} onClick={()=>grid.orderBy(x)}>{x}{x&&grid.funnel(x)}</th>)}</tr></thead>
}
function Simple({fields,rows}:{fields:string[],rows:(string|number)[][]}){
 const grid=useGrid(rows,(r,k)=>String(r[fields.indexOf(k)]??''))
 return <table><Header fields={fields} grid={grid}/><tbody>{grid.visible.map((row,i)=><tr key={i}>{row.map((x,j)=><td key={j}>{x}</td>)}</tr>)}</tbody></table>
}
function Desk(){
 const [portfolios,store]=useState<Group>(()=>get('algoloop.v1',{'NIFTY ATM':initial,'SENSEX ATM':{...initial,venue:'BFO',symbol:'SENSEX'}}))
 const [notes,write]=useState<Record<string,string>>(()=>get('algoloop.notes',{}))
 const [enabled,enable]=useState<string[]>([]),[done,complete]=useState<string[]>([])
 const [page,go]=useState(0),[editor,edit]=useState<Editor|null>(null)
 const [source,sources]=useState<Dataset[]>([]),[reports,history]=useState<Report[]>([])
 const [logs,log]=useState<LogRow[]>([]),[filter,restrict]=useState('All Logs'),[line,mark]=useState(-1)
 const [menu,show]=useState(''),[current,pick]=useState(''),[selected,expand]=useState('')
 const [start,from]=useState(initial.start_date),[end,to]=useState(initial.end_date),[weekday,setday]=useState('All weekdays')
 const [engine,choose]=useState<Engine>('tick'),[busy,wait]=useState(false),[group,groupBy]=useState('')
 const [detail,inspect]=useState<Result[]|null>(null),[modal,open]=useState(''),[plot,graph]=useState<number[]>([])
 const [tag,title]=useState('')
 const [activeReport,selectReport]=useState<Report|null>(null)
 const file=useRef<HTMLInputElement>(null)
 const [users,updateUsers]=useState<User[]>(()=>get(userKey,[firstUser]))
 function storeUsers(list:User[]){localStorage.setItem(userKey,JSON.stringify(list));updateUsers(list)}
 const [catalog,setCatalog]=useState<Tag[]>(()=>get('algoloop.tags.v1',[]))
 const tags=mergeTags(catalog,portfolios)
 function storeTags(list:Tag[]){localStorage.setItem('algoloop.tags.v1',JSON.stringify(list));setCatalog(list)}
 useEffect(()=>{if(!localStorage.getItem('algoloop.tags.v1'))request('/strategy-tags').then((list:Tag[])=>{if(!localStorage.getItem('algoloop.tags.v1'))storeTags(mergeTags(list,portfolios))}).catch(fail)
  function sync(e:StorageEvent){if(e.key===userKey)updateUsers(get(userKey,[firstUser]));if(e.key==='algoloop.tags.v1')setCatalog(get('algoloop.tags.v1',[]));if(e.key==='algoloop.v1')store(get('algoloop.v1',{}))}
  window.addEventListener('storage',sync);return ()=>window.removeEventListener('storage',sync)},[])
 function addTag(raw:string,on=true){
  const name=cleanTag(raw)
  if(tags.some(t=>t.name===name))throw Error('Strategy Tag already exists. Select '+name+' from the list.')
  storeTags([...tags,{name,enabled:on}]);return name
 }
 function renameTag(old:string,change:Tag){
  const name=change.name
  if(name===old){storeTags(tags.map(t=>t.name===old?change:t));return}
  if(tags.some(t=>t.name===name))throw Error('Tag already exists')
  const next=Object.fromEntries(Object.entries(portfolios).map(([n,c])=>[n,tagName(c)===old?assigned(c,name):c]))
  persist(next);storeTags(tags.map(t=>t.name===old?change:t));grid.clear()
 }
 function record(message:string,type='Messages',name='',strategy=tagName(portfolios[name])){const user=[...new Set(strategy.split(', ').map(s=>tags.find(t=>t.name===s)?.user??'SIM1'))].join(', ');log(v=>[{message,type,name,strategy,user,time:new Date().toLocaleTimeString('en-GB',{fractionalSecondDigits:3,hour:'2-digit',minute:'2-digit',second:'2-digit'})},...v])}
 function fail(e:unknown){record(String(e),'Errors');window.alert(String(e))}
 async function refresh(){history(await request('/reports'))}
 useEffect(()=>{refresh().catch(fail);request('/datasets').then(sources).catch(fail);record('Historical tick replay ready. Missing tick dates stay incomplete.')},[])
 function persist(p:Group){store(p);localStorage.setItem('algoloop.v1',JSON.stringify(p));enable(old=>old.filter(n=>Object.hasOwn(p,n)))}
 const recentFor=(n:string)=>reports.find(r=>r.names.length===1&&r.names[0]===n&&r.engine===engine)
 function cell(n:string,k:string){const c=portfolios[n];switch(k){
  case 'symbol':return c.symbol
  case 'Enabled':return enabled.includes(n)?'True':'False'
  case 'Strategy Tag':return tagName(c)
  case 'Start Time':return c.entry
  case 'SqOff Time':return c.square_off
  case 'Current Value':return '—'
  case 'PNL':return money(recentFor(n)?.profit??null)
  default:return n
 }}
 const grid=useGrid(Object.keys(portfolios),cell,group),visible=grid.visible
 const active=visible.includes(current)?current:visible[0]
 const runNames=enabled.length?enabled:active?[active]:[]
 const hiddenEnabled=enabled.filter(n=>!visible.includes(n)).length
 async function save(name:string,c:Config,note=''){
 try{
 if(!/^[A-Za-z0-9][A-Za-z0-9_ .()-]{0,79}$/.test(name))throw Error('Use a portfolio name beginning with a letter or number.')
 if(Object.hasOwn(portfolios,name)&&editor?.from!==name)throw Error('Choose a unique portfolio name')
 c=assigned(c,cleanTag(tagName(c)))
 if(!tags.some(t=>t.name===tagName(c)))throw Error('Choose a saved Strategy Tag')
 await request('/validate',c)
 const next={...portfolios}
 if(editor?.from&&editor.from!==name)delete next[editor.from]
 next[name]=c;persist(next);const updated={...notes,[name]:note};write(updated);localStorage.setItem('algoloop.notes',JSON.stringify(updated));pick(name);edit(null);go(0);grid.clear();record('Portfolio saved','Messages',name,tagName(c))
 }catch(e){fail(e)}
 }
 async function load(r:Report,popup=true){
 const data:Result[]=await request('/reports/'+r.id+'/results');inspect(data);selectReport(r);title(r.names.join(' + '));if(popup)open('summary')
 return data
 }
 async function run(names:string[]){
 if(!names.length||busy)return
 try{
 const blocked=names.find(n=>!tags.find(t=>t.name===tagName(portfolios[n]))?.enabled)
 if(blocked)throw Error('Enable '+tagName(portfolios[blocked])+' in Strategies before running '+blocked)
 wait(true);show('');record('Starting '+engine+' replay · '+names.join(', '),'Messages',names.length===1?names[0]:'',[...new Set(names.map(n=>tagName(portfolios[n])))].join(', '))
 const body:Group={}
 for(const n of names){const c=portfolios[n];body[n]={...forRun(c,tags,users),start_date:start,end_date:end,weekdays:weekday==='All weekdays'?c.weekdays:[['Monday','Tuesday','Wednesday','Thursday','Friday'].indexOf(weekday)]}}
 const r:Report=await request('/reports?engine='+engine,body)
 await refresh();const data=await load(r,false);go(5)
 data.forEach((result,i)=>result.daily.filter(d=>d.status==='incomplete').forEach(d=>record(d.session+' '+d.detail,'Warnings',names[i])))
 const runTags=[...new Set(data.map(d=>tagName(d.config)))].join(', ')
 record(r.html?'HTML report saved · '+r.id:'No complete result. Review the session details.',r.html?'Messages':'Warnings',names.length===1?names[0]:'',runTags)
 }catch(e){fail(e)}finally{wait(false)}
 }
 function copy(n:string,clone:boolean){
 let name=n+' Copy';let i=1;while(Object.hasOwn(portfolios,name))name=n+' Copy '+(++i)
 if(clone){persist({...portfolios,[name]:portfolios[n]});pick(name);record('Cloned '+n,'Messages',name)}else edit({name,c:portfolios[n],v2:false})
 }
 async function removeReport(r:Report){
 if(!confirm('Move this local result to the Archive folder?'))return
 await request('/reports/'+r.id,undefined,'DELETE');await refresh()
 if(activeReport?.id===r.id){inspect(null);selectReport(null)}
 }
 async function payoff(c:Config){
 try{
 const p=await request('/preview?engine='+engine,{...c,start_date:start,end_date:end})
 if(new Set(p.expiries).size!==1)throw Error('Payoff needs a common expiry')
 const points=Array.from({length:101},(_,i)=>{const x=p.spot+(i-50)*p.step/4;return p.qty.reduce((a:number,q:number,j:number)=>a+q*(p.prices[j]-Math.max(0,(x-p.strikes[j])*(p.rights[j]==='CE'?1:-1))),0)})
 graph(points);title(c.symbol+' · '+p.expiries[0]+' · expiry payoff before costs');open('plot')
 }catch(e){fail(e)}
 }
 function report(n:string){
 const r=reports.find(x=>x.names.includes(n)&&x.html&&x.engine===engine)
 if(r)window.open('/reports/'+r.id+'/report.html','_blank');else record('Run a backtest first','Warnings',n)
 }
 function newEditor(v2=false){edit({c:{...initial,start_date:start,end_date:end,legs:initial.legs.map(l=>({...l,side:'buy',stop:null,on_stop:null,wait_pct:0})),loss_paise:null},name:'New Portfolio',v2})}
 function toggle(k:string){show(menu===k?'':k)}
 const logFields=['Timestamp','Log Type','User','Strategy','Portfolio','Message']
 const logGrid=useGrid(logs.filter(x=>filter==='All Logs'||x.type===filter),(x,k)=>[x.time,x.type,x.user,x.strategy,x.name,x.message][logFields.indexOf(k)])
 const reportFields=['ID','Name','Delete','Result Date','From Date','To Date','Days','Multiplier','Slippage #','PNL *','Open Result','New Format Reports','New Reports','CSV','Engine']
 const reportGrid=useGrid(reports,(r,k)=>[String(reports.length-reports.indexOf(r)),r.names.join(' + '),'',format(r.created),format(r.start),format(r.end),String(r.days),'1',[...new Set(r.slippage)].join(', '),money(r.profit),'Open',r.html?'HTML Report':'Incomplete',r.html?'Download HTML':'',r.html?'Trades':'',r.engine??'minute'][reportFields.indexOf(k)])
 const selectedLogs=logGrid.visible
 function copyLogs(rows:LogRow[]){return rows.map(x=>[x.time,x.type,x.user,x.strategy,x.name,x.message].join('\t')).join('\n')}
 const tabs=pages.map((t,i)=><button key={t} className={page===i?'current':''} onClick={()=>{go(i);show('');if(i===5)refresh().catch(fail)}}>{t}</button>)
 const trades=detail?.flatMap((d,i)=>d.trades.map(t=>({t,user:d.config.simulator_id??"SIM1",name:activeReport?.names[i]||d.config.symbol})))??[]
 const timeOf=(t:Result['trades'][number],phase:'entry'|'exit')=>String((t as unknown as Record<string,string>)[phase+'_time']??(t.session+' '+clock(t[phase==='entry'?'entry_min':'exit_min'])))
 const chartMin=Math.min(0,...plot),chartMax=Math.max(0,...plot)
 const y=(v:number)=>220-(v-chartMin)/(chartMax-chartMin||1)*195
 return <div className="desk" onClick={e=>{if(!(e.target as HTMLElement).closest('.pop'))show('')}}>
 <Title title=" - Advanced Backtesting Platform (Premium)"/>
 <nav>{tabs}</nav>
 {page===0&&<div className="group" onDragOver={e=>e.preventDefault()} onDrop={e=>labels.includes(e.dataTransfer.getData('text'))&&groupBy(e.dataTransfer.getData('text'))}>{group?<button onClick={()=>groupBy('')}>{group} ×</button>:'Drag a column to group'}{grid.active.map(k=><button key={k} onClick={()=>grid.remove(k)}>{k} ×</button>)}{hiddenEnabled>0&&<span className="hiddenEnabled">{hiddenEnabled} hidden enabled portfolios included in Run Backtest</span>}<i/><span>{busy?'Running…':engine==='tick'?'Tick':'1 Minute'}</span></div>}
 <div className="workspace">
 {page===0&&<table className="portfolioGrid"><thead><tr>{labels.map((x,i)=><th key={x} draggable={!!x} onDragStart={e=>e.dataTransfer.setData('text',x)} onClick={()=>grid.orderBy(x)}>
 {i===1&&<input aria-label="Enable visible portfolios" type="checkbox" checked={!!visible.length&&visible.every(n=>enabled.includes(n))} onClick={e=>e.stopPropagation()} onChange={e=>{enable(e.target.checked?[...new Set([...enabled,...visible])]:enabled.filter(n=>!visible.includes(n)));complete(done.filter(n=>!visible.includes(n)))}}/>}{x}{[1,2,3,4,16,17,18,19].includes(i)&&grid.funnel(x)}</th>)}</tr></thead><tbody>
 {visible.map((n,j)=>{const c=portfolios[n]
 const recent=reports.find(r=>r.names.length===1&&r.names[0]===n&&r.engine===engine)
 return <Fragment key={n}>{group&&(j===0||cell(visible[j-1],group)!==cell(n,group))&&<tr className="groupRow"><td colSpan={labels.length}>{group} • {cell(n,group)}</td></tr>}
 <tr onClick={()=>pick(n)} className={current===n?'chosen':c.tick_settings?.carry?'overnightRow':''}>
 <td><button onClick={()=>expand(selected===n?'':n)}>{selected===n?'−':'+'}</button></td>
 <td><input type="checkbox" aria-label={'Enable '+n} checked={enabled.includes(n)} onChange={e=>{enable(e.target.checked?[...enabled,n]:enabled.filter(x=>x!==n));complete(done.filter(x=>x!==n))}}/></td>
 <td>{n}</td><td>{c.symbol}</td><td>{tagName(c)}</td>
 <td><button disabled={busy} title="Execute historical replay" className="triangle" onClick={()=>run([n])}>▶</button></td>
 <td><button title="Edit" onClick={()=>edit({name:n,from:n,c,v2:false})}>✏️</button></td>
 <td><button title="Make Copy" onClick={()=>copy(n,false)}>📑</button></td>
 <td><button title="Clone" onClick={()=>copy(n,true)}>🗂️</button></td>
 <td><button title="Delete" onClick={()=>{if(confirm('Remove '+n+' from AlgoLoop?')){const next={...portfolios};delete next[n];persist(next)}}}>❌</button></td>
 <td><button title="Mark As Completed" onClick={()=>{enable(enabled.filter(x=>x!==n));complete([...done,n])}}>{done.includes(n)?'✔':'🗃️'}</button></td>
 <td><button title="Reset" onClick={()=>{complete(done.filter(x=>x!==n));enable(enabled.filter(x=>x!==n));record('Reset','Messages',n)}}>↺</button></td>
 <td><button title="PayOff" onClick={()=>payoff(c)}>♟</button></td><td><button title="Chart" onClick={()=>report(n)}>📊</button></td>
 <td><button title="Repeat backtest" disabled={busy} onClick={()=>run([n])}>▶</button></td><td>—</td><td>{money(recent?.profit??null)}</td><td>—</td><td>{c.entry}</td><td>{c.square_off}</td></tr>
 {selected===n&&<tr><td colSpan={labels.length}><Simple fields={['ID','B/S','CE/PE','Lots','Expiry','Strike','Wait & Trade','Stoploss','Target','On Stoploss']} rows={c.legs.map(l=>[l.id,l.side,l.right,l.lots,l.expiry,l.strike.mode+' '+l.strike.value,l.wait_pct+'%',l.stop?.value??'—',l.target?.value??'—',l.on_stop?.mode??'None'])}/></td></tr>}</Fragment>})}</tbody></table>}
 {page===1&&<Users users={users} tags={tags} results={detail} save={storeUsers}/>}
 {page===2&&<Strategies users={users} tags={tags} save={storeTags} portfolios={portfolios} rename={renameTag} results={detail} open={n=>{grid.only('Strategy Tag',n);go(0)}}/>}
 {page===3&&<Simple fields={['User','Portfolio','Symbol','Qty','B/S','Entry Time','Entry Price','Exit Time','Exit Price','PNL','Exit Reason']} rows={trades.map(({t,name,user})=>[user,name,t.contract_id,t.quantity,t.side,timeOf(t,'entry'),money(t.entry_paise),timeOf(t,'exit'),money(t.exit_paise),money(t.net_paise),t.reason])}/>}
 {page===4&&<Simple fields={['Timestamp','User','Portfolio','Symbol','B/S','Qty','Price','Order Status','Reason']} rows={trades.flatMap(({t,name,user})=>[[timeOf(t,'entry'),user,name,t.contract_id,t.side,t.quantity,money(t.entry_paise),'Completed','Entry'],[timeOf(t,'exit'),user,name,t.contract_id,t.side==='sell'?'buy':'sell',t.quantity,money(t.exit_paise),'Completed',t.reason]]).sort((a,b)=>String(a[0]).localeCompare(String(b[0])))}/>}
 {page===5&&<table className="history"><Header fields={reportFields} grid={reportGrid}/><tbody>
 {reportGrid.visible.map(r=><tr key={r.id} className={r.id===activeReport?.id?'chosen':''}><td title={r.id}>{reports.length-reports.indexOf(r)}</td><td title={r.names.join(', ')}>{r.names[0]}{r.names.length>1?' +'+(r.names.length-1):''}</td><td><button onClick={()=>removeReport(r).catch(fail)}>❌</button></td><td>{format(r.created)}</td><td>{format(r.start)}</td><td>{format(r.end)}</td><td>{r.days}</td><td>1</td><td>{[...new Set(r.slippage)].join(', ')}</td><td>{money(r.profit)}</td>
 <td><button onClick={()=>load(r).catch(fail)}>📂 Open</button></td>
 <td>{r.html?<a target="_blank" href={'/reports/'+r.id+'/report.html'}>📊 HTML Report</a>:'Incomplete'}</td>
 <td>{r.html&&<a href={'/reports/'+r.id+'/report.html?download=true'}>Download HTML</a>}</td>
 <td>{r.html&&<a href={'/reports/'+r.id+'/trades.csv'}>Trades</a>}</td><td>{r.engine??'minute'}</td></tr>)}</tbody></table>}
 </div>
 <div className="toolsbar">
 {page===0?<><div className="pop"><button className="emerald" onClick={()=>toggle('add')}><span className="greenPlus">✚</span> Add Portfolio <b>▾</b></button>{menu==='add'&&<aside><button onClick={()=>{newEditor();show('')}}>➕ Add Portfolio</button><button onClick={()=>{newEditor(true);show('')}}>➕ Add Portfolio V2</button></aside>}</div>
 <div className="pop"><button onClick={()=>toggle('opts')}>ℹ️ Options <b>▾</b></button>{menu==='opts'&&<aside>
 <button onClick={()=>{enable(visible);show('')}}>Enable visible portfolios</button><button onClick={()=>{enable([]);show('')}}>Disable all</button><button onClick={()=>{grid.clear();groupBy('');show('')}}>Clear filters</button>
 <button onClick={()=>{if(active)edit({name:active,from:active,c:portfolios[active],v2:true});show('')}}>Edit Portfolio V2</button></aside>}</div>
 <button className="switch" onClick={()=>expand(selected?'':active)}>Portfolio</button>
 <button onClick={()=>{grid.clear();groupBy('');refresh();record('Grid refreshed')}}>🖌️ Re-Paint</button>
 <button title="Help" onClick={()=>window.open('/guide','_blank')}>ℹ️</button>
 <button title="Edit Portfolio" disabled={!active} onClick={()=>edit({name:active,from:active,c:portfolios[active],v2:false})}>✏️</button>
 <label className="greeks">Greeks, Multiply by Lots<input type="checkbox" disabled/></label>
 <label>Portfolio Auto-Enable Time<input type="time" step="1" value="00:00:00" disabled/></label>
 <button disabled>🔄 Refresh Greeks</button></>:page===2||page===1?<><div className="hints setupHelp"><div>PRESS ENTER TO SAVE THE ROW.　 <em>PRESS ESC TO CANCEL SAVING.</em>　　 <strong>USE TAB FOR BETTER EXPERIENCE WHILE FILLING DATA.</strong></div>
 <span>{page===1?'Simulator accounts are local. Click an alias to edit. Available margin is simulated and does not constrain fills.':'Click a Strategy Tag to edit it. The earliest user, strategy or portfolio SqOff time applies. 00:00:00 disables a cutoff.'}</span><br/>
 <span>Limits use daily gross MTM at each recorded second in Tick mode. PNL uses the loaded report. </span><a href="/verification" target="_blank">Verification</a></div>
 <button onClick={()=>{if(activeReport)load(activeReport,false).catch(fail);else refresh().catch(fail)}}>🖌️ Re-Paint</button></>:page===5?<><button onClick={async()=>{const before=prompt('Archive results created before YYYY-MM-DD');if(!before||!/^\d{4}-\d{2}-\d{2}$/.test(before))return;const old=reports.filter(x=>x.created.slice(0,10)<before);if(old.length&&confirm('Move '+old.length+' results to Archive?')){for(const x of old)await request('/reports/'+x.id,undefined,'DELETE');await refresh()}}}>❌ Delete Old Results</button>
 <div className="hints">* PNL includes the selected fee schedule. Open the HTML report for the complete breakdown.<br/><span># Slippage is included in the HTML and CSV results. Tick and minute runs are listed separately.</span></div></>:<button onClick={()=>go(0)}>Portfolio</button>}
 <i/><button className="file" onClick={()=>download(page===1?'Simulators.json':page===2?'StrategyTags.json':'AlgoLoop.json',JSON.stringify(page===1?users:page===2?tags:page===5?reports:portfolios,null,2))}><big>📤</big>Export</button>
 <button className="file" onClick={()=>file.current?.click()}><big>📥</big>Import</button><input hidden type="file" accept=".json" ref={file} onChange={async e=>{
 try{const f=e.target.files?.[0];if(!f)return;const data=JSON.parse(await f.text());if(page===1){
  if(!Array.isArray(data))throw Error('Choose an exported Simulators.json file')
  const merged=new Map(users.map(u=>[u.id,u]))
  for(const item of data){const u=validateUser(item);if(!merged.has(u.id))merged.set(u.id,u)}
  storeUsers([...merged.values()]);return
 }if(page===2){
  if(!Array.isArray(data))throw Error('Choose an exported StrategyTags.json file')
  const merged=new Map<string,Tag>(tags.map(t=>[t.name,t]))
  for(const t of data){if(typeof t?.name!=='string'||typeof t?.enabled!=='boolean')throw Error('Invalid strategy tag file');const name=cleanTag(t.name);const user=t.user??'SIM1';if(!users.some(u=>u.id===user))throw Error('Import Simulator '+user+' first');if(!merged.has(name))merged.set(name,{name,enabled:t.enabled,user,...validatePolicy(t)})}
  storeTags([...merged.values()]);return
 }if(!data||Array.isArray(data)||typeof data!=='object'||!Object.keys(data).length)throw Error('Choose an exported AlgoLoop portfolio JSON file.')
 const all={...portfolios}
 for(const [n,v] of Object.entries(data)){if(Object.hasOwn(all,n)||!/^[A-Za-z0-9][A-Za-z0-9_ .()-]{0,79}$/.test(n))throw Error('Duplicate or invalid portfolio name '+n);all[n]=await request('/validate',v)}
 const added=Object.keys(data).map(n=>all[n])
 const nextTags=mergeTags(tags,all)
 persist(all);storeTags(nextTags)
 if(added.every(c=>c.start_date===added[0].start_date&&c.end_date===added[0].end_date)){
  from(added[0].start_date);to(added[0].end_date);setday('All weekdays')
 }
 go(0)}catch(err){fail(err)}finally{e.target.value=''}}}/>
 </div>
 <div className="runbar">
 <label className="slip"><input type="checkbox" disabled/>Add<br/>Dynamic<br/>Slippage</label><button title="Reset dates and filters" onClick={()=>{from(initial.start_date);to(initial.end_date);setday('All weekdays');choose('tick');grid.clear();reportGrid.clear();logGrid.clear();groupBy('')}}>🔄</button>
 <label>Test Mode<select><option>Backtest</option></select></label>
 <Select label="Data" v={engine} items={['tick','minute']} set={choose}/>
 <label>Freak Protect<select disabled><option>Off</option></select></label>
 <label>From Date<input type="date" value={start} onChange={e=>from(e.target.value)}/></label>
 <label>To Date<input type="date" value={end} onChange={e=>to(e.target.value)}/></label>
 <Select label="Run On Days" v={weekday} items={['All weekdays','Monday','Tuesday','Wednesday','Thursday','Friday']} set={setday}/>
 <button className="play" disabled={busy||!runNames.length} title={'Run Backtest · '+runNames.length+' portfolios including '+hiddenEnabled+' hidden'} aria-label="Run Backtest" onClick={()=>run(runNames)}>{busy?'…':'▶'}</button><i/>
 <div className="pop"><button onClick={()=>toggle('trade')}>🌍 Options Trading <b>▾</b></button>{menu==='trade'&&<aside><button onClick={()=>{newEditor();show('')}}>Options Portfolio Execution</button><button onClick={()=>{go(3);show('')}}>Show Quick Positions Window</button><button disabled={!active} onClick={()=>{payoff(portfolios[active]);show('')}}>Options Strategies Payoff</button><button disabled>Conditional Builder using Indicators</button></aside>}</div>
 <button onClick={()=>go(1)}>🛠️ Settings <b>▾</b></button></div>
 <div className="logbar">{['All Logs','Errors','Warnings','Messages','Trading'].map((s,i)=><button key={s} onClick={()=>restrict(s)}>{['✔️','❌','⚠️','ℹ️',''][i]} {i?logs.filter(x=>x.type===s).length+' ':''}{s}</button>)}
 <button onClick={()=>log([])}>🧹 Clear Logs</button><button onClick={()=>navigator.clipboard.writeText(copyLogs(logs))}>📑 Copy All</button><button onClick={()=>navigator.clipboard.writeText(copyLogs(selectedLogs.slice(line,line+1)))}>📋 Copy Selected</button><button onClick={()=>download('Logs.tsv',copyLogs(selectedLogs))}>📤 Export</button>
 <b>NIFTY</b> — <b>BNF</b> — <b>SNX</b> —</div>
 <div className="logs"><table><Header fields={logFields} grid={logGrid}/><tbody>{selectedLogs.map((x,i)=><tr key={i} onClick={()=>mark(i)} className={line===i?'chosen':x.type}><td>{x.time}</td><td>{x.type}</td><td>{x.user}</td><td>{x.strategy}</td><td>{x.name}</td><td>{x.message}</td></tr>)}</tbody></table></div>
 {editor&&(editor.analysis?<div className="shade"><div className="v2"><App resolve={c=>forRun(c,tags,users)} engine={engine} start={editor.c} title={editor.name} close={()=>edit(null)} done={save}/></div></div>:<Classic tags={tags} createTag={addTag} v2={editor.v2} engine={engine} cfg={{...editor.c,start_date:start,end_date:end}} title={editor.name} ds={source} done={save} remarks={notes[editor.name]||''} close={()=>edit(null)} advanced={(n,c)=>edit({...editor,name:n,c,analysis:true})} payoff={payoff}/>)}
 {modal&&<div className="shade"><div className="review"><Title title={tag} close={()=>open('')}/><div className="reviewBody">
 {modal==='plot'?<><svg viewBox="0 0 750 250"><path d={'M10 '+y(0)+' H740'} stroke="#777"/><polyline stroke="#007b88" fill="none" strokeWidth={2} points={plot.map((v,i)=>[10+i*7.3,y(v)].join(',')).join(' ')}/></svg>Shown range · {money(chartMin)} to {money(chartMax)} · ±50% of 50 strike steps</>:detail?.map((r,i)=><section key={i}><h2>{activeReport?.names[i]} · {activeReport?.engine??'minute'}</h2><Analysis result={r}/></section>)}
 </div></div></div>}
 </div>
}
createRoot(document.getElementById('root')!).render(<Desk/>)
