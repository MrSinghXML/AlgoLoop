"""Exercise calendar-date legs and re-entry gating on the available overnight ticks."""
from monitor_cases import ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import batch
import json

def verify():
    path=ROOT/'delayed-json'
    configs=json.loads((path/'input.json').read_text())
    results=batch([StrategyConfig.model_validate_json(json.dumps(v)) for v in configs.values()])
    for name,result in zip(configs,results,strict=True):
        print(name,[(x.leg_id,x.entry_time,x.exit_time,x.cycle) for x in result.trades],flush=True)
        assert result.metrics and result.trades,result.daily
        if 'LEG_' in name:
            delayed,=[t for t in result.trades if t.leg_id=='PE']
            assert delayed.entry_time[11:]>='10:30:00' and delayed.entry_time[:10]==str(delayed.session)
        if 'DAY_' in name:assert not any(t.cycle for t in result.trades)
        (path/(name+'.json')).write_text(result.model_dump_json(indent=1))
if __name__=='__main__':verify()
