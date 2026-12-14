"""Generate a self-contained view of cross-engine discrepancies."""
from collections import Counter
import csv,html
from engine import ROOT
with (ROOT/'multi-comparison.csv').open(newline='') as f:
    data=list(csv.DictReader(f))
with (ROOT/'additional-comparison.csv').open(newline='') as f:
    data.extend(csv.DictReader(f))
data.sort(key=lambda r:(r['Date'],r['Portfolio']))
counts=Counter(r['Status'] for r in data)
absent='Reference fills absent from local ticks'
def esc(v):return html.escape(str(v))
def group(r):
    if r['Status']!='different':return r['Status']
    return 'missing fill' if r[absent] else 'other difference'
buckets=Counter(group(r) for r in data)
def render(r):
    cells=''.join('<td>'+esc(r[k])+'</td>' for k in ('Date','Portfolio','AlgoLoop','mtQuant'))
    notes='<br>'.join(esc(x) for x in r['Differences'].split(' | '))
    if r[absent]:notes+='<p>Reference fills absent from local ticks</p>'+'<br>'.join(esc(x) for x in r[absent].split(' | '))
    return '<tr data-result="'+group(r)+'">'+cells+'<td>'+group(r)+'</td><td><details><summary>Inspect</summary>'+notes+'</details></td></tr>'
body="""<!doctype html><html lang="en"><meta charset="utf-8"><title>AlgoLoop | Multi-Leg audit</title>
<style>body{font:15px Segoe UI,system-ui;color:#1d3045;margin:3%;background:#f5f7fa}td,th{padding:10px;text-align:left;vertical-align:top;border-bottom:1px solid #ddd}td:nth-child(3),td:nth-child(4){text-align:right;font-variant-numeric:tabular-nums}th{position:sticky;top:0;background:#1d3045;color:white}table{width:100%;border-collapse:collapse;background:white}summary,button{cursor:pointer;color:#086769}button,input{padding:9px;margin:3px;border:1px solid #aabccb;background:white;border-radius:4px}button.active{background:#086769;color:white}tr[data-result="exact"] td:nth-child(5){color:#08744b}tr[data-result="missing fill"] td:nth-child(5){color:#a84911}details{max-width:400px}p{max-width:980px;line-height:1.5}</style>
<h1>AlgoLoop / Multi-Leg audit</h1>
<p>27–29 October, 1–3 December and 8–10 December 2026 · NIFTY and SENSEX · India time · Gross ₹ before charges</p>
<p>October covers the calendar and trigger tests. Early December covers selected exit rules. The full suite covers 8–10 December. Type a date such as 2026-10-27 or a name such as MONTH to narrow the table. Counts cover the full dataset.</p>
<p>Each row is an independent scenario. Exact requires matching contracts, sides, quantities, timestamps, prices, reasons and gross P&L. Missing fill means at least one reference price was absent from the local ticks in that second. Other differences include cases with no reference trades. Neither label establishes the sole cause.</p>
<p>CUSTOM and DTE0 deliberately compare a local trigger against a different native limit instruction. Filtered dates and no-trade rows do not count as exact. Inspect the first differing field before comparing totals.</p>
<input id="search" placeholder="Portfolio, symbol or date">"""
for k,v in [('All',len(data)),*sorted(buckets.items())]:
    body+=f'<button data-filter="{k}">{k} ({v})</button>'
body+='<table><thead><tr><th>Date</th><th>Portfolio</th><th>AlgoLoop</th><th>mtQuant</th><th>Result</th><th>Evidence</th></tr></thead><tbody>'+''.join(map(render,data))+'</tbody></table>'
body+="""<script>
let chosen='All'
const searchBox=document.getElementById('search')
function refresh(){
for(const b of document.querySelectorAll('button'))b.classList.toggle('active',b.dataset.filter===chosen)
for(const r of document.querySelectorAll('tbody tr'))r.hidden=(chosen!=='All'&&chosen!==r.dataset.result)||!(r.cells[0].textContent+' '+r.cells[1].textContent).toLowerCase().includes(searchBox.value.toLowerCase())
}
for(const b of document.querySelectorAll('button'))b.onclick=()=>{chosen=b.dataset.filter;refresh()}
searchBox.oninput=refresh;refresh()</script></html>"""
(ROOT/'multi-audit.html').write_text(body,encoding='utf-8')
print(len(data),buckets)
