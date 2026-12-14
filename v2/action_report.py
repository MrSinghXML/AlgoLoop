"""Render comparisons only for portfolios that can be paired with persisted native settings."""
import csv,json,base64
from collections import Counter

def action_results(root,table,write):
    summary=[['mtQuant run','Dates in December 2026','Exact','Different','Both flat','No reference','Incomplete','Settings differ']]
    rows=[['Run','Portfolio','Date','Status','Local trades','mtQuant trades','AlgoLoop gross INR','mtQuant gross INR','Details','Missing prints']]
    discrepancies=[['Run','Portfolio','Field','Requested','Read back','Result']]
    details=[]
    downloads=[]
    for name,dates in [('hedge-verified','8–10'),('hedge-holdout','1–3'),('start-json','8–10'),('breakout-json','8–10'),('breakout-holdout','1–3'),('entry-json','8–10'),('order-json','1 and 8'),('limit-json','8–10'),('series-json','8–10'),('levels-json','8–10'),('carry-json','7–8 and 9–10')]:
        folder=root/'evidence'/name
        run=json.loads((folder/'mtquant.json').read_text())['run_id']
        data=base64.b64encode((folder/'input.json').read_bytes()).decode('ascii')
        downloads.append(f'<a href="data:application/json;base64,{data}" download="{name}.json">{run} · {name}</a>')
        with (folder/'settings-check.csv').open(newline='') as f:checks=list(csv.reader(f))[1:]
        with (folder/'comparison.csv').open(newline='') as f:pairs=list(csv.reader(f))[1:]
        counts=Counter(row[-1] for row in checks)
        excluded={r[0] for r in checks if r[-1]=='different'}
        discrepancies.extend([[run,*r] for r in checks if r[-1]!='same'])
        for row in pairs:
            if row[0] in excluded:row[2]='settings differ'
            rows.append([run,*row])
        subset=Counter(r[2] for r in pairs)
        summary.append([run,dates,*[subset[k] for k in ('exact','different','no trades','no reference','incomplete','settings differ')]])
        assert sum(summary[-1][2:])==len(pairs)
        details.append(f"{run} · {counts['same']} confirmed, {counts['omitted default']} omitted defaults, {counts['different']} differences")
    write(root/'evidence/action-comparison.csv',rows)
    write(root/'evidence/action-summary.csv',summary)
    print(*summary,sep='\n')
    with (root/'evidence/series-json/contracts.csv').open(newline='') as f:series=list(csv.reader(f))
    with (root/'evidence/levels-json/levels.csv').open(newline='') as f:levels=list(csv.reader(f))
    matched=[r for r in series[1:] if r[-2]=='same']
    eligible=[r for r in series[1:] if r[-2]!='settings differ']
    local=root/'evidence/delayed-json'
    delayed=[['Portfolio','Leg','Cycle','Entry','Exit','Result INR']]
    for name in json.loads((local/'input.json').read_text()):
        for t in json.loads((local/(name+'.json')).read_text())['trades']:
            delayed.append([name,t['leg_id'],t['cycle'],t['entry_time'],t['exit_time'],t['gross_paise']/100])
    extra=base64.b64encode((local/'input.json').read_bytes()).decode('ascii')
    totals=[sum(x[i] for x in summary[1:]) for i in range(2,8)]
    summary.append(['Total','',*totals])
    return f"""<h2>Tick comparisons from MTBT-0023 through MTBT-0033</h2>
<p>{totals[0]} exact and {totals[1]} different among {sum(totals[:2])} comparable portfolio-days with trades. {sum(totals[2:])} other cases are shown separately. The same market dates and some control strategies recur across tests.</p>
<details><summary>Download AlgoLoop inputs by mtQuant test</summary><p>Import one set at a time in Multi-Leg. The second hedge and breakout sets reuse portfolio names on other dates.</p>{'<br>'.join(downloads)}</details>
<p>Historical tick replay using As Of Start and no added costs. Overnight tests use NRML, intraday tests use MIS. Each cell counts portfolio-days. Exact requires at least one trade. Two flat ledgers, missing references and mismatched settings are reported separately.</p>
{table(summary)}
<p>MTBT-0023 and MTBT-0024 cover hedge selection, rounding, premium rules, delayed entry, action size, risk offset and comparison exits. The second date range also informed the final rounding rule. Both runs omit the Stop Portfolio case when no hedge qualifies.</p>
<p>MTBT-0025 covers exposure, Max Lots and leg actions at entry. The native app returned no gap settings for five portfolios. These 15 days are excluded from agreement counts. Local gaps use the first spot print in the opening minute and the previous weekday’s closing print. Missing prior data marks the day incomplete.</p>
<p>MTBT-0026 and MTBT-0027 compare static and rolling strategy premiums. AlgoLoop checks five-second samples and allows entry one second later. This is an inferred timing rule. Local futures data is unavailable on some sessions. No alternative contracts or fabricated prices are used. Breakout support covers calls, puts, straddles and one-step strangles.</p>
<p>MTBT-0028 covers underlying levels, rounding before adjustments, premium entry and crossover. The native run omitted all three rolling straddle variants and one crossover. Those results are unverified.</p>
<p>MTBT-0029 compares six variations on the two NIFTY expiry sessions. A negative two-point re-entry adjustment matched on both days. The two native timeout actions gave the same fills despite their different settings. Local timeout behavior follows the guide and is unverified. The LTP simulation has no partial fills or margin model.</p>
<p>MTBT-0030 isolates initial orders. Scheduled market and limit entries had the same native prices. After Wait &amp; Trade, a limit based on the threshold explains some delayed fills. That interpretation is inferred. Differences remain in timestamps and prices.</p>
<p>MTBT-0031 matched {len(matched)} of {len(eligible)} rolling contract selections by date, strike, side and units. {sum(r[-1]=='absent' for r in eligible)} had no tick stream. The native template retained current-week legs despite the portfolio date of 15 December. All three fixed-date cases are excluded.</p>
<details><summary>Expiry selection versus available ticks</summary><section>{table(series)}</section></details>
<p>MTBT-0032 tests underlying, strike and absolute premium stops and targets. Of {len(levels)-1} legs, {sum(r[7]==r[8] for r in levels[1:])} matched by exit reason, {sum(r[9]==r[10] for r in levels[1:])} by exit time and {sum(r[12]==r[13] for r in levels[1:])} by price. Local timestamps have second precision. AlgoLoop uses the first underlying update at that second for the option batch, then processes later underlying updates in file order. A quote source earlier than the decision identifies an as-of fill. Separate streams have no shared sub-second sequence.</p>
<details><summary>Underlying values and exit differences</summary><section>{table(levels)}</section></details>
<p>MTBT-0033 checks five NRML portfolios. The two sessions cover 7–8 and 9–10 December. Entry and exit timestamps and reasons agreed for all ten legs. Only the 10:00 monitoring window case matched all fills. The date column is the final exit date. The simulator calculates realized P&amp;L on that date and does not mark open positions to market each night. BTST counts weekdays. A missing weekday file is incomplete. The positional schedule counts calendar days before the earliest leg expiry. Rollover, overnight adjustments, calendar exceptions, fees and user-level risk are not verified.</p>
<details><summary>Local only · delayed legs and re-entry</summary><p>Six further tests used the same overnight sessions. No mtQuant figures are included in the counts for these. <a href="data:application/json;base64,{extra}" download="delayed-json.json">Download local inputs</a></p>{table(delayed)}</details>
<p>Bid/ask filtering remains unavailable on the LTP feed. A reference price absent at the execution second may be an earlier quote used by a timer.</p>
<details><summary>Requested settings and native readback</summary><p>{'<br>'.join(details)}</p>{table(discrepancies)}</details>
<details open><summary>Trade differences by date</summary><input type=search placeholder="Search by run, portfolio, session or mismatch"><section>{table(rows)}</section></details>"""
