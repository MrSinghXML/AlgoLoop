"""Reconcile On Start, Qty by Exposure and gap tests with mtQuant run MTBT-0025."""
import json
from monitor_cases import ROOT,check
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

def build():
    folder=ROOT/'start-json'
    base=next(iter(json.loads((ROOT/'expiry-json/input.json').read_text()).values()))
    result={}
    for row in json.loads((folder/'cases.json').read_text()):
        spec=row['overrides']
        opts=dict(product='MIS',entry_quote='as_of_start')
        for key in ('qty_by_exposure','max_lots','underlying_gap_conditions'):
            if key in spec:opts[key]=spec[key]
        legs=[]
        for src in spec['legs']:
            code=src['instrument_type'].upper()
            actions=[dict(action=a['action']+'_leg',leg_id='PE',delay_seconds=a['delay_seconds']) for a in src.get('on_start',[])]
            legs.append(dict(id=code,right=code,side='sell',lots=1,expiry='weekly',on_start=actions,
                wait_pct=src.get('wait_and_trade',{}).get('value',0),idle=src.get('is_idle',False)))
        cfg=StrategyConfig.model_validate_json(json.dumps(dict(base,start_date='2026-12-08',end_date='2026-12-10',
            weekdays=[0,1,2,3,4],legs=legs,dte=[],loss_paise=None,tick_settings=opts)))
        local=translate(cfg)
        for k in ['qty_by_exposure','max_lots','underlying_gap_conditions','start_time','sqoff_time','exchange_symbol','leg_execution']:
            assert local.get(k)==spec.get(k),k
        for a,b in zip(local['legs'],spec['legs']):
            for k in ('on_start','lots','instrument_type','expiry_type','action','is_idle'):
                assert a.get(k)==b.get(k),k
            assert a['wait_and_trade']['value']==b.get('wait_and_trade',{}).get('value',0)
        result[row['new_portfolio_id']]=cfg.model_dump(mode='json')
    (folder/'input.json').write_text(json.dumps(result,indent=1))
    check(folder)

if __name__=='__main__':build()
