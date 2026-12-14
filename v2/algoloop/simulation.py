import hashlib
from datetime import timedelta
import numpy as np
from .data import Dataset,Gap
from .models import TradeRecord,Daily,BacktestResult
from .selection import trigger,choose,minute
from .risk import scan,plan,REASONS
from .execution import charges
from .analytics import metrics

def simulate(c,chain,tariff,kernel=scan):
    spot=next((k for k,v in chain.rows.items() if v[1]=='SPOT'),None)
    if spot not in chain.quotes:raise Gap('Spot stream missing')
    m=trigger(c,chain,spot)
    if m is None:return 'no_signal',[]
    rows=choose(c,chain,spot,m)
    if not rows:return 'filtered',[]
    prices=np.stack([chain.quotes[r[0]] for r in rows])
    for i,r in enumerate(rows):
        prices[i,:,:r[7]]=0
        prices[i,:,r[8]+1:]=0
    legs,basket=plan(c,rows)
    if any(r[5]*l.lots>10**7 for l,r in zip(c.legs,rows)) or c.slippage_ticks>10**5:raise Gap('Order size exceeds safe arithmetic range')
    records,bad,idx=kernel(prices,chain.quotes[spot],legs,basket,m,minute(c.square_off))
    if bad>=0:raise Gap(f'{c.legs[idx].id} {rows[idx][0]} missing or invalid observation at {bad//60:02d}:{bad%60:02d} IST')
    trades=[]
    for rec in records:
        i,cycle,start,end,raw,close,entry,exit,reason=map(int,rec)
        l,r=c.legs[i],rows[i]
        qty=r[5]*l.lots
        buy,sell=(entry,exit) if l.side=='buy' else (exit,entry)
        gross=(sell-buy)*qty
        fees=charges(buy*qty,sell*qty,tariff)
        trades.append(TradeRecord(session=chain.day,leg_id=l.id,cycle=cycle,contract_id=r[0],expiry=r[2],
            strike_paise=r[3],right=l.right,side=l.side,quantity=qty,entry_signal_min=start-1,entry_min=start,
            exit_signal_min=end-1,exit_min=end,entry_raw=raw,exit_raw=close,entry_paise=entry,exit_paise=exit,
            reason=REASONS[reason],gross_paise=gross,fees=fees,net_paise=gross-fees.total))
    return ('ok' if trades else 'no_signal'),trades

def run(c):
    c.check_minute()
    ds=Dataset(c.dataset)
    ledger=[]
    trades=[]
    try:
        span=(c.end_date-c.start_date).days+1
        if span>3660:raise ValueError('Maximum interval is 3660 days')
        for j in range(span):
            d=c.start_date+timedelta(days=j)
            if d.weekday() not in c.weekdays:continue
            hours=ds.sessions.get((c.venue,d))
            if hours and not hours[2]:continue
            try:
                if not hours:raise Gap('No verified exchange calendar for date')
                if not hours[0]<minute(c.entry)<minute(c.square_off)<hours[1]:raise Gap('Outside session hours')
                tariff=ds.fee(c,d)
                status,done=simulate(c,ds.session(c,d),tariff)
                trades.extend(done)
                ledger.append(Daily(session=d,status=status,net_paise=sum(t.net_paise for t in done)))
            except Gap as e:
                ledger.append(Daily(session=d,status='incomplete',net_paise=None,detail=str(e)))
        if not ledger:raise ValueError('No selected sessions')
        uid=hashlib.sha256((ds.digest+c.model_dump_json()).encode()).hexdigest()
        return BacktestResult(run_id=uid,manifest_sha256=ds.digest,config=c,trades=tuple(trades),daily=tuple(ledger),metrics=metrics(c,trades,ledger))
    finally:ds.close()
