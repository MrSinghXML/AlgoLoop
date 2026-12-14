"""NIFTY contracts on either side of a weekly rollover. Pin one pair to a date."""
import json
from monitor_cases import check,ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

def make():
    folder=ROOT/'series-json'
    folder.mkdir(exist_ok=True)
    inputs={}
    cases=[]
    for expiry in ('weekly','next_weekly','next_next_weekly','monthly','next_monthly','next_next_monthly','default'):
        name='ALGOLOOP_'+expiry.upper()+'_T20'
        cfg=json.loads((ROOT/'limit-json/input.json').read_text())['ALGOLOOP_BASE_T19']
        for l in cfg['legs']:l.update(expiry=expiry)
        if expiry=='default':cfg['default_expiry']='2026-12-15'
        model=StrategyConfig.model_validate_json(json.dumps(cfg))
        inputs[name]=model.model_dump(mode='json')
        spec=translate(model)
        native={k:spec[k] for k in ('exchange','exchange_symbol','strategy_tag','underlying_type','start_time','sqoff_time','leg_execution','legs','default_expiry') if k in spec}
        native.update(price_type='ltp',product_type=model.tick_settings.product.lower(),entry_order_type='market')
        for leg in native['legs']:
            if expiry=='default':leg.pop('expiry_type')
            leg.pop('wait_and_trade')
            leg.pop('sl_wait_seconds')
            leg['strike_selection']['atm_offset_unit']='strikes'
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=native))
    for path,data in [('input',inputs),('cases',cases)]:
        (folder/(path+'.json')).write_text(json.dumps(data,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':make()
