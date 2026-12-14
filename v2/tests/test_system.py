from datetime import date
import json,pytest,numpy as np
from pydantic import ValidationError
from algoloop.models import StrategyConfig
from algoloop.data import Chain,Gap
from algoloop.selection import choose,trigger,delta

DAY=date(2026,12,8)
def config(legs=None,**params):
    d=dict(symbol='NIFTY',venue='NFO',start_date=str(DAY),end_date=str(DAY),entry='09:20',square_off='09:26',capital_paise=10000000,fee_schedule='gross',dataset='dec26',legs=legs or [dict(id='a',side='sell',right='CE',lots=1)])
    return StrategyConfig.model_validate_json(json.dumps({**d,**params}))

def fixture():
    rows=[('spot','SPOT',None,None,False,1,1,555,929,'x')]
    for k in [9500,10000,10500]:
        for r in ['CE','PE']:rows.append((r+str(k),r,DAY,k,True,65,5,555,929,'x'))
    ids=np.repeat([r[0] for r in rows],15)
    prices=np.repeat([10000,700,200,500,500,250,750],15)
    return Chain(rows,dict(contract_id=ids,minute_ist=np.tile(np.arange(555,570),len(rows)),open_paise=prices,close_paise=prices),DAY,True)

@pytest.mark.parametrize('symbol,venue',[(s,'NFO') for s in ('NIFTY','BANKNIFTY','MIDCPNIFTY','FINNIFTY')]+[('SENSEX','BFO'),('BANKEX','BFO')])
def test_index_segments(symbol,venue):
    from algoloop.api import strikes
    from fastapi import HTTPException
    assert config(symbol=symbol,venue=venue).venue==venue
    wrong='NFO' if venue=='BFO' else 'BFO'
    with pytest.raises(ValidationError):config(symbol=symbol,venue=wrong)
    with pytest.raises(HTTPException):strikes(DAY,symbol,venue=wrong)

def test_schema():
    c=config()
    assert StrategyConfig.model_validate_json(c.model_dump_json())==c
    with pytest.raises(ValidationError):config(legs=[dict(id=str(i),side='buy',right='PE',lots=1) for i in range(25)])
    with pytest.raises(ValidationError):config(typo=True)

def test_selection():
    chain=fixture()
    def pick(**s):
        c=config([dict(id='a',side='sell',right='CE',lots=1,strike=s)])
        return choose(c,chain,'spot',559)[0][3]
    assert pick()==10000
    assert pick(mode='steps',value=-1)==9500
    assert pick(mode='points',value=5)==10500
    assert pick(mode='premium',value=5,match='lt')==10500
    assert pick(mode='width',value=0.5)==10500
    with pytest.raises(Gap):pick(mode='points',value=7)
    chain.quotes['CE10000'][1,560:]=30000
    assert pick(mode='premium',value=5)==10000
    chain.quotes['CE10000'][1,559]=0
    with pytest.raises(Gap):pick()
    assert delta(100,100,1,0,0,7.96556746,True)==pytest.approx(.53982784,abs=1e-7)

def test_custom_strike_step():
    from algoloop.ticks import translate
    from fast import key
    f=fixture()
    f.quotes['spot'][1,559]=10300
    c=config(strike_step=10,tick_settings=dict(strategy_tag='TEST'))
    c.check_minute()
    assert choose(c,f,'spot',559)[0][3]==10000
    assert choose(config(),f,'spot',559)[0][3]==10500
    assert key(translate(c))!=key(translate(config()))
    with pytest.raises(Gap):choose(config([leg(strike=dict(mode='steps',value=1))],strike_step=10),f,'spot',559)
    with pytest.raises(ValidationError):config(strike_step=0)
    with pytest.raises(ValidationError):config([leg(strike=dict(mode='points',value=50))],strike_step=100)
    with pytest.raises(ValidationError):config([leg(strike=dict(mode='steps',value=21))])
    config([leg(strike=dict(mode='steps',value=21))],allow_far_strikes=True)

def test_signal():
    q=fixture()
    c=config(signal=dict(series='sma',period=2,op='gt',threshold=101))
    q.quotes['spot'][1,561]=11000
    assert trigger(c,q,'spot')==561
    assert choose(config(dte=[1]),q,'spot',559)==[]

from algoloop.simulation import simulate
from algoloop.risk import scan
from algoloop.execution import fill,charges
from algoloop.analytics import metrics
from algoloop.models import Daily

zero={k:0 for k in 'brokerage_paise brokerage_cap_paise brokerage_ppb stt_sell_ppb exchange_ppb gst_ppb sebi_ppb stamp_buy_ppb'.split()}
zero['stt_unit_paise']=1
def leg(**kw):return {**dict(id='a',side='sell',right='CE',lots=1),**kw}

def test_causality():
    f=fixture()
    c=config([leg(stop=dict(unit='percent',value=25),on_stop=dict(mode='cost',count=1))])
    prices=f.quotes['CE10000']
    prices[1,560]=625
    prices[0,561]=700
    prices[1,561]=499
    prices[0,562]=480
    a=simulate(c,f,zero)[1]
    assert [(x.entry_min,x.exit_min,x.reason) for x in a]==[(560,561,'stop'),(562,566,'clock')]
    assert a[0].exit_paise==700 and a[1].entry_paise==480
    prices[:,562:]=600
    assert simulate(c,f,zero)[1][0]==a[0]
    prices[0,561]=0
    with pytest.raises(Gap):simulate(c,f,zero)

def test_basket_and_limits():
    f=fixture()
    legs=[leg(id=str(i),right=['CE','PE'][i%2]) for i in range(24)]
    c=config(legs,loss_paise=5000)
    f.quotes['CE10000'][1,560]=520
    t=simulate(c,f,zero)[1]
    assert len(t)==24 and all(x.reason=='basket_loss' and x.exit_min==561 for x in t)
    f.quotes['CE10000'][1,560]=300
    c=config(lock=dict(reaches_paise=10000,floor_paise=3000))
    assert simulate(c,f,zero)[1][0].reason=='lock'

def test_wait_and_trail():
    f=fixture()
    c=config([leg(wait_pct=-5,stop=dict(unit='points',value=1),trail_points=dict(every=1,by=1))])
    f.quotes['CE10000'][1,560:563]=[475,400,500]
    t=simulate(c,f,zero)[1][0]
    assert (t.entry_min,t.exit_min,t.reason)==(561,563,'stop')

@pytest.mark.parametrize("every,by,ep,bp",[(3,1.5,True,True),(6,3,False,False),(3,3,True,False),(6,1.5,False,True)])
def test_trail_units(every,by,ep,bp):
    from algoloop.ticks import translate
    f=fixture()
    c=config([leg(stop=dict(unit='percent',value=10),
                trail_points=dict(every=every,by=by,every_percent=ep,by_percent=bp)),
              leg(id='b',right='PE')])
    translated=translate(c)['legs']
    assert translated[0]['sl_trail']==dict(trail_every=dict(value=every,is_percent=ep),trail_by=dict(value=by,is_percent=bp))
    assert 'sl_trail' not in translated[1]
    f.quotes['CE10000'][0,560]=20000
    f.quotes['CE10000'][1,560:565]=[19390,21000,18700,21395,21400]
    trade=simulate(c,f,zero)[1][0]
    assert (trade.exit_min,trade.reason)==(565,'stop')

def test_trail_validation():
    for bad in [dict(every=10,by=0),dict(every=1,by=2),dict(every=.001,by=.001)]:
        with pytest.raises(ValidationError):config([leg(stop=dict(unit='points',value=10),trail_points=bad)])
    with pytest.raises(ValidationError):config([leg(trail_points=dict(every=2,by=1))])
    old=config([leg(stop=dict(unit='points',value=10),trail_points=dict(every=2,by=1))])
    assert not old.legs[0].trail_points.every_percent and not old.legs[0].trail_points.by_percent

def test_slip_cost():
    assert fill(501,1,5,0,10)==505
    assert fill(500,-1,5,1,0)==495
    tariff=dict(zero,brokerage_paise=2000,stt_sell_ppb=1_000_000,gst_ppb=180_000_000,stamp_buy_ppb=3000)
    x=charges(1_000_000,2_000_000,tariff)
    assert (x.stt,x.stamp,x.gst,x.total)==(2000,3,720,6723)
    assert metrics(config(),[],[Daily(session=DAY,status='incomplete',net_paise=None)]) is None

def test_compiled_matches_scalar():
    rng=np.random.default_rng(23)
    c=config([leg(id=str(i),right=['CE','PE'][i%2],side=['buy','sell'][i%2],stop=dict(unit='percent',value=20),target=dict(unit='points',value=1),on_target=dict(mode='immediate',count=2),on_stop=dict(mode='momentum',momentum_pct=-3,count=2)) for i in range(6)],move_to_cost=True)
    for _ in range(60):
        f=fixture()
        for k in ['CE10000','PE10000']:f.quotes[k][:,560:567]=rng.integers(50,151,(2,7))*5
        assert simulate(c,f,zero)==simulate(c,f,zero,scan.py_func)

def test_api(monkeypatch):
    from fastapi.testclient import TestClient
    from algoloop import api
    from algoloop.models import BacktestResult
    client=TestClient(api.app)
    assert client.post('/backtests',json={'symbol':'BAD'}).status_code==422
    assert 'StrategyConfig' in client.get('/openapi.json').json()['components']['schemas']
    if not (api.ROOT/'dec26'/'manifest.json').exists():return
    params=dict(engine='minute',day=str(DAY),symbol='NIFTY',venue='NFO',dataset='dec26',entry_min=560)
    menus=client.get('/ladder',params=params).json()
    assert menus['weekly']['step']==50 and 25900 in menus['weekly']['strikes']
    assert client.get('/ladder',params={**params,'dataset':'missing'}).status_code==422
    body=config().model_dump(mode='json')
    response=client.post('/backtests?engine=minute',json=body)
    assert response.status_code==200,response.text
    result=BacktestResult.model_validate_json(response.content)
    assert len(result.trades)==1
    csv=client.post('/trades.csv?engine=minute',json=body)
    assert csv.headers['x-run-id']==result.run_id and len(csv.text.splitlines())==2
    body['end_date']='2026-12-11'
    assert client.post('/backtests?engine=minute',json=body).json()['metrics'] is None
