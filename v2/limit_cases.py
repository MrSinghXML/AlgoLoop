"""Separate the effect of initial limit fills from leg exits and re-entry."""
import json
from monitor_cases import check,ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

def make():
    folder=ROOT/'limit-json'
    folder.mkdir(exist_ok=True)
    inputs={}
    cases=[]
    for key,order,side,wait in [('BASE','market','sell',0),('LIM','limit','sell',0),('BUY','limit','buy',0),('SLL','sl_limit','sell',0),('WT','limit','sell',-5),('BUYWT','limit','buy',5)]:
        name='ALGOLOOP_'+key+'_T19'
        cfg=json.loads((ROOT/'start-json/input.json').read_text())['ALGOLOOP_QTY_T15']
        cfg['tick_settings'].update(qty_by_exposure=0,entry_order_type=order)
        for l in cfg['legs']:l.update(side=side,wait_pct=wait)
        model=StrategyConfig.model_validate_json(json.dumps(cfg))
        inputs[name]=model.model_dump(mode='json')
        spec=translate(model)
        native={k:spec[k] for k in ('exchange','exchange_symbol','strategy_tag','underlying_type','start_time','sqoff_time','leg_execution','legs')}
        native.update(price_type='ltp',product_type=model.tick_settings.product.lower(),entry_order_type=order)
        for leg in native['legs']:
            if not wait:leg.pop('wait_and_trade')
            leg.pop('sl_wait_seconds')
            leg['strike_selection']['atm_offset_unit']='strikes'
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=native))
    for path,data in [('input',inputs),('cases',cases)]:
        (folder/(path+'.json')).write_text(json.dumps(data,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':make()
