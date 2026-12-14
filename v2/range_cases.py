"""Translate the paired strategy breakout tests and verify every trigger parameter."""
import json
from monitor_cases import ROOT,check
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

def build():
    folder=ROOT/'breakout-json'
    base=json.loads((ROOT/'start-json/input.json').read_text())['ALGOLOOP_QTY_T15']
    result={}
    for row in json.loads((folder/'cases.json').read_text()):
        spec=row['overrides']
        params=dict(spec['strategy_range_breakout'])
        params.update(params.pop('breakout_value'))
        opts=dict(product='MIS',entry_quote='as_of_start',strategy_range_breakout=params)
        cfg=StrategyConfig.model_validate_json(json.dumps(dict(base,tick_settings=opts)))
        local=translate(cfg)
        control=local['strategy_range_breakout']
        if not control['breakout_minutes']:control.pop('breakout_minutes')
        assert spec['strategy_range_breakout']==control
        for k in ('start_time','sqoff_time','exchange_symbol','leg_execution'):
            assert spec[k]==local[k]
        for a,b in zip(local['legs'],spec['legs']):
            assert a['strike_selection']['atm_offset']==b['strike_selection']['atm_offset']
            for k in ('lots','instrument_type','expiry_type','action'):assert a[k]==b[k]
        result[row['new_portfolio_id']]=cfg.model_dump(mode='json')
    (folder/'input.json').write_text(json.dumps(result,indent=1))
    check(folder)

if __name__=='__main__':build()
