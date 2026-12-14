import type {Settings} from './panels'
import {Num,Toggle} from './main'

const names={start_time:'StartTime',combined_premium:'CombinedPremium',underlying_level:'UnderlyingLevel',combined_premium_crossover:'CombinedPremiumCrossover',rolling_straddle_breakout:'RollingStraddleBreakout'} as const
const info={
 start_time:'Start at the selected portfolio time. A leg can still wait for its own premium condition.',
 underlying_level:'Wait for the selected underlying to cross the level in either direction during the entry window.',
 combined_premium:'Enter at the requested signed premium or better. A credit uses a negative price. For example, −100 qualifies for a −90 entry.',
 combined_premium_crossover:'Wait for the signed basket price to reach or cross the level. Starting beyond the level alone does not trigger entry.',
 rolling_straddle_breakout:'Track the ATM call plus put. Positive changes look for an increase, negative changes for a decrease.'
}
export function EntryMode({o,set}:{o:Settings,set:(v:Partial<Settings>)=>void}){
 const mode=o.order_execution_mode??'start_time'
 const based=o.execution_based_on??'none'
 const rolling=mode==='rolling_straddle_breakout'
 return <div className="entryMode">
 <label className="entryHelp" title={info[mode]}>Portfolio Execution Mode
 <select value={mode} onChange={e=>{
 const next=e.target.value as keyof typeof names
 set({order_execution_mode:next,execution_based_on:next==='rolling_straddle_breakout'?'start_time':'none',entry_target_value:null,execution_rounding:0,execution_adjust_price:0,execution_percent:false})
 }}>
 {Object.entries(names).map(([k,label])=><option key={k} value={k}>{label}</option>)}
 </select></label>
 {mode!=='start_time'&&<>
 <label title="Use an absolute level or calculate one from the opening or scheduled price.">Based On
 <select value={based} onChange={e=>set({execution_based_on:e.target.value as Settings['execution_based_on'],entry_target_value:null,execution_rounding:0,execution_adjust_price:0,execution_percent:false})}>
 {!rolling&&<option value="none">None</option>}<option value="day_open">DayOpen</option><option value="start_time">StartTime</option></select></label>
 {based==='none'?<Num label={mode==='underlying_level'?'Underlying Level':'Entry Price'} value={o.entry_target_value} set={entry_target_value=>set({entry_target_value})}/>:<>
 <div title="Round first. With reference 18,114, rounding 100 and adjustment +50, the calculated level is 18,150."><Num label="Rounding Value" value={o.execution_rounding||null} set={execution_rounding=>set({execution_rounding})}/></div>
 <Num label="Adjust Price" value={o.execution_adjust_price||null} set={execution_adjust_price=>set({execution_adjust_price})}/>
 <Toggle label="%" v={!!o.execution_percent} set={execution_percent=>set({execution_percent})}/></>}
 </>}
 </div>
}
