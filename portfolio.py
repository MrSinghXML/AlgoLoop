import tkinter as tk
from tkinter import ttk,messagebox
from datetime import time
from copy import deepcopy
from math import isfinite
from engine import EXPIRIES,WEEKDAYS

def number(value):
    x=float(value)
    if not isfinite(x) or x<0: raise ValueError('Enter a non-negative number')
    return x

def editor(parent,source,commit):
    case=deepcopy(source)
    o=case['overrides']
    w=tk.Toplevel(parent)
    w.vars=[]
    w.configure(bg='white')
    style=ttk.Style()
    for widget in ['TFrame','TLabel','TLabelframe','TLabelframe.Label','TCheckbutton']:
        style.configure(widget,background='white')
    style.configure('TLabel',foreground='#22639b')
    style.map('TCombobox',fieldbackground=[('readonly','white')],foreground=[('readonly','#101926')])
    w.title('AlgoLoop  -  Options Portfolio Execution')
    width=min(parent.winfo_screenwidth()-64,1640)
    height=min(parent.winfo_screenheight()-110,680)
    w.geometry(f'{width}x{height}+{(parent.winfo_screenwidth()-width)//2}+{(parent.winfo_screenheight()-height)//2}')
    w.transient(parent)
    w.grab_set()
    tk.Label(w,text='   AlgoLoop    Options Portfolio Execution',font=('Georgia',12,'bold'),anchor='w',bg='#222222',fg='white',pady=9).pack(fill='x')
    top=ttk.Frame(w,padding=12)
    top.pack(fill='x')
    def field(frame,row,col,label,initial,choices=(),width=15):
        ttk.Label(frame,text=label).grid(row=row,column=col,sticky='w',padx=5,pady=5)
        v=tk.StringVar(w,value=str(initial))
        w.vars.append(v)
        box=ttk.Combobox(frame,textvariable=v,values=choices,width=width,state='readonly') if choices else ttk.Entry(frame,textvariable=v,width=width)
        box.grid(row=row,column=col+1,padx=5,sticky='ew')
        return v
    def vertical(title,value,choices,width=12):
        box=ttk.Frame(top)
        box.pack(side='left',padx=5)
        ttk.Label(box,text=title,foreground='#286390').pack(anchor='w')
        var=tk.StringVar(w,value=value)
        w.vars.append(var)
        ttk.Combobox(box,textvariable=var,values=choices,width=width,state='readonly').pack()
        return var
    symbol=vertical('Symbol',o['exchange_symbol'],['NIFTY','SENSEX'])
    expiry=vertical('Expiry',o['legs'][0]['expiry_type'],EXPIRIES,15)
    lots_default=vertical('Default Lots','1',list(range(1,101)),6)
    strategy=vertical('Predefined Strategies','Custom',['Custom','Short Straddle','Long Straddle','Short Strangle','Bull Call Spread','Bear Put Spread'],18)
    strike_mode=vertical('Strike Selection','relative',['relative','fixed','premium'])
    underlying=vertical('Underlying',o.get('underlying_type','spot').title(),['Spot','Future'],8)
    vertical('Price Type','LTP',['LTP'],7)
    flags=ttk.Frame(top)
    flags.pack(side='left',padx=12)
    cost=tk.BooleanVar(w,value=o.get('move_sl_to_cost',False))
    ttk.Checkbutton(flags,text='Move SL to Cost',variable=cost).pack(anchor='w')
    for text in ['Positional Portfolio','Buy Trades First','Allow Far Strikes','Implied Futures']:
        ttk.Checkbutton(flags,text=text,state='disabled').pack(anchor='w')
    legs=ttk.Frame(w,padding=4)
    legs.pack(fill='x')
    bottom=ttk.Frame(w,padding=12)
    bottom.pack(side='bottom',fill='x')
    name=field(bottom,0,0,'Portfolio Name',case['new_portfolio_id'],width=34)
    remarks=field(bottom,0,2,'Remarks',case.get('remarks',''),width=25)
    style=ttk.Style()
    style.configure('Editor.TNotebook',background='white',tabmargins=(0,0,0,0))
    style.configure('Editor.TNotebook.Tab',padding=(6,7),font=('Segoe UI',9))
    style.map('Editor.TNotebook.Tab',background=[('selected','white'),('!selected','#e6e6e6')],foreground=[('selected','#1265a2'),('!selected','#303030')])
    tabs=ttk.Notebook(w,style='Editor.TNotebook')
    tabs.pack(fill='both',expand=True,padx=10)
    def section(title):
        frame=ttk.Frame(tabs,padding=10)
        tabs.add(frame,text=title)
        return frame
    timing=section('Execution Parameters')
    def pending(title):
        frame=section(title)
        tabs.tab(frame,state='disabled')
    ranges=section('Range Breakout')
    extra=section('Extra Conditions')
    other=section('Other Settings')
    reentry=section('ReExecute')
    monitoring=section('Monitoring')
    hedge=section('Dynamic Hedge')
    hedge_config=o.get('dynamic_hedge_settings',{})
    hedge_distance=field(hedge,0,0,'Fixed Distance (strikes)',hedge_config.get('fixed_distance',2))
    hedge_exit=field(hedge,0,2,'SqOff On',hedge_config.get('sq_off_on','portfolio_sq_off'),['portfolio_sq_off','leg_sq_off'],20)
    ttk.Label(hedge,text='Mark Hedge Req on a sell leg to buy an outward hedge of equal size.').grid(row=1,column=0,columnspan=4,pady=10)
    target_page=section('Target Settings')
    risk=section('Stoploss Settings')
    exits=section('Exit Settings')
    broker=section('At Broker')
    pending('Security')
    def group(frame,title):
        box=ttk.LabelFrame(frame,text=title,padding=8)
        box.pack(side='left',fill='both',expand=True,padx=5)
        return box
    def toggle(frame,row,label,initial):
        var=tk.BooleanVar(w,value=initial)
        ttk.Checkbutton(frame,text=label,variable=var).grid(row=row,column=0,columnspan=2,sticky='w',pady=6)
        return var
    exit_cfg=o.get('exit_settings',{})
    slices=o.get('order_slicing',{})
    exit_order=field(exits,0,0,'Exit Order Type',exit_cfg.get('exit_order_type','market'),['market'])
    slice_exit=toggle(exits,1,'Slice Exit Orders',exit_cfg.get('slice_exit_orders',False))
    ttk.Label(exits,text='Exit slicing starts at SqOff Time. The last slice needs a local tick by 15:30.').grid(row=2,column=0,columnspan=4,sticky='w')
    entry_order=field(broker,0,0,'Entry Order Type',o.get('entry_order_type','market'),['market'])
    slice_type=field(broker,1,0,'Order Slicing',slices.get('type','not_reqd'),['not_reqd','time_sliced'])
    slice_size=field(broker,2,0,'Lots Per Order',slices.get('lots_per_order',1))
    slice_delay=field(broker,3,0,'Wait In Seconds',slices.get('wait_in_seconds',1))
    ttk.Label(broker,text='Historical simulation only. Each slice uses the first LTP at or after its scheduled time.').grid(row=4,column=0,columnspan=4,sticky='w')
    range_fields={}
    for key,title in [('underlying_range_breakout','Underlying Range Breakout'),('leg_range_breakout','Legs Range Breakout')]:
        f=group(ranges,title)
        block=o.get(key,{})
        active=toggle(f,0,title,bool(block))
        until=field(f,1,0,'Range End Time',block.get('range_end_time','09:30:00'))
        margin=field(f,2,0,'Range Buffer',block.get('buffer',{}).get('value',0))
        if key.startswith('underlying'):
            option=field(f,3,0,'Entry At',block.get('entry_at','any'),['any','range_high','range_low'])
        else:option=toggle(f,3,'Opposite Side SL',block.get('opposite_side_sl',False))
        range_fields[key]=(active,until,margin,option)
    wt=group(extra,'Combined Wait & Trade Settings')
    combined_wait=field(wt,0,0,'Wait & Trade Value %',o.get('combined_wait_and_trade',{}).get('value',0))
    limits={}
    for side in ('ce','pe'):
        key='all_'+side+'_legs_pnl_cap'
        block=o.get(key,{})
        area=group(extra,'All '+side.upper()+' Legs Combined P&L (Rupees Only)')
        limits[key]={k:field(area,j,0,title,block.get(k,{}).get('value',0)) for j,(k,title) in enumerate([('max_profit','Max Profit'),('max_loss','Max Loss')])}
    cancel=toggle(other,0,'If One Side Activated, then Cancel Other Side',o.get('if_one_side_activated_cancel_other_side',False))
    pc=o.get('premium_comparison_monitoring',{})
    compare_active=toggle(other,1,'Premium Comparison Monitoring',pc.get('active',False))
    diff_pct=field(other,2,0,'Difference Percentage',pc.get('difference_percent',50))
    diff_points=field(other,2,2,'Min Points',pc.get('min_points',10))
    diff_seconds=field(other,3,0,'Min Hold for Seconds',pc.get('min_hold_seconds',5))
    diff_side=field(other,3,2,'Which Leg to SqOff',pc.get('leg_sq_off','high_premium'),['high_premium','low_premium'])
    lock=o.get('combined_target_lock_trail',{})
    lock_fields={k:field(target_page,j+1,0,title,lock.get(k,0)) for j,(k,title) in enumerate([('profit_reaches','If Profit Reaches'),('lock_at','Lock Minimum Profit At'),('increase_in_profit','For Every Increase In Profit By'),('trail_by','Trail Profit By')])}
    hold=field(risk,2,0,'SL Wait Seconds',o.get('combined_sl_wait_seconds',0))
    only_loss=toggle(risk,3,'On SL SqOff only Loss Making Legs',o.get('sqoff_only_loss_making_legs',False))
    combined_trail=o.get('combined_sl_trail',{})
    trail_step=field(risk,0,2,'For Every Increase In Profit By',combined_trail.get('trail_every',{}).get('value',0))
    trail_size=field(risk,1,2,'Trail SL By',combined_trail.get('trail_by',{}).get('value',0))
    monitors={}
    for title,items in [('Leg Target Monitoring',['leg_target']),('Leg Stoploss Monitoring',['leg_sl']),('Combined Target & SL Monitoring',['combined_target','combined_sl'])]:
        frame=group(monitoring,title)
        for j,k in enumerate(items):
            cfg=o.get(k+'_monitoring',{})
            monitors[k]=(field(frame,j*2,0,'SL' if k.endswith('sl') else 'Target',cfg.get('type','realtime'),['realtime','minute_close','interval']),field(frame,j*2+1,0,'Minutes / seconds',cfg.get('value',5)))
    rex=o.get('reexecute_settings',{})
    re=o.get('reentry_settings',{})
    delays=group(reentry,'Portfolio ReExecution')
    prevent=toggle(delays,0,'No ReEntry / ReExecute after Portfolio End Time',rex.get('no_reentry_after_end_time',True))
    rex_delay=field(delays,1,0,'Delay in Seconds',rex.get('execute_reexecute_portfolio_delay_seconds',0),width=9)
    safety=field(delays,2,0,'Safety Seconds',rex.get('portfolio_reexecution_safety_seconds',5),width=9)
    counts=group(reentry,'Portfolio ReExecute Counts')
    maximum=field(counts,0,0,'Max ReExecute Count',rex.get('portfolio_max_reexecute_count',20),width=8)
    caps={}
    for i,k in enumerate(('sl','target'),1):
        caps[k]=field(counts,i,0,'On'+k.upper()+' ReExecute Count',rex.get('portfolio_on_'+k+'_reexecute_count',0),width=8)
    rebox=group(reentry,'ReEntry Settings')
    mode_re=field(rebox,0,0,'ReEntry Monitoring',re.get('monitoring_type','realtime'),['realtime','interval','minute_close'],13)
    period=field(rebox,1,0,'Minutes / seconds',re.get('monitoring_minutes',0),width=10)
    delay_re=field(rebox,2,0,'Min Delay (Sec.)',re.get('min_delay_seconds',0),width=10)
    original=toggle(rebox,3,'ReEntry at Original Entry Price',re.get('at_original_leg_price',True))
    avoid_cost=toggle(rebox,4,'No ReEntry if Moved SL to Cost',re.get('no_reentry_if_moved_sl_to_cost',True))
    window=group(reentry,'ReEntry Window')
    monitor_from=field(window,0,0,'Start Time',re.get('monitor_start_time','09:15:10'),width=11)
    monitor_to=field(window,1,0,'End Time',re.get('monitor_end_time','15:25:00'),width=11)
    adjustment=field(window,2,0,'Trigger adjust %',re.get('limit_price_adjust',{}).get('value',0),width=11)
    order=field(window,3,0,'Order Type',re.get('order_type','limit'),['market','limit'],10)
    trigger=field(window,4,0,'ReEntry Trigger On',re.get('trigger_type','none'),['none','entry_price','sl_price'],10)
    buf=field(window,5,0,'Buffer',re.get('trigger_buffer',{}).get('value',0),width=10)
    buf_unit=field(window,5,2,'Unit','%' if re.get('trigger_buffer',{}).get('is_percent') else 'points',['%','points'],6)
    schedule=ttk.LabelFrame(timing,text='Timings',padding=12)
    schedule.pack(side='right',fill='y')
    start=field(schedule,0,0,'Start Time',o['start_time'])
    end=field(schedule,0,2,'SqOff Time',o['sqoff_time'])
    entry_end=field(schedule,1,2,'End Time',o.get('end_time','00:00:00'))
    dte=field(schedule,1,0,'DTE (blank for all)',','.join(map(str,o.get('dte_selection') or [])))
    weekdays=ttk.LabelFrame(schedule,text='Run On Days')
    weekdays.grid(row=2,column=0,columnspan=4,sticky='ew',pady=6)
    active_days={}
    for day in WEEKDAYS:
        active_days[day]=tk.BooleanVar(w,value=day in (o.get('run_on_days') or WEEKDAYS))
        ttk.Checkbutton(weekdays,text=day.title(),variable=active_days[day]).pack(side='left',padx=4)
    execution=ttk.Frame(timing)
    execution.pack(side='left',anchor='n')
    field(execution,0,0,'Strategy Tag','DEFAULT',['DEFAULT'])
    field(execution,0,2,'Legs Execution','Parallel',['Parallel'])
    field(execution,1,0,'Execution Mode','Start Time',['Start Time'])
    maxlots=field(execution,1,2,'Max Lots',o.get('max_lots',0))
    gap=field(execution,2,0,'Premium Gap',o.get('premium_gap',{}).get('value',0))
    gap_unit=field(execution,2,2,'Gap Unit','%' if o.get('premium_gap',{}).get('is_percent') else 'points',['points','%'])
    loss=field(risk,0,0,'Combined SL ₹',o.get('combined_sl_value',{}).get('value',0))
    profit=field(target_page,0,0,'Combined Target ₹',o.get('combined_target_value',{}).get('value',0))
    ttk.Checkbutton(risk,text='Move SL to Cost',variable=cost).grid(row=1,column=0,columnspan=2,pady=10)
    area=tk.Canvas(legs,height=104,background='white',highlightthickness=0)
    scroll=ttk.Scrollbar(legs,command=area.yview)
    scroll.pack(side='right',fill='y')
    area.configure(yscrollcommand=scroll.set)
    area.pack(fill='x')
    across=ttk.Scrollbar(legs,orient='horizontal',command=area.xview)
    across.pack(fill='x')
    area.configure(xscrollcommand=across.set)
    body=ttk.Frame(area)
    area.create_window(0,0,anchor='nw',window=body)
    body.bind('<Configure>',lambda _:area.configure(scrollregion=area.bbox('all')))
    labels=['B/S','CE/PE','Lots','Strike','Value','Wait & Trade %','SL Value','Unit','TGT Value','ReEntry','Start Time','SL Wait','Trail Every %','Trail By %','On Target','On Stoploss','Hedge Req','TGT Unit','Reach ₹','Lock ₹','Step ₹','Trail ₹']
    labels.append('Idle')
    labels.append('Target ReEntry')
    labels.append('Expiry')
    columns=[22,0,1,2,24,3,4,16,5,17,8,7,6,11,14,15,10,9,23,12,13,18,19,20,21]
    ttk.Label(body,text='ID').grid(row=0,column=0)
    for i,title in enumerate(labels):ttk.Label(body,text=title.replace(' ','\n',1),justify='center').grid(row=0,column=columns.index(i)+2,padx=3)
    lines=[]
    def remove(line):
        for child in line[1]:child.destroy()
        lines.remove(line)
        for i,item in enumerate(lines,1):item[1][-1].configure(text=str(i)+'.')
    def add(l):
        row=max([r[3] for r in lines]+[0])+1
        sel=l['strike_selection']
        sl=l.get('sl_value',{})
        defaults=[l['action'],l['instrument_type'],l['lots'],sel['method'],sel.get('fixed_strike',sel.get('atm_offset',0)),l.get('wait_and_trade',{}).get('value',0),sl.get('value',0),'%' if sl.get('is_percent',True) else 'points',l.get('target_value',{}).get('value',0),(l.get('on_sl') or [{}])[0].get('max_count',0),l.get('start_time','')]
        defaults.extend([l.get('sl_wait_seconds',0),l.get('sl_trail',{}).get('trail_every',{}).get('value',0),l.get('sl_trail',{}).get('trail_by',{}).get('value',0)])
        defaults.extend(['SqOff' if any(a.get('scope')=='current_portfolio' and a.get('action')=='sq_off' for a in l.get(k,[])) else 'None' for k in ['on_target','on_sl']])
        defaults.append('Yes' if l.get('is_dynamic_hedge_required') else 'No')
        if l.get('sl_type')=='absolute_premium':defaults[7]='absolute'
        defaults.append('absolute' if l.get('target_type')=='absolute_premium' else '%' if l.get('target_value',{}).get('is_percent',True) else 'points')
        defaults.extend(l.get('target_lock_trail',{}).get(k,0) for k in ['profit_reaches','lock_at','increase_in_profit','trail_by'])
        if sel['method']=='value_based':
            defaults[3:5]=['premium',sel['value_target']]
        choices={0:['sell','buy'],1:['ce','pe'],3:['relative','fixed','premium'],7:['%','points','absolute'],14:['None','SqOff'],15:['None','SqOff'],16:['Yes','No'],17:['%','points','absolute']}
        line=([],[],l,row)
        defaults.append('Yes' if l.get('is_idle') else 'No')
        defaults.append((l.get('on_target') or [{}])[0].get('max_count',0))
        choices[22]=['Yes','No']
        defaults.append(l.get('expiry_type',expiry.get()))
        choices[24]=EXPIRIES
        for i,x in enumerate(defaults):
            v=tk.StringVar(w,value=str(x))
            b=ttk.Combobox(body,textvariable=v,values=choices[i],width=9 if i==3 else 6,state='readonly') if i in choices else ttk.Entry(body,textvariable=v,width=11 if i==10 else 7)
            if i in (16,22):b=ttk.Checkbutton(body,variable=v,onvalue='Yes',offvalue='No')
            elif i==2:b=ttk.Spinbox(body,from_=1,to=10000,textvariable=v,width=4)
            elif i==24:b.configure(width=15)
            elif i in (0,1):
                b.configure(width=4 if i==0 else 3)
                def tint(*_,widget=b,var=v):
                    widget.configure(foreground='#c61919' if var.get() in ('sell','pe') else '#1452b4')
                v.trace_add('write',tint)
                tint()
            b.grid(row=row,column=columns.index(i)+2,padx=2,pady=4)
            line[0].append(v)
            line[1].append(b)
        b=tk.Button(body,text='✖',fg='#d41919',bg='white',relief='flat',width=2,command=lambda:remove(line))
        b.grid(row=row,column=1)
        line[1].append(b)
        ident=ttk.Label(body,text=str(len(lines)+1)+'.')
        ident.grid(row=row,column=0)
        line[1].append(ident)
        lines.append(line)
    for leg in o['legs']:add(leg)
    expiry.trace_add('write',lambda *_:[line[0][24].set(expiry.get()) for line in lines])
    def add_default():
        add(dict(action='sell',instrument_type='ce',lots=int(lots_default.get()),strike_selection=dict(method=strike_mode.get(),atm_offset=0)))
        area.update_idletasks()
        area.yview_moveto(1)
    def preset(*_):
        kind=strategy.get()
        if kind=='Custom':return
        if lines and not messagebox.askyesno('Predefined Strategies','Replace the legs in this editor?',parent=w):
            strategy.set('Custom')
            return
        for line in lines[:]:remove(line)
        for i in range(2):
            side=['ce','pe'][i]
            direction='sell' if kind.startswith('Short') else 'buy'
            offset=0
            if kind=='Short Strangle':offset=[1,-1][i]
            if kind.endswith('Spread'):
                side='ce' if kind.startswith('Bull') else 'pe'
                direction=['buy','sell'][i]
                offset=i if side=='ce' else -i
            add(dict(action=direction,instrument_type=side,lots=int(lots_default.get()),strike_selection=dict(method='relative',atm_offset=offset)))
    strategy.trace_add('write',preset)
    ttk.Button(top,text='+ Add Leg',command=add_default).pack(side='right')
    ttk.Label(legs,text='Relative strikes use signed steps from ATM. Set Idle to Yes to activate a later leg start and select its strike at that time.').pack(anchor='w')
    def save():
        try:
            a,b=time.fromisoformat(start.get()),time.fromisoformat(end.get())
            if not time(9,15)<=a<b<=time(15,30) or not lines or not name.get().strip():raise ValueError('Check portfolio name, legs and session times')
            adj=float(adjustment.get())
            if not -100<adj<=0:raise ValueError('Re-entry adjustment must be above −100 and at most zero')
            new=[]
            for vs,_,original_leg,_ in lines:
                action,side,lots,method,value,wait,sl,unit,target,count,when,delay,every,by,on_target,on_sl,required,tunit,reach,locked,step,trail,idle,target_count,leg_expiry=[v.get() for v in vs]
                wait=float(wait)
                if int(lots)<1 or int(count)<0 or not isfinite(wait) or wait<=-100:raise ValueError('Check lots, re-entry count and Wait %')
                if int(count) and (action=='buy' and adj or not number(sl)):raise ValueError('Re-entry requires a stop. Use zero adjustment for buy legs.')
                l=deepcopy(original_leg)
                l['is_idle']=idle=='Yes'
                if l['is_idle'] and not when:raise ValueError('Enter a start time for the idle leg')
                if int(delay)<0:raise ValueError('Negative SL delay')
                l['sl_wait_seconds']=int(delay)
                if bool(number(every))!=bool(number(by)) or (number(every) and not number(sl)):raise ValueError('Trailing needs a stop, step and amount')
                l.pop('sl_trail',None)
                if number(every):l['sl_trail']=dict(trail_every=dict(value=number(every),is_percent=True),trail_by=dict(value=number(by),is_percent=True))
                for k in ['on_sl','start_time','sl_value','target_value','sl_type','target_type']:l.pop(k,None)
                if method=='premium':
                    if not number(value):raise ValueError('Enter target premium')
                    sel=dict(method='value_based',value_type='nearest_premium',value_target=number(value),match_condition='any')
                else:sel=dict(method=method,**{('atm_offset' if method=='relative' else 'fixed_strike'):int(value)})
                if required=='Yes' and action!='sell':raise ValueError('Hedges require a sell leg')
                l.update(leg_sno=len(new)+1,action=action,instrument_type=side,lots=int(lots),expiry_type=leg_expiry,strike_selection=sel,wait_and_trade=dict(value=wait,is_percent=True),is_dynamic_hedge_required=required=='Yes')
                if when:
                    if not a<=time.fromisoformat(when)<b:raise ValueError('Leg time outside session')
                    l['start_time']=when
                if number(sl):l.update(sl_type='absolute_premium' if unit=='absolute' else 'premium',sl_value=dict(value=number(sl),is_percent=unit=='%'))
                else:l.pop('sl_trail',None)
                if number(target):l.update(target_type='absolute_premium' if tunit=='absolute' else 'premium',target_value=dict(value=number(target),is_percent=tunit=='%'))
                l.pop('target_lock_trail',None)
                if any(number(v) for v in (reach,locked,step,trail)):
                    if number(reach)<=number(locked) or bool(number(step))!=bool(number(trail)):raise ValueError('Check leg profit lock')
                    l['target_lock_trail']=dict(profit_reaches=number(reach),lock_at=number(locked),increase_in_profit=number(step),trail_by=number(trail))
                l.pop('on_target',None)
                if int(target_count)<0 or (int(target_count) and (on_target=='SqOff' or not number(target))):raise ValueError('Check target action and re-entry count')
                if int(target_count):l['on_target']=[dict(action='re_entry',max_count=int(target_count))]
                if int(count) and on_sl=='SqOff':raise ValueError('Choose either ReEntry or SqOff for a stop')
                if int(count):l['on_sl']=[dict(action='re_entry',max_count=int(count))]
                for k,val in [('on_target',on_target),('on_sl',on_sl)]:
                    if val=='SqOff':l[k]=[dict(scope='current_portfolio',action='sq_off')]
                new.append(l)
            case['new_portfolio_id']=name.get().strip()
            case['remarks']=remarks.get()
            o.update(exchange_symbol=symbol.get(),exchange='nfo' if symbol.get()=='NIFTY' else 'bfo',start_time=str(a),sqoff_time=str(b),legs=new,dte_selection=[0] if dte.get()=='0 DTE' else [],move_sl_to_cost=cost.get(),combined_sl_type='combined_loss' if number(loss.get()) else 'none',combined_sl_value=dict(value=number(loss.get())),combined_target_type='combined_profit' if number(profit.get()) else 'none',combined_target_value=dict(value=number(profit.get())),reentry_settings=dict(limit_price_adjust=dict(value=adj,is_percent=True)))
            o['dte_selection']=[int(n.strip()) for n in dte.get().split(',')] if dte.get().strip() else []
            if any(n<0 for n in o['dte_selection']):raise ValueError('DTE must be zero or positive')
            o['run_on_days']=[d for d,v in active_days.items() if v.get()]
            if not o['run_on_days']:raise ValueError('Select at least one weekday')
            for key,(active,until,margin,option) in range_fields.items():
                o.pop(key,None)
                if active.get():
                    t=time.fromisoformat(until.get())
                    if not a<t<b or t.second:raise ValueError('Use a whole minute within the session for range end')
                    option_key='entry_at' if key.startswith('underlying') else 'opposite_side_sl'
                    o[key]=dict(range_end_time=str(t),buffer=dict(value=number(margin.get())),**{option_key:option.get()})
            if sum(x[0].get() for x in range_fields.values())>1:raise ValueError('Simultaneous underlying and leg range monitoring is unverified. Choose one.')
            for key,values in limits.items():
                o.pop(key,None)
                if any(number(v.get()) for v in values.values()):
                    o[key]={k:dict(value=number(v.get())) for k,v in values.items()}
            protection={k:number(v.get()) for k,v in lock_fields.items()}
            o.pop('combined_target_lock_trail',None)
            if any(protection.values()):
                if protection['profit_reaches']<=protection['lock_at'] or bool(protection['increase_in_profit'])!=bool(protection['trail_by']):raise ValueError('Check profit protection thresholds')
                o['combined_target_lock_trail']=protection
            pct=float(combined_wait.get())
            if not isfinite(pct) or int(hold.get())<0:raise ValueError('Check Wait & Trade and SL delay')
            o.update(combined_wait_and_trade=dict(value=pct,is_percent=True),combined_sl_wait_seconds=int(hold.get()),sqoff_only_loss_making_legs=only_loss.get(),if_one_side_activated_cancel_other_side=cancel.get())
            if int(delay_re.get())<0:raise ValueError('Invalid re-entry delay')
            cutoff=time.fromisoformat(entry_end.get())
            if cutoff!=time() and not a<cutoff<=b:raise ValueError('End Time must follow Start Time and be within the session. Use 00:00:00 for no cutoff.')
            o['end_time']=str(cutoff)
            t0,t1=map(time.fromisoformat,(monitor_from.get(),monitor_to.get()))
            if t1!=time() and t0>=t1:raise ValueError('Check the ReEntry window')
            if mode_re.get()!='realtime' and int(period.get())<1:raise ValueError('Set a positive ReEntry monitoring interval')
            if adj and order.get()=='market':raise ValueError('Trigger adjustment requires limit mode')
            o['reentry_settings']={**re,**o['reentry_settings'],**dict(order_type=order.get(),monitor_start_time=str(t0),monitor_end_time=str(t1),min_delay_seconds=int(delay_re.get()),monitoring_type=mode_re.get(),monitoring_minutes=int(period.get()),at_original_leg_price=original.get(),no_reentry_if_moved_sl_to_cost=avoid_cost.get())}
            o['reentry_settings'].update(trigger_type=trigger.get(),trigger_buffer=dict(value=number(buf.get()),is_percent=buf_unit.get()=='%'))
            settings=dict(rex,no_reentry_after_end_time=prevent.get(),portfolio_max_reexecute_count=int(maximum.get()),portfolio_reexecution_safety_seconds=int(safety.get()),execute_reexecute_portfolio_delay_seconds=number(rex_delay.get()))
            if int(safety.get())<0 or int(maximum.get())<0:raise ValueError('Check ReExecution safety and maximum')
            for k,v in caps.items():
                o['combined_'+k+'_value']['is_percent']=False
                n=int(v.get())
                if not 0<=n<=int(maximum.get()):raise ValueError('Check ReExecute counts')
                settings['portfolio_on_'+k+'_reexecute_count']=n
                key='on_combined_'+k
                o.pop(key,None)
                if n:
                    if o['combined_'+k+'_type']=='none':raise ValueError('Set a corresponding combined SL or target for ReExecute')
                    if any(x[0].get() for x in range_fields.values()) or only_loss.get():raise ValueError('Range and partial stops are unsupported with portfolio ReExecute')
                    o[key]=[dict(action='re_execute')]
            o['reexecute_settings']=settings
            for k,(mode,interval) in monitors.items():
                o.pop(k+'_monitoring',None)
                if mode.get()!='realtime':
                    if int(interval.get())<=0:raise ValueError('Enter a positive monitoring interval')
                    o[k+'_monitoring']=dict(type=mode.get(),value=int(interval.get()))
            o.pop('combined_sl_trail',None)
            if number(trail_step.get()) or number(trail_size.get()):
                if min(number(trail_step.get()),number(trail_size.get()),number(loss.get()))<=0:raise ValueError('Enter loss, step and trail amounts')
                o['combined_sl_trail']=dict(trail_every=dict(value=number(trail_step.get())),trail_by=dict(value=number(trail_size.get())))
            o['underlying_type']=underlying.get().lower()
            if int(maxlots.get())<0 or (number(gap.get()) and len(new)<2):raise ValueError('Check max lots and premium gap')
            o['max_lots']=int(maxlots.get())
            o['premium_gap']=dict(value=number(gap.get()),is_percent=gap_unit.get()=='%')
            o.pop('dynamic_hedge_settings',None)
            if any(l['is_dynamic_hedge_required'] for l in new):
                if int(hedge_distance.get())<1:raise ValueError('Choose a positive hedge distance')
                o['dynamic_hedge_settings']=dict(hedge_type='fixed_distance',fixed_distance=int(hedge_distance.get()),sq_off_on=hedge_exit.get())
            o.pop('premium_comparison_monitoring',None)
            if compare_active.get():
                if int(diff_seconds.get())<0 or int(diff_points.get())<0:raise ValueError('Check premium comparison values')
                if {l['instrument_type'] for l in new}!={'ce','pe'}:raise ValueError('Premium comparison requires CE and PE')
                o['premium_comparison_monitoring']=dict(active=True,difference_percent=number(diff_pct.get()),min_points=int(diff_points.get()),min_hold_seconds=int(diff_seconds.get()),leg_sq_off=diff_side.get(),action='none')
            o['entry_order_type']=entry_order.get()
            o['exit_settings']=dict(exit_cfg,exit_order_type=exit_order.get(),slice_exit_orders=slice_exit.get())
            o.pop('order_slicing',None)
            if slice_type.get()!='not_reqd':
                from slicing import validate
                o['order_slicing']=dict(type=slice_type.get(),lots_per_order=int(slice_size.get()),wait_in_seconds=number(slice_delay.get()))
                validate(o)
            elif slice_exit.get():raise ValueError('Choose time_sliced under At Broker before slicing exits')
            commit(case)
            w.destroy()
        except Exception as exc:messagebox.showerror('Portfolio',str(exc),parent=w)
    bottom.columnconfigure(4,weight=1)
    tk.Button(bottom,text='✓  SAVE PORTFOLIO',command=save,bg='#404040',fg='white',pady=9,padx=12).grid(row=0,column=5,padx=8)
    ttk.Button(bottom,text='Cancel',command=w.destroy).grid(row=0,column=6)
    return w,save
