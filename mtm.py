"""Mark simulated fills at the last available LTP of each exchange second."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk,filedialog
import csv
from datafeed import load

def path(day,symbol,trades,feed=None):
    instruments,ticks=feed if feed is not None else load(day)
    contracts={(str(x.expiry),x.strike,x.instrument_type.lower()):x.instrument_token
               for x in instruments[instruments.name.eq(symbol)].itertuples()}
    increments={}
    for leg in trades:
        if leg.get('orders'):
            held=0
            sign=1 if leg['action']=='buy' else -1
            token=contracts[leg['expiry'],leg['strike'],leg['instrument_type']]
            orders=leg['orders']
            idx=0
            last=0
            for ts,price,*_ in ticks[token]:
                if ts<datetime.fromisoformat(orders[0]['time']):continue
                p=round(price*100)
                increments[ts]=increments.get(ts,0)+(p-last)*held
                last=p
                while idx<len(orders) and datetime.fromisoformat(orders[idx]['time'])==ts:
                    order=orders[idx]
                    qty=sign*order['quantity']*(1 if order['phase']=='entry' else -1)
                    increments[ts]+=(p-round(order['price']*100))*qty
                    held+=qty
                    idx+=1
                if idx==len(orders):break
            if held or idx!=len(orders):raise ValueError('Incomplete order history')
            continue
        entry=datetime.fromisoformat(leg['entry_time'])
        exit=datetime.fromisoformat(leg['exit_time'])
        token=contracts[leg['expiry'],leg['strike'],leg['instrument_type']]
        qty=leg['quantity']*(1 if leg['action']=='buy' else -1)
        prev=round(leg['entry_price']*100)
        increments.setdefault(entry,0)
        for ts,p,*_ in ticks[token]:
            if ts<entry:continue
            if ts>=exit:break
            current=round(p*100)
            increments[ts]=increments.get(ts,0)+(current-prev)*qty
            prev=current
        increments[exit]=increments.get(exit,0)+(round(leg['exit_price']*100)-prev)*qty
    total=peak=0
    series=[]
    for ts,amount in sorted(increments.items()):
        total+=amount
        peak=max(peak,total)
        series.append((str(ts.time()),total/100,(total-peak)/100))
    if total!=sum(round(x['pnl_gross']*100) for x in trades):
        raise ValueError('Terminal MTM differs from trade P&L')
    return series

def show(parent,name,symbol,history):
    from concurrent.futures import ProcessPoolExecutor
    from bisect import bisect_left
    w=tk.Toplevel(parent)
    w.title('AlgoLoop  |  MTM Analyser  |  '+name)
    w.geometry('980x520')
    top=ttk.Frame(w,padding=10)
    top.pack(fill='x')
    ds=ttk.Combobox(top,values=sorted(history),state='readonly',width=14)
    ds.current(0)
    ds.pack(side='left')
    summary=ttk.Label(top,text='Loading')
    summary.pack(side='left',padx=10)
    tooltip=ttk.Label(w,anchor='center')
    tooltip.pack(side='bottom',fill='x',pady=10)
    canvas=tk.Canvas(w,bg='white',highlightthickness=0)
    canvas.pack(fill='both',expand=True)
    data=[]
    def export():
        if not data:return
        f=filedialog.asksaveasfilename(parent=w,defaultextension='.csv',initialfile='MTM-'+ds.get()+'.csv')
        if f:
            with open(f,'w',newline='') as stream:
                wr=csv.writer(stream)
                wr.writerow(['Time IST','Gross INR','Drawdown INR'])
                wr.writerows(data)
    ttk.Button(top,text='Export CSV',command=export).pack(side='right')
    def seconds(t):
        h,m,s=map(int,t.split(':'))
        return 3600*h+60*m+s
    def draw(*_):
        canvas.delete('all')
        if not data:return
        width=max(50,canvas.winfo_width()-125)
        height=max(40,canvas.winfo_height()-80)
        lo=min(0,min(v for _,v,_ in data))
        hi=max(0,max(v for _,v,_ in data))
        first=seconds(data[0][0])
        span=max(1,seconds(data[-1][0])-first)
        def y(v):return 25+height*(hi-v)/(hi-lo or 1)
        xs=[85+width*(seconds(t)-first)/span for t,_,_ in data]
        for i in range(6):
            amount=lo+(hi-lo)*i/5
            canvas.create_line(85,y(amount),85+width,y(amount),fill='#dee6ec')
            canvas.create_text(76,y(amount),text=f'{amount:,.0f}',anchor='e')
            t=first+int(span*i/5)
            canvas.create_text(85+i*width/5,height+50,text=f'{t//3600:02}:{t//60%60:02}:{t%60:02}')
        canvas.create_line(85,y(0),85+width,y(0),fill='#718091')
        points=[(xs[i],y(v)) for i,(_,v,_) in enumerate(data)]
        canvas.create_line([points[0]]+points,fill='#137b91',width=1.5)
        def hover(e):
            if not data:return
            idx=min(bisect_left(xs,e.x),len(data)-1)
            if idx and abs(e.x-xs[idx-1])<abs(e.x-xs[idx]):idx-=1
            t,v,dd=data[idx]
            canvas.delete('cursor')
            canvas.create_line(xs[idx],25,xs[idx],height+25,fill='#81683c',tags='cursor')
            tooltip.configure(text=f'{t} IST      Gross ₹{v:,.2f}      Drawdown ₹{dd:,.2f}')
        canvas.bind('<Motion>',hover)
    def refresh(*_):
        day=ds.get()
        ds.configure(state='disabled')
        data.clear()
        draw()
        summary.configure(text='Reading local LTP updates…')
        tooltip.configure(text='')
        pool=ProcessPoolExecutor(1)
        pending=pool.submit(path,day,symbol,history[day])
        pool.shutdown(wait=False)
        def poll():
            if not pending.done():
                w.after(150,poll)
                return
            ds.configure(state='readonly')
            if pending.exception():
                summary.configure(text=str(pending.exception()))
                return
            data.extend(pending.result())
            values=[v for _,v,_ in data]
            summary.configure(text=f'Gross ₹{values[-1]:,.2f}     High ₹{max(values):,.2f}     Low ₹{min(values):,.2f}     Max drawdown ₹{min(x[2] for x in data):,.2f}')
            tooltip.configure(text='Move over the chart for the last mark of each recorded second. Gross before charges.')
            draw()
        poll()
    ds.bind('<<ComboboxSelected>>',refresh)
    canvas.bind('<Configure>',draw)
    refresh()
    return w
