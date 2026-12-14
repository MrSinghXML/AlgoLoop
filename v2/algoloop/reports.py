"""Local adapter for the user's mtQuant 1.0 HTML export. Never reuse its trades."""
import os,re,json,hashlib,base64,csv,io,uuid,shutil
from datetime import datetime,timezone
from pathlib import Path
from statistics import mean
from functools import lru_cache
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from .models import BacktestResult,StrategyConfig
from .simulation import run

from .data import ROOT as DATA_ROOT
REPORTS=Path(os.environ.get('ALGOLOOP_REPORTS',DATA_ROOT/'Reports'))
SOURCE=Path(os.environ.get('APPDATA',Path.home()))/'mtQuant/Settings/DetailedReports/46/DoNotUpload/report.html'
ASSETS=Path(__file__).resolve().parents[1]/'web/node_modules'
BEGIN='/* MTQ-DATA-BEGIN */'
END='/* MTQ-DATA-END */'
router=APIRouter()

@lru_cache(1)
def template():
    local=REPORTS.parent/'AlgoLoop-layout-122.json'
    if not local.is_file():local=Path(__file__).resolve().parents[1]/'assets/AlgoLoop-layout-122.json'
    if local.is_file():
        layout=local.read_bytes()
        if hashlib.sha256(layout).hexdigest()!='49d4e1532b31cdeee0187fdb4bdeb75fd91aa586e3da3cc443b6a9bbcf9972dd':
            raise ValueError('Local report layout integrity check failed')
        return tuple(json.loads(layout))
    src=SOURCE.read_text(encoding='utf8')
    if hashlib.sha256(src.encode()).hexdigest()!='c7ac2b561e4182f8376536a83740a1e1f7ce6eb20d17a768241de651e3083213':
        raise ValueError('Report template changed. Verify the local export before rendering.')
    before,tail=src.split(BEGIN)
    raw,after=tail.split(END)
    columns={k:v['columns'] for k,v in json.loads(raw).items() if 'columns' in v}
    before=re.sub(r'<link [^>]*>','',before)
    js=(ASSETS/'chart.js/dist/chart.umd.js').read_text(encoding='utf8').replace('//# sourceMappingURL=chart.umd.js.map','')
    before=re.sub(r'<script src="https://cdn[^>]*></script>',lambda _: '<script>'+js+'</script>',before)
    css=''
    for slug,family in [('inter','Inter'),('bricolage-grotesque','Bricolage Grotesque'),('jetbrains-mono','JetBrains Mono')]:
        font=ASSETS/'@fontsource-variable'/slug/'files'/(slug+'-latin-wght-normal.woff2')
        data=base64.b64encode(font.read_bytes()).decode()
        css+="@font-face{font-family:'"+family+"';font-weight:100 900;src:url(data:font/woff2;base64,"+data+") format('woff2')}"
    before=before.replace('<head>',"""<head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'">""").replace('</head>','<style>'+css+'</style></head>')
    return before.replace('mtQuant','AlgoLoop'),after.replace('mtQuant','AlgoLoop').replace('Brokerage','Charges').replace('after brokerage','after charges'),columns

def times(m):return f'{m//60:02d}:{m%60:02d}:00'
def unit(x):
    if not x:return 'none'
    if x.unit.startswith('spot_'):return 'underlying'
    if x.unit.startswith('strike_'):return 'strike'
    return 'absolute_premium' if x.unit=='absolute_premium' else 'premium'
def label(x):return '0' if not x else f'{x.value:g}'+('%' if x.unit.endswith('percent') else '')

def payload(names,results,uid,now):
    before,after,columns=template()
    tables={k:[] for k in columns}
    run=dict(schema_version='1.0',run_id=uid,name=' + '.join(names),portfolio_ids=names,start_date=min(str(x.config.start_date) for x in results),
        end_date=max(str(x.config.end_date) for x in results),status='completed',created_at_utc=now,completed_at_utc=now,currency='INR',timezone='Asia/Kolkata',
        tags=[],notes='AlgoLoop minute simulation. Charges include taxes. No VIX, broker margin or intraday extremes supplied.',
        generated_by=dict(app='AlgoLoop',app_version='2',report_schema_version='1.0',generated_at_utc=now))
    for name,r in zip(names,results):
        c=r.config
        if not r.metrics:raise ValueError('Incomplete data. See the session log before generating a report.')
        def add(table,**values):
            tables[table].append(dict(portfolio_id=name,root_portfolio_id=name,user_account=c.simulator_id,**values))
        o=c.tick_settings
        add('portfolios',is_rex_slot=False,strategy_tag=o.strategy_tag if o else 'DEFAULT',exchange_symbol=c.symbol,product=o.product.lower() if o else 'nrml',start_time=str(c.entry),sqoff_time=str(c.square_off),
            combined_sl_type='combined_loss' if c.loss_paise else 'none',combined_sl_value=str((c.loss_paise or 0)/100),
            combined_target_type='combined_profit' if c.profit_paise else 'none',combined_target_value=str((c.profit_paise or 0)/100),
            entry_order_type=o.entry_order_type if o else 'market',fail_leg_action=o.fail_leg_action if o else None,
            on_entry_wait_action=o.on_entry_wait_action if o else None,entry_wait_seconds=o.entry_wait_seconds if o else None,
            reentry_wait_seconds=o.reentry_wait_seconds if o else None,is_positional=bool(o and o.carry and o.carry.mode=="positional"),is_btst_or_stbt=bool(o and o.carry and o.carry.mode=="btst"),num_configured_legs=len(c.legs),move_sl_to_cost=c.move_to_cost,implied_future_atm=c.underlying=='synthetic',
            order_execution_mode='condition' if c.signal else o.order_execution_mode if o else 'start_time',entry_condition=c.signal.model_dump_json() if c.signal else None,
            leg_sl_at_broker=bool(o and o.broker_sl),leg_target_at_broker=bool(o and o.broker_target),tgt_sl_entry_on_per_lot_basis=bool(o and o.per_lot))
        leg_index={}
        for i,l in enumerate(c.legs,1):
            leg_index[l.id]=i
            add('legs',leg_serial_number=i,instrument_type=l.right.lower(),action=l.side,lots=l.lots,quantity=next((x.quantity for x in r.trades if x.leg_id==l.id),None),
                expiry_rule=str(c.default_expiry) if l.expiry=='default' else l.expiry,strike_method=l.value_selection.value_type if l.value_selection else l.strike.mode,strike_value=(l.value_selection.value_target if l.value_selection.value_target is not None else f'{l.value_selection.value_min} – {l.value_selection.value_max}') if l.value_selection else l.strike.value,target_type=unit(l.target),target_value=label(l.target),
                sl_type=unit(l.stop),sl_value=label(l.stop),wait_and_trade_value=l.wait_pct or l.wait_points,wait_and_trade_is_percent=not bool(l.wait_points),is_idle=l.idle,is_dynamic_hedge_required=l.hedge,day_from_start=l.day_from_start)
            for seq,action in enumerate(l.on_start,1):
                add('leg_actions',leg_serial_number=i,trigger='on_start',action_sequence=seq,scope='leg',action=action.action,
                    destination_leg=action.leg_id,delay_seconds=action.delay_seconds)
            for key,action in [('on_sl',l.after_stop),('on_target',l.after_target)]:
                if action:add('leg_actions',leg_serial_number=i,trigger=key,action_sequence=1,scope='current_portfolio' if action.action=='sq_off_portfolio' else 'leg',action=action.action,max_count=action.max_count,delay_seconds=action.delay_seconds,opposite_position=action.opposite_position,quantity=action.quantity,quantity_percent=action.quantity_percent,risk_on=getattr(action,"risk_on",0))
            for key,action in [('on_sl',l.on_stop),('on_target',l.on_target)]:
                if action:add('leg_actions',leg_serial_number=i,trigger=key,action_sequence=1,scope='leg',action='re_entry',max_count=action.count,delay_seconds=action.delay_seconds,opposite_position=action.opposite_position,quantity=action.quantity,quantity_percent=action.quantity_percent,risk_on=getattr(action,"risk_on",0))
        last={}
        for t in r.trades:
            day=str(t.session)
            mid=len(tables['trades'])+1
            i=leg_index[t.leg_id]
            reason={'stop':'sl','clock':'sq_off_portfolio_eod','basket_loss':'sl','basket_profit':'target','lock':'target'}.get(t.reason,t.reason)
            hedge=getattr(t,'hedge',False)
            prev=last.get((day,i,hedge))
            add('trades',trade_id=mid,date=day,leg_serial_number=i,mapping_id=mid,linked_mapping_id=prev[0] if prev else 0,entry_quote_time=getattr(t,'entry_quote_time',None),exit_quote_time=getattr(t,'exit_quote_time',None),
                underlying_at_entry=t.underlying_entry_paise/100 if getattr(t,'underlying_entry_paise',None) else None,
                underlying_at_exit=t.underlying_exit_paise/100 if getattr(t,'underlying_exit_paise',None) else None,
                trade_origin='dynamic_hedge' if hedge else 're_entry' if t.cycle else 're_execute' if getattr(t,'reexecution',0) else 'original',is_hedge_leg=hedge,was_idle=c.legs[i-1].idle,instrument_type=t.right.lower(),strike=t.strike_paise/100,
                expiry=str(t.expiry),dte_at_entry=(t.expiry-(datetime.fromisoformat(t.entry_time).date() if getattr(t,'entry_time',None) else t.session)).days,action=t.side,lots=t.quantity//t.lot_size if getattr(t,'lot_size',None) else c.legs[i-1].lots,quantity=t.quantity,
                entry_time=getattr(t,'entry_time',day+' '+times(t.entry_min)),exit_time=getattr(t,'exit_time',day+' '+times(t.exit_min)),entry_price=t.entry_paise/100,exit_price=t.exit_paise/100,
                exit_reason=reason,pnl_gross=t.gross_paise/100,brokerage=t.fees.total/100,pnl=t.net_paise/100,orders_count=2,
                triggered_by=prev[1] if prev else None,entry_signal_time=day+' '+times(t.entry_signal_min) if hasattr(t,'entry_signal_min') else None)
            if prev:add('action_log',timestamp=getattr(t,'entry_time',day+' '+times(t.entry_min)),leg_serial_number=i,source_mapping_id=prev[0],trigger=prev[1],
                        scope='leg',action_fired='re_entry' if t.cycle else 're_execute',resulting_portfolio_id=name,resulting_leg_serial_number=i,resulting_mapping_id=mid)
            last[day,i,hedge]=(mid,reason)
        cumulative=0
        days={}
        for d in r.daily:
            if d.status=='filtered':continue
            dt=str(d.session)
            trades=[x for x in r.trades if x.session==d.session]
            cumulative+=d.net_paise
            days[dt]=d.net_paise/100
            add('daily',date=dt,day_pnl=days[dt],cumulative_pnl=cumulative/100,num_trades=len(trades),wins=sum(x.net_paise>0 for x in trades),
                losses=sum(x.net_paise<0 for x in trades),legs_active=len({t.leg_id for t in trades}),legs_entered=len(trades),legs_exited=len(trades),
                call_pnl=sum(x.net_paise for x in trades if x.right=='CE')/100,put_pnl=sum(x.net_paise for x in trades if x.right=='PE')/100,
                fut_pnl=0,brokerage=sum(x.fees.total for x in trades)/100)
        if not days:raise ValueError('No eligible days in '+name)
        values=[t.net_paise/100 for t in r.trades]
        wins=[v for v in values if v>0]
        losses=[v for v in values if v<0]
        m=r.metrics
        add('portfolio_summary',trading_days=len(days),total_trades=len(values),winning_trades=len(wins),losing_trades=len(losses),
            win_rate_pct=m.win_rate_pct,total_pnl_gross=sum(x.gross_paise for x in r.trades)/100,total_brokerage=sum(x.fees.total for x in r.trades)/100,
            total_pnl=m.net_paise/100,avg_trade_pnl=mean(values) if values else None,avg_win=mean(wins) if wins else None,avg_loss=mean(losses) if losses else None,
            largest_win=max(wins,default=None),largest_loss=min(losses,default=None),expectancy=mean(values) if values else None,profit_factor=m.profit_factor,
            max_drawdown=-m.max_drawdown_paise/100,winning_days=sum(v>0 for v in days.values()),losing_days=sum(v<0 for v in days.values()),
            best_day_pnl=max(days.values()),best_day_date=max(days,key=days.get),worst_day_pnl=min(days.values()),worst_day_date=min(days,key=days.get),
            max_consecutive_wins=m.max_wins,max_consecutive_losses=m.max_losses,reexecute_count=sum(bool(getattr(t,'reexecution',0)) and not t.cycle for t in r.trades),reentry_count=sum(t.cycle>0 for t in r.trades),
            pyramiding_count=0,dynamic_hedge_count=sum(getattr(t,'hedge',False) for t in r.trades))
    cum=0
    for day in sorted({d['date'] for d in tables['daily']}):
        subset=[d for d in tables['daily'] if d['date']==day]
        value=round(sum(d['day_pnl'] for d in subset),2)
        cum=round(cum+value,2)
        tables['run_daily'].append(dict(date=day,total_pnl=value,cumulative_pnl=cum,total_portfolios=len(subset),
            total_legs=sum(d['legs_active'] for d in subset),total_trades=sum(d['num_trades'] for d in subset)))
    days=tables['run_daily']
    summary=dict(run_id=uid,first_trading_date=days[0]['date'],last_trading_date=days[-1]['date'],total_portfolios=len(names),
        total_trading_days=len(days),total_trades_all_portfolios=len(tables['trades']),combined_total_pnl=cum,intraday_tracking=False,
        combined_gross_pnl=round(sum(t['pnl_gross'] for t in tables['trades']),2),combined_brokerage=round(sum(t['brokerage'] for t in tables['trades']),2),
        winning_days=sum(d['total_pnl']>0 for d in days),losing_days=sum(d['total_pnl']<0 for d in days),flat_days=sum(d['total_pnl']==0 for d in days))
    if getattr(results[0],'engine',None)=='tick':run['notes']=run['notes'].replace('minute','tick')
    if any(x.config.tick_settings and x.config.tick_settings.carry for x in results):
        run['notes']+=' Overnight P&L is grouped by final portfolio exit date. No daily mark-to-market.'
    data=dict(run=run,run_summary=summary)
    for k,cols in columns.items():
        extra={'leg_actions':['opposite_position','delay_seconds','quantity','quantity_percent','risk_on','destination_leg'],'portfolios':['user_account','entry_order_type','fail_leg_action','on_entry_wait_action','entry_wait_seconds','reentry_wait_seconds'],'trades':['user_account','entry_quote_time','exit_quote_time','underlying_at_entry','underlying_at_exit']}.get(k,[])
        cols=cols+[col for col in extra if col not in cols]
        data[k]=dict(columns=cols,rows=[[row.get(col) for col in cols] for row in tables[k]])
    encoded=json.dumps(data,allow_nan=False,ensure_ascii=True).replace('<',r'\u003c')
    return before+BEGIN+'\n'+encoded+'\n'+END+after,data

def save(names,results):
    now=datetime.now(timezone.utc)
    uid=now.strftime('%Y%m%d%H%M%S')+'-'+uuid.uuid4().hex[:8]
    REPORTS.mkdir(exist_ok=True,parents=True)
    stage=REPORTS/('.'+uid)
    stage.mkdir()
    try:
        meta=dict(id=uid,names=names,users=sorted({r.config.simulator_id for r in results}),created=now.isoformat(),start=min(str(r.config.start_date) for r in results),
             end=max(str(r.config.end_date) for r in results),days=len(set(d.session for r in results for d in r.daily if d.status!='filtered')),
             complete=all(r.metrics for r in results),slippage=[(str(r.config.slippage_ticks)+' ticks' if r.config.slippage_ticks else str(r.config.slippage_bps)+' bps') for r in results],
             profit=sum(r.metrics.net_paise for r in results) if all(r.metrics for r in results) else None)
        meta['engine']=getattr(results[0],'engine','minute')
        (stage/'results.json').write_text('['+','.join(r.model_dump_json() for r in results)+']',encoding='utf8')
        if meta['complete'] and meta['days'] and all(any(d.status!='filtered' for d in r.daily) for r in results):
            html,data=payload(names,results,uid,now.isoformat())
            folder=stage/'DoNotUpload'
            folder.mkdir()
            (folder/'report.html').write_text(html,encoding='utf8')
            for k,v in data.items():
                if k in ('run','run_summary'):
                    (stage/('run_metadata.json' if k=='run' else k+'.json')).write_text(json.dumps(v,indent=2),encoding='utf8')
                else:
                    key={'daily':'daily_summary','run_daily':'run_daily_summary','reexecutions':'portfolio_reexecutions'}.get(k,k)
                    with (stage/(key+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
                        writer=csv.writer(f)
                        writer.writerow(v['columns'])
                        writer.writerows(v['rows'])
        meta['html']=(stage/'DoNotUpload/report.html').exists()
        (stage/'index.json').write_text(json.dumps(meta))
        stage.rename(REPORTS/uid)
        return meta
    finally:
        if stage.exists() and stage.parent==REPORTS and stage.name=='.'+uid:shutil.rmtree(stage)

def folder(uid):
    if not re.fullmatch(r'[0-9]{14}-[a-f0-9]{8}',uid) or not (REPORTS/uid).is_dir():raise HTTPException(404,'Unknown run')
    return REPORTS/uid

@router.post('/reports')
def generate(body:dict,engine:str='tick'):
    if not 1<=len(body)<=48 or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_ .()-]{0,79}',k) for k in body):raise HTTPException(422,'Use 1–48 named portfolios with letters, numbers, spaces, parentheses, dots or hyphens.')
    try:
        configs=[StrategyConfig.model_validate_json(json.dumps(d)) for d in body.values()]
        from .ticks import batch
        if engine not in ('tick','minute'):raise ValueError('Choose tick or minute')
        return save(list(body),batch(configs) if engine=='tick' else [run(c) for c in configs])
    except (ValueError,OverflowError) as e:raise HTTPException(422,str(e)) from e

@router.get('/reports')
def history():
    return [json.loads(f.read_text()) for f in sorted(REPORTS.glob('[0-9]*/index.json'),reverse=True)]

@router.get('/reports/{uid}/report.html')
def report(uid:str,download:bool=False):
    file=folder(uid)/'DoNotUpload/report.html'
    if not file.is_file():raise HTTPException(404,'No complete HTML report')
    return FileResponse(file,media_type='text/html',filename=('AlgoLoop-'+uid+'.html') if download else None)

@router.get('/reports/{uid}/results')
def details(uid:str):
    return FileResponse(folder(uid)/'results.json',media_type='application/json')

@router.get('/reports/{uid}/trades.csv')
def trades_csv(uid:str):
    path=folder(uid)/'trades.csv'
    if not path.exists():raise HTTPException(404,'No complete trade report')
    return FileResponse(path,filename=uid+'-trades.csv')

@router.delete('/reports/{uid}')
def archive(uid:str):
    path=folder(uid)
    archive=REPORTS/'Archive'
    archive.mkdir(exist_ok=True)
    path.rename(archive/path.name)
    return {'archived':uid}
