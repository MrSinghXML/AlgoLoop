import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import json,csv,os,webbrowser
from datetime import date,datetime,timedelta
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from engine import load,replay,ROOT
from fast import jobs,run
from portfolio import editor

def batch(day,cases):
    ready=run(day,cases)
    return {c['new_portfolio_id']:ready[c['new_portfolio_id']] for c in cases}

def app():
    w=tk.Tk()
    w.title('AlgoLoop  -  Advanced Backtesting Platform  |  Multi-Leg')
    w.geometry('1450x830')
    w.state('zoomed')
    w.configure(bg='white')
    w.option_add('*Font','{Segoe UI} 9')
    style=ttk.Style()
    style.theme_use('clam')
    style.configure('Treeview',background='white',fieldbackground='white',rowheight=32,borderwidth=0,font=('Segoe UI',9))
    style.configure('Treeview.Heading',background='white',foreground='#414141',padding=(3,10),borderwidth=0,font=('Segoe UI',9))
    style.map('Treeview',background=[('selected','#d7ebfb')],foreground=[('selected','#172b40')])
    style.configure('TNotebook',background='#414141',borderwidth=0,tabmargins=(15,0,0,0))
    style.configure('TNotebook.Tab',padding=(20,15),font=('Segoe UI',10),borderwidth=0)
    style.map('TNotebook.Tab',padding=[('selected',(20,15)),('!selected',(20,15))],expand=[('selected',(0,0,0,0))])
    style.map('TNotebook.Tab',background=[('selected','#505050'),('!selected','#414141')],foreground=[('selected','white'),('!selected','#c9c9c9')])
    def strip(parent,bg='white',**kwargs):
        f=tk.Frame(parent,bg=bg)
        f.pack(fill='x',**kwargs)
        return f
    def label(f,t,**kw):
        l=tk.Label(f,text=t,bg=f['bg'],**kw)
        l.pack(side='left',padx=6)
        return l
    def button(f,t,fn,color='#404040',side='left',fg='white'):
        b=tk.Button(f,text=t,command=fn,bg=color,fg=fg,relief='flat',bd=0,padx=11,pady=7,cursor='hand2',activebackground='#d2eafa')
        b.pack(side=side,padx=4,pady=4)
        return b
    title=strip(w,'#202020')
    label(title,'  ◉  AlgoLoop',fg='#75d4fa',font=('Segoe UI',16,'bold'),pady=5)
    label(title,' -  Advanced Backtesting Platform',fg='white',font=('Georgia',12,'bold'))
    tabs=ttk.Notebook(w)
    tabs.pack(fill='both',expand=True)
    def table(f,cols,widths=(),scroll=False):
        g=ttk.Treeview(f,columns=cols,show='headings',selectmode='browse')
        for i,c in enumerate(cols):
            g.heading(c,text=c,command=lambda key=c:sort(g,key))
            g.column(c,width=widths[i] if i<len(widths) else 118,minwidth=52,anchor='center',stretch=not scroll)
        if scroll:
            h=ttk.Scrollbar(f,orient='horizontal',command=g.xview)
            h.pack(side='bottom',fill='x')
            g.configure(xscrollcommand=h.set)
        v=ttk.Scrollbar(f,command=g.yview)
        v.pack(side='right',fill='y')
        g.configure(yscrollcommand=v.set)
        g.pack(fill='both',expand=True)
        return g
    def sort(g,key):
        ids=g.get_children()
        ordered=sorted(ids,key=lambda i:g.set(i,key))
        if list(ids)==ordered:ordered.reverse()
        for n,i in enumerate(ordered):g.move(i,'',n)
    def page(t):
        f=tk.Frame(tabs,bg='white')
        tabs.add(f,text=t)
        return f
    multi=page('MULTI-LEG')
    group=strip(multi,'#f7f7f7')
    label(group,'Group by',fg='#444444',pady=8)
    mode=ttk.Combobox(group,values=['None','Symbol','Status','Expiry'],state='readonly',width=14)
    mode.current(0)
    mode.pack(side='left')
    label(group,'Filter')
    query=tk.StringVar()
    ttk.Entry(group,textvariable=query,width=32).pack(side='left')
    grid=table(multi,['Enabled','Status','Portfolio Name','Symbol','Execute / SqOff','Edit','Make Copy','Clone','Delete','Mark As Completed','Reset','PayOff','Chart','ReExecute','Part Entry / Exit','PNL','Current Value','Start','SqOff','Expiry'],[80,110,270,96,135,70,100,76,75,165,70,75,70,100,135,100,120,94,94,110],True)
    settings=table(page('USER SETTINGS'),['Property','Value'])
    for k,v in [('Data','D:/TICK_DATA'),('Time zone','IST'),('Price','LTP'),('Mode','Historical backtest'),('Costs','Gross before fees')]:settings.insert('','end',values=(k,v))
    strategies=table(page('STRATEGIES'),['Portfolio','Leg','Option','Side','Strike','Lots','Wait %','Stop','Target','Re-entry'],[280])
    positions=table(page('POSITIONS'),['Portfolio','Date','Leg','Strike','Qty','Side','Entry','Exit','Gross INR'],[240,115,65,80,68,70,175,175,110])
    orders=table(page('ORDER BOOK'),['Portfolio','Date','Time','Leg','Strike','Action','Qty','Price','Reason'],[250])
    results=table(page('BACKTEST RESULTS'),['Date','Portfolio','Status','Trades','Gross INR','Spot','Expiry','Details'],[120,265,100,80,100,90,120,220])
    tools=strip(w)
    bar=strip(w,'#fafafa')
    menu=strip(w)
    bottom=tk.Frame(w,height=180,bg='white')
    bottom.pack(fill='x')
    bottom.pack_propagate(False)
    logs=table(bottom,['Timestamp','Log Type','User','Strategy','Portfolio','Message'],[125,110,80,90,245,620])
    def log(msg,typ='MESSAGE',name=''):
        row=logs.insert('','end',values=(datetime.now().strftime('%H:%M:%S.%f')[:-3],typ,'Local','DEFAULT',name,msg))
        logs.see(row)
    def clear(g):g.delete(*g.get_children())
    def export(g):
        path=filedialog.asksaveasfilename(defaultextension='.csv')
        if path:
            with open(path,'w',newline='',encoding='utf-8-sig') as f:
                out=csv.writer(f)
                out.writerow(g['columns'])
                out.writerows(g.item(i,'values') for i in g.get_children())
    def current():return [grid,settings,strategies,positions,orders,results][tabs.index('current')]
    storage=ROOT/'workspace.json'
    from fast import probes as test_portfolios
    probes=test_portfolios()
    cases=jobs()+probes
    if storage.exists():cases=json.loads(storage.read_text())
    elif (ROOT/'personal.json').exists():cases.extend(json.loads((ROOT/'personal.json').read_text()))
    enabled=set()
    completed=set()
    pnl={}
    history={}
    fill_history={}
    def payoff(n):
        import payoff as plot
        try:plot.show(w,n,fill_history.get(n))
        except ValueError as e:log(str(e),'WARNING',n)
    def name(c):return c['new_portfolio_id']
    def refresh(select=None):
        old=grid.selection()
        clear(grid)
        clear(strategies)
        for i,c in enumerate(cases):
            o=c['overrides']
            n=name(c)
            status='Completed' if n in completed else 'Enabled' if n in enabled else 'Disabled'
            if query.get().lower() in (n+' '+o['exchange_symbol']).lower():
                grid.insert('','end',iid=str(i),values=('☑' if n in enabled else '☐',status,n,o['exchange_symbol'],'▶','✎','⧉','+','×','✓','↻','PayOff','▥','▶','—',pnl.get(n,'—'),'—',o['start_time'],o['sqoff_time'],o['legs'][0]['expiry_type']))
            for j,l in enumerate(o['legs']):
                s=l['strike_selection']
                strategies.insert('','end',values=(n,j+1,l['instrument_type'],l['action'],s.get('fixed_strike',s.get('atm_offset')),l['lots'],l.get('wait_and_trade',{}).get('value',0),l.get('sl_value',{}).get('value','—'),l.get('target_value',{}).get('value','—'),bool(l.get('on_sl'))))
        if mode.get()!='None':sort(grid,mode.get())
        key=str(select) if select is not None else old[0] if old else ''
        if grid.get_children():
            if not grid.exists(key):key=grid.get_children()[0]
            grid.selection_set(key)
            grid.see(key)
    query.trace_add('write',lambda *_:refresh())
    mode.bind('<<ComboboxSelected>>',lambda _:refresh())
    refresh()
    def persist():
        tmp=storage.with_suffix('.tmp')
        tmp.write_text(json.dumps(cases,indent=2))
        tmp.replace(storage)
    def edit(i=None,duplicate=False,source=None):
        c=deepcopy(source or (cases[i] if i is not None else jobs()[0]))
        if duplicate or i is None:
            if source is None:c['new_portfolio_id']=name(c)+'_COPY' if duplicate else 'New Portfolio'
            i=None
        def commit(item):
            if any(name(v).casefold()==name(item).casefold() for j,v in enumerate(cases) if i!=j):raise ValueError('Choose a unique portfolio name')
            if i is None:cases.append(item)
            else:
                reset(name(cases[i]))
                cases[i]=item
            persist()
            query.set('')
            refresh(len(cases)-1 if i is None else i)
            tabs.select(0)
            log('Portfolio saved',name=name(item))
        return editor(w,c,commit)
    def reset(n):
        enabled.discard(n)
        completed.discard(n)
        pnl.pop(n,None)
        history.pop(n,None)
        fill_history.pop(n,None)
    def chart(n):
        vals=history.get(n,[])
        if not vals:return log('Run this portfolio first','WARNING',n)
        win=tk.Toplevel(w)
        win.title(n+'  |  Cumulative gross PNL')
        canvas=tk.Canvas(win,width=750,height=340,bg='white')
        canvas.pack()
        line=[0]
        for _,x in vals:line.append(line[-1]+x)
        points=[(55+i*630/len(vals),280-225*(x-min(line))/(max(line)-min(line) or 1)) for i,x in enumerate(line)]
        canvas.create_line(points,fill='#137c88',width=3)
        for i,(x,y) in enumerate(points):
            canvas.create_text(x,y-15,text=f'{line[i]:,.2f}')
            if i:canvas.create_text(x,310,text=vals[i-1][0])
    def click(e):
        row=grid.identify_row(e.y)
        if not row or grid.identify_region(e.x,e.y)!='cell':return
        i=int(row)
        col=int(grid.identify_column(e.x)[1:])
        n=name(cases[i])
        grid.selection_set(row)
        if col==1:
            enabled.symmetric_difference_update([n])
            completed.discard(n)
        elif col in [5,14]:execute([cases[i]])
        elif col==6:edit(i)
        elif col in [7,8]:edit(i,True)
        elif col==9:
            if messagebox.askyesno('Delete portfolio','Remove '+n+' from this local workspace?'):
                reset(n)
                cases.pop(i)
                persist()
        elif col==10:
            completed.add(n)
            enabled.discard(n)
        elif col==11:reset(n)
        elif col==12:payoff(n)
        elif col==13:chart(n)
        elif col in [15,17]:log('This control is unavailable in historical replay','WARNING',n)
        else:return
        refresh(i)
    grid.bind('<ButtonRelease-1>',click)
    def save_config():
        if not grid.selection():return
        path=filedialog.asksaveasfilename(defaultextension='.json')
        if path:
            with open(path,'w') as f:json.dump(cases[int(grid.selection()[0])],f,indent=2)
    def import_config():
        path=filedialog.askopenfilename(filetypes=[('AlgoLoop portfolio','*.json')])
        if path:
            try:
                with open(path) as f:c=json.load(f)
                edit(source=c)
            except Exception as e:messagebox.showerror('Import',str(e))
    button(tools,'＋ Add Portfolio  ▾',edit,'#277c31')
    options=tk.Menu(w,tearoff=False)
    def verification():
        dialog=tk.Toplevel(w)
        dialog.title('AlgoLoop   •   Multi-Leg comparison   •   October and December 2026')
        dialog.geometry('1200x650')
        with (ROOT/'multi-comparison.csv').open(newline='') as f:
            records=list(csv.DictReader(f))
        with (ROOT/'additional-comparison.csv').open(newline='') as f:
            records.extend(csv.DictReader(f))
        controls=strip(dialog,'#414141')
        label(controls,'Multi-Leg    /    AlgoLoop vs mtQuant    •    Gross INR',fg='white',pady=10)
        search=tk.StringVar(dialog)
        ttk.Entry(controls,textvariable=search,width=30).pack(side='left',padx=10)
        detail=tk.Text(dialog,height=7,wrap='word',padx=10,pady=10)
        detail.pack(side='bottom',fill='x')
        g=table(dialog,['Portfolio','Date','Result','AlgoLoop','mtQuant','Local status'],[340,135,150,130,130,145])
        def fill(*_):
            clear(g)
            for i,r in enumerate(records):
                if search.get().lower() in ' '.join(r.values()).lower():
                    g.insert('','end',iid=str(i),values=list(r.values())[:6])
        def describe(_):
            if not g.selection():return
            r=records[int(g.selection()[0])]
            detail.delete('1.0','end')
            detail.insert('end',r['Portfolio']+'   '+r['Date']+'\n'+(r['Differences'].replace(' | ','\n') or r['Status']))
            if r.get('Reference fills absent from local ticks'):
                detail.insert('end','\nReference fills absent from local ticks\n'+r['Reference fills absent from local ticks'].replace(' | ','\n'))
        g.bind('<<TreeviewSelect>>',describe)
        search.trace_add('write',fill)
        fill()
    options.add_command(label='Multi-Leg comparison',command=verification)
    options.add_command(label='Load Multi-Leg test cases',command=lambda:(cases.extend([c for c in probes if name(c) not in {name(x) for x in cases}]),refresh()))
    options.add_command(label='Export portfolio JSON',command=save_config)
    options.add_command(label='Comparison report',command=lambda:webbrowser.open((ROOT/'multi-audit.html').as_uri()))
    options.add_command(label='Exit behavior comparison (CSV)',command=lambda:os.startfile(ROOT/'exit-policy.csv'))
    options.add_command(label='Enable visible portfolios',command=lambda:(enabled.update(name(cases[int(i)]) for i in grid.get_children()),completed.clear(),refresh()))
    options.add_command(label='Disable all',command=lambda:(enabled.clear(),refresh()))
    button(tools,'ⓘ  Options    ▾',lambda:options.tk_popup(w.winfo_pointerx(),w.winfo_pointery()))
    button(tools,'Portfolio',lambda:tabs.select(0),'#278ed6')
    button(tools,'Re-Paint',refresh)
    label(tools,'Greeks, Multiply by Lots',fg='#777777')
    ttk.Checkbutton(tools,state='disabled').pack(side='left')
    label(tools,'Portfolio Auto-Enable Time',fg='#777777')
    ttk.Entry(tools,state='disabled',width=10).pack(side='left')
    button(tools,'Import',import_config,side='right')
    button(tools,'Export',lambda:export(current()),side='right')
    ttk.Checkbutton(bar,text='Add Dynamic\nSlippage',state='disabled').pack(side='left',padx=8)
    def field(title,default,choices=None,width=13):
        f=tk.Frame(bar,bg=bar['bg'])
        f.pack(side='left',padx=6,pady=4)
        tk.Label(f,text=title,bg=bar['bg'],fg='#343434').pack(anchor='w')
        v=tk.StringVar(w,value=default)
        f.value=v
        b=ttk.Combobox(f,values=choices,state='readonly',textvariable=v,width=width) if choices else ttk.Entry(f,textvariable=v,width=width)
        b.pack()
        return v
    field('Test Mode','Backtest',['Backtest'])
    field('Freak Protect','Off',['Off'],8)
    start=field('From Date','08-Dec-2026')
    end=field('To Date','10-Dec-2026')
    days=field('Run On Days','Monday–Friday',['Monday–Friday','All days','Monday','Tuesday','Wednesday','Thursday','Friday'],16)
    workers=field('Workers','2',[1,2,3,4],6)
    policy=field('Exit behavior','Configured',['Configured','MCP observed'],14)
    button(bar,'Settings   ▾',lambda:tabs.select(1),side='right')
    def analyse():
        import mtm
        if not grid.selection():return log('Select a portfolio first','WARNING')
        case=cases[int(grid.selection()[0])]
        n=name(case)
        if not fill_history.get(n):return log('Run the selected portfolio first','WARNING',n)
        return mtm.show(w,n,case['overrides']['exchange_symbol'],fill_history[n])
    trading=tk.Menu(w,tearoff=False)
    for item in ['CSV / Excel Import','Options Quick Trade Panel','Options Strategies Payoff',
                 'Options Portfolio Execution','Show Quick Positions Window','Square Off All Logged-In Users',
                 'MTM Analyser','Refresh Masters','Conditional Builder using Indicators',
                 'Bulk Portfolio Creation CSV','Local AI Assistant']:
        callback={'Options Portfolio Execution':edit,'Show Quick Positions Window':lambda:tabs.select(3),'Options Strategies Payoff':lambda:payoff(name(cases[int(grid.selection()[0])])) if grid.selection() else None}.get(item)
        if item=='MTM Analyser':callback=analyse
        trading.add_command(label=item,state='normal' if callback else 'disabled',command=callback)
    button(bar,'Options Trading   ▾',lambda:trading.tk_popup(w.winfo_pointerx(),w.winfo_pointery()),side='right')
    def clip():
        w.clipboard_clear()
        w.clipboard_append('\n'.join('\t'.join(map(str,logs.item(i,'values'))) for i in (logs.selection() or logs.get_children())))
    button(menu,'All Logs',lambda:logs.yview_moveto(0),'white',fg='#202020')
    button(menu,'Clear Logs',lambda:clear(logs),'white',fg='#202020')
    button(menu,'Copy Selected / All',clip,'white',fg='#202020')
    button(menu,'Export',lambda:export(logs),'white',fg='#202020')
    summary=label(menu,'Ready   •   Historical LTP   •   Gross INR',fg='#155283')
    def execute(chosen=None):
        if str(play['state'])=='disabled':return
        try:
            if chosen is None:chosen=[c for c in cases if name(c) in enabled and name(c) not in completed]
            if not chosen and grid.selection():chosen=[cases[int(grid.selection()[0])]]
            if not chosen:raise ValueError('Select a portfolio')
            chosen=deepcopy(chosen)
            for c in chosen:
                c['overrides']['replay_policy']='observed_mcp_122' if policy.get()=='MCP observed' else 'configured'
            if policy.get()=='MCP observed':
                log('Experimental replay. Legs exit independently and standalone leg profit locks are inactive.','WARNING')
            def parse(s):
                try:return date.fromisoformat(s)
                except ValueError:return datetime.strptime(s,'%d-%b-%Y').date()
            a,b=parse(start.get()),parse(end.get())
            interval=[a+timedelta(days=i) for i in range((b-a).days+1)]
            dates=[str(d) for d in interval if days.get() in ('All days',d.strftime('%A')) or days.get()=='Monday–Friday' and d.weekday()<5]
            if not dates:raise ValueError('No days selected')
        except Exception as e:return messagebox.showerror('Backtest',str(e))
        for g in [results,orders,positions]:clear(g)
        tabs.select(5)
        play.configure(state='disabled')
        grid.unbind('<ButtonRelease-1>')
        log(f'Running {len(chosen)} portfolios on {len(dates)} dates')
        pool=ProcessPoolExecutor(max_workers=int(workers.get()))
        tasks={d:pool.submit(batch,d,chosen) for d in dates}
        for c in chosen:
            history[name(c)]=[]
            fill_history[name(c)]={}
            pnl.pop(name(c),None)
        def poll():
            done=sum(t.done() for t in tasks.values())
            summary.configure(text=f'{done} / {len(tasks)} dates processed')
            if done<len(tasks):
                w.after(120,poll)
                return
            pool.shutdown()
            for day,t in tasks.items():
                if t.exception():
                    log(str(t.exception()),'ERROR',day)
                    for c in chosen:results.insert('','end',values=(day,name(c),'Error','','','','',str(t.exception())))
                    continue
                for n,r in t.result().items():
                    audit=r['audit']
                    trades=r['trades']
                    amount=sum(x['pnl_gross'] for x in trades)
                    valid=audit['status']=='ok'
                    if valid:
                        if trades:fill_history[n][day]=trades
                        history[n].append((day,amount))
                        pnl[n]=sum(x for _,x in history[n])
                    elif audit['status']!='filtered':log(day+' '+str(audit.get('contract','')),'WARNING',n)
                    results.insert('','end',values=(day,n,audit['status'],len(trades),amount if valid else '—',audit.get('spot',''),audit.get('expiry',''),audit.get('contract','')))
                    for x in trades:
                        positions.insert('','end',values=[n]+[x[k] for k in ['date','instrument_type','strike','quantity','action','entry_time','exit_time','pnl_gross']])
                        for order in x.get('orders',[]):
                            side=x['action'] if order['phase']=='entry' else ('sell' if x['action']=='buy' else 'buy')
                            orders.insert('','end',values=(n,day,order['time'][11:],x['instrument_type'],x['strike'],side,order['quantity'],order['price'],order['phase']+' slice'))
                        if x.get('orders'):continue
                        for phase in ['entry','exit']:
                            side=x['action'] if phase=='entry' else ('sell' if x['action']=='buy' else 'buy')
                            orders.insert('','end',values=(n,day,x[phase+'_time'][11:],x['instrument_type'],x['strike'],side,x['quantity'],x[phase+'_price'],phase if phase=='entry' else x['exit_reason']))
            refresh()
            grid.bind('<ButtonRelease-1>',click)
            play.configure(state='normal')
            summary.configure(text=f'{len(positions.get_children())} closed trades   •   Gross INR   •   Check logs for data gaps')
            log('Backtest finished')
        poll()
    play=button(bar,'▶  Run Backtest',execute,'#277c31')
    log('Historical backtest ready. Check portfolios or select a row. Dates use IST.')
    if os.getenv('ALGOLOOP_SMOKE'):
        idx=trading.index('Conditional Builder using Indicators')
        assert trading.entrycget(idx,'state')=='disabled' and not trading.entrycget(idx,'command')
        def verify():
            if str(play['state'])=='disabled':
                w.after(150,verify)
                return
            assert len(positions.get_children())==12 and len(orders.get_children())==24
            payoff(name(cases[0]))
            chart(name(cases[0]))
            grid.selection_set('0')
            chart_window=analyse()
            def chart_test():
                texts=[x.cget('text') for f in chart_window.winfo_children() for x in f.winfo_children() if isinstance(x,ttk.Label)]
                if any('Reading local' in t for t in texts):
                    w.after(150,chart_test)
                    return
                try:
                    assert any('Max drawdown' in t for t in texts),texts
                    print('Tested results, orders, positions, payoff, chart and MTM Analyser',flush=True)
                finally:w.destroy()
            w.after(150,chart_test)
        def test():
            dlg,_=edit(0)
            dlg.update()
            print('Run button width',play.winfo_width(),'px',flush=True)
            for tab in dlg.winfo_children():
                if isinstance(tab,ttk.Notebook):
                    for frame in tab.winfo_children():
                        if frame.winfo_reqwidth()>tab.winfo_width() or frame.winfo_reqheight()>tab.winfo_height()-38:
                            print('Check fit',tab.tab(frame,'text'),frame.winfo_reqwidth(),frame.winfo_reqheight(),tab.winfo_width(),tab.winfo_height()-38,flush=True)
            dlg.destroy()
            verification()
            execute(cases[:2])
            w.after(300,verify)
        w.after(100,test)
    w.mainloop()

if __name__=='__main__':app()
