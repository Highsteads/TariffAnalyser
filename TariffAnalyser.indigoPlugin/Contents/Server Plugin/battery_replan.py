#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    battery_replan.py
# Description: Re-plans a home battery for one tariff over recorded solar and
#              house use, so tariffs can be compared with the battery charging
#              and discharging the way each tariff rewards, not as it was
#              recorded on the tariff the house was really on.
# Author:      CliveS & Claude Opus 5.5
# Date:        10-12-2026 12:10 UK
# Version:     1.0
#
# The method, in short
# --------------------
# Each half-hourly record gives the house's use and its solar, which do not
# depend on the tariff. What is left to choose is how much the battery charges
# or discharges in each record. This module finds the cheapest such plan for a
# tariff's prices by dynamic programming over the battery's stored energy,
# above the reserve split into equal steps (see _steps_for): a backward
# pass works out, for every
# record and every level of charge, the cheapest cost from there to the end of
# the period; a forward pass then follows the cheapest choices from the
# starting level. Besides every whole step, each record also tries the exact
# moves a best plan is mostly made of (full power, soaking up exactly the
# spare solar, covering exactly the house), reading costs between levels by a
# straight line, so the plan is not forced onto whole steps.
#
# On the author's records, 7-day windows in July, September and December
# 2026 came out between 0p and 0.6p a day dearer than the exact optimum
# found by a mixed-integer solver, and never cheaper (a cheaper answer would
# mean the planner was breaking a rule). In records outside the comparison's
# common half-hours the battery stands still (see plan()).
#
# What the model assumes, so the report can say it:
# - it knows every record's solar and use in advance (perfect foresight), so it
#   is the best the battery could have done, not what a real controller would;
# - the battery loses energy evenly on the way in and the way out (the square
#   root of the round trip each way) and has one power limit both ways;
# - it never goes below the reserve and ends the period with at least as much
#   stored as it started with, so no tariff is flattered by emptying it;
# - with export allowed it may sell stored energy; without, the battery only
#   covers the house; an export limit throws away anything above it;
# - a wear cost, if set, is charged on every kWh the battery delivers.
#
# Nothing here reads Indigo, the network or the clock: the caller hands over
# plain numbers, so the planner runs under tests with no live system.

import math
from array import array

# Levels of stored energy the planner chooses between: the energy between
# the reserve and full is split into steps of at least STEP_KWH, and into
# no fewer than MIN_STEPS and no more than STATE_STEPS of them. The time
# taken grows with the levels times the moves a record allows (power over
# step), so a floor on the step keeps a small, powerful battery quick. On the
# author's records (28 kWh above the reserve, 100 steps of 0.28 kWh) the 223
# days of records there were took about 11 s for ten tariffs (seven different
# sets of prices); a full year would take about 17 s. One tariff over a year
# took about 1 s for a 5 kWh battery at 10 kW and 7 s for 35 kWh at 30 kW.
STATE_STEPS = 100
MIN_STEPS   = 20
STEP_KWH    = 0.25

DEFAULT_ROUND_TRIP_PCT = 90.0
# Used when the records say nothing about the battery's lowest level.
DEFAULT_RESERVE_PCT    = 10.0
# The lowest level seen in a sunny fortnight says only that the reserve is no
# higher than that; this caps the estimate so a summer report does not shut
# most of the battery away.
RESERVE_ESTIMATE_CAP   = 20.0
# Records shorter than this are left out of the power estimate: a few seconds'
# burst over a five-minute record reads as an impossible rate.
_POWER_MIN_HOURS       = 0.2
# The power estimate is this share of the way up the observed charge and
# discharge rates, so one odd record cannot set it.
_POWER_PERCENTILE      = 0.98
# The reserve estimate is this share of the way up the state-of-charge
# readings, so a lone glitch reading of 0% cannot set it.
_RESERVE_PERCENTILE    = 0.01
# Total change in state of charge (percentage points) needed before the size
# estimate is trusted.
_MIN_SOC_TRAVEL        = 20.0

# What a kWh left in the battery at the end is worth, in pence (see plan()).
_KEEP_P_PER_KWH        = 0.01

INF = float("inf")


# ---------------------------------------------------------------------------
# Estimates from the records
# ---------------------------------------------------------------------------
# Row layout is tariff_engine._load_timeseries: 0 slot_start, 1 slot_end,
# 2 grid import, 3 grid export, 4 pv, 5 home, 6 soc start %, 7 soc end %,
# 8 battery net kWh (+ charging), 9 price, 10 action, 11 charge kWh,
# 12 discharge kWh (11 and 12 are None on older databases).

def kwh_per_pct(rows):
    """How many kWh one percent of state of charge holds, estimated from the
    records (battery energy over change in state of charge), or None."""
    energy = change = 0.0
    for row in rows:
        net, s0, s1 = row[8], row[6], row[7]
        if net is None or s0 is None or s1 is None or s1 == s0:
            continue
        energy += abs(net)
        change += abs(s1 - s0)
    if change <= 0 or energy <= 0:
        return None
    return energy / change


def _soc_travel(rows):
    return sum(abs(r[7] - r[6]) for r in rows if r[6] is not None and r[7] is not None)


def _percentile(values, share):
    """The value share of the way up the sorted values (nearest rank)."""
    values = sorted(values)
    if not values:
        return None
    return values[min(len(values) - 1, int(share * (len(values) - 1) + 0.5))]


def estimate_battery(rows, spans):
    """What the records say about the battery.

    rows:  _load_timeseries rows
    spans: [(start_epoch, end_epoch), ...] beside them

    Returns {"capacity_kwh", "power_kw", "reserve_pct", "start_soc_pct"};
    any value the records cannot support is None."""
    out = {"capacity_kwh": None, "power_kw": None, "reserve_pct": None,
           "start_soc_pct": None}
    per_pct = kwh_per_pct(rows)
    if per_pct and _soc_travel(rows) >= _MIN_SOC_TRAVEL:
        out["capacity_kwh"] = round(per_pct * 100.0, 1)

    rates = []
    for row, (s, e) in zip(rows, spans):
        hours = (e - s) / 3600.0
        if hours < _POWER_MIN_HOURS:
            continue
        net = row[8] or 0.0
        chg = row[11] if len(row) > 11 and row[11] is not None else max(0.0, net)
        dis = row[12] if len(row) > 12 and row[12] is not None else max(0.0, -net)
        rate = max(abs(chg), abs(dis)) / hours
        if rate > 0.05:
            rates.append(rate)
    power = _percentile(rates, _POWER_PERCENTILE)
    if power:
        out["power_kw"] = round(power, 1)

    # The reserve is read from the low end of the readings, not the lowest one:
    # the author's records hold three lone 0% readings in seven months (May,
    # July and October 2026) while the battery never really went below 15%.
    socs = [v for r in rows for v in (r[6], r[7]) if v is not None]
    if socs:
        low = _percentile(socs, _RESERVE_PERCENTILE)
        out["reserve_pct"] = max(0.0, float(min(math.floor(low), RESERVE_ESTIMATE_CAP)))
    for r in rows:
        if r[6] is not None:
            out["start_soc_pct"] = float(r[6])
            break
    return out


def _number(value):
    """A setting as a float, or None when blank or not a number."""
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def resolve(settings, estimate):
    """The planner's parameters from the user's settings, falling back to the
    estimates from the records.

    settings: {"capacity_kwh", "power_kw", "round_trip_pct", "reserve_pct",
               "export_allowed", "export_limit_kw", "wear_p"}; blank or
               missing values fall back
    estimate: estimate_battery()'s answer

    Returns (params, sources, reason). params is None, with reason saying
    why in plain English, when there is no battery to plan."""
    settings = settings or {}
    sources = {}

    def pick(name, lo, hi, default=None):
        value = _number(settings.get(name))
        if value is not None and lo <= value <= hi:
            sources[name] = "setting"
            return value
        est = estimate.get(name)
        if est is not None:
            sources[name] = "records"
            return est
        if default is not None:
            sources[name] = "default"
        return default

    capacity = pick("capacity_kwh", 0.5, 1000.0)
    if not capacity:
        return None, sources, ("the records do not show a battery moving enough to "
                               "measure its size, and no size is set in Configure")
    power = pick("power_kw", 0.1, 100.0)
    if not power:
        return None, sources, ("the records do not show the battery charging or "
                               "discharging, and no power is set in Configure")
    reserve = pick("reserve_pct", 0.0, 95.0, DEFAULT_RESERVE_PCT)

    rt = _number(settings.get("round_trip_pct"))
    if rt is not None and 50.0 <= rt <= 100.0:
        sources["round_trip_pct"] = "setting"
    else:
        rt = DEFAULT_ROUND_TRIP_PCT
        sources["round_trip_pct"] = "default"

    limit = _number(settings.get("export_limit_kw"))
    if limit is not None and not (0.0 <= limit <= 100.0):
        limit = None
    sources["export_limit_kw"] = "setting" if limit is not None else "none"

    wear = _number(settings.get("wear_p"))
    if wear is None or not (0.0 <= wear <= 100.0):
        wear = 0.0
    allowed = settings.get("export_allowed", True)
    allowed = allowed if isinstance(allowed, bool) else str(allowed).strip().lower() in (
        "true", "1", "yes", "on")

    start = estimate.get("start_soc_pct")
    start = reserve if start is None else min(100.0, max(reserve, start))
    params = {
        "capacity_kwh":    float(capacity),
        "power_kw":        float(power),
        "round_trip_pct":  float(rt),
        "reserve_pct":     float(reserve),
        "start_soc_pct":   float(start),
        "export_allowed":  bool(allowed),
        "export_limit_kw": limit,
        "wear_p":          float(wear),
    }
    return params, sources, ""


# ---------------------------------------------------------------------------
# The planner
# ---------------------------------------------------------------------------

def fill_prices(prices):
    """A copy with each missing price (None) taken from the record before, or
    for leading gaps the first known one. Returns (filled, how_many_filled);
    filled is None when no record has a price."""
    known = next((p for p in prices if p is not None), None)
    if known is None:
        return None, len(prices)
    out, filled, last = [], 0, known
    for p in prices:
        if p is None:
            out.append(last)
            filled += 1
        else:
            out.append(p)
            last = p
    return out, filled


class _Model:
    """One tariff's planning problem: the records and the battery. Levels of
    stored energy are counted in steps above the reserve; a move is a change
    of level, which may be a fraction of a step."""

    def __init__(self, loads, hours, imp, exp, params):
        self.loads  = loads
        self.hours  = hours
        self.imp    = imp
        self.exp    = exp
        cap         = params["capacity_kwh"]
        self.cap    = cap
        self.floor_kwh = params["reserve_pct"] / 100.0 * cap
        usable      = cap - self.floor_kwh
        steps       = _steps_for(usable, params["power_kw"])
        self.step   = usable / steps
        self.size   = steps + 1
        start_kwh   = params["start_soc_pct"] / 100.0 * cap - self.floor_kwh
        self.start  = min(steps, max(0, int(round(start_kwh / self.step))))
        self.idle   = set()
        self.eta    = math.sqrt(params["round_trip_pct"] / 100.0)
        self.power  = params["power_kw"]
        self.export_allowed = params["export_allowed"]
        self.limit  = params["export_limit_kw"]
        self.wear   = params["wear_p"]

    def flows(self, r, move):
        """(grid import kWh, export paid kWh, export thrown away kWh,
        battery AC kWh: + charging, - discharging) for a change of `move`
        steps in record r, or None if the change is not allowed."""
        stored = move * self.step
        ac = stored / self.eta if stored > 0 else stored * self.eta
        load = self.loads[r]
        net = load + ac
        if ac < 0 and not self.export_allowed and net < min(load, 0.0) - 1e-9:
            return None
        imp = net if net > 0 else 0.0
        exp = -net if net < 0 else 0.0
        if self.limit is not None:
            paid = min(exp, self.limit * self.hours[r])
        else:
            paid = exp
        return imp, paid, exp - paid, ac

    def cost(self, r, move):
        f = self.flows(r, move)
        if f is None:
            return INF
        imp, paid, _waste, ac = f
        return imp * self.imp[r] - paid * self.exp[r] + (self.wear * -ac if ac < 0 else 0.0)

    def limits(self, r):
        """(most it can rise, most it can fall) in record r, in steps."""
        h = self.hours[r]
        return (min(self.power * h * self.eta / self.step, self.size - 1),
                min(self.power * h / self.eta / self.step, self.size - 1))

    def choices(self, r):
        """[(move in steps, cost), ...] for record r: every whole step the
        power allows, plus the exact moves the best plan is usually made of,
        which seldom fall on a whole step: full power either way, soaking up
        exactly the spare solar, covering exactly the house, and charging
        exactly the spare solar above the export limit. A record outside the
        comparison (see plan()) allows only standing still."""
        if r in self.idle:
            return [(0, self.cost(r, 0))]
        h = self.hours[r]
        up, down = self.limits(r)
        moves = set(range(-min(self.size - 1, int(down + 1e-9)),
                          min(self.size - 1, int(up + 1e-9)) + 1))
        moves.add(up)
        moves.add(-down)
        load = self.loads[r]
        if load < 0:
            moves.add(min(-load * self.eta / self.step, up))
            if self.limit is not None and -load > self.limit * h:
                moves.add(min((-load - self.limit * h) * self.eta / self.step, up))
        elif load > 0:
            moves.add(-min(load / self.eta / self.step, down))
        return [(m, self.cost(r, m)) for m in sorted(moves)]


def _steps_for(usable_kwh, power_kw=None):
    """How many steps the energy between the reserve and full is split into:
    steps of STEP_KWH, or smaller for a slow battery so that full power for
    half an hour is at least four steps (a battery that moved less than one
    step a record planned badly)."""
    step = STEP_KWH
    if power_kw:
        step = min(step, power_kw * 0.5 / 4.0)
    return max(MIN_STEPS, min(STATE_STEPS, int(math.ceil(usable_kwh / step - 1e-9))))


class PlanError(Exception):
    """The planner could not keep to its own rules. It should never happen;
    the caller reports the tariff as not re-planned rather than show a
    figure that broke them."""


def _shifted(values, move, size):
    """values[i + move] for every level i, read between whole levels by a
    straight line; INF where i + move falls outside the battery."""
    k = math.floor(move)
    w = move - k
    if w > 1 - 1e-9:          # a hair below a whole step is that step
        k, w = k + 1, 0.0
    out = [INF] * size
    first = max(0, -k)
    if w < 1e-9:
        last = min(size - 1, size - 1 - k)
        if last >= first:
            out[first:last + 1] = values[first + k:last + k + 1]
        return out
    last = min(size - 1, size - 2 - k)
    if last >= first:
        a = values[first + k:last + k + 1]
        b = values[first + k + 1:last + k + 2]
        v = 1.0 - w
        out[first:last + 1] = [v * x + w * y for x, y in zip(a, b)]
    return out


def _value_at(values, level):
    """values read at a level that may lie between whole levels (by a
    straight line), or INF outside the battery. A hair either side of a
    whole level is that level, as in _shifted, so the forward pass reads
    exactly what the backward pass counted on."""
    top = len(values) - 1
    if level < -1e-9 or level > top + 1e-9:
        return INF
    k = math.floor(level)
    w = level - k
    if w > 1 - 1e-9:
        k, w = k + 1, 0.0
    if w < 1e-9:
        return values[k] if 0 <= k <= top else INF
    if k < 0 or k + 1 > top:
        return INF
    return (1.0 - w) * values[k] + w * values[k + 1]


def plan(loads, hours, imp, exp, params, counted=None):
    """The cheapest battery plan for one tariff, and what it costs.

    loads:   house use minus solar per record, kWh (negative = spare solar)
    hours:   each record's length in hours
    imp/exp: import and export price per record, pence per kWh; no None
             (see fill_prices)
    params:  resolve()'s answer
    counted: per record, whether it counts in the totals (the comparison's
             common half-hours); None = all. In a record that does not
             count the battery stands still: its prices there are only
             copies of a neighbour's, and a plan built on them could store
             energy at a price the totals never see.

    Returns a dict of totals over the counted records: import_p, export_p,
    wear_p, net_p (import - export + wear), import_kwh, export_kwh,
    wasted_kwh (export thrown away at the limit), grid_charge_kwh (battery
    charge taken from the grid), charge_kwh and discharge_kwh (battery, AC
    side), resold_kwh (export beyond the solar the house had spare, so at
    least that much was bought from the grid and sold back), plus
    start_soc_pct and end_soc_pct for the whole run and step_kwh. Raises
    PlanError if the plan would break its own rules."""
    n = len(loads)
    model = _Model(loads, hours, imp, exp, params)
    size = model.size
    top = size - 1
    if counted is not None:
        model.idle = {r for r in range(n) if not counted[r]}

    # Backward pass: best[r][j] is the cheapest cost from the start of record r
    # to the end of the period from level j, read between levels by a
    # straight line. The plan must end with at least what it started with.
    # Each kWh left at the end is worth a hundredth of a penny, far too
    # little to buy for, so that where storing spare solar and throwing it
    # away cost the same, the plan stores it.
    keep = _KEEP_P_PER_KWH * model.step
    later = [-keep * j if j >= model.start else INF for j in range(size)]
    best = [None] * (n + 1)
    best[n] = array("d", later)
    for r in range(n - 1, -1, -1):
        here = [INF] * size
        for move, c in model.choices(r):
            if c == INF:
                continue
            here = list(map(min, here, [c + v for v in _shifted(later, move, size)]))
        later = here
        best[r] = array("d", later)

    # Forward pass: follow the cheapest choice from the starting level. Of
    # equal choices the smallest change wins, so the battery does not cycle
    # for nothing. The level can fall between whole levels here, so besides
    # the record's own moves it may also move onto a whole level: the one
    # above or below, full, or where it started. Moving onto full is what
    # keeps a plan that must end full able to (a move the backward pass
    # counted on from the whole level below can overshoot from in between).
    t = {"import_p": 0.0, "export_p": 0.0, "wear_p": 0.0, "import_kwh": 0.0,
         "export_kwh": 0.0, "wasted_kwh": 0.0, "grid_charge_kwh": 0.0,
         "charge_kwh": 0.0, "discharge_kwh": 0.0}
    spare = 0.0
    j = float(model.start)
    for r in range(n):
        nxt = best[r + 1]
        pick, pick_val = None, INF
        options = model.choices(r)
        if r not in model.idle:
            up, down = model.limits(r)
            for target in {math.floor(j), math.ceil(j), top, model.start}:
                move = target - j
                if -down - 1e-9 <= move <= up + 1e-9 and abs(move) > 1e-12:
                    options.append((move, model.cost(r, move)))
        for move, c in options:
            if c == INF:
                continue
            level = j + move
            if level < -1e-9 or level > size - 1 + 1e-9:
                continue
            val = c + _value_at(nxt, level)
            if val == INF:
                continue
            tol = 1e-9 * max(1.0, abs(val))
            if pick is None or val < pick_val - tol or (
                    abs(val - pick_val) <= tol and abs(move) < abs(pick)):
                pick, pick_val = move, val
        if pick is None:
            raise PlanError(f"no allowed move in record {r}")
        imp_k, paid, waste, ac = model.flows(r, pick)
        j = min(max(j + pick, 0.0), float(top))
        if counted is not None and not counted[r]:
            continue
        spare += max(0.0, -loads[r])
        t["import_p"]   += imp_k * imp[r]
        t["export_p"]   += paid * exp[r]
        if ac < 0:
            t["wear_p"]        += -ac * model.wear
            t["discharge_kwh"] += -ac
        else:
            t["charge_kwh"]      += ac
            t["grid_charge_kwh"] += min(ac, imp_k)
        t["import_kwh"] += imp_k
        t["export_kwh"] += paid
        t["wasted_kwh"] += waste

    if j < model.start - 1e-6:
        raise PlanError(f"the plan ends at level {j:.3f}, below where it started "
                        f"({model.start})")
    t["resold_kwh"] = max(0.0, t["export_kwh"] - spare)
    cap = params["capacity_kwh"]
    out = {k: round(v, 3 if k.endswith("_kwh") else 2) for k, v in t.items()}
    out["net_p"] = round(t["import_p"] - t["export_p"] + t["wear_p"], 2)
    out["start_soc_pct"] = round((model.floor_kwh + model.start * model.step) / cap * 100.0, 1)
    out["end_soc_pct"] = round((model.floor_kwh + j * model.step) / cap * 100.0, 1)
    out["step_kwh"] = round(model.step, 3)
    return out
