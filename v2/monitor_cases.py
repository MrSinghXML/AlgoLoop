"""Generate native and local test inputs from the same strategy JSON. Check persisted MCP fields independently."""
import json,csv
from pathlib import Path
from algoloop.models import StrategyConfig
from algoloop.ticks import translate

ROOT=Path(__file__).resolve().parent/'evidence'
OUT=ROOT/'monitor-json'
def make():
    OUT.mkdir(exist_ok=True)
    local={}
    cases=[]
    for name,x in json.loads((ROOT/'monitor/input.json').read_text()).items():
        name=name.replace('_T09','_T10')
        o=x['tick_settings']
        o.update(reentry_order='market',no_reexecute_on_cost=True)
        if 'FORCEPX' in name:o['force_adjust']=2
        cfg=StrategyConfig.model_validate_json(json.dumps(x))
        s=translate(cfg)
        native={k:s[k] for k in ['exchange','exchange_symbol','strategy_tag','underlying_type','start_time','sqoff_time','leg_execution']}
        native.update(price_type='ltp',legs=[])
        for leg in s['legs']:
            leg['strike_selection']['atm_offset_unit']='strikes'
            if not leg['wait_and_trade']['value']:leg.pop('wait_and_trade')
            leg.pop('sl_wait_seconds')
            for act in leg.get('on_sl',[]):
                act.update(scope='leg')
                act.pop('mode',None)
                act.pop('momentum_pct',None)
            native['legs'].append(leg)
        if 'wait_monitor' in o or o.get('force_wait'):
            native['wait_and_trade_settings']=s['wait_and_trade_settings']
        if any(l.on_stop for l in cfg.legs):
            native['reentry_settings']=s['reentry_settings']
        if any(l.after_stop for l in cfg.legs):
            native['reexecute_settings']={k:v for k,v in s['reexecute_settings'].items() if k.startswith('leg_') or k.startswith('no_') or k=='execute_reexecute_sqoff_leg_delay_seconds'}
        for key in ['leg_range_breakout','underlying_range_breakout','leg_trail_sl_monitoring']:
            if key in s:native[key]=s[key]
        cases.append(dict(template_source='short_straddle',new_portfolio_id=name,idempotency_key=name,temporary=True,overrides=native))
        local[name]=cfg.model_dump(mode='json')
    (OUT/'input.json').write_text(json.dumps(local,indent=1))
    (OUT/'cases.json').write_text(json.dumps(cases,indent=1))

def flatten(data):
    out={}
    for k,v in data.items():
        if k=='legs':
            for idx,leg in enumerate(v):
                for key,x in flatten(leg).items():out[f'legs[{idx}].{key}']=x
        elif isinstance(v,dict):
            for key,x in flatten(v).items():out[k+'.'+key]=x
        elif isinstance(v,list) and v and isinstance(v[0],dict):
            for i,item in enumerate(v):
                for key,x in flatten(item).items():out[f'{k}[{i}].{key}']=x
        else:out[k]=v
    return out

def check(folder):
    cases=json.loads((folder/'cases.json').read_text())
    actual=json.loads((folder/'resolved.json').read_text())
    rows=[]
    for c in cases:
        name=c['new_portfolio_id']
        wanted=flatten(c['overrides'])
        result=next((p for p in actual['items'] if p['id']==name),{})
        values={}
        for key,val in result.items():
            if key.startswith('legs[].') and isinstance(val,list):
                for i,x in enumerate(val):values[key.replace('[]',f'[{i}]')]=x
            else:values[key]=val
        observed=flatten(values)
        if c['overrides'].get('default_expiry'):
            for i,l in enumerate(c['overrides']['legs']):
                key=f'legs[{i}].expiry_type'
                if 'expiry_type' not in l and observed.get(key):
                    rows.append([name,key,json.dumps('use portfolio default'),json.dumps(observed[key]),'different'])
        for key,x in wanted.items():
            y=observed.get(key)
            state='same' if y==x else 'omitted default' if y is None and (x in (0,False,None,'none','realtime') or x==[]) else 'different'
            rows.append([name,key,json.dumps(x),json.dumps(y),state])
    with (folder/'settings-check.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Portfolio','Field','Requested','Persisted','Result'])
        writer.writerows(rows)
    diffs=[r for r in rows if r[-1]=='different']
    print(folder.name,len(rows),'fields,',len(diffs),'different,',sum(r[-1]=='omitted default' for r in rows),'omitted defaults')
    for row in diffs[:15]:print(*row)
    return {r[0] for r in diffs}

if __name__=='__main__':
    make()
    for path in [ROOT/'monitor',OUT]:
        if (path/'resolved.json').is_file():check(path)
