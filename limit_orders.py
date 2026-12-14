"""LTP-only limit execution. A timer may cancel or convert, never invent a fill."""
from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING

def place(ts, mark, side, tick, kind, adjust, seconds):
    mark=Decimal(str(round(mark,8)))
    amount=Decimal(str(adjust.get('value',0)))
    offset=amount*mark/100 if adjust.get('is_percent') else amount*100
    limit=(mark+int(side)*offset)/int(tick)
    price=int(limit.to_integral_value(rounding=ROUND_FLOOR if side==1 else ROUND_CEILING))*tick
    until=ts+timedelta(seconds=seconds) if kind=='sl_limit' and seconds else None
    return dict(price=price,timeout=until)

def resolve(order, ts, candidate, side, action):
    """At the boundary process a simultaneous quote first, then the timer."""
    deadline=order['timeout']
    expired=deadline is not None and ts>=deadline
    crosses=candidate is not None and (candidate-order['price'])*side<=0
    if crosses and (not expired or ts==deadline or action=='none'):return 'fill'
    if expired and action!='none':return action
    return 'pending'
