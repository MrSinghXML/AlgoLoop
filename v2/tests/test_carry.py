from datetime import date
import json
import pytest
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
from algoloop.carry import sessions
from algoloop.data import Gap
from monitor_cases import ROOT

def cfg():
    return json.loads((ROOT/'carry-json/input.json').read_text())['ALGOLOOP_BT_T22']

def test_next_session_and_earlier_clock():
    x=StrategyConfig.model_validate_json(json.dumps(cfg()))
    assert x.entry>x.square_off and translate(x)['carry']['mode']=='btst'
    with pytest.raises(ValueError):x.check_minute()

@pytest.mark.parametrize('settings',[
    dict(product='MIS'),dict(carry=dict(mode='positional',start_day=1,sqoff_day=1)),
    dict(carry=dict(mode='btst',sl_start='10:00:00',sl_end='09:15:00')),
    dict(carry=dict(mode='btst',target_start='09:30:00',target_end='09:30:00')),
    dict(carry=dict(mode='btst',gap_day=0)),dict(carry=None),dict(entry_order_type='limit')
])
def test_invalid_overnight_combinations(settings):
    body=cfg()
    body['tick_settings'].update(settings)
    with pytest.raises(ValueError):StrategyConfig.model_validate_json(json.dumps(body))

def test_no_expiry_roll_or_weekend_quotes():
    start=date(2026,12,4)
    monday=date(2026,12,7)
    expiry=date(2026,12,8)
    assert sessions(start,expiry,dict(mode='btst',gap_day=1),expiry)==[monday]
    assert sessions(start,expiry,dict(mode='positional',start_day=4,sqoff_day=0),expiry)==[monday,expiry]
    assert not sessions(start,expiry,dict(mode='positional',start_day=3,sqoff_day=0),expiry)
    assert not sessions(start,expiry,dict(mode='btst',gap_day=2),monday)
    with pytest.raises(Gap):sessions(start,monday,dict(mode='btst',gap_day=2),expiry)

def test_delayed_leg_requires_time_and_idle():
    raw=cfg()
    raw['legs'][1]['day_from_start']=1
    with pytest.raises(ValueError):
        StrategyConfig.model_validate_json(json.dumps(raw))
    raw['legs'][1].update(idle=True,start_time='10:30:00')
    strategy=StrategyConfig.model_validate_json(json.dumps(raw))
    assert translate(strategy)['legs'][1]['day_from_start']==1

def test_delayed_cases_on_saved_ticks():
    directory=ROOT/'delayed-json'
    for name in json.loads((directory/'input.json').read_text()):
        result=json.loads((directory/(name+'.json')).read_text())
        assert result['metrics'] and result['engine']=='tick'
        trades=result['trades']
        if 'LEG_' in name:
            assert len(trades)==2
            pe,=[t for t in trades if t['right']=='PE']
            assert pe['entry_time']==pe['session']+' 10:30:00'
        else:
            gated=result['config']['tick_settings']['carry']['only_on_execution_day']
            assert any(t['cycle']>0 for t in trades)!=gated

