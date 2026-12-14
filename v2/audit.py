"""Generate the local field inventory and trade-by-trade comparison from saved MCP runs."""
import json,csv,html
from collections import Counter
from pathlib import Path
from expiry_report import expiry_html
from action_report import action_results

ROOT=Path(__file__).parent.resolve()
INDEX=json.loads((ROOT.parent/'catalog.json').read_text(encoding='utf8'))['fields']
GROUPS={
    'portfolio': 'all_ce_legs_pnl_cap all_pe_legs_pnl_cap buy_trades_first combined_sl_monitoring combined_sl_trail combined_sl_type combined_sl_value combined_sl_wait_seconds combined_target_lock_trail combined_target_monitoring combined_target_type combined_target_value combined_wait_and_trade delay_between_legs_seconds dte_selection dynamic_hedge_settings end_time entry_order_type exchange exchange_symbol exit_order_type exit_settings if_one_side_activated_cancel_other_side implied_future_atm leg_execution leg_range_breakout leg_sl_at_broker leg_sl_monitoring leg_target_at_broker leg_target_monitoring legs max_lots move_sl_to_cost on_combined_sl on_combined_target order_execution_mode order_slicing premium_comparison_monitoring premium_gap price_type product_type reentry_settings reexecute_settings run_on_days sqoff_only_loss_making_legs sqoff_time start_time straddle_width_multiplier strategy_tag tgt_sl_entry_on_per_lot_basis underlying_range_breakout underlying_type wait_and_trade_settings',
    'leg':'action expiry_type instrument_type is_dynamic_hedge_required is_idle leg_sno lots on_sl on_target quantity sl_trail sl_type sl_value sl_wait_seconds start_time strike_selection target_lock_trail target_type target_value wait_and_trade',
    'action_spec':'action leg_id max_count scope',
    'combined_action':'action',
    'underlying_range_breakout':'buffer entry_at range_end_time',
    'leg_range_breakout':'buffer opposite_side_sl range_end_time',
    'reexecute_settings':'execute_reexecute_portfolio_delay_seconds no_reentry_after_end_time portfolio_on_sl_reexecute_count portfolio_on_target_reexecute_count portfolio_reexecution_safety_seconds',
    'reentry_settings':'at_original_leg_price min_delay_seconds monitoring_minutes monitoring_type no_reentry_if_moved_sl_to_cost order_type',
    'dynamic_hedge_settings':'fixed_distance hedge_type sq_off_on',
    'exit_settings':'exit_order_type slice_exit_orders',
    'premium_comparison_monitoring':'active difference_percent min_points min_hold_seconds leg_sq_off',
    'wait_and_trade_settings':'trail_wait_and_trade'
}
for group in ('strike_selection','sl_trail','target_lock_trail','value_with_flag','order_slicing','legs_pnl_cap'):
    GROUPS[group]=' '.join(field['name'] for field in INDEX[group])
MONITOR_FIELDS={
    'portfolio':'leg_trail_sl_monitoring leg_trail_target_monitoring trail_sl_only_after_move_sl_to_cost',
    'action_spec':'opposite_position delay_seconds',
    'leg_range_breakout':'excluded_leg_ids monitoring_minutes',
    'underlying_range_breakout':'monitoring_minutes one_side_entry_only',
    'wait_and_trade_settings':'force_execute_other_legs_on_hit force_execute_time force_price_adjust monitoring_type monitoring_minutes',
    'reentry_settings':'monitor_start_time monitor_end_time trigger_buffer trigger_type limit_price_adjust',
    'reexecute_settings':'execute_reexecute_sqoff_leg_delay_seconds leg_reexecute_monitoring_minutes leg_reexecute_monitoring_type leg_reexecution_safety_seconds no_reexecute_if_moved_sl_to_cost no_strike_change_for_reexecute no_wait_and_trade_for_reexecute portfolio_max_reexecute_count'
}
def status(section,name):
    if section=='leg' and name=='day_from_start' or section=='reentry_settings' and name=='only_on_execution_day':
        return 'Partial overnight controls, local tests only'
    if section=='portfolio' and (name in ('is_btst_or_stbt','is_positional','positional_settings','btst_stbt_settings') or name.startswith(('positional_sl_monitor_','positional_target_monitor_'))) or section=='positional_settings' and name in ('start_day','sqoff_day','start_day_type') or section=='btst_stbt_settings' and name=='gap_day':
        return 'Partial NRML, before expiry or weekday gap, see MTBT-0033'
    if section=='leg' and name in ('sl_type','sl_value','target_type','target_value'):
        return 'Partial underlying, strike and premium, see MTBT-0032'
    if section=='portfolio' and name=='default_expiry':return 'Local fixed date, native inherited current week'
    if section=='leg' and name=='expiry_type':return 'Six rolling expiries, see MTBT-0031'
    if section=='portfolio' and name in ('fail_leg_action','on_entry_wait_action','entry_order_type') or section=='reentry_settings' and name=='wait_seconds':
        return 'Partial LTP simulation, see MTBT-0029 and MTBT-0030'
    if section=='portfolio' and name in ('order_execution_mode','entry_target_value','execution_adjust_price','execution_based_on','execution_rounding'):
        return 'Partial execution modes, see MTBT-0028'
    if section=='strategy_range_breakout' or section=='portfolio' and name=='strategy_range_breakout':
        return 'Partial strategy breakout, see MTBT-0026 and MTBT-0027'
    if name in {
        'dynamic_hedge_settings':'min_distance max_distance min_premium max_premium fail_action max_ce_pe_spread strike_round strike_step',
        'portfolio':'qty_by_exposure','leg':'on_start','action_spec':'risk_on quantity',
        'premium_comparison_monitoring':'action'
    }.get(section,'').split():return 'Partial tick support, see MTBT-0023 to MTBT-0025'
    if section=='underlying_gap_conditions' or section=='portfolio' and name=='underlying_gap_conditions':
        return 'Local only, native readback omitted settings'
    if name in MONITOR_FIELDS.get(section,'').split():return 'Partial tick support, parity unverified'
    if section=='portfolio' and name=='strike_step':return '24 relative contracts matched'
    if section=='portfolio' and name=='strategy_tag':return 'Simulator assignment and group risk, local tests only'
    if section=='portfolio' and name=='allow_far_strikes':return 'Partial or unverified'
    if section=='condition_guards' or name in ('on_condition_exit','entry_condition','exit_condition','re_arm_entry_condition','entry_condition_filter','entry_condition_guards','exit_condition_guards'):return 'Builder excluded'
    if name in ('leg_sl_at_broker','leg_target_at_broker','product_type','strategy_tag'):return 'Metadata only'
    if name in ('entry_order_type','exit_order_type','price_type','order_type','order_execution_mode'):return 'Market / LTP / time only'
    if name in GROUPS.get(section,'').split():return 'Partial or unverified'
    return 'Open'
def write(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
def table(rows):
    def cell(v,i):
        tag='td' if i else 'th'
        return '<'+tag+'>'+html.escape(str(v))+'</'+tag+'>'
    return '<table>'+''.join('<tr>'+''.join(cell(v,i) for v in row)+'</tr>' for i,row in enumerate(rows))+'</table>'
def main():
    log=[['Run','Test','Session','Result','Local trades','Reference trades','Local gross INR','Reference gross INR','Differences','Missing reference prints']]
    for suite in ('tick','greeks','conditions','actions','independent','trailing','steps','exchange'):
        folder=ROOT/'evidence'/suite
        source=json.loads((folder/'mtquant.json').read_text())
        with (folder/'comparison.csv').open(newline='') as f:
            reader=csv.reader(f); next(reader)
            log.extend([[source['run_id']]+row for row in reader])
    fields=[['MCP section','Field','Local status','Documented choices']]
    for group,items in INDEX.items():
        for item in items:
            name=item['name']
            fields.append([group,name,status(group,name),', '.join(map(str,item.get('values',[])))])
    write(ROOT/'evidence/fields.csv',fields)
    write(ROOT/'evidence/all-runs.csv',log)
    counts=Counter(row[3] for row in log[1:])
    held=Counter(row[3] for row in log[1:] if row[0]=='MTBT-0014')
    gaps=sum(bool(row[-1]) for row in log[1:])
    def contract_check(suite):
        folder=ROOT/'evidence'/suite
        contracts=[]
        for item in json.loads((folder/'mtquant.json').read_text())['portfolio_results']:
            pid=item['portfolio_id']
            local=json.loads((folder/(pid+'.json')).read_text())
            by_leg={(t['session'],t['right'].lower()):t for t in local['trades']}
            reference={(t['date'],t['instrument_type']):t for t in item['trades']}
            assert len(by_leg)==len(local['trades']) and len(reference)==len(item['trades'])
            for key in sorted(by_leg.keys()|reference.keys()):
                ours=by_leg.get(key)
                trade=reference.get(key)
                match=ours and trade and ours['expiry']==trade['expiry'] and ours['strike_paise']==round(trade['strike']*100)
                contracts.append([pid,*key,trade['expiry'] if trade else '',trade['strike'] if trade else '',ours['expiry'] if ours else '',ours['strike_paise']/100 if ours else '', 'yes' if match else 'no'])
        write(folder/'contracts.csv',[['Portfolio','Day','Right','Reference expiry','Reference strike','Local expiry','Local strike','Match']]+contracts)
        return contracts
    contracts=contract_check('steps')
    exchange=contract_check('exchange')
    tags=json.loads((ROOT/'evidence/exchange/tag-summary.json').read_text())
    stats=tags['tags'][0]
    with (ROOT/'evidence/exchange-asof/comparison.csv').open(newline='') as f:
        alt={tuple(row[:2]):row for row in list(csv.reader(f))[1:]}
    first=[row[1:] for row in log[1:] if row[0]==tags['run_id']]
    assert len(first)==len(alt)
    assert sum(int(x[4]) for x in first)==stats['total_trades']
    assert round(sum(float(x[6]) for x in first),2)==stats['total_pnl_gross']
    modes=[['Portfolio','Date','First Tick','As Of Start','First Tick INR','As Of Start INR','mtQuant INR']]
    for row in first:
        other=alt[tuple(row[:2])]
        modes.append([*row[:3],other[2],row[5],other[5],row[6]])
    write(ROOT/'evidence/exchange/entry-comparison.csv',modes)
    with (ROOT/'evidence/independent-asof/comparison.csv').open(newline='') as f:
        independent=list(csv.reader(f))[1:]
    previous={(row[1],row[2]):row[3] for row in log[1:] if row[0]=='MTBT-0014'}
    assert set(previous)=={tuple(row[:2]) for row in independent}
    gained=sum(row[2]=='exact' and previous[tuple(row[:2])]!='exact' for row in independent)
    lost=sum(row[2]!='exact' and previous[tuple(row[:2])]=='exact' for row in independent)
    print('Quote rule on 1-3 December',gained,'gained',lost,'lost')
    folder=ROOT/'evidence/monitor-json'
    rerun=ROOT/'evidence/monitor-mis'
    products=json.loads((rerun/'reported-products.json').read_text())
    assert all(p=='mis' for p in products.values())
    assert (rerun/'comparison.csv').read_bytes()==(folder/'comparison.csv').read_bytes()
    with (folder/'comparison.csv').open(newline='') as f:monitor=list(csv.reader(f))
    with (folder/'settings-check.csv').open(newline='') as f:checks=list(csv.reader(f))
    changes=[r for r in checks[1:] if r[-1]=='different']
    affected={r[0] for r in changes}
    matched=[r for r in monitor[1:] if r[2] in ('exact','different')]
    assert {r[0] for r in matched}==set(products)
    strict=[r for r in matched if r[0] not in affected]
    cfg=Counter(r[-1] for r in checks[1:])
    missing=sorted({r[0] for r in monitor[1:] if r[2]=='no reference'})
    open_fields=sum(r[2]=='Open' for r in fields[1:])
    print('JSON',cfg,len(matched),'with results,',len(strict),'without explicit differences,',sum(r[2]=='exact' for r in strict),'exact')
    print(counts,'Missing reference prints in',gaps,'rows',Counter(row[2] for row in fields[1:]))
    style="""body{font:14px Segoe UI,Arial;color:#18354c;margin:0}header{background:#242424;color:#fff;padding:18px 3%}h1{margin:0;font-size:22px}main{padding:0 3%}p{max-width:970px;line-height:1.55}section{max-height:62vh;overflow:auto;border:1px solid #bcc9d1}table{border-collapse:collapse;font-size:13px;width:100%}td,th{text-align:left;padding:8px;border-bottom:1px solid #ccd5db;vertical-align:top}th{position:sticky;top:0;background:#374959;color:white}td:nth-child(-n+4){white-space:nowrap}tr:nth-child(odd){background:#f2f7f9}input{padding:7px;width:350px;margin-bottom:8px}details{min-width:320px}summary{cursor:pointer;color:#145786}button{padding:8px}"""
    page=f"""<!doctype html><meta charset=utf-8><title>AlgoLoop comparison</title><style>{style}</style>
<header><h1>AlgoLoop &nbsp; | &nbsp; mtQuant 1.0.2.122 verification</h1>1–3 and 8–10 December 2026 · Tick · Historical gross INR · NFO and BFO</header>
<main>{action_results(ROOT,table,write)}
{expiry_html(ROOT,table,write)}
<h2>Shared strategy JSON · MTBT-0019 · 8–10 December</h2>
<p>The first local configurations carried NRML metadata. The {len(products)} reported mtQuant portfolios used MIS. Replaying AlgoLoop with MIS gave identical trades. The field check below covers the requested overrides only.</p>
<p>NIFTY · {len(monitor)-1} portfolio-days · {sum(r[2]=='exact' for r in matched)} exact · {sum(r[2]=='different' for r in matched)} different · {len(monitor)-1-len(matched)} without a reference. Trade counts matched on {sum(r[3]==r[4] for r in matched)} of {len(matched)} reported days.</p>
<p>mtQuant saved {cfg['same']} requested values unchanged, omitted {cfg['omitted default']} default values and returned {cfg['different']} differences. Omitted defaults are unconfirmed. Excluding portfolios with explicit differences leaves {sum(r[2]=='exact' for r in strict)} exact of {len(strict)} reported days.</p>
{table([checks[0]]+changes)}
<p>mtQuant returned no results on an isolated retry (MTBT-0020) for {', '.join(missing)}. These cases remain unverified. Their local results are excluded from paired totals.</p>
<input type=search placeholder="Find a JSON test, date or difference"><section>{table(monitor)}</section>
<details><summary>Requested and saved JSON settings</summary><input type=search placeholder="Find a strategy, field or status"><section>{table(checks)}</section></details>
<h2>Earlier suites · {counts['exact']} exact · {counts['different']} different · {counts['no reference']} without a reference · {counts['incomplete']} incomplete</h2>
<p>Exchange test MTBT-0017 covered NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX and BANKEX on 8–10 December. {sum(r[-1]=='yes' for r in exchange)} of {len(exchange)} contracts matched across both trade lists. A trade found on just one side counts as a mismatch. Days without any trades on either side are assessed separately in the table.</p>
<details><summary>MTBT-0017 · Entry quotes and Simulator checks</summary>
<p>First Tick matched {sum(r[2]=='exact' for r in first)} of {len(first)} portfolio-days. As Of Start matched {sum(r[2]=='exact' for r in alt.values())} using the same test days, shown separately from the totals. It uses an earlier regular-session trade only when the decision second has no option print. If no earlier regular-session quote exists, it waits for an eligible tick. The earlier price is a simulated mark, with no guarantee of an executable fill.</p>
<p>mtQuant reported {stats['total_trades']} trades for {stats['strategy_tag']} across {stats['portfolio_count']} portfolios. AlgoLoop recorded {sum(int(x[3]) for x in first)}. BANKEX on 9 December had two local trades and no reference trades. The 10 December BANKEX 72,600 call had no in-window ticks. Both settings leave that date incomplete.</p>
{table(modes)}
<p>Simulator runs use the assigned user and tag. The first enabled cutoff governs all linked portfolios in a batch. Gross profit, loss, lock and trail rules are assessed at each recorded second in Tick mode. Local tests cover shared exit, sibling independence, slippage, missing streams and lock thresholds. Numeric equivalence to mtQuant group limits remains unverified. Sliced orders and Minute replay do not support shared risk limits.</p></details>
<p>Strike Step test MTBT-0016 compared NIFTY CE at ATM + 1 and PE at ATM − 1 on 8–10 December, with steps of 100, 150, 200 and 500. {sum(r[-1]=='yes' for r in contracts)} of {len(contracts)} contracts matched on date, right, expiry and strike. The trade table also checks prices and timestamps.</p>
<p>Independent date check on 1–3 December 2026 (MTBT-0014), included above. {held['exact']} exact, {held['different']} different, {held['incomplete']} incomplete and {held['no reference']} without reference. The remaining runs use 8–10 December.</p>
<p>As Of Start matched {sum(row[2]=='exact' for row in independent)} of {len(independent)} on 1–3 December, including {gained} newly matched rows and {lost} previously matched rows lost. This alternative uses the same underlying datasets. It is excluded from the First Tick totals.</p>
<p>One row represents one portfolio on one date. Exact means every paired trade matches on contract, direction, quantity, entry and exit prices and seconds, origin, hedge flag, exit reason and gross P&amp;L. It does not certify untriggered rules. Never add profit across these independent test scenarios.</p>
<p>{gaps} rows include at least one mtQuant fill absent at that second in the local ZIP. This flags a price-source difference. It cannot rule out a logic difference. Missing portfolios are excluded from the exact count. The first three cases per index use an ATM short straddle, then a 5% drop before entry, then a 25% stop with one return to entry and a combined ₹2,500 loss limit.</p>
<p>Run MTBT-0012 left the sibling open after a current-portfolio square-off action. The mtQuant 1.0.2.122 setting reproduces this behaviour and permits same-second ReExecuteLeg. The Guide setting closes siblings and waits until a later second to select the strike again. These differences were identified and retested on the same dates. This is an in-sample comparison.</p>
<h2>Earlier trade comparisons</h2><input type=search placeholder="Filter by portfolio, date, result or difference"><section>{table(log)}</section>
<h2>{open_fields} open fields</h2><p>New tick controls have partial support. Trade matches in a given scenario do not establish full support for a setting.</p>
<h2>{len(fields)-1} configuration fields</h2><p>The inventory covers the MCP field catalogue. Partial means at least one path is exposed or implemented. It is not a claim of full support. Open means unimplemented or unmapped. The indicator condition builder is excluded by request. The desktop interface also has controls outside this catalogue.</p>
<input type=search placeholder="Filter by field, section or status"><section>{table(fields)}</section><p>Local evidence · <a href="https://docs.google.com/document/d/1j9L4G29zfi4acC3ok8SMqkimt3yQnjhliNROtTOAGCg/edit?usp=sharing">mtQuant guide</a></p></main>
<script>for(const input of document.querySelectorAll('input')){{const rows=[...input.nextElementSibling.querySelectorAll('tr')].slice(1);input.oninput=()=>{{for(const r of rows)r.hidden=!r.textContent.toLowerCase().includes(input.value.toLowerCase())}}}}for(const cell of document.querySelectorAll('td:nth-child(9),td:nth-child(10)')){{const items=cell.textContent.split(' | ');if(items.length<2)continue;const d=document.createElement('details'),s=document.createElement('summary');s.textContent=items.length+' items · '+items[0];d.append(s);for(const i of items.slice(1)){{const p=document.createElement('p');p.textContent=i;d.append(p)}}cell.replaceChildren(d)}}</script>"""
    (ROOT/'evidence/verification.html').write_text(page,encoding='utf8')
if __name__=='__main__':main()
