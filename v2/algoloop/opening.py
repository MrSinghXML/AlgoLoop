"""Opening gap inputs. Never skip an unverified missing session."""
from datetime import date,time,timedelta
from pathlib import Path
from .data import sha,Gap,TICKS

def previous_weekday(day):
    previous=date.fromisoformat(day)-timedelta(days=1)
    while previous.weekday()>4:previous-=timedelta(days=1)
    return previous

def close_prices(day,requests,loader,root=TICKS):
    prior=previous_weekday(day)
    path=root/f'{prior}_tick_data.zip'
    if not path.is_file():raise Gap(f'Opening gap needs a verified previous close. No tick ZIP for {prior}')
    master,streams=loader(str(prior))
    out={}
    for symbol,exchange in requests:
        name={'NIFTY':'NIFTY 50','BANKNIFTY':'NIFTY BANK','FINNIFTY':'NIFTY FIN SERVICE','MIDCPNIFTY':'NIFTY MID SELECT'}.get(symbol,symbol)
        venue='NSE' if exchange=='nfo' else 'BSE'
        tokens=master[(master.tradingsymbol==name)&(master.exchange==venue)].instrument_token.tolist()
        if not tokens:continue
        final=next((x for x in reversed(streams.get(tokens[0],[])) if x[0].date()==prior and time(15,30)<=x[0].time()<=time(16,0)),None)
        if final and final[1]>0:out[symbol,exchange]=round(final[1]*100)
    return out,sha(path)

def attach(day,jobs,loader):
    requests={(j['overrides']['exchange_symbol'],j['overrides']['exchange']) for j in jobs if j['overrides'].get('underlying_gap_conditions')}
    if not requests:return ''
    try:prices,digest=close_prices(day,requests,loader)
    except Gap as error:
        for j in jobs:
            s=j['overrides']
            if s.get('underlying_gap_conditions'):s['gap_error']=str(error)
        return 'missing prior close'
    for j in jobs:
        s=j['overrides']
        if s.get('underlying_gap_conditions'):
            s['previous_close_paise']=prices.get((s['exchange_symbol'],s['exchange']))
    return digest
