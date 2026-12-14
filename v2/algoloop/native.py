"""Validated settings for multi-leg tick replay."""
from datetime import time
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator

class Rule(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,allow_inf_nan=False)

class ValueStrike(Rule):
    value_type:Literal['premium','nearest_premium','delta','iv','theta','nearest_delta','nearest_straddle_premium']
    value_min:float|None=None
    value_max:float|None=None
    value_target:float|None=None
    match_condition:Literal['any','above_equal','below_equal']='any'
    max_depth:int=Field(5,ge=1,le=50)
    depth_side:Literal['both','itm','otm']='both'

    @model_validator(mode='after')
    def check(self):
        if self.value_type.startswith('nearest_'):
            if self.value_target is None or self.value_min is not None or self.value_max is not None:raise ValueError('Nearest selection needs a single target')
            values=(self.value_target,)
        else:
            if self.value_min is None or self.value_max is None or self.value_min>self.value_max or self.value_target is not None or self.match_condition!='any':raise ValueError('Enter a valid inclusive range')
            values=(self.value_min,self.value_max)
        if 'delta' in self.value_type and any(abs(x)>1 for x in values):raise ValueError('Delta must be between -1 and 1')
        if ('premium' in self.value_type or self.value_type=='iv') and min(values)<0:raise ValueError('Premium and IV must be non-negative')
        return self

class Watch(Rule):
    type:Literal['interval','minute_close']
    value:int=Field(ge=1,le=22500)
    @model_validator(mode='after')
    def check(self):
        if self.type=='minute_close' and self.value>375:raise ValueError('Monitoring exceeds trading session')
        return self

class Range(Rule):
    monitoring_minutes:int=Field(0,ge=0,le=375)
    excluded_leg_ids:tuple[int,...]=()
    buffer_percent:bool=False
    one_side_entry_only:bool=False
    range_end_time:time
    buffer:float=Field(0,ge=0)
    entry_at:Literal['any','range_high','range_low','ce_on_high_pe_on_low','pe_on_high_ce_on_low']='any'
    opposite_side_sl:bool=False

class LegAction(Rule):
    quantity:int=Field(100,gt=0,le=1000000)
    quantity_percent:bool=True
    risk_on:int=Field(0,ge=-100,le=100)
    delay_seconds:float=Field(0,ge=0,le=22500)
    opposite_position:bool=False
    action:Literal['sq_off_portfolio','sq_off_leg','execute_leg','re_execute_leg']
    leg_id:str|None=None
    max_count:int=Field(1,ge=1,le=100)
    @model_validator(mode='after')
    def check(self):
        if bool(self.leg_id)!=(self.action in ('sq_off_leg','execute_leg')):raise ValueError('Select a valid destination for the leg action')
        if self.opposite_position and self.action!='re_execute_leg':raise ValueError('Opposite position needs ReExecuteLeg')
        if self.action!='re_execute_leg' and (self.risk_on or self.quantity!=100 or not self.quantity_percent):
            raise ValueError('Risk and size changes require a re-execution')
        if self.delay_seconds and self.action=='sq_off_portfolio':raise ValueError('Delayed portfolio square-off is unavailable')
        return self

class Comparison(Rule):
    action:Literal['none','on_sl','on_target']='none'
    difference_percent:float=Field(ge=0)
    min_points:float=Field(ge=0)
    min_hold_seconds:int=Field(ge=0,le=22500)
    leg_sq_off:Literal['high_premium','low_premium']

class PremiumHedge(Rule):
    min_distance:int=Field(5,ge=0,le=500)
    max_distance:int=Field(20,ge=0,le=500)
    min_premium:float=Field(0,ge=0)
    max_premium:float=Field(0,ge=0)
    strike_step:float=Field(0,ge=0)
    max_ce_pe_spread:float=Field(0,ge=0)
    spread_percent:bool=False
    fail_action:Literal['ignore_field','stop_portfolio']='stop_portfolio'
    @model_validator(mode='after')
    def check(self):
        if not (self.max_distance or self.max_premium):raise ValueError('Enter maximum hedge distance or premium')
        if self.max_distance and self.min_distance>=self.max_distance:raise ValueError('Minimum hedge distance must be less than maximum')
        if self.max_premium and self.min_premium>self.max_premium:raise ValueError('Minimum hedge premium exceeds maximum')
        if self.strike_step and round(self.strike_step*100)<1:raise ValueError('Strike step is below one paisa')
        return self

class OpeningGap(Rule):
    min_gap_up:float=Field(0,ge=0)
    max_gap_up:float=Field(0,ge=0)
    min_gap_down:float=Field(0,ge=0)
    max_gap_down:float=Field(0,ge=0)
    @model_validator(mode='after')
    def check(self):
        if self.min_gap_up and self.min_gap_down:raise ValueError('A session cannot open both up and down')
        for lo,hi in [(self.min_gap_up,self.max_gap_up),(self.min_gap_down,self.max_gap_down)]:
            if hi and lo>hi:raise ValueError('Minimum opening gap exceeds maximum')
        if not any(self.model_dump().values()):raise ValueError('Enter at least one opening gap bound')
        return self

class StrategyBreakout(Rule):
    strategy_for_breakout:Literal['long_call','short_call','long_put','short_put','long_straddle','short_straddle','long_strangle','short_strangle']='long_straddle'
    monitoring:Literal['rolling','static']='rolling'
    underlying:Literal['spot','future','implied']='spot'
    based_on:Literal['start','high','low','average']='start'
    range_end_time:time|None=None
    breakout_minutes:int=Field(0,ge=0,le=375)
    value:float=Field(gt=-1000000,lt=1000000)
    is_percent:bool=True
    execute_actions:Literal['portfolio','ce_legs','pe_legs','buy_legs','sell_legs']='portfolio'
    @model_validator(mode='after')
    def check(self):
        if not self.value:raise ValueError('Breakout value must be nonzero')
        if self.range_end_time and (self.range_end_time.tzinfo or self.range_end_time.microsecond):
            raise ValueError('Choose a whole second for strategy range end')
        return self

class Carry(Rule):
    only_on_execution_day:bool=False
    mode:Literal['positional','btst']='positional'
    start_day:int=Field(1,ge=1,le=365)
    sqoff_day:int=Field(0,ge=0,le=364)
    gap_day:int=Field(1,ge=1,le=30)
    sl_start:time=time(9,15)
    sl_end:time=time(15,30)
    target_start:time=time(9,15)
    target_end:time=time(15,30)
    @model_validator(mode='after')
    def check(self):
        if self.mode=='positional' and self.start_day<=self.sqoff_day:
            raise ValueError('Start Day must be further from expiry than SqOff Day')
        for a,b in ((self.sl_start,self.sl_end),(self.target_start,self.target_end)):
            if a.tzinfo or b.tzinfo or a.microsecond or b.microsecond or not time(9,15)<=a<b<=time(15,30):
                raise ValueError('Use increasing whole-second windows within 09:15 to 15:30')
        return self

class TickSettings(Rule):
    carry:Carry|None=None
    fail_leg_action:Literal['keep_placed_legs','exit_placed_legs']='exit_placed_legs'
    entry_order_type:Literal['market','limit','sl_limit']='market'
    entry_limit_adjust:float=Field(0,ge=-100000,le=100000)
    entry_limit_percent:bool=False
    entry_wait_seconds:float=Field(0,ge=0,le=22500)
    on_entry_wait_action:Literal['none','cancel_order','convert_to_market']='none'
    reentry_wait_seconds:float=Field(0,ge=0,le=22500)
    order_execution_mode:Literal['start_time','combined_premium','underlying_level','combined_premium_crossover','rolling_straddle_breakout']='start_time'
    execution_based_on:Literal['none','day_open','start_time']='none'
    entry_target_value:float|None=None
    execution_adjust_price:float=0
    execution_percent:bool=False
    execution_rounding:float=Field(0,ge=0)
    strategy_range_breakout:StrategyBreakout|None=None
    underlying_gap_conditions:OpeningGap|None=None
    qty_by_exposure:float=Field(0,ge=0,le=1000000000)
    premium_hedge:PremiumHedge|None=None
    hedge_round:int=Field(0,ge=0,le=100000)
    leg_trail_sl:Watch|None=None
    leg_trail_target:Watch|None=None
    trail_after_cost:bool=False
    wait_monitor:Watch|None=None
    force_wait:bool=False
    force_seconds:int=Field(0,ge=0,le=22500)
    force_adjust:float=Field(0,ge=-100000,le=100000)
    force_percent:bool=False
    reentry_start:time=time(9,15,10)
    reentry_end:time=time(15,25)
    trigger_type:Literal['none','sl_price','entry_price']='none'
    trigger_buffer:float=Field(0,ge=0,le=100000)
    trigger_percent:bool=False
    reentry_order:Literal['market','limit','sl_limit']='limit'
    limit_adjust:float=Field(0,ge=-100000,le=100000)
    limit_percent:bool=False
    leg_reexecute_delay:float=Field(0,ge=0,le=22500)
    leg_safety:int=Field(3,ge=0,le=22500)
    leg_reexecute:Watch|None=None
    no_reexecute_on_cost:bool=False
    reuse_strike:bool=False
    skip_wait:bool=False
    portfolio_max:int=Field(0,ge=0,le=200)
    entry_quote:Literal['first_tick','as_of_start']='first_tick'
    action_policy:Literal['mtquant_122','guide']='mtquant_122'
    hedge_distance:int=Field(5,ge=1,le=100)
    hedge_exit:Literal['leg_sq_off','portfolio_sq_off']='leg_sq_off'
    product:Literal['NRML','MIS']='NRML'
    strategy_tag:str=Field('DEFAULT',pattern=r'^[A-Za-z0-9_ .()-]{1,60}$')
    buy_first:bool=True
    sequential:bool=False
    leg_delay:int=Field(0,ge=0,le=22500)
    per_lot:bool=False
    broker_sl:bool=False
    broker_target:bool=False
    slice_lots:int=Field(0,ge=0,le=10000)
    slice_seconds:int=Field(1,ge=1,le=22500)
    slice_exit:bool=False
    comparison:Comparison|None=None
    width:float=Field(0,ge=-100,le=100)
    reexecute_sl:int=Field(0,ge=0,le=100)
    reexecute_target:int=Field(0,ge=0,le=100)
    reexecute_delay:float=Field(0,ge=0,le=22500)
    safety_seconds:int=Field(5,ge=0,le=22500)
    end_time:time|None=None
    max_lots:int=Field(0,ge=0,le=10000)
    premium_gap:float=Field(0,ge=0)
    underlying_range_breakout:Range|None=None
    leg_range_breakout:Range|None=None
    combined_wait_pct:float=Field(0,gt=-100,le=1000)
    cancel_other:bool=False
    ce_profit:float=Field(0,ge=0)
    ce_loss:float=Field(0,ge=0)
    pe_profit:float=Field(0,ge=0)
    pe_loss:float=Field(0,ge=0)
    combined_sl_wait_seconds:int=Field(0,ge=0,le=22500)
    sqoff_only_loss_making_legs:bool=False
    leg_sl:Watch|None=None
    leg_target:Watch|None=None
    combined_sl:Watch|None=None
    combined_target:Watch|None=None
    reentry:Watch|None=None
    delay_seconds:int=Field(0,ge=0,le=22500)
    at_original:bool=True
    no_reentry_after_end:bool=True
    no_reentry_on_cost:bool=True
    trail_wait:bool=False
    @model_validator(mode='after')
    def check(self):
        u,l=self.underlying_range_breakout,self.leg_range_breakout
        if self.entry_order_type=='market' and self.entry_limit_adjust:raise ValueError('Market entry has no limit adjustment')
        if self.entry_order_type!='sl_limit' and self.entry_wait_seconds:raise ValueError('Entry wait requires SL_LIMIT')
        if self.reentry_order!='sl_limit' and self.reentry_wait_seconds:raise ValueError('Re-entry wait requires SL_LIMIT')
        if self.on_entry_wait_action!='none' and not (self.entry_wait_seconds or self.reentry_wait_seconds):
            raise ValueError('Choose a positive wait time before setting the timeout action')
        if self.entry_order_type!='market' and self.slice_lots:raise ValueError('Order slicing requires market entry')
        if self.order_execution_mode!='start_time':
            if u or l or self.strategy_range_breakout or self.premium_gap or self.combined_wait_pct or self.qty_by_exposure or self.slice_lots:
                raise ValueError('Use a single portfolio trigger without exposure sizing or slices')
            if self.execution_based_on=='none':
                if self.order_execution_mode=='rolling_straddle_breakout' or self.entry_target_value is None:
                    raise ValueError('Set an entry price or choose a relative reference')
                if self.order_execution_mode=='underlying_level' and self.entry_target_value<=0:
                    raise ValueError('Underlying level must be positive')
            if self.order_execution_mode=='rolling_straddle_breakout' and not self.execution_adjust_price:
                raise ValueError('Set a signed rolling straddle adjustment')
        if self.premium_hedge and self.hedge_round:raise ValueError('Strike rounding requires fixed distance')
        if any(t.tzinfo or t.microsecond for t in (self.reentry_start,self.reentry_end)) or self.reentry_start>=self.reentry_end:
            raise ValueError('Enter an increasing re-entry window in whole IST seconds')
        if self.trigger_type=='none' and self.trigger_buffer:raise ValueError('Choose a re-entry trigger before entering a buffer')
        if self.reentry_order=='market' and self.limit_adjust:raise ValueError('Market re-entry cannot have a limit adjustment')
        if self.force_wait and (self.cancel_other or not (self.force_seconds or self.force_adjust)):
            raise ValueError('Forced Wait & Trade requires a time or price and is incompatible with Cancel Other Side')
        if u and (u.excluded_leg_ids or u.one_side_entry_only and u.entry_at not in ('ce_on_high_pe_on_low','pe_on_high_ce_on_low')):
            raise ValueError('One Side Entry requires directional CE/PE mapping. Exclusion is only available for leg breakout.')
        if l and l.one_side_entry_only:raise ValueError('One Side Entry is an underlying setting')
        if u and u.opposite_side_sl or l and l.entry_at!='any':raise ValueError('Invalid breakout type')
        if (u or l) and (self.combined_wait_pct or self.premium_gap):raise ValueError('Range and premium triggers must be tested separately')
        if u and l and u.range_end_time>=l.range_end_time:raise ValueError('Leg range must end after underlying range')
        return self
