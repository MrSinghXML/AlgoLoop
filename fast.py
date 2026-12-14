"""Cache market inputs only. Always replay each strategy."""
from engine import ROOT, prepare, simulate, load, replay, has_chain
from datafeed import Reader,TICK_ROOT
from concurrent.futures import ProcessPoolExecutor
import pickle, json, hashlib, time, statistics,os
SUITES=('multi','monitor','selection','risk','idle','compare-premium','chains','calendar-cases','slices')

def probes():
    return [p for suite in SUITES for p in json.loads((ROOT/(suite+'.json')).read_text())]

def jobs():
    return [c for file in ['cases.json','extended.json'] for c in json.loads((ROOT/file).read_text())]

def key(o):
    return json.dumps([any(l.get(k) in ('underlying','strike') for l in o['legs'] for k in ('sl_type','target_type')),o.get('default_expiry'),o if o.get('order_execution_mode') or o.get('strategy_range_breakout') else None,o if o.get('qty_by_exposure') else None,o.get('previous_close_paise'),o.get('gap_error'),o.get('underlying_gap_conditions'),o.get('hedge_decision'),[l.get('wait_and_trade') for l in o['legs'] if l.get('is_dynamic_hedge_required')],o['exchange_symbol'],o.get('exchange'),o.get('entry_quote'),o.get('strike_step'),o.get('allow_far_strikes'),o.get('underlying_type','spot'),o['start_time'],o['sqoff_time'],o.get('dte_selection'),o.get('rate_bps'),o.get('dividend_bps'),[l.get('event_idle') for l in o['legs']],
        o.get('underlying_range_breakout'),o.get('premium_gap'),o.get('dynamic_hedge_settings'),o.get('run_on_days'),o.get('order_slicing',{}).get('type','not_reqd'),
        [(l['instrument_type'],l['expiry_type'],l['strike_selection'],l.get('start_time') if l.get('is_idle') else None,l.get('is_dynamic_hedge_required',False),l['lots'] if l.get('is_dynamic_hedge_required') else 0) for l in o['legs']]],sort_keys=True)

def run(day,cases=None):
    if cases is None:cases=jobs()
    digest=hashlib.sha256()
    for path in [ROOT/'engine.py',ROOT/'hedges.py',ROOT/'strategy_range.py',ROOT/'entry_modes.py',ROOT/'strike_values.py',ROOT/'datafeed.py',ROOT/'fast.py',TICK_ROOT/f'{day}_tick_data.zip']:
        digest.update(path.read_bytes())
    directory=ROOT/'cache'
    directory.mkdir(exist_ok=True)
    groups={}
    for case in cases:
        groups.setdefault(key(case['overrides']),[]).append(case)
    raw=None
    out={}
    def market(spec):
        nonlocal raw
        signature=key(spec)
        path=directory/(hashlib.sha256(digest.digest()+signature.encode()).hexdigest()+'.bin')
        if path.exists():
            with path.open('rb') as f:return Reader(f).load()
        if raw is None:raw=load(day)
        feed=prepare(day,spec,*raw)
        tmp=path.with_suffix(f'.{os.getpid()}.tmp')
        with tmp.open('wb') as f:pickle.dump(feed,f,protocol=4)
        tmp.replace(path)
        return feed
    for group in groups.values():
        feed=None
        for case in group:
            spec=case['overrides']
            try:
                if feed is None:feed=market(spec)
                if has_chain(spec):
                    trades,audit=replay(day,spec,None,None,fast=True,initial=feed,market=market)
                else:trades,audit=simulate(feed,spec,market=market)
            except FileNotFoundError:raise
            except Exception as e:
                trades,audit=[],dict(status='Error',contract=str(e))
            out[case['new_portfolio_id']]=dict(trades=trades,audit=audit)
    return out

if __name__=='__main__':
    baseline=json.loads((ROOT/'local.json').read_text())
    durations=[]
    for trial in range(4):
        start=time.perf_counter()
        with ProcessPoolExecutor(max_workers=3) as pool:
            result=dict(zip(baseline,pool.map(run,baseline)))
        elapsed=time.perf_counter()-start
        if result!=baseline:
            raise RuntimeError([(d,k) for d in baseline for k in baseline[d] if baseline[d][k]!=result[d][k]])
        durations.append(elapsed)
        print(trial,elapsed,'identical',flush=True)
    (ROOT/'benchmark.json').write_text(json.dumps(dict(seconds=durations,warm_median=statistics.median(durations[1:]),identical=True)))
