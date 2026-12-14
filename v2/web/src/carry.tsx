import type {Settings} from './panels'
import {Num,Toggle} from './main'
type Carry=NonNullable<Settings['carry']>
export const overnight:Carry={only_on_execution_day:false,mode:'positional',start_day:1,sqoff_day:0,gap_day:1,sl_start:'09:15:00',sl_end:'15:30:00',target_start:'09:15:00',target_end:'15:30:00'}
export function CarryFields({rule,change}:{rule:Carry,change:(r:Carry)=>void}){
 const set=(delta:Partial<Carry>)=>change({...rule,...delta})
 return <div className="carryFields">
 <div className="couple" title="Run On Days applies to entry. Start and SqOff count back from the earliest leg expiry. BTST counts subsequent weekdays.">
 <Toggle label="BTST" v={rule.mode==='btst'} set={x=>set({mode:x?'btst':'positional'})}/>
 {rule.mode==='btst'?<Num label="Gap Day" value={rule.gap_day} set={gap_day=>set({gap_day})}/>:<>
 <Num label="Start Day" value={rule.start_day} set={start_day=>set({start_day})}/>
 <Num label="SqOff Day" value={rule.sqoff_day} set={sqoff_day=>set({sqoff_day})}/></>}
 </div>

 <small>NRML · Premium risk from the next session · No rollover · Gross P&amp;L on final exit</small>
 </div>
}
export function CarryMonitoring({rule,change}:{rule:Carry,change:(r:Carry)=>void}){
 return <div className="carryFields">{(['target','sl'] as const).map(key=><fieldset key={key}>
 <legend>Positional Portfolio {key==='sl'?'SL':'Target'} Monitoring Times</legend>
 <div className="couple" title="The same daily window applies to legs and combined risk after the entry session.">
 {(['start','end'] as const).map(side=><label key={side}>{side==='start'?'Start Time':'End Time'}<input type="time" step="1" value={rule[`${key}_${side}`]} onChange={e=>change({...rule,[key+'_'+side]:e.target.value})}/></label>)}
 </div></fieldset>)}</div>
}
