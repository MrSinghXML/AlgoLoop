from pathlib import Path
import json
from fastapi.testclient import TestClient
from algoloop.api import app

if __name__=='__main__':
    client=TestClient(app)
    full={s+' ATM':json.loads(Path(f'evidence/ALGOLOOP_{s}_FULL_MINUTE_01.json').read_text())['config'] for s in ['NIFTY','SENSEX']}
    r=client.post('/reports',json=full)
    print(r.status_code,r.text[:600],flush=True)
    meta=r.json()
    assert meta['engine']=='tick' and meta['html']
    base='/reports/'+meta['id']
    html=client.get(base+'/report.html').text
    assert 'MTBT-0008' not in html and 'cdn.jsdelivr.net' not in html
    data=json.loads(html.split('/* MTQ-DATA-BEGIN */')[1].split('/* MTQ-DATA-END */')[0])
    assert data['run_summary']['combined_total_pnl']==meta['profit']/100
    for result in client.get(base+'/results').json():
        print(result['config']['symbol'],len(result['trades']),result['trades'][0],result['metrics']['net_paise'])
    missing=dict(full['NIFTY ATM'],start_date='2026-11-03',end_date='2026-11-03')
    gap=client.post('/backtests',json=missing).json()
    print(gap['daily'])
    assert gap['metrics'] is None and gap['daily'][0]['status']=='incomplete'
