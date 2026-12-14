"""Expiry profile for positions open at the first complete entry."""
from tkinter import Toplevel, Canvas, Label
def profile(fills):
    if not fills: raise ValueError('Run a portfolio with at least one fill first')
    first={}
    for f in sorted(fills,key=lambda x:x['entry_time']):
        first.setdefault((f['instrument_type'],f['strike'],f['action']),f)
    stamp=max(x['entry_time'] for x in first.values())
    open_legs=[x for x in fills if x['entry_time']<=stamp<=x['exit_time']]
    if len({x['expiry'] for x in open_legs})!=1:raise ValueError('Select positions sharing one expiry')
    def payoff(price):
        total=0
        for x in open_legs:
            intrinsic=max(0,(price-x['strike'])*(1 if x['instrument_type']=='ce' else -1))
            total+=(intrinsic-x['entry_price'])*x['quantity']*(1 if x['action']=='buy' else -1)
        return round(total,2)
    strikes=sorted({x['strike'] for x in open_legs})
    width=max(100,3*sum(x['entry_price'] for x in open_legs))
    knots=[max(0,strikes[0]-width)]+strikes+[strikes[-1]+width]
    return stamp,open_legs,[(x,payoff(x)) for x in knots],payoff

def show(parent,name,days):
    if not days:raise ValueError('Backtest this portfolio before opening its payoff')
    day=max(days)
    stamp,legs,points,fn=profile(days[day])
    win=Toplevel(parent)
    win.title('AlgoLoop   |   Options Strategies Payoff')
    Label(win,text='  '+name+'     •     '+stamp+' IST     •     Expiry '+legs[0]['expiry'],font=('Segoe UI',12,'bold'),bg='#222222',fg='white',pady=12,anchor='w').pack(fill='x')
    canvas=Canvas(win,width=920,height=422,bg='white',highlightthickness=0)
    canvas.pack()
    left,right=points[0][0],points[-1][0]
    low,high=min([y for _,y in points]+[-1]),max([y for _,y in points]+[1])
    def px(x):return 92+790*(x-left)/(right-left)
    def py(y):return 360-320*(y-low)/(high-low)
    for i in range(6):
        y=low+i*(high-low)/5
        canvas.create_line(92,py(y),882,py(y),fill='#e5e9ed')
        canvas.create_text(84,py(y),text=f'{y:,.0f}',anchor='e')
    canvas.create_line(92,py(0),882,py(0),fill='#667786',dash=(5,3))
    for (a,b),(c,d) in zip(points,points[1:]):
        segment=[(a,b),(c,d)]
        if b*d<0:
            zero=a-b*(c-a)/(d-b)
            segment.insert(1,(zero,0))
            canvas.create_text(px(zero),py(0)-13,text=f'{zero:.2f}',fill='#253e56')
        for (u,v),(x,y) in zip(segment,segment[1:]):
            canvas.create_line(px(u),py(v),px(x),py(y),width=3,fill='#128562' if v+y>=0 else '#c94f46')
    for x,y in points:canvas.create_text(px(x),383,text=f'{x:,.0f}')
    readout=Label(win,text='Move over chart for expiry P&L in INR. Open legs only, before charges.',pady=8)
    readout.pack()
    def hover(e):
        x=left+max(0,min(1,(e.x-92)/790))*(right-left)
        canvas.delete('cursor')
        canvas.create_line(px(x),30,px(x),360,fill='#778899',tags='cursor')
        readout.config(text=f'Underlying {x:,.2f}      Gross expiry P&L ₹{fn(x):,.2f}      {len(legs)} open legs')
    canvas.bind('<Motion>',hover)
