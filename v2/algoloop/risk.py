"""Integer-paise close signal / next open simulation. No data-frame operations inside the clock."""
import numpy as np
from numba import njit
from .execution import fill

WAIT,ENTRY,OPEN,EXIT,REARM,DONE=range(6)
REASONS=('','stop','target','basket_loss','basket_profit','lock','clock')
# columns in the per-leg numeric plan
SIGN,RIGHT,QTY,TICK,WAIT_PCT,SL_UNIT,SL,TP_UNIT,TP,EVERY,BY,STOP_MODE,STOP_COUNT,STOP_PCT,TARGET_MODE,TARGET_COUNT,TARGET_PCT=range(17)
EVERY_PCT,BY_PCT=17,18
SCALE=1_000_000

def plan(c,rows):
    def limit(x):
        if x is None:return (0,0)
        return (('points','percent','spot_points').index(x.unit)+1,round(x.value*(10000 if x.unit=='percent' else 100)))
    def again(x):
        if x is None:return (0,0,0)
        return (('immediate','cost','momentum').index(x.mode)+1,x.count,round(x.momentum_pct*10000))
    legs=[]
    for l,r in zip(c.legs,rows):
        t=l.trail_points
        legs.append([1 if l.side=='buy' else -1,1 if l.right=='CE' else -1,l.lots*r[5],r[6],round(l.wait_pct*10000),
            *limit(l.stop),*limit(l.target),round(t.every*(10000 if t.every_percent else 100)) if t else 0,
            round(t.by*(10000 if t.by_percent else 100)) if t else 0,*again(l.on_stop),*again(l.on_target),
            int(bool(t and t.every_percent)),int(bool(t and t.by_percent))])
    lock=c.lock
    t=c.trail_paise
    limits=[c.loss_paise or 0,c.profit_paise or 0,int(t.every) if t else 0,int(t.by) if t else 0,
        lock.reaches_paise if lock else 0,lock.floor_paise if lock else 0,lock.step_paise or 0 if lock else 0,lock.increment_paise or 0 if lock else 0,
        c.slippage_ticks,c.slippage_bps,int(c.move_to_cost),int(c.wait_reference=='scheduled_open')]
    return np.array(legs,dtype=np.int64),np.array(limits,dtype=np.int64)

@njit(cache=True)
def crossed(p,base,pct):
    return p*SCALE>=base*(SCALE+pct) if pct>0 else p*SCALE<=base*(SCALE+pct)

@njit(cache=True,nogil=True)
def scan(q,spot,p,b,start,end):
    n=len(p)
    states=np.empty(n,np.int64)
    for i in range(n):states[i]=WAIT if p[i,WAIT_PCT] else ENTRY
    a=np.zeros((12,n),np.int64)
    entry,first,raw,when,under,high,cost,reason,last,stops,targets,cycles=a
    records=np.zeros((n*(end-start+1),9),np.int64)
    realized=0
    peak=0
    count=0
    for m in range(start+1,end+1):
        stopped=False
        for phase in (EXIT,ENTRY):
            for i in range(n):
                if states[i]!=phase:continue
                z=p[i]
                px=q[i,0,m]
                if not px:return records[:count],m,i
                sign=z[SIGN] if phase==ENTRY else -z[SIGN]
                executed=fill(px,sign,z[TICK],b[8],b[9])
                if executed<=0:return records[:count],m,i
                if phase==EXIT:
                    realized+=(executed-entry[i])*z[SIGN]*z[QTY]
                    records[count,0]=i
                    records[count,1]=cycles[i]
                    records[count,2]=when[i]
                    records[count,3]=m
                    records[count,4]=raw[i]
                    records[count,5]=px
                    records[count,6]=entry[i]
                    records[count,7]=executed
                    records[count,8]=reason[i]
                    count+=1
                    last[i]=executed
                    states[i]=DONE
                    if reason[i]==1:
                        stopped=True
                        if stops[i]<z[STOP_COUNT]:
                            stops[i]+=1
                            states[i]=REARM
                    elif reason[i]==2 and targets[i]<z[TARGET_COUNT]:
                        targets[i]+=1
                        states[i]=REARM
                    cycles[i]+=1
                else:
                    states[i]=OPEN
                    raw[i]=px
                    entry[i]=executed
                    if cycles[i]==0:first[i]=executed
                    when[i]=m
                    high[i]=0
                    cost[i]=0
                    under[i]=spot[0,m]
                    if z[SL_UNIT]==3 and not under[i]:return records[:count],m,i
        if m==end:break
        if m==end-1:
            for i in range(n):
                if states[i]==OPEN:
                    reason[i]=6
                    states[i]=EXIT
                else:states[i]=DONE
            continue
        total=realized
        for i in range(n):
            if states[i]==DONE:continue
            px=q[i,1,m]
            if not px:return records[:count],m,i
            if states[i]==OPEN:
                change=(px-entry[i])*p[i,SIGN]
                total+=change*p[i,QTY]
                high[i]=max(high[i],change)
                if stopped and b[10] and change>0 and when[i]<m:cost[i]=1
        peak=max(peak,total)
        floor=-b[0]+(peak//b[2]*b[3] if b[2] else 0)
        locked=b[5]+((peak-b[4])//b[6]*b[7] if b[6] else 0)
        cause=0
        if b[0] and total<=floor:cause=3
        elif b[4] and peak>=b[4] and total<=locked:cause=5
        elif b[1] and total>=b[1]:cause=4
        if cause:
            for i in range(n):
                if states[i]==OPEN:
                    reason[i]=cause
                    states[i]=EXIT
                else:states[i]=DONE
            continue
        for i in range(n):
            z=p[i]
            px=q[i,1,m]
            if states[i]==WAIT:
                base=q[i,0,start+1] if b[11] else q[i,1,start]
                if not base:return records[:count],m,i
                if crossed(px,base,z[WAIT_PCT]):states[i]=ENTRY
            elif states[i]==REARM:
                k=STOP_MODE if reason[i]==1 else TARGET_MODE
                mode=z[k]
                if mode==1 or (mode==2 and (px-first[i])*z[SIGN]*(1 if reason[i]==1 else -1)>=0) or (mode==3 and crossed(px,last[i],z[k+2])):
                    states[i]=ENTRY
            elif states[i]==OPEN:
                move=(px-entry[i])*z[SIGN]
                hit=cost[i]!=0 and move<=0
                if z[SL_UNIT]==1 or z[SL_UNIT]==2:
                    distance=move*SCALE+z[SL]*(entry[i] if z[SL_UNIT]==2 else SCALE)
                    hit=hit or distance<=0
                    if not hit and z[EVERY]:
                        step=z[EVERY]*(entry[i] if z[EVERY_PCT] else SCALE)
                        inc=z[BY]*(entry[i] if z[BY_PCT] else SCALE)
                        hit=high[i]*SCALE//step >= (distance-1)//inc+1
                elif z[SL_UNIT]==3:
                    if not spot[1,m]:return records[:count],m,i
                    hit=hit or (spot[1,m]-under[i])*z[SIGN]*z[RIGHT]<=-z[SL]
                target=(z[TP_UNIT]==1 and move>=z[TP]) or (z[TP_UNIT]==2 and move*SCALE>=entry[i]*z[TP])
                if hit or target:
                    reason[i]=1 if hit else 2
                    states[i]=EXIT
    return records[:count],-1,-1
