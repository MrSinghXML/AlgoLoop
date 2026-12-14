"""Paired trade audit and portable AlgoLoop JSON downloads for the two 0DTE sessions."""
import csv,json,base64
from algoloop.models import StrategyConfig
from pathlib import Path
from itertools import zip_longest

def expiry_html(root,table,write):
    primary=root/'evidence/expiry-json'
    other=root/'evidence/expiry-asof'
    def read(path):return json.loads(path.read_text())
    def download(name,body,label):
        data=base64.b64encode(json.dumps(body,indent=2).encode()).decode()
        return f'<a download="{name}.json" href="data:application/json;base64,{data}">{label}</a>'
    ref=read(primary/'mtquant.json')
    remote,=ref['portfolio_results']
    key=remote['portfolio_id']
    trades=remote['trades']
    sessions=sorted({t['date'] for t in trades})
    assert read(other/'mtquant.json')==ref
    with (primary/'settings-check.csv').open(newline='') as f:settings=list(csv.reader(f))
    pairs=[['Quote rule','Session','Leg','Cycle','Source','Strike','Qty','Entry','Price','Exit','Price','Reason','Gross INR','Match']]
    summary=[['Date','First Tick INR','As Of Start INR','mtQuant INR','First Tick exact trades','As Of Start exact trades']]
    configs={}
    results={}
    for name,folder in [('First Tick',primary),('As Of Start',other)]:
        configs[name]=read(folder/'input.json')[key]
        results[name]=read(folder/(key+'.json'))
        def normalized_config(data):return StrategyConfig.model_validate_json(json.dumps(data)).model_dump(mode='json')
        assert normalized_config(results[name]['config'])==normalized_config(configs[name])
        assert all(r['net_paise'] is not None for r in results[name]['daily'])
    normalized=json.loads(json.dumps(configs['As Of Start']))
    normalized['tick_settings']['entry_quote']='first_tick'
    assert normalized==configs['First Tick']
    for day in sessions:
        mt=[t for t in trades if t['date']==day]
        amounts=[]
        counts=[]
        for rule,res in results.items():
            local=[t for t in res['trades'] if t['session']==day]
            amounts.append(sum(t['gross_paise'] for t in local)/100)
            exact=total=0
            for right in ('CE','PE'):
                ours=sorted((t for t in local if t['right']==right),key=lambda t:t['entry_time'])
                theirs=sorted((t for t in mt if t['instrument_type']==right.lower()),key=lambda t:t['entry_time'])
                for i,(a,b) in enumerate(zip_longest(ours,theirs)):
                    av=[a['strike_paise']/100,a['quantity'],a['entry_time'][11:],a['entry_paise']/100,
                        a['exit_time'][11:],a['exit_paise']/100,a['reason'],a['gross_paise']/100] if a else []
                    bv=[b['strike'],b['quantity'],b['entry_time'][11:],b['entry_price'],
                        b['exit_time'][11:],b['exit_price'],b['exit_reason'],b['pnl_gross']] if b else []
                    match=bool(a and b and av==bv and a['side']==b['action'] and a['expiry']==b['expiry']
                        and a['hedge']==b['is_hedge_leg'] and ('re_entry' if a['cycle'] else 'original')==b['trade_origin'])
                    exact+=int(match)
                    total+=1
                    for source,values in [('AlgoLoop',av),('mtQuant',bv)]:
                        pairs.append([rule,day,right,i,source,*(values or ['—']*8),'yes' if match else 'no'])
            counts.append(f'{exact}/{total}')
        summary.append([day,*amounts,round(sum(t['pnl_gross'] for t in mt),2),*counts])
    summary.append(['Total',*(round(sum(r[i] for r in summary[1:]),2) for i in range(1,4)),'',''])
    write(primary/'paired-trades.csv',pairs)
    write(primary/'summary.csv',summary)
    links=' · '.join([download('NIFTY-0DTE-First-Tick',{key:configs['First Tick']},'First Tick JSON'),
        download('NIFTY-0DTE-As-Of-Start',{key+'_ASOF':configs['As Of Start']},'As Of Start JSON'),
        download('mtQuant-input',read(primary/'cases.json'),'mtQuant MCP request')])
    quotes=[['NIFTY 25,900 CE','Local quote INR']]+read(primary/'reentry-quotes.json')
    return f"""<h2>NIFTY 0DTE · {ref['run_id']} · 1 and 8 December 2026</h2>
<p>09:20–15:25 IST · MIS · One lot of 65 · Sell ATM CE and PE in parallel · −5% Wait &amp; Trade per leg · 25% leg stop · One re-entry at cost · ₹2,500 combined stop. All results are historical gross amounts.</p>
{table(summary)}
<p>First Tick uses the first print at or after the scheduled decision. As Of Start uses the most recent available quote if there is no print at the decision time. Only that local setting changed. Both comparisons use the same mtQuant run.</p>
<p>On 8 December, mtQuant sold the call again at ₹65.50 at 14:53:54. The local archive recorded ₹65.85 then, above the ₹65.75 re-entry level. The next quote at 14:53:56 was ₹65.70. The two fills differ by ₹13 for 65 units.</p>
<p>{links}</p>
<details><summary>Paired trades and local quotes</summary>{table(pairs)}{table(quotes)}</details>
<details><summary>mtQuant JSON readback · {sum(r[-1]=='same' for r in settings)} confirmed · {sum(r[-1]=='omitted default' for r in settings)} omitted defaults · {sum(r[-1]=='different' for r in settings)} differences</summary>{table(settings)}</details>"""
