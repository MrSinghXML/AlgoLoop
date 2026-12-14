"""Prepare the NIFTY expiry test from a single AlgoLoop JSON for the two historical engines."""
from pathlib import Path
import json
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
from monitor_cases import check

ROOT=Path(__file__).resolve().parent/'evidence'/'expiry-json'

def project(cfg):
    s=translate(cfg)
    o=cfg.tick_settings
    if not (cfg.symbol=='NIFTY' and cfg.dte==(0,) and o.product=='MIS' and cfg.fee_schedule=='gross'
        and not cfg.slippage_ticks and not cfg.slippage_bps and cfg.loss_paise==250000
        and len(cfg.legs)==2 and {l.right for l in cfg.legs}=={'CE','PE'}
        and all(l.strike.mode=='atm' and l.expiry=='weekly' and l.lots==1 and l.side=='sell'
                and l.wait_pct==-5 and l.stop.unit=='percent' and l.stop.value==25
                and l.on_stop.count==1 and l.on_stop.mode=='cost' for l in cfg.legs)):
        raise ValueError('Expected one-lot expiry-day NIFTY ATM short straddle with original risk rules')
    fields='exchange exchange_symbol strategy_tag underlying_type start_time sqoff_time leg_execution dte_selection combined_sl_type combined_sl_value wait_and_trade_settings reentry_settings legs'
    payload={k:s[k] for k in fields.split()}
    payload.update(price_type='ltp',product_type=o.product.lower(),entry_order_type='market')
    payload['combined_sl_value']['is_percent']=False
    for leg in payload['legs']:
        leg['strike_selection']['atm_offset_unit']='strikes'
        for act in leg['on_sl']:
            act.update(scope='leg')
            del act['mode'],act['momentum_pct']
    return payload

def make():
    raw=json.loads((ROOT/'input.json').read_text())
    cases=[]
    for key,body in raw.items():
        cfg=StrategyConfig.model_validate_json(json.dumps(body))
        cases.append(dict(template_source='short_straddle',new_portfolio_id=key,idempotency_key=key,
                          temporary=True,overrides=project(cfg)))
    (ROOT/'cases.json').write_text(json.dumps(cases,indent=2))
    if (ROOT/'resolved.json').is_file():check(ROOT)
if __name__=='__main__':make()
