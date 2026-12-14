import csv,io,json
from pathlib import Path
from fastapi import FastAPI,HTTPException,Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import ValidationError
from .models import INDEX_VENUES,StrategyConfig,BacktestResult,TradeRecord,Fees
from .simulation import run
from .data import ROOT,Dataset,TICKS

app=FastAPI(title='AlgoLoop',version='1.0.0')
from .reports import router
app.include_router(router)
from fastapi.responses import RedirectResponse
from datetime import date
from functools import lru_cache

@lru_cache(12)
def ladder(day,symbol,venue,stamp):
    from datafeed import load
    df=load(str(day),master_only=True)
    df=df[df.name.eq(symbol)&df.exchange.eq(venue)]
    months=sorted(str(t) for t in df[df.instrument_type.eq('FUT')].expiry.unique() if str(t)>=str(day))
    options=df[df.instrument_type.isin(['CE','PE'])]
    weeks=sorted(str(t) for t in options.expiry.unique() if str(t)>=str(day))
    out={}
    for name,dates in [('weekly',weeks if set(weeks[:3])-set(months) else []),('monthly',months)]:
        for i,exp in enumerate(dates[:3]):
            rows=options[options.expiry.astype(str)==exp]
            strikes=sorted(float(x) for x in rows.strike.unique())
            if strikes:out['next_'*i+name]=dict(expiry=exp,strikes=strikes,step=min((b-a for a,b in zip(strikes,strikes[1:])),default=0),lot=int(rows.iloc[0].lot_size))
    return out

@app.get('/ladder')
def strikes(day:date,symbol:str,engine:str='tick',dataset:str='',venue:str='',entry_min:int=560):
    venue=venue or INDEX_VENUES.get(symbol,'')
    if venue not in ('NFO','BFO') or INDEX_VENUES.get(symbol,venue)!=venue:
        raise HTTPException(422,'Exchange does not match the underlying')
    if engine=='minute':
        from .data import Gap
        ds=None
        try:
            ds=Dataset(dataset)
            part=ds.parts.get((venue,symbol,str(day)))
            if not part:raise Gap('No minute contracts for the selected day and symbol')
            path=f'contracts/venue={venue}/symbol={symbol}/session_date={day}/part.parquet'
            rows=[r for r in ds.read(path).fetchall() if r[1] in ('CE','PE') and r[2]>=day and r[7]<=entry_min-1<=r[8]]
            out={}
            for mode in ('weekly','monthly'):
                if mode=='weekly' and not part['weekly']:continue
                dates=sorted({r[2] for r in rows if mode=='weekly' or r[4]})
                for i,ex in enumerate(dates[:3]):
                    contracts=[r for r in rows if r[2]==ex]
                    values=sorted({r[3] for r in contracts})
                    step=min((b-a for a,b in zip(values,values[1:])),default=0)
                    out['next_'*i+mode]=dict(expiry=str(ex),strikes=[k/100 for k in values],step=step/100,lot=contracts[0][5])
            return out
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        finally:
            if ds:ds.close()
    if engine!='tick':raise HTTPException(422,'Choose tick or minute')
    path=TICKS/(str(day)+'_tick_data.zip')
    if not path.exists():raise HTTPException(404,'Missing tick archive')
    return ladder(day,symbol,venue,path.stat().st_mtime_ns)

@app.get('/guide')
def guide():
    return RedirectResponse('https://docs.google.com/document/d/1j9L4G29zfi4acC3ok8SMqkimt3yQnjhliNROtTOAGCg/edit?usp=sharing')

@app.get('/verification')
def verification():
    from fastapi.responses import FileResponse, HTMLResponse
    path=Path(__file__).resolve().parents[1]/'evidence/verification.html'
    if path.is_file():return FileResponse(path,media_type='text/html')
    return HTMLResponse('<!doctype html><meta charset="utf-8"><title>AlgoLoop verification</title>'
        '<main style="font:16px Segoe UI,sans-serif;max-width:650px;margin:4em auto">'
        '<h1>AlgoLoop verification</h1><p>This installation contains the application and source only. '
        'Historical comparison reports were excluded.</p><a href="/">Open AlgoLoop</a></main>')

@app.post('/preview')
def preview(body:dict,engine:str='tick'):
    from .selection import trigger,choose
    ds=None
    try:
        c=StrategyConfig.model_validate_json(json.dumps(body))
        if engine=='tick':
            from .ticks import preview as tick_preview
            return tick_preview(c)
        if engine!='minute':raise ValueError('Choose tick or minute')
        c.check_minute()
        ds=Dataset(c.dataset)
        chain=ds.session(c,c.start_date)
        spot=next((k for k,r in chain.rows.items() if r[1]=='SPOT'),None)
        m=trigger(c,chain,spot)
        if m is None:raise ValueError('No signal on the first date')
        rows=choose(c,chain,spot,m)
        if not rows:raise ValueError('First date excluded by DTE')
        strikes=sorted({r[3] for r in chain.rows.values() if r[1]=='CE' and r[2]==rows[0][2] and r[7]<=m<=r[8]})
        prices=[chain.price(r[0],m) for r in rows]
        qty=[r[5]*leg.lots*(1 if leg.side=='sell' else -1) for r,leg in zip(rows,c.legs)]
        return dict(engine='minute',spot=chain.price(spot,m),lot=rows[0][5],step=round((c.strike_step or 0)*100) or min((b-a for a,b in zip(strikes,strikes[1:])),default=0),prices=prices,
          value=sum(p*q for p,q in zip(prices,qty)),qty=qty,strikes=[x[3] for x in rows],rights=[x[1] for x in rows],expiries=[x[2] for x in rows])
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:
        if ds:ds.close()

@app.post('/validate')
def validate(body:dict):
    try:return StrategyConfig.model_validate_json(json.dumps(body))
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])

@app.get('/strategy-tags')
def strategy_tags():
    path=ROOT/'strategy-tags.json'
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else [{'name':'DEFAULT','enabled':True}]

@app.get('/datasets')
def datasets():
    result=[]
    for path in sorted(ROOT.glob('*/manifest.json')):
        if path.parent.name.startswith('.'):continue
        ds=Dataset(path.parent.name)
        try:
            result.append(dict(id=path.parent.name,assumptions=ds.info['assumptions'],sha256=ds.digest,
                partitions=ds.info['partitions'],schedules=sorted(set(r['schedule'] for r in ds.fees))))
        finally:ds.close()
    return result

from .ticks import TickResult,TickTrade,batch
def execute(body,engine):
    try:
        cfg=StrategyConfig.model_validate_json(json.dumps(body,allow_nan=False))
        if engine=='minute':return run(cfg)
        if engine!='tick':raise ValueError('Choose tick or minute')
        return batch([cfg])[0]
    except ValidationError as exc:
        raise HTTPException(422,detail=exc.errors(include_context=False,include_input=False,include_url=False)) from exc
    except (ValueError,OverflowError) as exc:raise HTTPException(422,detail=str(exc)) from exc

@app.post('/backtests',response_model=BacktestResult|TickResult)
def backtests(body:dict,engine:str='tick'):
    return execute(body,engine)

@app.post('/trades.csv',response_class=Response)
def export_csv(body:dict,engine:str='tick'):
    result=execute(body,engine)
    stream=io.StringIO(newline='')
    keys=[k for k in (TradeRecord if engine=='minute' else TickTrade).model_fields if k!='fees']+['fee_'+k for k in Fees.model_fields]+['run_id','user_account','strategy_tag']
    writer=csv.DictWriter(stream,fieldnames=keys)
    writer.writeheader()
    for t in result.trades:
        row=t.model_dump()
        fees=row.pop('fees')
        writer.writerow({**row,**{'fee_'+k:v for k,v in fees.items()},'run_id':result.run_id,'user_account':result.config.simulator_id,'strategy_tag':result.config.tick_settings.strategy_tag if result.config.tick_settings else 'DEFAULT'})
    return Response(stream.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="AlgoLoop-'+result.run_id[:12]+'.csv"','X-Run-ID':result.run_id})

base_schema=app.openapi
def schema():
    spec=base_schema()
    model=StrategyConfig.model_json_schema(ref_template='#/components/schemas/{model}')
    defs=spec['components']['schemas']
    defs.update(model.pop('$defs'))
    defs['StrategyConfig']=model
    for p in ('/backtests','/trades.csv'):
        spec['paths'][p]['post']['requestBody']['content']['application/json']['schema']={'$ref':'#/components/schemas/StrategyConfig'}
    return spec
app.openapi=schema

web=Path(__file__).resolve().parents[1]/'web'
if (web/'dist').is_dir():app.mount('/',StaticFiles(directory=web/'dist',html=True),name='dashboard')
if __name__=='__main__':
    (web/'openapi.json').write_text(json.dumps(schema(),indent=2))
