"""Point-in-time dynamic hedge selection. Premium distances are counted from ATM."""
from bisect import bisect_right

def premium_candidates(chain,strikes,atm,side,settings,ticks,stamp):
    if settings.get('max_bid_ask_spread',{}).get('value'):
        raise ValueError('Bid/ask spreads cannot be computed from LTP-only ticks')
    lo=settings.get('min_distance',0)
    hi=settings.get('max_distance',0) or len(strikes)
    floor=round(settings.get('min_premium',0)*100)
    cap=round(settings.get('max_premium',0)*100)
    grid=round(settings.get('strike_step',0)*100)
    rows={r.strike:r.instrument_token for r in chain.itertuples() if r.instrument_type==side.upper()}
    result=[]
    for n in range(lo,min(hi,len(strikes)-1)+1):
        index=atm+(n if side=='ce' else -n)
        if index<0 or index>=len(strikes):break
        k=float(strikes[index])
        if grid and round(k*100)%grid:continue
        seq=ticks.get(rows.get(k),[])
        pos=bisect_right(seq,stamp,key=lambda x:x[0])-1
        if pos<0 or seq[pos][0].date()!=stamp.date():continue
        px=round(seq[pos][1]*100)
        if px<=0 or px<floor or cap and px>cap:continue
        result.append((px,n,k))
    if not result and settings.get('fail_action')=='ignore_field' and (cap or floor):
        return premium_candidates(chain,strikes,atm,side,dict(settings,min_premium=0,max_premium=0),ticks,stamp)
    return sorted(result)

def pair_candidates(groups,spread):
    selected={i:candidates[0][2] for i,(_,_,candidates) in groups.items() if candidates}
    if not spread.get('value'):return selected
    used=set()
    for i,(t,side,first) in groups.items():
        if not first or i in used:continue
        for j,(other_time,other_side,second) in groups.items():
            if j in used or not second or other_time!=t or other_side==side:continue
            def score(pair):
                a,b=pair
                delta=abs(a[0]-b[0])
                limit=spread['value']*(min(a[0],b[0])/100 if spread.get('is_percent') else 100)
                return (delta>limit,delta if delta>limit else 0,a[0]+b[0],a[1]+b[1])
            a,b=min(((a,b) for a in first for b in second),key=score)
            selected[i],selected[j]=a[2],b[2]
            used.update((i,j))
            break
    return selected

def fixed_strike(strikes,index,side,settings):
    j=index+settings['fixed_distance']*(1 if side=='ce' else -1)
    if not 0<=j<len(strikes):return None
    target=float(strikes[j])
    multiple=settings.get('strike_round',0)
    if multiple:
        steps,rem=divmod(round(target*100),multiple*100)
        # The hedge may round farther out, never back through the requested distance.
        target=(steps+int(rem>0 and side=='ce'))*multiple
    if target not in strikes or (target-strikes[index])*(1 if side=='ce' else -1)<=0:return None
    return target
