"""Map native order-execution cases back to validated AlgoLoop configurations."""
from monitor_cases import check,ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
import json

def build():
    folder=ROOT/'entry-json'
    base=json.loads((ROOT/'start-json/input.json').read_text())['ALGOLOOP_QTY_T15']
    cases={}
    for row in json.loads((folder/'cases.json').read_text()):
        spec=row['overrides']
        adj=spec.get('execution_adjust_price',{})
        opts=dict(product='MIS',entry_quote='as_of_start',order_execution_mode=spec['order_execution_mode'],
                  execution_based_on=spec.get('execution_based_on','none'),entry_target_value=spec.get('entry_target_value'),
                  execution_adjust_price=adj.get('value',0),execution_percent=adj.get('is_percent',False),
                  execution_rounding=spec.get('execution_rounding',0))
        cfg=StrategyConfig.model_validate_json(json.dumps(dict(base,tick_settings=opts)))
        local=translate(cfg)
        for key in ('execution_adjust_price','execution_based_on','order_execution_mode','entry_target_value','execution_rounding','exchange','exchange_symbol','start_time','sqoff_time','leg_execution'):
            if key in spec:assert local[key]==spec[key],key
        for a,b in zip(local['legs'],spec['legs']):
            for key in ('instrument_type','action','lots','expiry_type'):assert a[key]==b[key]
            assert a['strike_selection']['atm_offset']==b['strike_selection']['atm_offset']
        cases[row['new_portfolio_id']]=cfg.model_dump(mode='json')
    (folder/'input.json').write_text(json.dumps(cases,indent=1))
    check(folder)
if __name__=='__main__':build()
