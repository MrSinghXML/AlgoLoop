"""Generate paired AlgoLoop and mtQuant configuration files for dynamic hedge and action tests."""
import json
from pathlib import Path
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
from monitor_cases import check,ROOT

def build(folder,trial):
    base=next(iter(json.loads((ROOT/'expiry-json/input.json').read_text()).values()))
    folder.mkdir(exist_ok=True)
    local={}
    cases=[]
    for original in json.loads((ROOT/'hedge-json/cases.json').read_text()):
        seed=original['overrides']
        name=original['new_portfolio_id'].replace('_T13',trial)
        if 'underlying_gap_conditions' in seed:continue
        opts=dict(entry_quote='as_of_start',product='MIS',reentry_order='market',reentry_start='09:20:00',reentry_end='15:25:00')
        if h:=seed.get('dynamic_hedge_settings'):
            opts['hedge_exit']=h['sq_off_on']
            if h['hedge_type']=='premium_based':
                opts['premium_hedge']=dict(min_distance=5,max_distance=max(6,h['max_distance']),min_premium=h.get('min_premium',0),
                    max_premium=h['max_premium'],strike_step=h.get('strike_step',0),fail_action=h['fail_action'],
                    max_ce_pe_spread=h.get('max_ce_pe_spread',{}).get('value',0))
            else:opts.update(hedge_round=h.get('strike_round',0),hedge_distance=h['fixed_distance'])
        if comp:=seed.get('premium_comparison_monitoring'):
            opts['comparison']={k:v for k,v in comp.items() if k!='active'}
        legs=[]
        for src in seed['legs']:
            right=src['instrument_type'].upper()
            n=src['strike_selection']['atm_offset']
            leg=dict(id=right,right=right,side='sell',lots=1,expiry='weekly',hedge=src.get('is_dynamic_hedge_required',False),
                     strike=dict(mode='steps' if n else 'atm',value=n),wait_pct=src.get('wait_and_trade',{}).get('value',0))
            for k,field in [('sl','stop'),('target','target')]:
                if k+'_value' not in src:continue
                leg[field]=dict(unit='percent',value=src[k+'_value']['value'])
                act=src['on_'+k][0]
                if act['action']=='re_entry':
                    leg['on_'+field]=dict(count=1,mode='cost',quantity=act.get('quantity',{}).get('value',100))
                else:leg['after_'+field]=dict(action='re_execute_leg',risk_on=act['risk_on'])
            legs.append(leg)
        x=dict(base,start_date='2026-12-08',end_date='2026-12-10',dte=[],weekdays=[0,1,2,3,4],loss_paise=None,tick_settings=opts,legs=legs)
        cfg=StrategyConfig.model_validate_json(json.dumps(x))
        local[name]=cfg.model_dump(mode='json')
        spec=translate(cfg)
        out={k:spec[k] for k in seed if k in spec}
        out.update(product_type=opts['product'].lower(),price_type='ltp',entry_order_type='market')
        for l in out['legs']:
            l['strike_selection']['atm_offset_unit']='strikes'
            if not l['wait_and_trade']['value']:l.pop('wait_and_trade')
            for a in l.get('on_sl',[])+l.get('on_target',[]):
                a.pop('mode',None)
                a.pop('momentum_pct',None)
                a['scope']='leg'
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=out))
    (folder/'input.json').write_text(json.dumps(local,indent=1))
    (folder/'cases.json').write_text(json.dumps(cases,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':build(ROOT/'hedge-verified','_T14')
