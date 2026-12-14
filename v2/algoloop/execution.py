from numba import njit
from .models import Fees

@njit(cache=True)
def fill(raw,sign,tick,ticks,bps):
    amount=raw*(10000+sign*bps)
    unit=10000*tick
    return ((amount+(unit-1 if sign==1 else 0))//unit+sign*ticks)*tick

def charges(buy,sell,r):
    def rate(amount,key,unit=1):
        den=1_000_000_000*unit
        return ((amount*r[key+'_ppb']+den//2)//den)*unit
    def broker(amount):
        x=r['brokerage_paise']+rate(amount,'brokerage')
        return min(x,r['brokerage_cap_paise'] or x)
    b=broker(buy)+broker(sell)
    ex=sum(rate(x,'exchange') for x in [buy,sell])
    sebi=sum(rate(x,'sebi') for x in [buy,sell])
    return Fees(brokerage=b,exchange=ex,sebi=sebi,stt=rate(sell,'stt_sell',r['stt_unit_paise']),
                stamp=rate(buy,'stamp_buy'),gst=rate(b+ex+sebi,'gst'))
