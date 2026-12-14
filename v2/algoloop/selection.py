from math import exp,log,sqrt,erf
from .data import Gap

def cdf(x):return (1+erf(x/sqrt(2)))/2

def delta(s,k,t,r,q,p,call):
    if min(s,k,t,p)<=0:return None
    a,b=s*exp(-q*t),k*exp(-r*t)
    if not max(0,a-b if call else b-a)<p<(a if call else b):return None
    def option(vol):
        v=vol*sqrt(t)
        d=log(a/b)/v+v/2
        return (a*cdf(d)-b*cdf(d-v) if call else b*cdf(v-d)-a*cdf(-d)),cdf(d if call else -d)*exp(-q*t)
    lo,hi=1e-7,10.
    if not option(lo)[0]<=p<=option(hi)[0]:return None
    for _ in range(55):
        v=(lo+hi)/2
        if option(v)[0]<p:lo=v
        else:hi=v
    return option((lo+hi)/2)[1]

def minute(t):return t.hour*60+t.minute

def trigger(c,chain,spot):
    start,end=minute(c.entry)-1,minute(c.square_off)-1
    if not c.signal:return start
    s=c.signal
    for m in range(start,end):
        n=s.period+(s.series=='rsi')
        if m-n+1<555:continue
        vals=[chain.price(spot,j) for j in range(m-n+1,m+1)]
        if not min(vals):raise Gap(f'Missing signal observation at minute {m}')
        x=sum(vals)/n/100
        if s.series=='rsi':
            diffs=[b-a for a,b in zip(vals,vals[1:])]
            up=sum(max(0,d) for d in diffs)
            den=sum(abs(d) for d in diffs)
            x=100*up/den if den else 50
        if (x>s.threshold if s.op=='gt' else x<s.threshold):return m
    return None

def expiry(chain,rows,mode,default=None):
    if mode.endswith('weekly') and not chain.weekly:raise Gap('No weekly series certified for this symbol')
    exps=sorted({r[2] for r in rows if r[1] in ('CE','PE') and r[2]>=chain.day and (not mode.endswith('monthly') or r[4])})
    if mode=='default':
        if default not in exps:raise Gap('Default expiry unavailable')
        return default
    i=mode.count('next_')
    if i>=len(exps):raise Gap('Expiry unavailable')
    return exps[i]

def choose(c,chain,spot,m):
    if c.default_expiry and chain.day>c.default_expiry and any(l.expiry=='default' for l in c.legs):return []
    rows=[r for r in chain.rows.values() if r[7]<=m<=r[8]]
    s=chain.price(spot,m)
    if not s:raise Gap(f'Missing spot at {m}')
    first=expiry(chain,rows,c.legs[0].expiry,c.default_expiry)
    if c.dte and (first-chain.day).days not in c.dte:return []
    selected=[]
    for leg in c.legs:
        ex=expiry(chain,rows,leg.expiry,c.default_expiry)
        table={(r[3],r[1]):r[0] for r in rows if r[2]==ex and r[1] in ('CE','PE')}
        step=round((c.strike_step or 0)*100)
        strikes=sorted(k for k,right in table if right==leg.right and (not step or k%step==0))
        if not strikes:raise Gap('Empty contract ladder')
        tau=((ex-chain.day).days+(930-m-1)/1440)/365
        rate=c.rate_bps/10000
        def nearest(x):return int((x+step/2)//step)*step if step else min(strikes,key=lambda k:(abs(k-x),-k))
        def pair(k):
            a,b=(chain.price(table.get((k,kind)),m) for kind in ['CE','PE'])
            if not a or not b:raise Gap('Missing ATM pair')
            return a,b
        ref=s
        if c.underlying=='future':
            futures=sorted((r[2],r[0]) for r in rows if r[1]=='FUT')
            if not futures or not (ref:=chain.price(futures[0][1],m)):raise Gap('Missing front future')
        if c.underlying=='synthetic':
            k=nearest(s)
            call,put=pair(k)
            ref=k+exp(rate*tau)*(call-put)
        atm=nearest(ref)
        v=leg.strike
        k=atm
        if v.mode=='steps' and step:k=atm+int(v.value)*step
        elif v.mode=='steps':
            j=strikes.index(atm)+int(v.value)
            if not 0<=j<len(strikes):raise Gap('Step outside listed chain')
            k=strikes[j]
        elif v.mode=='fixed':k=round(v.value*100)
        elif v.mode=='points':
            if abs(v.value*100-round(v.value*100))>1e-6:raise Gap('Sub-paise strike offset')
            k=atm+round(v.value*100)
        elif v.mode=='width':k=nearest(atm+v.value*sum(pair(atm)))
        elif v.mode in ('delta','premium'):
            candidates=[]
            for x in strikes:
                p=chain.price(table[x,leg.right],m)
                if not p:continue
                value=delta(s,x,tau,rate,c.dividend_bps/10000,p,leg.right=='CE') if v.mode=='delta' else p/100
                if value is None or (v.match=='lt' and value>=v.value) or (v.match=='gt' and value<=v.value):continue
                err=abs(value-v.value)
                if v.tolerance is None or err<=v.tolerance:candidates.append((err,abs(atm-x),-x))
            if not candidates:raise Gap('No liquid strike meets selection')
            k=-min(candidates)[2]
        cid=table.get((k,leg.right))
        if not cid or not chain.price(cid,m):raise Gap(f'{leg.id} missing {ex} {k/100:g} {leg.right} at decision')
        selected.append(chain.rows[cid])
    return selected
