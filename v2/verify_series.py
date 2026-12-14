"""Check contract identity before fills, including listed but unquoted contracts."""
from monitor_cases import ROOT
from algoloop.models import StrategyConfig
from algoloop.ticks import translate
from engine import prepare,load
import csv,json
from collections import Counter

def main():
    folder=ROOT/'series-json'
    names=json.loads((folder/'input.json').read_text())
    remote=json.loads((folder/'mtquant.json').read_text())['portfolio_results']
    rows=[]
    for day in sorted({t['date'] for p in remote for t in p['trades']}):
        df,ticks=load(day)
        for p in remote:
            name=p['portfolio_id']
            spec=translate(StrategyConfig.model_validate_json(json.dumps(names[name])))
            for leg in spec['legs']:
                side=leg['instrument_type']
                ref,=[t for t in p['trades'] if t['date']==day and t['instrument_type']==side]
                feed,info=prepare(day,dict(spec,legs=[leg]),df,ticks)
                if feed:
                    state,=feed[0]
                    sel=dict(expiry=state['expiry'],strike=state['strike'],right=side,lot=state['lot_size'])
                else:sel=info['selection']
                exact=sel['expiry']==ref['expiry'] and sel['strike']==ref['strike'] and sel['lot']*leg['lots']==ref['quantity']
                status='settings differ' if 'default_expiry' in spec else 'same' if exact else 'different'
                rows.append([name,day,side,sel['expiry'],ref['expiry'],sel['strike'],ref['strike'],sel['lot'],ref['quantity'],status,'available' if feed else 'absent'])
        del df,ticks
    print(Counter((r[-2],r[-1]) for r in rows))
    with (folder/'contracts.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Portfolio','Day','Right','Local expiry','mtQuant expiry','Local strike','mtQuant strike','Local lot','mtQuant units','Selection','Local ticks'])
        writer.writerows(rows)
if __name__=='__main__':main()
