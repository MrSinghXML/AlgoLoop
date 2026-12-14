"""Check the two-engine strategy contract independently of market data and mtQuant availability."""
import json
import pytest
from pydantic import ValidationError
from algoloop.native import TickSettings
from algoloop.models import StrategyConfig
from expiry_case import ROOT, project
from monitor_cases import flatten

@pytest.mark.parametrize('values',[
    dict(reentry_start='10:15:00',reentry_end='10:14:59'),
    dict(trigger_type='none',trigger_buffer=1),
    dict(reentry_order='market',limit_adjust=1),
    dict(force_wait=True),
    dict(force_wait=True,force_seconds=4,cancel_other=True),
    dict(leg_safety=-1),
    dict(entry_order_type='market',entry_limit_adjust=1),
    dict(on_entry_wait_action='cancel_order'),
    dict(entry_order_type='limit',entry_wait_seconds=1),
    dict(reentry_order='market',reentry_wait_seconds=2),
    dict(order_execution_mode='underlying_level',entry_target_value=-1),
    dict(order_execution_mode='combined_premium',entry_target_value=80,qty_by_exposure=100000),
    dict(order_execution_mode='rolling_straddle_breakout'),
    dict(premium_hedge=dict(min_distance=5,max_distance=4)),
    dict(premium_hedge=dict(min_premium=10,max_premium=5)),
    dict(underlying_gap_conditions=dict(min_gap_up=5,max_gap_up=1)),
    dict(underlying_gap_conditions=dict(min_gap_up=1,min_gap_down=1)),
    dict(strategy_range_breakout=dict(value=0))
])
def test_invalid_control_pairs(values):
    with pytest.raises(ValidationError):
        TickSettings.model_validate_json(json.dumps(values))

def test_original_expiry_request_from_single_source():
    name,=json.loads((ROOT/'input.json').read_text())
    body=json.loads((ROOT/'input.json').read_text())[name]
    cfg=StrategyConfig.model_validate_json(json.dumps(body))
    case,=json.loads((ROOT/'cases.json').read_text())
    assert case['new_portfolio_id']==name
    spec=project(cfg)
    assert spec==case['overrides']
    assert spec['product_type']=='mis' and spec['dte_selection']==[0]
    assert spec['combined_sl_value']==dict(value=2500,is_percent=False)
    assert spec['leg_execution']=='parallel'
    assert spec['reentry_settings']['at_original_leg_price']
    for leg in spec['legs']:
        assert leg['wait_and_trade']==dict(value=-5,is_percent=True)
        assert leg['sl_value']==dict(value=25,is_percent=True)
        assert leg['on_sl'][0]['action']=='re_entry'
        assert leg['on_sl'][0]['max_count']==1
    body['legs'][1]['wait_pct']=0
    with pytest.raises(ValueError,match='original risk rules'):
        project(StrategyConfig.model_validate_json(json.dumps(body)))

def test_quoted_alternative_only_changes_local_quote_rule():
    raw=json.loads((ROOT/'input.json').read_text())
    alt=json.loads((ROOT.parent/'expiry-asof/input.json').read_text())
    name,=raw
    assert raw[name]['tick_settings']['entry_quote']=='first_tick'
    assert alt[name]['tick_settings']['entry_quote']=='as_of_start'
    alt[name]['tick_settings']['entry_quote']='first_tick'
    assert raw==alt

def test_nested_leg_audit_keeps_actions_independent():
    obj={'legs':[{'on_sl':[{'max_count':1}]},{'on_sl':[{'max_count':2}]}]}
    assert flatten(obj)=={'legs[0].on_sl[0].max_count':1,'legs[1].on_sl[0].max_count':2}
