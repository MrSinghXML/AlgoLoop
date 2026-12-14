"""Compare premium, underlying and strike stops and targets on the same ATM pair."""
import json
from monitor_cases import check,ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

def make():
    folder=ROOT/'levels-json'
    folder.mkdir(exist_ok=True)
    inputs={}
    cases=[]
    for key,unit,amount,side in [
        ('UNDER','spot_points',35,'sell'),('UNDERBUY','spot_points',35,'buy'),
        ('STRIKE','strike_points',50,'sell'),('STRIKEBUY','strike_points',50,'buy'),
        ('UPCT','spot_percent',.2,'sell'),('KPCT','strike_percent',.2,'sell'),
        ('ABS','absolute_premium',0,'sell'),('ABSBUY','absolute_premium',0,'buy')]:
        name='ALGOLOOP_'+key+'_T21'
        cfg=json.loads((ROOT/'limit-json/input.json').read_text())['ALGOLOOP_BASE_T19']
        for leg in cfg['legs']:
            leg.update(side=side,stop=dict(unit=unit,value=amount or (240 if side=='sell' else 45)),
                target=dict(unit=unit,value=amount or (45 if side=='sell' else 240)))
        model=StrategyConfig.model_validate_json(json.dumps(cfg))
        inputs[name]=model.model_dump(mode='json')
        spec=translate(model)
        native={k:spec[k] for k in ('exchange','exchange_symbol','strategy_tag','underlying_type','start_time','sqoff_time','leg_execution','legs')}
        native.update(price_type='ltp',product_type=model.tick_settings.product.lower(),entry_order_type='market')
        for leg in native['legs']:
            leg.pop('wait_and_trade')
            leg.pop('sl_wait_seconds')
            leg['strike_selection']['atm_offset_unit']='strikes'
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=native))
    for path,data in [('input',inputs),('cases',cases)]:
        (folder/(path+'.json')).write_text(json.dumps(data,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':make()
