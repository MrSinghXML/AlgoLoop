"""Publish immutable research partitions from trusted AlgoLoop tick archives."""
import sys,hashlib,json,uuid,re,argparse,shutil
from pathlib import Path
from datetime import date
import pyarrow as pa
import pyarrow.parquet as pq
import duckdb
from .data import ROOT,sha,TICKS
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from datafeed import load
SPOT={'NIFTY':'NIFTY 50','SENSEX':'SENSEX','BANKNIFTY':'NIFTY BANK','FINNIFTY':'NIFTY FIN SERVICE','MIDCPNIFTY':'NIFTY MID SELECT'}

def candles(stream,day,rejected):
    bars={}
    prev=None
    for ts,price,*_ in stream:
        if ts.date()!=day:
            key=str(ts.date())
            rejected[key]=rejected.get(key,0)+1
            continue
        m=ts.hour*60+ts.minute
        if not 555<=m<930:continue
        if prev and ts<prev:raise ValueError('Unordered trades')
        prev=ts
        p=round(price*100)
        if p<=0:continue
        if m not in bars:bars[m]=[p,p,p,p,1]
        else:
            b=bars[m]
            b[1]=max(p,b[1])
            b[2]=min(p,b[2])
            b[3]=p
            b[4]+=1
    return bars

def publish(dataset,days,symbols,archive=TICKS,fees=None):
    if not re.fullmatch('[A-Za-z0-9_-]{1,64}',dataset):raise ValueError('Invalid dataset')
    if any(not re.fullmatch('[A-Z0-9&_-]{1,32}',x) for x in symbols):raise ValueError('Invalid symbol')
    target=ROOT/dataset
    if target.exists():raise FileExistsError(target)
    stage=ROOT/('.build-'+uuid.uuid4().hex)
    stage.mkdir(parents=True)
    db=duckdb.connect()
    try:
        db.execute((Path(__file__).resolve().parents[1]/'schema.sql').read_text())
        metadata=[]
        venues={s:('BFO' if s=='SENSEX' else 'NFO') for s in symbols}
        for name in ('bars','contracts'):
            db.execute(f'CREATE TEMP TABLE {name}_tmp AS SELECT * EXCLUDE (venue,symbol,session_date) FROM {name} LIMIT 0')
        for raw in sorted(set(days)):
            day=date.fromisoformat(raw)
            digest=sha(archive/(raw+'_tick_data.zip'))
            master,ticks=load(raw,archive)
            for venue in set(venues.values()):
                db.execute('INSERT INTO sessions VALUES (?,?,555,930,true,?)',[venue,day,digest])
            for sym,v in venues.items():
                chain=master[(master.name==sym)&(master.exchange==v)&master.instrument_type.isin(['CE','PE','FUT'])]
                spot=master[(master.tradingsymbol==SPOT.get(sym,sym))&(master.exchange==('BSE' if v=='BFO' else 'NSE'))]
                if len(spot)!=1 or chain.empty:raise ValueError(f'{sym} master or spot missing')
                months=set(chain[chain.instrument_type.eq('FUT')].expiry)
                rows=[]
                bars=[]
                rejected={}
                for row in [next(spot.itertuples()),*chain.itertuples()]:
                    isspot=row.exchange!=v
                    kind='SPOT' if isspot else row.instrument_type
                    cid=v+'-'+str(row.tradingsymbol)
                    exp=None if isspot else row.expiry
                    if exp and exp<day:continue
                    rows.append((cid,kind,exp,round(row.strike*100) if kind in ('CE','PE') else None,exp in months,1 if isspot else int(row.lot_size),1 if isspot else round(row.tick_size*100),555,929,digest))
                    for m,(o,h,l,c,n) in candles(ticks.get(row.instrument_token,()),day,rejected).items():
                        bars.append((cid,m,o,h,l,c,None,None,n,digest))
                if not bars:raise ValueError(f'No observations for {sym} {day}')
                weekly=any(r[1]=='CE' and not r[4] and r[2] and (r[2]-day).days<22 for r in rows)
                metadata.append(dict(symbol=sym,venue=v,day=raw,weekly=weekly,rows=len(bars),excluded_dates=rejected))
                for name,records in [('contracts',rows),('bars',bars)]:
                    folder=stage/name/f'venue={v}'/f'symbol={sym}'/f'session_date={raw}'
                    folder.mkdir(parents=True)
                    schema=db.execute(f'SELECT * FROM {name}_tmp').to_arrow_table().schema
                    table=pa.Table.from_arrays([pa.array(col,type=t.type) for col,t in zip(zip(*records),schema)],schema=schema)
                    db.register('batch_rows',table)
                    db.execute(f'INSERT INTO {name} SELECT ?,?,?,* FROM batch_rows',[v,sym,day])
                    pq.write_table(table,folder/'part.parquet',compression='zstd')
                    db.unregister('batch_rows')
                print(metadata[-1],flush=True)
            del ticks,master
            db.close()
            db=duckdb.connect()
            db.execute((Path(__file__).resolve().parents[1]/'schema.sql').read_text())
            for name in ('bars','contracts'):
                db.execute(f'CREATE TEMP TABLE {name}_tmp AS SELECT * EXCLUDE (venue,symbol,session_date) FROM {name} LIMIT 0')
        for venue in set(venues.values()):
            db.execute("INSERT INTO fee_rules VALUES ('gross',?,DATE '1990-01-01',DATE '2099-12-31',0,0,0,0,0,0,0,0,1,'Gross only, excludes costs')",[venue])
        if fees:db.execute('INSERT INTO fee_rules SELECT * FROM read_csv_auto(?)',[str(fees)])
        for row in metadata:
            src=pq.ParquetFile(stage/'bars'/('venue='+row['venue'])/('symbol='+row['symbol'])/('session_date='+row['day'])/'part.parquet').read(columns=['source_sha256'])[0][0].as_py()
            db.execute('INSERT OR IGNORE INTO sessions VALUES (?,?,555,930,true,?)',[row['venue'],row['day'],src])
        for name in ('sessions','fee_rules'):
            pq.write_table(db.execute('SELECT * FROM '+name).to_arrow_table(),stage/(name+'.parquet'),compression='zstd')
        manifest=dict(version=1,clock='IST minute start',assumptions='Archive LTP, regular session, daily master assumed available at open, weekly cycles inferred from listed near expiries. Publication times unverified.',partitions=metadata,files={p.relative_to(stage).as_posix():sha(p) for p in sorted(stage.rglob('*.parquet'))})
        (stage/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
        stage.rename(target)
    finally:
        db.close()
        if stage.exists() and stage.parent==ROOT and stage.name.startswith('.build-'):shutil.rmtree(stage)

if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('dataset')
    cmd.add_argument('days',nargs='+')
    cmd.add_argument('--symbols',nargs='+',default=list(SPOT))
    cmd.add_argument('--fees',type=Path)
    a=cmd.parse_args()
    publish(a.dataset,a.days,a.symbols,fees=a.fees)
