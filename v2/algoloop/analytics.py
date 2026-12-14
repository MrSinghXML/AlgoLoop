from statistics import mean,stdev
from math import sqrt,log,exp
from .models import Metrics

def metrics(c,trades,daily):
    if any(d.status=='incomplete' for d in daily):return None
    net=[x.net_paise for x in trades]
    gain=sum(x for x in net if x>0)
    loss=-sum(x for x in net if x<0)
    wins=losses=up=down=0
    for x in net:
        up=up+1 if x>0 else 0
        down=down+1 if x<0 else 0
        wins=max(wins,up)
        losses=max(losses,down)
    value=peak=c.capital_paise
    dd=0
    frac=0.
    returns=[]
    valid=True
    for d in daily:
        if d.status=='filtered':continue
        if value>0:returns.append(d.net_paise/value)
        value+=d.net_paise
        valid=valid and value>0
        peak=max(peak,value)
        dd=max(dd,peak-value)
        frac=max(frac,(peak-value)/peak)
    calmar=sharpe=sortino=None
    if valid and len(returns)>1:
        ann=log(value/c.capital_paise)*252/len(returns)
        if frac and ann<650:calmar=(exp(ann)-1)/frac
        sd=stdev(returns)
        downside=sqrt(mean(min(0.,r)**2 for r in returns))
        if sd:sharpe=sqrt(252)*mean(returns)/sd
        if downside:sortino=sqrt(252)*mean(returns)/downside
    return Metrics(net_paise=sum(net),win_rate_pct=100*sum(v>0 for v in net)/len(net) if net else None,
        profit_factor=gain/loss if loss else None,expectancy_paise=mean(net) if net else None,
        max_drawdown_paise=dd,max_drawdown_pct=frac*100,calmar=calmar,sharpe=sharpe,sortino=sortino,max_wins=wins,max_losses=losses)
