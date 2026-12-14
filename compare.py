import json, csv, html
from pathlib import Path
from itertools import zip_longest
from collections import Counter

root=Path(__file__).parent
def read(name):
    return json.loads((root/(name+'.json')).read_text())
local=read('local')
ref=read('reference')
ref['portfolio_results'] += [p for p in read('reference2')['portfolio_results'] if '_SINGLE_' not in p['portfolio_id']]
catalog=read('catalog')
keys='strike expiry action quantity entry_time entry_price exit_time exit_price exit_reason pnl_gross'.split()
rows=[]
details=[]
for p in ref['portfolio_results']:
    name=p['portfolio_id']
    assert p['trades_total']==len(p['trades'])
    for day in ('2026-12-08','2026-12-09','2026-12-10'):
        item=local[day][name]
        if item['audit']['status']=='unavailable':
            rows.append([name.split('_')[1],name.split('_')[2],day,'missing data','','','','','',item['audit']['contract']])
            continue
        a=item['trades']
        b=[t for t in p['trades'] if t['date']==day]
        mismatch=[]
        for side in ['ce','pe']:
            def legs(ts):
                return sorted((t for t in ts if t['instrument_type']==side),key=lambda t:(t['strike'],t['action'],t['entry_time']))
            for i,(x,y) in enumerate(zip_longest(legs(a),legs(b),fillvalue={}),1):
                diff=[k for k in keys if x.get(k)!=y.get(k)]
                mismatch.extend(diff)
                details.append([name,day,side,i,','.join(diff) or 'exact']+[v for k in keys for v in (x.get(k),y.get(k))])
        x,y=[round(sum(t['pnl_gross'] for t in trades),2) for trades in (a,b)]
        status='filtered' if not a and not b and item['audit']['status']=='filtered' else ('different' if mismatch else 'exact' if a else 'no fills')
        rows.append([name.split('_')[1],name.split('_')[2],day,status,x,y,round(x-y,2),len(a),len(b),', '.join(dict.fromkeys(mismatch))])
headers=['Index','Case','IST date','Result','AlgoLoop','mtQuant','Difference','Local fills','Reference fills','Different fields']
for name,head,data in [('sessions',headers,rows),('fills',['Case','Day','Leg','Sequence','Difference']+[k+' '+src for k in keys for src in ['local','mtQuant']],details)]:
    with (root/(name+'.csv')).open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(head)
        w.writerows(data)
print(Counter(r[3] for r in rows),Counter(r[4]=='exact' for r in details))
for r in rows:
    if r[1] in ['BASE','DTE0']: print(r[:7])
def cells(row,tag='td'):
    return '<tr>'+''.join(f'<{tag}>{html.escape(str(v))}</{tag}>' for v in row)+'</tr>'
page="""<!doctype html><meta charset="utf-8"><title>AlgoLoop | Verification</title>
<style>body{background:#f5f7fa;color:#132940;font:15px system-ui;margin:4%}table{background:white;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{padding:10px;text-align:left;border-bottom:1px solid #dee5eb}th{position:sticky;top:0;background:#12304a;color:white}input{padding:10px;width:300px;margin:16px 0}a{color:#086559}tr:hover{background:#e5f5f0}</style>
<h1>AlgoLoop / Replay comparison</h1><p>8–10 December 2026 · IST · Gross ₹ · AlgoLoop minus mtQuant · MTBT-0007 and MTBT-0008</p>
<p>Each row is a separate experiment. Never add overlapping scenarios. CUSTOM and DTE0 compare different re-entry instructions.</p>
<a href="fills.csv">Paired trades</a> · <a href="sessions.csv">Sessions</a> · <a href="PLAN.md">Coverage</a>
<br><input placeholder="Filter by symbol, case, date or result" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.innerText.toLowerCase().includes(this.value.toLowerCase())">
<table><thead>"""+cells(headers,'th')+'</thead><tbody>'+''.join(map(cells,rows))+'</tbody></table>'
(root/'report.html').write_text(page,encoding='utf-8')
