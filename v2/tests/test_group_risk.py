from datetime import datetime,timedelta
import pytest
import pandas as pd
from pydantic import ValidationError
from algoloop.group_risk import apply_limits,breach
from algoloop.models import GroupLimits

def test_lock_steps():
    rule=GroupLimits(lock_at=10000,lock_profit=6000,every=5000,trail_by=2500)
    assert breach(rule,9999,10) is None
    assert breach(rule,14999,6001) is None
    assert breach(rule,15000,8500)=='lock'
    with pytest.raises(ValidationError):GroupLimits(every=20,trail_by=30)
    with pytest.raises(ValidationError):GroupLimits(lock_at=200,lock_profit=200)

def sample():
    t=datetime(2026,12,8,9,20)
    def stamp(n):return t+timedelta(seconds=n)
    master=pd.DataFrame([dict(name='NIFTY',exchange='NFO',instrument_type=kind,expiry='2026-12-08',
                          strike=25900,tick_size=.05,instrument_token=i) for i,kind in enumerate(('CE','PE'))])
    quotes={0:[(stamp(0),100),(stamp(1),110),(stamp(3),120),(stamp(5),82)],
            1:[(stamp(0),100),(stamp(2),105),(stamp(4),80)]}
    results={}
    jobs=[]
    for i,kind in enumerate(('ce','pe')):
        trade=dict(entry_time=str(t),exit_time=str(stamp(6)),entry_price=100,exit_price=80,pnl_gross=200,
                   quantity=10,expiry='2026-12-08',strike=25900,instrument_type=kind,action='sell')
        results[str(i)]=dict(audit=dict(status='ok'),trades=[trade,dict(trade,entry_time=str(stamp(8)),exit_time=str(stamp(9)))])
        jobs.append(dict(new_portfolio_id=str(i),overrides=dict(exchange='nfo',exchange_symbol='NIFTY'),limits={
            ('user','SIM1'):GroupLimits(loss_paise=15000)}))
    return jobs,results,master,quotes

def test_simulator_shared_cutoff_and_later_entries():
    jobs,results,master,quotes=sample()
    apply_limits(jobs,results,master,quotes)
    a,=results['0']['trades']
    b,=results['1']['trades']
    assert a['exit_time']==b['exit_time']=='2026-12-08 09:20:02'
    assert a['exit_quote_time']=='2026-12-08 09:20:01'
    assert (a['pnl_gross'],b['pnl_gross'])==(-100,-50)
    assert b['exit_reason']=='user_sl'

def test_strategy_exits_book_to_parent_and_do_not_stop_other_tag():
    jobs,results,master,quotes=sample()
    jobs[0]['limits']['strategy','SIM1','ONE']=GroupLimits(loss_paise=10000)
    jobs[0]['overrides']['slippage_ticks']=1
    apply_limits(jobs,results,master,quotes)
    a,=results['0']['trades']
    b,=results['1']['trades']
    assert (a['exit_reason'],a['exit_price'])==('strategy_sl',110.05)
    assert (b['exit_reason'],b['exit_price'])==('user_sl',105)

def test_prior_entry_mark_keeps_real_time_on_group_exit():
    jobs,results,master,quotes=sample()
    quotes[0]=[(datetime(2026,12,8,9,18),100),(datetime(2026,12,8,9,20,5),87)]
    results['0']['trades'][0]['entry_quote_time']='2026-12-08 09:18:00'
    results['0']['trades'][0]['entry_price']=99.95
    jobs[0]['overrides']['slippage_ticks']=1
    quotes[1][1]=(datetime(2026,12,8,9,20,2),119)
    apply_limits(jobs,results,master,quotes)
    a,=results['0']['trades']
    assert a['exit_time']=='2026-12-08 09:20:02'
    assert a['exit_quote_time']=='2026-12-08 09:18:00'
    assert a['exit_price']==100.05

def test_account_gap_invalidates_its_group():
    jobs,results,master,quotes=sample()
    quotes.pop(0)
    apply_limits(jobs,results,master,quotes)
    assert all(r['audit']['status']=='unavailable' and not r['trades'] for r in results.values())
