from mtm import path
from fast import jobs,probes
from verify_multi import read,load
from collections import Counter

if __name__=='__main__':
    symbols={p['new_portfolio_id']:p['overrides']['exchange_symbol'] for p in jobs()+probes()}
    totals=Counter()
    for day,group in read('replay-results.json').items():
        feed=load(day)
        for name,case in group.items():
            if not case['trades']:continue
            values=path(day,symbols[name],case['trades'],feed)
            assert values and max(v[2] for v in values)<=0
            totals[symbols[name]]+=1
        del feed
    print('Closing MTM reconciled',totals)
