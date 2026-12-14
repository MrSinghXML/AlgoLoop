from datetime import date, time
import json
from pathlib import Path
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .native import ValueStrike,LegAction,TickSettings

INDEX_VENUES={r['symbol']:r['venue'] for r in json.loads(
    (Path(__file__).resolve().parents[1]/'web/src/instruments.json').read_text(encoding='utf8'))}

Pos = Annotated[int, Field(gt=0, le=1_000_000_000)]
Nat = Annotated[int, Field(ge=0, le=1_000_000_000)]
class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)

class Selection(Contract):
    mode: Literal["atm","steps","points","fixed","premium","delta","width"]="atm"
    value: float=0
    match: Literal["nearest","lt","gt"]="nearest"
    tolerance: float | None=Field(None, ge=0)
    @model_validator(mode="after")
    def domain(self):
        if self.mode=="delta" and not 0<self.value<1: raise ValueError("Use absolute delta between 0 and 1")
        if self.mode=="premium" and self.value<=0: raise ValueError("Premium must be positive")
        if self.mode=="steps" and not self.value.is_integer(): raise ValueError("Steps must be whole")
        if self.mode=="atm" and self.value: raise ValueError("ATM has no offset")
        if self.mode=="fixed" and self.value<=0:raise ValueError("Fixed strike must be positive")
        if self.mode!="premium" and self.match!="nearest": raise ValueError("Only premiums have comparison filters")
        return self

class Limit(Contract):
    unit: Literal["points","percent","spot_points","spot_percent","spot_level","strike_points","strike_percent","absolute_premium"]
    value: float=Field(gt=0,le=1e7)

class Reentry(Contract):
    quantity:int=Field(100,gt=0,le=1000000)
    quantity_percent:bool=True
    opposite_position:bool=False
    delay_seconds:float=Field(0,ge=0,le=22500)
    mode: Literal["immediate","cost","momentum"]
    count: int=Field(ge=1,le=100)
    momentum_pct: float=Field(0,gt=-100,le=1000)
    @model_validator(mode="after")
    def check(self):
        if (self.mode=="momentum") != bool(self.momentum_pct): raise ValueError("Momentum needs a nonzero signed percent")
        return self

class Trail(Contract):
    every: float=Field(gt=0)
    by: float=Field(gt=0)

class LegTrail(Trail):
    every_percent: bool=False
    by_percent: bool=False
    @model_validator(mode="after")
    def precision(self):
        for n, pct in ((self.every,self.every_percent),(self.by,self.by_percent)):
            scaled=n*(10000 if pct else 100)
            if n>1_000_000 or scaled<0.999999 or abs(round(scaled)-scaled)>1e-6:
                raise ValueError("Trail needs whole paise or up to four decimals for percentages")
        if self.every_percent==self.by_percent and self.by>self.every:
            raise ValueError("Trail SL By exceeds the profit step")
        return self

class LegLock(Contract):
    reaches_paise: Nat
    floor_paise: Nat
    step_paise: Pos | None=None
    increment_paise: Pos | None=None
    @model_validator(mode="after")
    def check(self):
        trail_only=self.reaches_paise==self.floor_paise==0 and self.step_paise is not None
        if (not trail_only and self.floor_paise>=self.reaches_paise) or (self.step_paise is None)!=(self.increment_paise is None):
            raise ValueError("Lock below trigger and specify both trail values or neither")
        if self.step_paise and self.increment_paise>self.step_paise: raise ValueError("Lock increment exceeds step")
        return self

class Lock(LegLock):
    reaches_paise: Pos

class LegConfig(Contract):
    on_start:tuple[LegAction,...]=Field((),max_length=24)
    hedge:bool=False
    target_lock:LegLock|None=None
    value_selection: ValueStrike | None=None
    sl_wait_seconds:int=Field(0,ge=0,le=22500)
    idle:bool=False
    day_from_start:int=Field(0,ge=0,le=365)
    start_time:time|None=None
    after_target:LegAction|None=None
    after_stop:LegAction|None=None
    wait_points:float=Field(0,ge=-1000000,le=1000000)
    id: str=Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    side: Literal["buy","sell"]
    right: Literal["CE","PE"]
    lots: int=Field(ge=1,le=10000)
    expiry: Literal["weekly","next_weekly","next_next_weekly","monthly","next_monthly","next_next_monthly","default"]="weekly"
    strike: Selection=Selection()
    wait_pct: float=Field(0,gt=-100,le=1000)
    stop: Limit | None=None
    target: Limit | None=None
    trail_points: LegTrail | None=None
    on_stop: Reentry | None=None
    on_target: Reentry | None=None
    @model_validator(mode="after")
    def check(self):
        if self.hedge and (self.side!='sell' or self.idle or self.start_time):raise ValueError('Hedge requires an active sell leg')
        if self.wait_points and self.wait_pct:raise ValueError('Wait & Trade requires one unit')
        if self.sl_wait_seconds and not self.stop:raise ValueError('SL Wait needs a stoploss')
        if self.value_selection and 'delta' in self.value_selection.value_type:
            v=self.value_selection
            if any(x is not None and (x<0 if self.right=='CE' else x>0) for x in (v.value_min,v.value_max,v.value_target)):raise ValueError('Use positive CE delta and negative PE delta')
        if self.after_stop and (not self.stop or self.on_stop) or self.after_target and (not self.target or self.on_target):raise ValueError('Choose one action per configured limit')
        if self.trail_points and (not self.stop or self.stop.unit not in ("points","percent")): raise ValueError("Trailing requires premium stop")
        if (self.on_stop and not self.stop) or (self.on_target and not self.target): raise ValueError("Re-entry requires its exit rule")
        return self

class Signal(Contract):
    series: Literal["spot","sma","rsi"]
    period: int=Field(1,ge=1,le=374)
    op: Literal["gt","lt"]
    threshold: float
    @model_validator(mode="after")
    def check(self):
        if self.series=="spot" and self.period!=1: raise ValueError("Spot has period one")
        if self.series=="rsi" and not 0<=self.threshold<=100: raise ValueError("Invalid RSI threshold")
        return self

class GroupLimits(Contract):
    profit_paise: Nat=0
    loss_paise: Nat=0
    lock_at: Nat=0
    lock_profit: Nat=0
    every: Nat=0
    trail_by: Nat=0

    @model_validator(mode='after')
    def check(self):
        if self.lock_profit>self.lock_at or (self.lock_at and self.lock_profit==self.lock_at):
            raise ValueError('Locked profit must be below the activation amount')
        if bool(self.every)!=bool(self.trail_by) or self.trail_by>self.every or (self.every and not self.lock_at):
            raise ValueError('Set a profit lock and a valid trail step and amount')
        return self

class StrategyConfig(Contract):
    default_expiry:date|None=None
    user_limits: GroupLimits|None=None
    tag_limits: GroupLimits|None=None
    simulator_id: str=Field('SIM1',pattern=r'^SIM[1-9][0-9]{0,5}$')
    strike_step:float|None=Field(None,ge=0.01,le=1000000)
    allow_far_strikes:bool=False
    tick_settings:TickSettings|None=None
    version: Literal["1"]="1"
    symbol: str=Field(pattern=r"^[A-Z0-9&_-]{1,32}$")
    venue: Literal["NFO","BFO"]
    start_date: date
    end_date: date
    entry: time=time(9,20)
    square_off: time=time(15,15)
    weekdays: tuple[Annotated[int,Field(ge=0,le=4)],...]=(0,1,2,3,4)
    dte: tuple[Nat,...]=()
    underlying: Literal["spot","future","synthetic"]="spot"
    wait_reference: Literal["scheduled_open","decision_close"]="scheduled_open"
    signal: Signal | None=None
    rate_bps: int=Field(0,ge=-1000,le=5000)
    dividend_bps: int=Field(0,ge=0,le=5000)
    legs: tuple[LegConfig,...]=Field(min_length=1,max_length=24)
    move_to_cost: bool=False
    loss_paise: Pos | None=None
    profit_paise: Pos | None=None
    trail_paise: Trail | None=None
    lock: Lock | None=None
    slippage_ticks: Nat=0
    slippage_bps: Nat=Field(0,le=9999)
    fee_schedule: str=Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    capital_paise: int=Field(gt=0,le=10**15)
    dataset: str=Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    @model_validator(mode="after")
    def validate_run(self):
        if self.venue!=INDEX_VENUES.get(self.symbol,self.venue):
            raise ValueError(f'{self.symbol} belongs to {INDEX_VENUES[self.symbol]}, not {self.venue}')
        if self.start_date>self.end_date or not self.weekdays: raise ValueError("Invalid session selection")
        holding=self.tick_settings and self.tick_settings.carry
        if holding:
            if self.tick_settings.product!='NRML':raise ValueError('Overnight portfolios require NRML')
            if not time(9,15)<=self.entry<time(15,30) or not time(9,15)<=self.square_off<=time(15,30):raise ValueError('Overnight times must be in the regular session')
        if any(t.tzinfo or t.microsecond for t in (self.entry,self.square_off)) or not holding and not time(9,15)<=self.entry<self.square_off<=time(15,31):
            raise ValueError("Use whole IST seconds in the regular session")
        if any(leg.expiry=='default' for leg in self.legs):
            if not self.default_expiry:raise ValueError('Select a default expiry date')
            if self.default_expiry<self.start_date:raise ValueError('Default expiry precedes the test')
        opt=self.tick_settings or TickSettings()
        if opt.trail_after_cost and (not self.move_to_cost or not any(l.trail_points for l in self.legs)):
            raise ValueError('Enable Move SL to Cost and configure a leg trail first')
        if opt.force_wait and sum(bool(l.wait_pct or l.wait_points) for l in self.legs)<2:
            raise ValueError('Force execution requires two or more Wait & Trade legs')
        if opt.leg_range_breakout and not set(opt.leg_range_breakout.excluded_leg_ids)<=set(range(1,len(self.legs)+1)):
            raise ValueError('Select existing legs to exclude from breakout')
        if opt.underlying_range_breakout and opt.underlying_range_breakout.entry_at.endswith('_on_low'):
            if self.underlying=='synthetic' or any(l.idle or l.hedge or l.start_time for l in self.legs) or opt.leg_range_breakout:
                raise ValueError('Directional breakout requires active unhedged legs, spot or future and no leg range')
        if self.strike_step and abs(self.strike_step*100-round(self.strike_step*100))>1e-6:
            raise ValueError('Strike Step must be expressed in whole paise')
        for leg in self.legs:
            if leg.value_selection:continue
            radius=40 if self.allow_far_strikes else 20
            if leg.strike.mode=='steps' and abs(leg.strike.value)>radius:
                raise ValueError(f'{leg.id} exceeds the {radius} strike limit')
            if self.strike_step and leg.strike.mode in ('points','fixed'):
                ratio=leg.strike.value/self.strike_step
                if abs(ratio-round(ratio))>1e-7:raise ValueError(f'{leg.id} is not a multiple of Strike Step')
                if leg.strike.mode=='points' and abs(ratio)>radius:raise ValueError(f'{leg.id} exceeds the {radius} strike limit')
        def check_clock(t):
            if t.tzinfo or t.microsecond or not self.entry<=t<=self.square_off:raise ValueError('Invalid portfolio time window')
        if holding:
            if opt.end_time and (opt.end_time.tzinfo or opt.end_time.microsecond or not self.entry<=opt.end_time<=time(15,30)):
                raise ValueError('End Time must be on the entry day after Start Time')
            if self.fee_schedule!='gross' or self.user_limits or self.tag_limits:raise ValueError('Overnight replay requires gross accounting without user or strategy limits')
            if any(l.on_start or l.after_target or l.after_stop or l.idle and not l.start_time or l.hedge for l in self.legs):
                raise ValueError('Overnight replay requires scheduled legs without linked actions or hedges')
            if not any(not l.idle and not l.start_time for l in self.legs):raise ValueError('One leg must be active at the portfolio start')
            if opt.reentry or opt.reentry_order=='sl_limit' or any(r and r.opposite_position for l in self.legs for r in (l.on_stop,l.on_target)):
                raise ValueError('Overnight re-entry supports realtime market or limit orders on the original side')
            if any(r and r.unit.startswith(('spot_','strike_')) for l in self.legs for r in (l.stop,l.target)):
                raise ValueError('Overnight legs require premium-based stops and targets')
            excluded=('slice_lots','reexecute_sl','reexecute_target','underlying_range_breakout','leg_range_breakout','strategy_range_breakout','comparison','premium_gap','combined_wait_pct','leg_sl','leg_target','leg_trail_sl','leg_trail_target','combined_sl','combined_target','wait_monitor','force_wait','combined_sl_wait_seconds','ce_profit','ce_loss','pe_profit','pe_loss')
            if opt.order_execution_mode!='start_time' or opt.entry_order_type!='market' or any(getattr(opt,k) for k in excluded):
                raise ValueError('Use StartTime, market orders and realtime monitoring for overnight portfolios')
            if self.trail_paise or self.lock:raise ValueError('Overnight combined trailing and lock rules are unavailable')
        elif opt.end_time:check_clock(opt.end_time)
        for rule in [opt.underlying_range_breakout,opt.leg_range_breakout]:
            if rule:
                check_clock(rule.range_end_time)
                if rule.range_end_time<=self.entry:raise ValueError('Range must extend beyond entry')
        if (opt.premium_gap or opt.combined_wait_pct) and len(self.legs)<2:raise ValueError('Premium triggers need at least two legs')
        if (opt.combined_sl_wait_seconds or opt.sqoff_only_loss_making_legs) and not self.loss_paise:raise ValueError('Set a combined stoploss first')
        destinations={l.id:l for l in self.legs}
        if opt.qty_by_exposure and (opt.slice_lots or opt.per_lot or any(l.idle or l.hedge or l.start_time for l in self.legs)):
            raise ValueError('Exposure sizing requires a common entry time, unsliced active legs and portfolio-level amounts')
        if opt.underlying_gap_conditions and self.underlying!='spot':
            raise ValueError('Opening gap filters require spot prices')
        armed=set()
        for leg in self.legs:
            if leg.day_from_start:
                if not holding or not leg.start_time or not leg.idle:raise ValueError('Day From Start requires a scheduled idle leg in a positional or BTST portfolio')
                if leg.start_time.tzinfo or leg.start_time.microsecond or not time(9,15)<=leg.start_time<time(15,30):raise ValueError('Choose a regular-session start for the delayed leg')
            elif leg.start_time and holding:
                if not self.entry<=leg.start_time<time(15,30):raise ValueError('Check the start time of the leg on the entry day')
            elif leg.start_time:check_clock(leg.start_time)
            if any(a.action not in ('execute_leg','sq_off_leg') for a in leg.on_start):
                raise ValueError('On Start supports executing or squaring off another leg')
            for a in (leg.after_stop,leg.after_target,*leg.on_start):
                if not a or not a.leg_id:continue
                if a.leg_id not in destinations or leg.id==a.leg_id:raise ValueError('Choose another existing leg')
                if a.action=='execute_leg':
                    if not destinations[a.leg_id].idle or destinations[a.leg_id].start_time:raise ValueError('Execute Leg requires an idle leg without a scheduled start')
                    armed.add(a.leg_id)
        if all(l.idle and not l.start_time for l in self.legs):raise ValueError('At least one leg must start')
        if any(l.idle and not l.start_time and l.id not in armed for l in self.legs):raise ValueError('Set a start time or Execute Leg action for each idle leg')
        if len({x.id for x in self.legs})!=len(self.legs): raise ValueError("Duplicate leg id")
        if self.slippage_ticks and self.slippage_bps: raise ValueError("Choose one slippage unit")
        for leg in self.legs:
            for limit in [leg.stop,leg.target]:
                if limit:
                    scale=10000 if limit.unit.endswith("percent") else 100
                    if (limit.unit!="spot_level" and limit.value>10000) or abs(round(limit.value*scale)-limit.value*scale)>1e-6:
                        raise ValueError("Use whole paise or four decimal places for percent, up to 10000")
        if self.trail_paise and self.trail_paise.by>self.trail_paise.every:raise ValueError("Basket trail exceeds step")
        if self.trail_paise and (not self.loss_paise or not self.trail_paise.every.is_integer() or not self.trail_paise.by.is_integer()):
            raise ValueError("Basket trail needs a loss limit and whole paise")
        return self

    def check_minute(self):
        if any(l.on_start for l in self.legs):raise ValueError('On Start actions require Tick replay')
        if any(a and (a.opposite_position or a.delay_seconds or a.quantity!=100 or not a.quantity_percent) for l in self.legs for a in (l.on_stop,l.on_target)):
            raise ValueError('Opposite or delayed re-entry requires Tick replay')
        if any((l.stop and l.stop.unit not in ('points','percent','spot_points')) or (l.target and l.target.unit not in ('points','percent')) for l in self.legs):
            raise ValueError('This risk rule requires Tick replay')
        if self.user_limits or self.tag_limits:
            raise ValueError('User and Strategy MTM limits require Tick replay')
        if any(t.second for t in (self.entry,self.square_off)) or not time(9,16)<=self.entry<self.square_off<=time(15,29):
            raise ValueError('Minute mode requires whole minutes from 09:16 to 15:29')
        if self.tick_settings and self.tick_settings.model_copy(update={'strategy_tag':'DEFAULT'})!=TickSettings() or any(l.hedge or l.target_lock or l.value_selection or l.after_target or l.after_stop or l.idle or l.start_time or l.sl_wait_seconds or l.wait_points for l in self.legs):
            raise ValueError('This portfolio has tick-only settings. Select Tick to run it.')

class Fees(Contract):
    brokerage: Nat
    stt: Nat
    exchange: Nat
    gst: Nat
    sebi: Nat
    stamp: Nat
    @property
    def total(self):
        return sum(self.model_dump().values())

class TradeRecord(Contract):
    session: date
    leg_id: str
    cycle: Nat
    contract_id: str
    expiry: date
    strike_paise: Pos
    right: Literal["CE","PE"]
    side: Literal["buy","sell"]
    quantity: Pos
    entry_signal_min: Nat
    entry_min: Nat
    exit_signal_min: Nat
    exit_min: Nat
    entry_raw: Pos
    exit_raw: Pos
    entry_paise: Pos
    exit_paise: Pos
    reason: Literal["stop","target","basket_loss","basket_profit","lock","clock"]
    gross_paise: int
    fees: Fees
    net_paise: int
    @model_validator(mode="after")
    def reconcile(self):
        if not self.entry_signal_min+1==self.entry_min<=self.exit_signal_min or self.exit_min!=self.exit_signal_min+1:
            raise ValueError("Invalid causal order")
        if self.session>self.expiry or self.exit_min>=1440: raise ValueError("Outside contract session")
        if (self.exit_paise-self.entry_paise)*self.quantity*(1 if self.side=="buy" else -1)!=self.gross_paise or self.net_paise!=self.gross_paise-self.fees.total:
            raise ValueError("Trade reconciliation failed")
        return self

class Daily(Contract):
    session: date
    status: Literal["ok","filtered","no_signal","incomplete"]
    net_paise: int | None
    detail: str=""
    @model_validator(mode="after")
    def check(self):
        if (self.status=="incomplete")!=(self.net_paise is None): raise ValueError("Data gap must have null P&L")
        return self

class Metrics(Contract):
    net_paise: int
    win_rate_pct: float | None
    profit_factor: float | None
    expectancy_paise: float | None
    max_drawdown_paise: int
    max_drawdown_pct: float
    calmar: float | None
    sharpe: float | None
    sortino: float | None
    max_wins: Nat
    max_losses: Nat

class BacktestResult(Contract):
    run_id: str
    manifest_sha256: str=Field(pattern="^[0-9a-f]{64}$")
    config: StrategyConfig
    trades: tuple[TradeRecord,...]
    daily: tuple[Daily,...]
    metrics: Metrics | None
    @model_validator(mode="after")
    def reconcile(self):
        if not self.daily or len({x.session for x in self.daily})!=len(self.daily): raise ValueError("Invalid session ledger")
        totals={x.session:0 for x in self.daily if x.status=="ok"}
        for t in self.trades:
            if t.session not in totals: raise ValueError("Unbooked session")
            totals[t.session]+=t.net_paise
        if any(x.net_paise!=totals.get(x.session,0) for x in self.daily if x.status!="incomplete"): raise ValueError("Daily reconciliation failed")
        if any(x.status=="incomplete" for x in self.daily)!=(self.metrics is None): raise ValueError("Incomplete run must withhold metrics")
        if self.metrics and self.metrics.net_paise!=sum(totals.values()): raise ValueError("Run reconciliation failed")
        return self
