"""Map the five native overnight scenarios to validated local inputs."""
import json
from monitor_cases import ROOT,check
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
from engine import WEEKDAYS

def build(name='carry-json'):
    folder=ROOT/name
    result={}
    for case in json.loads((folder/'cases.json').read_text()):
        s=case['overrides']
        body=json.loads((ROOT/'limit-json/input.json').read_text())['ALGOLOOP_BASE_T19']
        cfg=s.get('positional_settings',{})
        carry=dict(mode='positional' if cfg else 'btst',start_day=cfg.get('start_day',1),sqoff_day=cfg.get('sqoff_day',0),gap_day=s.get('btst_stbt_settings',{}).get('gap_day',1))
        for k in ('sl','target'):
            for side in ('start','end'):
                key=f'positional_{k}_monitor_{side}_time'
                if key in s:carry[k+'_'+side]=s[key]
        body.update(entry=s['start_time'],square_off=s['sqoff_time'],start_date='2026-12-07',end_date='2026-12-10',
            weekdays=[WEEKDAYS.index(d) for d in s['run_on_days']],tick_settings=dict(product='NRML',entry_quote='as_of_start',carry=carry))
        if re:=s.get('reentry_settings'):
            carry['only_on_execution_day']=re['only_on_execution_day']
            body['tick_settings'].update(reentry_order=re['order_type'],reentry_start=re['monitor_start_time'],reentry_end=re['monitor_end_time'])
        for l,leg in zip(body['legs'],s['legs'],strict=True):
            if leg.get('is_idle'):l.update(idle=True,day_from_start=leg['day_from_start'],start_time=leg['start_time'])
            for source,key in [('sl','stop'),('target','target')]:
                if 'on_'+source in leg:l['on_'+key]=dict(mode='cost',count=leg['on_'+source][0]['max_count'])
                if source+'_value' in leg:l[key]=dict(unit='percent',value=leg[source+'_value']['value'])
        model=StrategyConfig.model_validate_json(json.dumps(body))
        local=translate(model)
        for a,b in zip(local['legs'],s['legs'],strict=True):
            for field in ('action','lots','instrument_type','expiry_type','sl_type','sl_value','target_type','target_value'):
                assert a.get(field)==b.get(field)
        result[case['new_portfolio_id']]=model.model_dump(mode='json')
    (folder/'input.json').write_text(json.dumps(result,indent=1))
    if (folder/'resolved.json').exists():check(folder)
if __name__=='__main__':
    build()
    build('delayed-json')
