"""Measure quote coverage at the requested clock, independent of simulated fills."""
from pathlib import Path
import csv,json,sys
from datetime import datetime
from bisect import bisect_left
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from datafeed import load
folder=Path(__file__).resolve().parent/'evidence/exchange'

def check():
    reference=json.loads((folder/'mtquant.json').read_text())
    cases=json.loads((folder/'input.json').read_text())
    rows=[]
    for day in sorted({t['date'] for item in reference['portfolio_results'] for t in item['trades']}):
        master,feed=load(day)
        for item in reference['portfolio_results']:
            c=cases[item['portfolio_id']]
            symbol=c['symbol']
            listed=master[(master.exchange==c['venue'])&(master.name==symbol)]
            now=datetime.fromisoformat(day+' '+c['entry'])
            end=datetime.fromisoformat(day+' '+c['square_off'])
            trades=[t for t in item['trades'] if t['date']==day]
            if not trades and symbol=='BANKEX':
                token=master[(master.tradingsymbol=='BANKEX')&(master.exchange=='BSE')].iloc[0].instrument_token
                spot=next(px for ts,px,*_ in feed[token] if ts>=now)
                exp=min(e for e in listed[listed.instrument_type=='FUT'].expiry if str(e)>=day)
                strikes=listed[(listed.expiry==exp)&(listed.instrument_type=='CE')].strike
                strike=min(strikes,key=lambda k:(abs(spot-k),-k))
                trades=[dict(instrument_type=kind,strike=strike,expiry=str(exp)) for kind in ('ce','pe')]
            for trade in trades:
                right=trade['instrument_type'].upper()
                instrument=listed[(listed.instrument_type==right)&(listed.strike==trade['strike'])&(listed.expiry.astype(str)==trade['expiry'])].iloc[0]
                seq=feed.get(instrument.instrument_token,[])
                i=bisect_left(seq,now,key=lambda x:x[0])
                prev=seq[i-1] if i else None
                after=seq[i] if i<len(seq) and seq[i][0]<=end else None
                rows.append([day,symbol,right,trade['strike'],trade.get('entry_price',''),str(prev[0].time()) if prev else '',prev[1] if prev else '',str(after[0].time()) if after else '',after[1] if after else '',len(seq),sum(now<=x[0]<=end for x in seq)])
    with (folder/'entry-quotes.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['Date','Index','Right','Strike','mtQuant entry','Prior time','Prior price','First eligible time','First eligible price','Total ticks','In window'])
        w.writerows(rows)
    available=[r for r in rows if r[4]!='']
    print('Before',sum(r[4]==r[6] for r in available),'After',sum(r[4]==r[8] for r in available),'Total',len(available))
    for row in rows:
        if row[1] in ('FINNIFTY','BANKEX'):print(row)
if __name__=='__main__':check()
