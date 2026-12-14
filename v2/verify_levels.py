"""Attribute differences without treating matching exit reasons as matched trades."""
import json,csv
from monitor_cases import ROOT

def compare():
    directory=ROOT/'levels-json'
    rows=[['Portfolio','Date','Right','Local underlying entry','Reference underlying entry','Local underlying exit','Reference underlying exit','Local reason','Reference reason','Local exit','Reference exit','Local quote source','Local exit INR','Reference exit INR']]
    remote=json.loads((directory/'mtquant.json').read_text())['portfolio_results']
    for p in remote:
        name=p['portfolio_id']
        local=json.loads((directory/(name+'.json')).read_text())['trades']
        assert len(local)==len(p['trades'])
        for r in p['trades']:
            t,=[a for a in local if a['session']==r['date'] and a['right'].lower()==r['instrument_type']]
            assert t['strike_paise']==100*r['strike'] and t['expiry']==r['expiry'] and t['quantity']==r['quantity'] and t['side']==r['action']
            def mark(k):return t[k]/100 if t.get(k) is not None else ''
            rows.append([name,r['date'],t['right'],mark('underlying_entry_paise'),r['underlying_at_entry'],mark('underlying_exit_paise'),r['underlying_at_exit'],t['reason'],r['exit_reason'],t['exit_time'],r['exit_time'],t['exit_quote_time'] or t['exit_time'],t['exit_paise']/100,r['exit_price']])
    with (directory/'levels.csv').open('w',newline='') as f:csv.writer(f).writerows(rows)
    print('Legs',len(rows)-1,'reasons',sum(r[7]==r[8] for r in rows[1:]),'times',sum(r[9]==r[10] for r in rows[1:]),'prices',sum(r[12]==r[13] for r in rows[1:]))
if __name__=='__main__':compare()
