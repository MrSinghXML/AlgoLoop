"""Derive execution variants from the paired NIFTY expiry-day strategy."""
import json
from expiry_case import project, ROOT
from monitor_cases import check
from algoloop.models import StrategyConfig

def make():
    folder=ROOT.parent/'order-json'
    folder.mkdir(exist_ok=True)
    body,=json.loads((ROOT.parent/'expiry-asof/input.json').read_text()).values()
    inputs={}
    cases=[]
    for key,changes in {
        'KEEP':dict(fail_leg_action='keep_placed_legs'),
        'LIMIT':dict(entry_order_type='limit'),
        'SELL':dict(reentry_order='limit',limit_adjust=-2),
        'PCT':dict(reentry_order='limit',limit_adjust=2,limit_percent=True),
        'CANCEL':dict(reentry_order='sl_limit',limit_adjust=-5,reentry_wait_seconds=3,on_entry_wait_action='cancel_order',entry_order_type='sl_limit'),
        'CONVERT':dict(reentry_order='sl_limit',limit_adjust=-5,reentry_wait_seconds=3,on_entry_wait_action='convert_to_market',entry_order_type='sl_limit')
    }.items():
        name='ALGOLOOP_'+key+'_T18'
        cfg=StrategyConfig.model_validate_json(json.dumps(dict(body,tick_settings={**body['tick_settings'],**changes})))
        inputs[name]=cfg.model_dump(mode='json')
        spec=project(cfg)
        o=cfg.tick_settings
        spec.update(entry_order_type=o.entry_order_type,fail_leg_action=o.fail_leg_action,on_entry_wait_action=o.on_entry_wait_action)
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=spec))
    for path,data in [('input',inputs),('cases',cases)]:
        (folder/(path+'.json')).write_text(json.dumps(data,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':make()
