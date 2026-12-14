"""Reproducible exchange-clock tests independent of downloaded prices."""
from engine import replay,quote_index
from datetime import date,datetime,timedelta
import pandas as pd
import unittest

day='2026-12-08'
start=datetime.fromisoformat(day+' 09:20:00')
def at(n):return start+timedelta(seconds=n)
def series(*entries):return [(at(n),v) for n,v in entries]

class Timing(unittest.TestCase):
    def setUp(self):
        self.d=pd.DataFrame([dict(name='NIFTY',instrument_type=kind,expiry=date.fromisoformat(exp),strike=strike,lot_size=65,instrument_token=k,tradingsymbol=str(k)) for k,kind,strike,exp in [
            (1,'CE',100,day),(2,'CE',150,day),(3,'PE',100,day),(4,'PE',100,'2026-12-15'),(5,'FUT',0,'2026-12-15')]])
        self.d['exchange']='NFO'
        self.d.loc[len(self.d)]=dict(name='NIFTY',instrument_type='EQ',instrument_token=256265,tradingsymbol='NIFTY 50',exchange='NSE')
        self.t={256265:series((0,101),(15,149)),1:series((0,100),(1,125),(1,96),(2,101),(3,99),(30,80)),2:series((0,55),(15,50),(30,55)),3:series((0,80),(30,85)),4:series((0,77),(30,75))}
        self.leg=dict(action='sell',instrument_type='ce',expiry_type='current_week',lots=1,strike_selection=dict(method='relative',atm_offset=0),sl_type='premium',sl_value=dict(value=25,is_percent=True),on_sl=[dict(action='re_entry',max_count=1)])
        self.spec=dict(exchange_symbol='NIFTY',start_time='09:20:00',sqoff_time='09:20:30',legs=[self.leg])
    def run_case(self,**params):
        a,_=replay(day,dict(self.spec,**params),self.d,self.t)
        b,_=replay(day,dict(self.spec,**params),self.d,self.t,fast=True)
        self.assertEqual(a,b)
        return a
    def test_wait_and_trade_resting_limit_at_level(self):
        self.leg.update(wait_and_trade=dict(value=-5,is_percent=True))
        self.t[1]=series((0,100),(1,90),(2,94.95),(5,95.05),(30,80))
        market,=self.run_case(action_policy='mtquant_122')
        limit,=self.run_case(action_policy='mtquant_122',entry_order_type='limit')
        self.assertEqual(market['entry_time'],str(at(1)))
        self.assertEqual(limit['entry_time'],str(at(5)))
        self.leg.update(action='buy',wait_and_trade=dict(value=5,is_percent=True))
        self.t[1]=series((0,100),(1,110),(2,105.05),(4,104.85),(30,100))
        buy,=self.run_case(action_policy='mtquant_122',entry_order_type='limit')
        self.assertEqual(buy['entry_time'],str(at(4)))
    def test_pinned_expiry_keeps_contract_and_lot_size(self):
        self.leg.update(expiry_type='default',instrument_type='pe')
        self.d.loc[self.d.instrument_token==4,'lot_size']=75
        same,=self.run_case(default_expiry=day,record_ids=True)
        later,=self.run_case(default_expiry='2026-12-15',record_ids=True)
        self.assertEqual((same['expiry'],same['lot_size'],same['entry_price']),(day,65,80))
        self.assertEqual((later['expiry'],later['lot_size'],later['quantity'],later['entry_price']),('2026-12-15',75,75,77))
        self.assertEqual(self.run_case(default_expiry='2026-12-15',dte_selection=[0]),[])
    def test_pinned_expiry_missing_vs_expired(self):
        self.leg['expiry_type']='default'
        for when,status in [('2026-12-07','filtered'),('2026-12-09','unavailable')]:
            trades,info=replay(day,dict(self.spec,default_expiry=when),self.d,self.t)
            self.assertFalse(trades)
            self.assertEqual(info['status'],status)
    def test_limit_improvement_and_unfilled(self):
        self.leg.pop('on_sl')
        sell=self.run_case(entry_order_type='limit',entry_limit_adjust=dict(value=-10,is_percent=True))
        self.assertEqual((sell[0]['entry_price'],sell[0]['entry_time']),(125,str(at(1))))
        self.leg['action']='buy'
        buy=self.run_case(entry_order_type='limit',entry_limit_adjust=dict(value=-4))
        self.assertEqual((buy[0]['entry_price'],buy[0]['entry_time']),(96,str(at(1))))
        self.assertEqual(self.run_case(entry_order_type='limit',entry_limit_adjust=dict(value=-25)),[])
    def test_fractional_timer_does_not_create_prices(self):
        self.t[1]=series((0,100),(4,101),(6,104),(30,99))
        params=dict(entry_order_type='sl_limit',entry_limit_adjust=dict(value=-3),entry_wait_seconds=1.5)
        self.assertEqual(self.run_case(**params,on_entry_wait_action='cancel_order'),[])
        converted,=self.run_case(**params,on_entry_wait_action='convert_to_market')
        self.assertEqual((converted['entry_price'],converted['entry_time']),(101,str(at(4))))
        resting,=self.run_case(**params,on_entry_wait_action='none')
        self.assertEqual(resting['entry_time'],str(at(6)))
        params['entry_wait_seconds']=6
        at_deadline,=self.run_case(**params,on_entry_wait_action='cancel_order')
        self.assertEqual(at_deadline['entry_time'],str(at(6)))
    def test_adjustment_does_not_move_reentry_trigger(self):
        self.t[1]=series((0,100),(1,125),(2,105),(3,99),(4,102),(30,99))
        _,trade=self.run_case(reentry_settings=dict(order_type='limit',limit_price_adjust=dict(value=8)))
        self.assertEqual(trade['entry_time'],str(at(3)))
        _,trade=self.run_case(reentry_settings=dict(order_type='limit',limit_price_adjust=dict(value=-3)))
        self.assertEqual(trade['entry_time'],str(at(4)))
        opts=dict(order_type='sl_limit',limit_price_adjust=dict(value=-3),wait_seconds=.5)
        self.assertEqual(len(self.run_case(reentry_settings=opts,on_entry_wait_action='cancel_order')),1)
    def test_rejected_limit_and_placed_sibling(self):
        self.leg.pop('on_sl')
        self.leg.pop('sl_type')
        self.spec['legs'].append(dict(self.leg,instrument_type='pe'))
        self.t[1]=series((0,100),(3,105),(30,110))
        settings=dict(entry_order_type='limit',entry_limit_adjust=dict(value=85))
        ended,=self.run_case(**settings,fail_leg_action='exit_placed_legs')
        kept,=self.run_case(**settings,fail_leg_action='keep_placed_legs')
        self.assertEqual(ended['exit_time'],str(at(0)))
        self.assertEqual(kept['exit_time'],str(at(30)))
    def test_underlying_long_and_short_with_sparse_quotes(self):
        self.t[256265]=series((0,101),(4,103),(6,106),(20,100))
        self.leg.pop('on_sl')
        self.leg.update(sl_type='underlying',sl_value=dict(value=5),target_type='underlying',target_value=dict(value=5))
        for right,action,why in [('ce','buy','target'),('pe','sell','target'),('pe','buy','sl'),('ce','sell','sl')]:
            self.leg.update(action=action,instrument_type=right)
            fill,=self.run_case()
            self.assertEqual((fill['exit_reason'],fill['exit_time']),(why,str(at(6))))
            self.assertEqual(fill['exit_quote_time'],str(at(3 if right=='ce' else 0)))
    def test_intra_second_cross_and_reversal(self):
        self.t[256265]=series((0,101),(4,103),(4,106),(4,102),(20,100))
        self.leg.pop('on_sl')
        self.leg.update(sl_type='underlying',sl_value=dict(value=5))
        fill,=self.run_case(record_ids=True)
        self.assertEqual(fill['exit_time'],str(at(4)))
        self.assertEqual(fill['exit_quote_time'],str(at(3)))
        self.assertEqual((fill['underlying_at_entry'],fill['underlying_at_exit']),(10100,10600))
    def test_strike_reference_and_underlying_percent(self):
        self.leg.pop('on_sl')
        self.t[256265]=series((0,101),(2,105),(6,106.05),(10,108))
        self.leg.update(sl_type='strike',sl_value=dict(value=5,is_percent=True))
        self.assertEqual(self.run_case()[0]['exit_time'],str(at(2)))
        self.leg.update(sl_type='underlying')
        self.assertEqual(self.run_case()[0]['exit_time'],str(at(6)))
        self.leg.update(sl_absolute=True,sl_value=dict(value=108))
        self.assertEqual(self.run_case()[0]['exit_time'],str(at(10)))
    def test_guide_trailing_stop(self):
        self.leg.pop('on_sl')
        self.leg.update(sl_value=dict(value=10,is_percent=True),
            sl_trail=dict(trail_every=dict(value=3,is_percent=True),trail_by=dict(value=1.5,is_percent=True)))
        for low,bound in [(198,220),(194,217),(193.90,217),(190,217),(187,214)]:
            self.t[1]=series((0,200),(1,low),(2,200),(3,bound-.05),(4,bound),(30,225))
            result=self.run_case()[0]
            self.assertEqual((result['exit_time'],result['exit_price'],result['exit_reason']),(str(at(4)),bound,'sl'))

    def test_trail_target_without_lock(self):
        self.leg.update(target_lock_trail=dict(profit_reaches=0,lock_at=0,increase_in_profit=650,trail_by=325))
        self.t[1]=series((0,100),(1,101),(2,90),(3,94),(4,95),(30,100))
        result=self.run_case()[0]
        self.assertEqual((result['exit_time'],result['exit_price']),(str(at(4)),95))

    def test_no_future_or_later_duplicate(self):
        s=series((0,10),(1,20),(1,25),(3,1))
        self.assertEqual([quote_index(s,at(n)) for n in [-1,0,1,2,4]],[-1,0,1,2,3])
        self.t[1]=series((0,100),(0,55),(30,55))
        self.leg['strike_selection']=dict(method='value_based',value_type='nearest_premium',value_target=55)
        self.assertEqual(self.run_case()[0]['strike'],150)
    def test_first_cross_not_exact_or_same_second(self):
        a,b=self.run_case()
        self.assertEqual((a['exit_price'],b['entry_price'],b['entry_time']),(125,99,str(at(3))))
    def test_entry_cutoff_inclusive(self):
        self.assertEqual(len(self.run_case(end_time='09:20:02')),1)
        self.assertEqual(len(self.run_case(end_time='09:20:03')),2)
        self.assertEqual(len(self.run_case(end_time='09:20:02',reexecute_settings=dict(no_reentry_after_end_time=False))),2)
    def test_monitoring_interval(self):
        a,b=self.run_case(reentry_settings=dict(monitoring_type='interval',monitoring_minutes=5))
        self.assertEqual((b['entry_time'],b['entry_price']),(str(at(5)),99))
    def test_no_entry_without_arming(self):
        re=dict(trigger_type='entry_price',trigger_buffer=dict(value=40,is_percent=True))
        self.assertEqual(len(self.run_case(reentry_settings=re)),1)
        self.t[1].insert(3,(at(2),140))
        self.assertEqual(len(self.run_case(reentry_settings=re)),2)
    def test_reexecute_reselects_after_stop_and_discards_old_stream(self):
        self.leg['on_sl']=[dict(scope='leg',action='re_execute',max_count=1)]
        self.t[1]=series((0,100),(1,125),(15,999),(16,999),(30,999))
        a,b=self.run_case()
        self.assertEqual((a['strike'],b['strike'],b['entry_price'],b['exit_price']),(100,150,50,55))
        self.assertEqual(b['entry_time'],str(at(15)))
    def test_execute_idle_and_sqoff(self):
        idle=dict(self.leg,instrument_type='pe',is_idle=True,event_idle=True)
        self.t[256265]=series((0,101),(3,102))
        self.t[3]=series((0,80),(3,85),(30,86))
        self.leg['on_sl']=[dict(scope='leg',action='execute',leg_id=2)]
        a,b=self.run_case(legs=[self.leg,idle])
        self.assertEqual(b['entry_time'],str(at(3)))
        self.leg['on_sl']=[dict(scope='leg',action='sq_off',leg_id=2)]
        a,b=self.run_case(legs=[self.leg,dict(idle,is_idle=False,event_idle=False)])
        self.assertEqual((b['exit_time'],b['exit_reason']),(str(at(1)),'sq_off_other_portfolio'))
    def test_target_portfolio(self):
        self.leg.update(sl_type='none',target_type='premium',target_value=dict(value=4,is_percent=True),on_target=[dict(scope='current_portfolio',action='sq_off')])
        a,b=self.run_case(legs=[self.leg,dict(self.leg,instrument_type='pe')])
        self.assertEqual((a['exit_reason'],b['exit_reason'],a['exit_time'],b['exit_time']),('target','other',str(at(1)),str(at(1))))
        a,b=self.run_case(legs=[self.leg,dict(self.leg,instrument_type='pe')],action_policy='mtquant_122')
        self.assertEqual(b['exit_reason'],'sq_off_portfolio_eod')
    def test_same_second_reexecution(self):
        self.t[256265]=series((0,101),(1,149))
        self.t[2]=series((0,55),(1,65),(30,50))
        self.leg.update(on_sl=[dict(scope='leg',action='re_execute',max_count=1)])
        a,b=self.run_case(action_policy='mtquant_122')
        self.assertEqual((b['strike'],b['entry_time'],b['entry_price']),(150,str(at(1)),65))
    def test_hedge_follows_parent(self):
        self.leg.update(is_dynamic_hedge_required=True,on_sl=[])
        a,b=self.run_case(dynamic_hedge_settings=dict(hedge_type='fixed_distance',fixed_distance=1,sq_off_on='leg_sq_off'),record_ids=True)
        self.assertEqual((b['action'],b['strike'],b['parent_index'],b['exit_time']),('buy',150,0,a['exit_time']))
    def test_costs_on_both_sides(self):
        self.leg.update(sl_type='none',on_sl=[])
        a,=self.run_case(slippage_ticks=2)
        self.assertEqual((a['entry_price'],a['exit_price'],a['pnl_gross']),(99.90,80.10,1287))
        self.leg.update(action='buy')
        a,=self.run_case(slippage_bps=10)
        self.assertEqual((a['entry_price'],a['exit_price'],a['pnl_gross']),(100.10,79.90,-1313))
    def test_wait_reference_signed_units(self):
        self.t[1]=series((0,200),(1,195),(2,190),(30,195))
        self.leg['wait_and_trade']=dict(value=-5,is_percent=False)
        self.assertEqual(self.run_case()[0]['entry_time'],str(at(1)))
        self.leg['wait_and_trade']['is_percent']=True
        self.assertEqual(self.run_case()[0]['entry_time'],str(at(2)))
    def test_strike_range_no_rounding_or_future(self):
        self.t[1]=series((0,79.95),(1,80),(30,80))
        self.leg['strike_selection']=dict(method='value_based',value_type='premium',value_min=80,value_max=90,max_depth=5)
        self.assertEqual(self.run_case(),[])
        self.t[2]=series((0,90),(30,77))
        self.assertEqual(self.run_case()[0]['strike'],150)
        self.leg['strike_selection'].update(depth_side='itm')
        self.assertEqual(self.run_case(),[])
    def test_nearest_premium_constraints_and_straddle(self):
        self.leg['strike_selection']=dict(method='value_based',value_type='nearest_premium',value_target=55,match_condition='above_equal')
        self.assertEqual(self.run_case()[0]['strike'],150)
        self.leg['strike_selection'].update(value_target=56)
        self.assertEqual(self.run_case()[0]['strike'],100)
        self.leg['strike_selection'].update(value_type='nearest_straddle_premium',value_target=30,match_condition='any')
        self.assertEqual(self.run_case()[0]['strike'],150)
    def test_black_scholes_and_signed_put(self):
        from strike_values import greeks
        call=greeks(100,100,1,0,0,7.9655674554,True)
        put=greeks(100,100,1,0,0,7.9655674554,False)
        self.assertAlmostEqual(call['iv'],0.2,8)
        self.assertAlmostEqual(call['delta']-put['delta'],1,9)
        self.assertAlmostEqual(put['theta'],call['theta'],9)
        self.assertLess(put['theta'],0)
    def test_expiries(self):
        legs=[self.leg,dict(self.leg,instrument_type='pe',expiry_type='current_month')]
        self.assertEqual({x['expiry'] for x in self.run_case(legs=legs)},{day,'2026-12-15'})
        self.assertEqual(self.run_case(run_on_days=['wednesday']),[])
        self.assertEqual(self.run_case(dte_selection=[1,2]),[])
    def test_stop_recheck(self):
        self.t[1]=series((0,100),(1,125),(2,90),(4,127),(5,128),(30,90))
        self.leg.update(sl_wait_seconds=3,on_sl=[])
        self.assertEqual(self.run_case()[0]['exit_time'],str(at(4)))
        self.assertEqual(self.run_case(action_policy='mtquant_122')[0]['exit_reason'],'sq_off_portfolio_eod')
        self.t[1]=series((0,100),(1,125),(4,127),(5,128),(30,90))
        self.assertEqual(self.run_case(action_policy='mtquant_122')[0]['exit_time'],str(at(5)))
    def test_optional_scheduled_quote_is_point_in_time(self):
        self.t[1]=series((-6,98),(3,100),(26,97))
        regular,=self.run_case()
        self.assertEqual((regular['entry_time'],regular['entry_price']),(str(at(3)),100))
        t,=self.run_case(entry_quote='as_of_start')
        self.assertEqual((t['entry_time'],t['entry_price'],t['entry_quote_time']),(str(at(0)),98,str(at(-6))))
        self.t[1]=series((-400,150),(3,100),(26,97))
        t,=self.run_case(entry_quote='as_of_start')
        self.assertEqual((t['entry_time'],t['entry_price']),(str(at(3)),100))
    def test_scheduled_exit_preserves_last_print(self):
        self.t[1]=series((0,100),(22,97),(31,60))
        trade,=self.run_case(action_policy='mtquant_122')
        self.assertEqual((trade['exit_price'],trade['exit_quote_time'],trade['exit_time']),(97,str(at(22)),str(at(30))))
    def test_reverse_side_on_each_leg_stop(self):
        self.leg.update(on_sl=[dict(action='re_entry',max_count=2,opposite_position=True)])
        self.t[1]=series((0,100),(1,125),(2,90),(30,89))
        trades=self.run_case(action_policy='mtquant_122')
        self.assertEqual([(t['action'],t['entry_time']) for t in trades],
                         [('sell',str(at(0))),('buy',str(at(1))),('sell',str(at(2)))])

    def test_force_uses_only_observed_prices_at_timer(self):
        self.leg.pop('sl_type')
        self.leg.pop('on_sl')
        self.leg['wait_and_trade']=dict(value=-10,is_percent=True)
        self.t[1]=series((0,100),(1,89),(30,75))
        self.t[3]=series((0,100),(30,99))
        legs=[self.leg,dict(self.leg,instrument_type='pe')]
        a,b=self.run_case(legs=legs,wait_and_trade_settings=dict(monitoring_type='interval',
            monitoring_minutes=5,force_execute_other_legs_on_hit=True,force_execute_time=3))
        self.assertEqual((a['entry_time'],a['entry_price'],a['entry_quote_time']),(str(at(5)),89,str(at(1))))
        self.assertEqual((b['entry_time'],b['entry_price'],b['entry_quote_time']),(str(at(8)),100,str(at(0))))

    def test_reexecute_preserves_contract_and_obeys_safety(self):
        self.leg.update(on_sl=[dict(scope='leg',action='re_execute',max_count=1)])
        self.t[256265]=series((0,101),(1,149))
        self.t[1]=series((0,100),(1,125),(30,95))
        self.t[2]=series((0,55),(1,65),(30,50))
        opts=dict(no_strike_change_for_reexecute=True,leg_reexecution_safety_seconds=1)
        a,b=self.run_case(action_policy='mtquant_122',reexecute_settings=opts)
        self.assertEqual((b['strike'],b['entry_time'],b['entry_price']),(100,str(at(1)),125))
        opts['leg_reexecution_safety_seconds']=2
        self.assertEqual(len(self.run_case(action_policy='mtquant_122',reexecute_settings=opts)),1)

    def test_reentry_window_and_action_delay(self):
        self.leg['on_sl'][0]['delay_seconds']=3
        self.t[1]=series((0,100),(1,125),(2,99),(4,97),(5,96),(30,95))
        self.assertEqual(self.run_case()[1]['entry_time'],str(at(4)))
        self.assertEqual(self.run_case(reentry_settings=dict(monitor_start_time='09:20:05'))[1]['entry_time'],str(at(5)))
        self.assertEqual(len(self.run_case(reentry_settings=dict(monitor_end_time='09:20:03'))),1)

    def test_hedge_cap_and_ignore_field(self):
        self.leg.update(is_dynamic_hedge_required=True,on_sl=[])
        self.t[2]=series((0,55),(15,3),(30,4))
        settings=dict(hedge_type='premium_based',min_distance=1,max_distance=2,max_premium=10,fail_action='stop_portfolio')
        self.assertFalse(self.run_case(dynamic_hedge_settings=settings))
        settings['fail_action']='ignore_field'
        trades=self.run_case(dynamic_hedge_settings=settings,record_ids=True)
        self.assertEqual([(t['strike'],t['entry_price']) for t in trades if t['hedge']],[(150,55)])

    def test_hedge_wait_chooses_at_trigger_not_at_start(self):
        self.leg.update(is_dynamic_hedge_required=True,on_sl=[],wait_and_trade=dict(value=-5,is_percent=True))
        self.t[1]=series((0,100),(1,94),(30,89))
        self.t[2]=series((0,55),(1,12),(2,5),(30,3))
        hedge=dict(hedge_type='premium_based',min_distance=1,max_distance=2,max_premium=15,fail_action='stop_portfolio')
        data=self.run_case(dynamic_hedge_settings=hedge,record_ids=True)
        self.assertEqual([(t['entry_time'],t['entry_price']) for t in data if t['hedge']],[(str(at(1)),12)])
        hedge['max_premium']=10
        self.assertEqual(self.run_case(dynamic_hedge_settings=hedge),[])

    def test_hedge_round_outwards_and_pair_spread(self):
        from hedges import fixed_strike,pair_candidates
        grid=list(range(25000,27001,50))
        for side,expected in [('ce',26400),('pe',25600)]:
            self.assertEqual(fixed_strike(grid,20,side,dict(fixed_distance=5,strike_round=200)),expected)
        choices={0:(0,'ce',[(400,20,26950),(450,19,26900)]),1:(0,'pe',[(490,20,24950)])}
        self.assertEqual(pair_candidates(choices,dict(value=.5)),{0:26900,1:24950})
        self.assertEqual(pair_candidates(choices,dict(value=0)),{0:26950,1:24950})

    def test_comparison_chains_into_reentry(self):
        self.leg.update(sl_value=dict(value=300,is_percent=True))
        self.t[1]=series((0,100),(1,150),(2,99),(30,88))
        self.t[3]=series((0,100),(30,98))
        rows=self.run_case(legs=[self.leg,dict(self.leg,instrument_type='pe')],
            premium_comparison_monitoring=dict(active=True,difference_percent=40,leg_sq_off='high_premium',action='on_sl'))
        self.assertEqual([(t['entry_time'],t['exit_reason']) for t in rows if t['instrument_type']=='ce'],
                         [(str(at(0)),'sl'),(str(at(2)),'sq_off_portfolio_eod')])

    def test_action_units_and_risk(self):
        self.leg['on_sl'][0].update(quantity=dict(value=200,is_percent=True))
        self.assertEqual([r['quantity'] for r in self.run_case()],[65,130])
        self.leg['on_sl'][0].update(quantity=dict(value=20,is_percent=False))
        with self.assertRaisesRegex(ValueError,'whole lots'):self.run_case()
        self.leg['on_sl']=[dict(scope='leg',action='re_execute',max_count=1,risk_on=1)]
        self.t[256265]=series((0,101),(1,101),(2,101))
        self.assertEqual([r['strike'] for r in self.run_case()],[100,150])

    def test_on_start_delay(self):
        idle=dict(self.leg,instrument_type='pe',is_idle=True,event_idle=True)
        self.leg.update(on_sl=[],on_start=[dict(scope='leg',action='execute',leg_id=2,delay_seconds=5)])
        self.t[256265]=series((0,101),(5,101))
        self.t[3]=series((0,66),(5,76),(30,80))
        a,b=self.run_case(legs=[self.leg,idle],action_policy='mtquant_122')
        self.assertEqual((b['entry_price'],b['entry_time']),(76,str(at(5))))

    def test_exposure_sync_and_max_lots(self):
        self.leg.update(on_sl=[])
        self.t[1]=series((0,30),(1,100),(30,99))
        self.t[3]=series((2,100),(30,95))
        cfg=dict(legs=[self.leg,dict(self.leg,instrument_type='pe')],qty_by_exposure=50000)
        self.assertEqual([(t['quantity'],t['entry_time']) for t in self.run_case(**cfg)],[(195,str(at(2)))]*2)
        self.assertEqual([t['quantity'] for t in self.run_case(**cfg,max_lots=2)],[130,130])

    def test_open_gap_requires_prior_close(self):
        self.t[256265]=series((-300,101),(0,101),(15,149))
        spec=dict(underlying_gap_conditions=dict(min_gap_up=1,max_gap_up=1))
        self.assertTrue(self.run_case(**spec,previous_close_paise=10000))
        self.assertFalse(self.run_case(**spec,previous_close_paise=10100))
        _,audit=replay(day,dict(self.spec,**spec),self.d,self.t)
        self.assertEqual(audit['status'],'unavailable')

    def test_strategy_range_uses_signed_reference_and_direction(self):
        from strategy_range import premium_trigger
        for percent,value,target in [(True,10,-11000),(True,-10,-9000),(False,10,-9000),(False,-10,-11000)]:
            cfg=dict(based_on='start',breakout_value=dict(value=value,is_percent=percent))
            seq=series((0,-10000),(5,-20000-target),(10,target))
            self.assertEqual(premium_trigger(seq,cfg,None,timedelta(0)),at(10))

    def test_strategy_window_removes_stale_prices(self):
        from strategy_range import premium_trigger
        cfg=dict(based_on='low',breakout_value=dict(value=5,is_percent=False))
        seq=series((0,1000),(5,1100),(10,1500),(15,1900))
        self.assertEqual(premium_trigger(seq,cfg,None,timedelta(seconds=5)),None)
        self.assertEqual(premium_trigger(seq,cfg,at(5),timedelta(0)),at(10))
        cfg.update(based_on='average')
        self.assertEqual(premium_trigger(seq,cfg,at(5),timedelta(0)),at(15))

    def test_strategy_breakout_does_not_fill_before_decision(self):
        self.leg.update(on_sl=[],sl_type='none')
        self.t[1]=series((0,100),(4,105),(5,110),(6,102),(10,190),(30,98))
        trigger=dict(strategy_for_breakout='long_call',monitoring='static',underlying='spot',
                     based_on='start',breakout_value=dict(value=10,is_percent=True),execute_actions='ce_legs')
        a,=self.run_case(strategy_range_breakout=trigger,legs=[self.leg,dict(self.leg,instrument_type='pe')])
        self.assertEqual((a['instrument_type'],a['entry_time'],a['entry_price']),('ce',str(at(6)),102))

    def test_entry_price_or_crossing(self):
        from entry_modes import first_match,adjusted
        cfg=dict(execution_rounding=100,execution_adjust_price=dict(value=50,is_percent=False))
        self.assertEqual(adjusted(1811400,cfg),1815000)
        series=[(at(0),101,-10000),(at(1),101,-9800),(at(2),101,-8900)]
        self.assertEqual(first_match(series,'combined_premium',-9000,0)[0],at(0))
        self.assertEqual(first_match(series,'combined_premium_crossover',-9000,0)[0],at(2))
        self.assertIsNone(first_match(series,'combined_premium_crossover',-10100,0))

    def test_underlying_cross_reselects_at_trigger(self):
        self.leg.update(on_sl=[],sl_type='none')
        t,=self.run_case(order_execution_mode='underlying_level',entry_target_value=125)
        self.assertEqual((t['entry_time'],t['strike']),(str(at(15)),150))
        self.assertEqual(self.run_case(order_execution_mode='underlying_level',entry_target_value=125,end_time='09:20:14'),[])

    def test_spacing(self):
        self.t[1]=series((0,100),(3,100),(30,90))
        legs=[self.leg,dict(self.leg,instrument_type='pe')]
        a,b=self.run_case(legs=legs,delay_between_legs_seconds=3,action_policy='mtquant_122')
        self.assertEqual((a['entry_time'],b['entry_time']),(str(at(3)),str(at(0))))
    def test_slices_and_residual(self):
        self.leg.pop('sl_type')
        self.leg.pop('on_sl')
        self.leg['lots']=5
        self.t[1]=series((0,100),(3,110),(6,120),(30,90),(33,80),(36,70))
        opts=dict(order_slicing=dict(type='time_sliced',lots_per_order=2,wait_in_seconds=3),exit_settings=dict(slice_exit_orders=True))
        a,=self.run_case(**opts)
        self.assertEqual([o['quantity'] for o in a['orders']],[130,130,65]*2)
        self.assertEqual((a['entry_price'],a['exit_price'],a['pnl_gross']),(108,82,8450))
        self.assertEqual(a['exit_time'],str(at(36)))
        self.t[1].pop()
        self.assertEqual(self.run_case(**opts),[])
    def test_chain_uses_new_atm(self):
        self.leg.pop('sl_type')
        opts=dict(combined_sl_type='combined_loss',combined_sl_value=dict(value=250),on_combined_sl=[dict(action='re_execute')],reexecute_settings=dict(portfolio_max_reexecute_count=1,portfolio_reexecution_safety_seconds=1,execute_reexecute_portfolio_delay_seconds=14))
        self.t[1]=series((0,100),(1,125),(30,90))
        a,b=self.run_case(**opts)
        self.assertEqual((a['strike'],b['strike'],b['entry_time']),(100,150,str(at(15))))
        opts['reexecute_settings']['portfolio_reexecution_safety_seconds']=2
        self.assertEqual(len(self.run_case(**opts)),1)

if __name__=='__main__':unittest.main()
