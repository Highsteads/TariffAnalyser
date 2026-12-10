#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    test_battery_replan.py
# Description: Tests for the battery re-plan (v1.14): the planner against
#              small made-up cases whose cheapest plan can be worked out by
#              hand, the estimates and fallbacks, the comparison's replan
#              block, the report section and the plugin's settings. Every
#              fixture here is invented; none is a recording.
# Author:      CliveS & Claude Opus 5.5
# Date:        10-12-2026 13:40 UK
# Version:     1.0
#
# Run:  python3 -m pytest tests/test_battery_replan.py -q

import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import date

import pytest

SERVER_PLUGIN = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..",
    "TariffAnalyser.indigoPlugin", "Contents", "Server Plugin"))
sys.path.insert(0, SERVER_PLUGIN)

import battery_replan as br      # noqa: E402
import report_generator as rg    # noqa: E402
import tariff_engine as te       # noqa: E402


def _params(**over):
    p = {"capacity_kwh": 10.0, "power_kw": 5.0, "round_trip_pct": 100.0,
         "reserve_pct": 0.0, "start_soc_pct": 0.0, "export_allowed": True,
         "export_limit_kw": None, "wear_p": 0.0}
    p.update(over)
    return p


def _plan(loads, imp, exp=None, counted=None, **over):
    n = len(loads)
    return br.plan(loads, [1.0] * n, imp, exp or [0.0] * n, _params(**over), counted)


# ---------------------------------------------------------------------------
# The planner: known answers
# ---------------------------------------------------------------------------

def test_charges_at_night_for_the_dear_hours():
    # 4 kWh needed in two dear hours; charge it in the two cheap ones first.
    t = _plan([0, 0, 2, 2], [5, 5, 30, 30])
    assert t["net_p"] == pytest.approx(20.0, abs=0.01)
    assert t["grid_charge_kwh"] == pytest.approx(4.0, abs=0.01)
    assert t["discharge_kwh"] == pytest.approx(4.0, abs=0.01)


def test_round_trip_loss_is_paid_for():
    # 81% round trip: 4 kWh out needs 4 / 0.81 in, at 5p. Charging moves in
    # whole steps (here 0.25 kWh), so allow one step's price.
    t = _plan([0, 0, 2, 2], [5, 5, 30, 30], round_trip_pct=81.0)
    assert t["net_p"] == pytest.approx(4 / 0.81 * 5, abs=0.25 / 0.9 * 5 + 0.01)
    assert t["net_p"] >= 4 / 0.81 * 5 - 1e-6


def test_flat_prices_never_charge_from_the_grid():
    t = _plan([2, 2, 2, 2], [20, 20, 20, 20], round_trip_pct=90.0)
    assert t["net_p"] == pytest.approx(160.0, abs=0.01)
    assert t["grid_charge_kwh"] == pytest.approx(0.0, abs=1e-6)
    assert t["charge_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_wear_can_make_the_battery_not_worth_using():
    t = _plan([0, 0, 2, 2], [5, 5, 30, 30], wear_p=50.0)
    assert t["net_p"] == pytest.approx(120.0, abs=0.01)
    assert t["discharge_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_power_limit_holds():
    # Only 2 kWh can go in during the cheap hour at 2 kW, and only 2 kWh can
    # come out in each dear one.
    t = _plan([0, 2, 2], [5, 30, 30], power_kw=2.0)
    assert t["net_p"] == pytest.approx(2 * 5 + 2 * 30, abs=0.01)
    t = _plan([0, 0, 4], [5, 5, 30], power_kw=2.0)
    assert t["net_p"] == pytest.approx(2 * 5 + 2 * 30, abs=0.01)


def test_soaks_up_exactly_the_spare_solar():
    # 1.05 kWh spare at a 0p export price, 81% round trip: 0.945 kWh stored,
    # which is not a whole step, then exactly the 0.8505 kWh the house needs.
    t = _plan([-1.05, 0.8505], [30, 30], [0, 0], round_trip_pct=81.0)
    assert t["net_p"] == pytest.approx(0.0, abs=0.05)


def test_reserve_holds():
    # Starting at the reserve, the battery cannot discharge first and refill
    # later; with no reserve it can.
    held = _plan([2, 0], [30, 5], reserve_pct=50.0, start_soc_pct=50.0)
    free = _plan([2, 0], [30, 5], reserve_pct=0.0, start_soc_pct=50.0)
    assert held["net_p"] == pytest.approx(60.0, abs=0.01)
    assert free["net_p"] == pytest.approx(10.0, abs=0.01)


def test_ends_with_at_least_what_it_started_with():
    t = _plan([2, 2], [30, 30], start_soc_pct=100.0)
    assert t["net_p"] == pytest.approx(120.0, abs=0.01)
    assert t["end_soc_pct"] >= t["start_soc_pct"]


def test_sells_stored_energy_only_when_allowed():
    # Buy at 10p, sell at 20p: worth it only if the battery may export.
    yes = _plan([0, 0], [10, 10], [0, 20], start_soc_pct=50.0)
    no = _plan([0, 0], [10, 10], [0, 20], start_soc_pct=50.0, export_allowed=False)
    assert yes["net_p"] == pytest.approx(50 - 100, abs=0.01)
    assert yes["resold_kwh"] == pytest.approx(5.0, abs=0.01)
    assert no["net_p"] == pytest.approx(0.0, abs=0.01)
    assert no["export_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_battery_not_allowed_to_export_still_lets_solar_out():
    t = _plan([-3], [10], [15], export_allowed=False, start_soc_pct=100.0)
    assert t["export_kwh"] == pytest.approx(3.0, abs=0.01)
    assert t["resold_kwh"] == pytest.approx(0.0, abs=1e-6)    # it was all solar
    assert t["net_p"] == pytest.approx(-45.0, abs=0.01)


def test_export_limit_stores_what_would_be_thrown_away():
    # 4 kWh spare solar, 1 kW limit: export 1, store the other 3, lose none.
    t = _plan([-4], [10], [10], export_limit_kw=1.0)
    assert t["export_kwh"] == pytest.approx(1.0, abs=0.01)
    assert t["wasted_kwh"] == pytest.approx(0.0, abs=0.01)
    assert t["charge_kwh"] == pytest.approx(3.0, abs=0.01)
    # The same with 3.05 kWh over the limit and losses, so the store is not a
    # whole step.
    t = _plan([-4.05], [10], [10], export_limit_kw=1.0, round_trip_pct=81.0)
    assert t["wasted_kwh"] < 0.005


def test_export_limit_throws_away_what_a_full_battery_cannot_take():
    t = _plan([-4], [10], [10], export_limit_kw=1.0, start_soc_pct=100.0)
    assert t["export_p"] == pytest.approx(10.0, abs=0.01)
    assert t["wasted_kwh"] == pytest.approx(3.0, abs=0.01)


def test_counted_records_only_are_totalled():
    # The battery stands still in the record that does not count, so it only
    # charges for the one dear record that does.
    t = _plan([0, 0, 2, 2], [5, 5, 30, 30], counted=[True, True, True, False])
    assert t["import_kwh"] == pytest.approx(2.0, abs=0.01)
    assert t["discharge_kwh"] == pytest.approx(2.0, abs=0.01)


def test_no_charging_at_a_copied_price_outside_the_comparison():
    # The first record's price is only a copy (it is outside the common
    # half-hours); a negative one must not fill the battery for free.
    t = _plan([0, 2], [-50, 30], counted=[False, True])
    assert t["net_p"] == pytest.approx(60.0, abs=0.01)
    assert t["charge_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_a_battery_that_starts_full_ends_full():
    # Half-hour records and losses put the level between whole steps; the
    # plan must still end full (found by the review of c455522).
    loads = [0.5] * 48
    imp = [13.9 if 4 <= i < 10 else 32.5 if 32 <= i < 38 else 23.2 for i in range(48)]
    exp = [4.2 if 4 <= i < 10 else 27.7 if 32 <= i < 38 else 9.7 for i in range(48)]
    p = _params(capacity_kwh=13.5, power_kw=5.0, round_trip_pct=90.0, reserve_pct=10.0,
                start_soc_pct=100.0)
    t = br.plan(loads, [0.5] * 48, imp, exp, p)
    assert t["end_soc_pct"] >= t["start_soc_pct"] - 1e-9
    p99 = dict(p, start_soc_pct=99.0)
    t99 = br.plan(loads, [0.5] * 48, imp, exp, p99)
    # Starting a little lower can only cost the same or less, never much more.
    assert t["net_p"] <= t99["net_p"] + 15.0


def test_plans_keep_every_rule_on_random_cases():
    import random
    rng = random.Random(11)
    for case in range(60):
        n = rng.choice([12, 48])
        h = rng.choice([0.5, 1 / 12, 0.4])
        loads = [rng.uniform(-3, 3) for _ in range(n)]
        imp = [rng.uniform(-5, 40) for _ in range(n)]
        exp = [rng.uniform(0, 30) for _ in range(n)]
        p = _params(capacity_kwh=rng.choice([5.0, 13.5, 35.0]),
                    power_kw=rng.choice([3.0, 5.0, 10.0]),
                    round_trip_pct=rng.choice([85.0, 90.0, 100.0]),
                    reserve_pct=rng.choice([0.0, 10.0, 20.0, 80.0]),
                    start_soc_pct=rng.choice([100.0, 99.7, 50.0, 0.0]),
                    export_allowed=rng.random() < 0.5,
                    export_limit_kw=rng.choice([None, 0.0, 2.0]))
        p["start_soc_pct"] = max(p["start_soc_pct"], p["reserve_pct"])
        counted = [rng.random() < 0.9 for _ in range(n)]
        t = br.plan(loads, [h] * n, imp, exp, p, counted)
        assert t["end_soc_pct"] >= t["start_soc_pct"] - 1e-6, case
        assert t["charge_kwh"] >= 0 and t["discharge_kwh"] >= 0
        if p["export_limit_kw"] == 0.0:
            assert t["export_kwh"] == pytest.approx(0.0, abs=1e-6)


def test_reading_between_levels_matches_both_passes():
    # The forward pass (_value_at) must read exactly what the backward pass
    # (_shifted) counted on, including a hair either side of a whole level.
    import random
    rng = random.Random(3)
    inf = br.INF
    for _ in range(300):
        size = rng.randint(2, 8)
        values = [inf if rng.random() < 0.3 else rng.uniform(-5, 5) for _ in range(size)]
        move = rng.choice([rng.uniform(-size, size), rng.randint(-size, size) - 1e-12,
                           rng.randint(-size, size) + 1e-12])
        shifted = br._shifted(values, move, size)
        for i in range(size):
            got = br._value_at(values, i + move)
            if shifted[i] == inf:
                assert got == inf
            else:
                assert got == pytest.approx(shifted[i], abs=1e-9)


def test_a_plan_ending_below_its_start_is_refused(monkeypatch):
    # Blind the forward pass to the end rule: it must refuse, not report.
    def blind(values, level):
        top = len(values) - 1
        return 0.0 if -1e-9 <= level <= top + 1e-9 else br.INF
    monkeypatch.setattr(br, "_value_at", blind)
    with pytest.raises(br.PlanError):
        _plan([2, 2], [30, 30], start_soc_pct=100.0)


def test_step_size_follows_the_battery():
    assert br._steps_for(5.0) == 20
    assert br._steps_for(10.0) == 40
    assert br._steps_for(28.0) == 100
    assert br._steps_for(0.4) == br.MIN_STEPS
    # A slow battery gets finer steps: 0.6 kW for half an hour is four steps.
    assert br._steps_for(10.0, 0.6) == 100
    assert br._steps_for(10.0, 10.0) == 40


def test_a_slow_battery_still_plans_well():
    # 0.5 kW, half-hour records: 0.25 kWh a record at most. Cheap first half,
    # dear second half; it should store all it can and use it.
    n = 8
    loads = [0.0] * 4 + [0.5] * 4
    imp = [5.0] * 4 + [30.0] * 4
    t = br.plan(loads, [0.5] * n, imp, [0.0] * n,
                _params(power_kw=0.5, round_trip_pct=100.0))
    assert t["net_p"] == pytest.approx(1.0 * 5 + 1.0 * 30, abs=0.05)


def test_planner_never_beats_the_rules_on_random_cases():
    # Whatever the prices, the plan can be no cheaper than the cheapest
    # possible import (every kWh at the lowest price) less every kWh of
    # spare solar sold at the highest export price.
    import random
    rng = random.Random(7)
    for _ in range(20):
        n = 24
        loads = [rng.uniform(-3, 3) for _ in range(n)]
        imp = [rng.uniform(5, 40) for _ in range(n)]
        exp = [rng.uniform(0, 20) for _ in range(n)]
        t = br.plan(loads, [0.5] * n, imp, exp,
                    _params(round_trip_pct=90.0, start_soc_pct=40.0, reserve_pct=10.0))
        need = sum(max(0, x) for x in loads)
        spare = sum(max(0, -x) for x in loads)
        assert t["net_p"] >= need * min(imp) / 1.0 - spare * max(exp) - 1e-6
        assert t["end_soc_pct"] >= t["start_soc_pct"] - 1e-9


# ---------------------------------------------------------------------------
# Prices, estimates and settings
# ---------------------------------------------------------------------------

def test_fill_prices():
    assert br.fill_prices([None, 5, None, 7]) == ([5, 5, 5, 7], 2)
    assert br.fill_prices([None, None]) == (None, 2)


def _row(soc0, soc1, net, chg=None, dis=None):
    return ("2026-07-01T00:00:00", "2026-07-01T00:30:00", 0, 0, 0, 0,
            soc0, soc1, net, None, "", chg, dis)


def test_estimates_size_power_reserve_and_start():
    rows, spans = [], []
    soc = 40.0
    for i in range(200):
        step = 1.0 if i % 2 == 0 else -1.0
        rows.append(_row(soc, soc + step, 0.35 * step,
                         5.0 if step > 0 else 0.0, 5.0 if step < 0 else 0.0))
        spans.append((i * 1800, (i + 1) * 1800))
        soc += step
    est = br.estimate_battery(rows, spans)
    assert est["capacity_kwh"] == pytest.approx(35.0, abs=0.5)
    assert est["power_kw"] == pytest.approx(10.0, abs=0.01)
    assert est["reserve_pct"] == 20.0          # 40% seen, capped at 20
    assert est["start_soc_pct"] == 40.0


def test_reserve_estimate_ignores_a_lone_zero():
    rows = [_row(15.0 + (i % 5), 16.0 + (i % 5), 0.1) for i in range(300)]
    rows[10] = _row(0.0, 16.0, 0.1)
    est = br.estimate_battery(rows, [(0, 1800)] * len(rows))
    assert est["reserve_pct"] == 15.0


def test_too_little_movement_gives_no_size():
    rows = [_row(50.0, 51.0, 0.35)] * 5
    assert br.estimate_battery(rows, [(0, 1800)] * 5)["capacity_kwh"] is None


def test_resolve_prefers_settings_then_records_then_defaults():
    est = {"capacity_kwh": 35.0, "power_kw": 10.0, "reserve_pct": 15.0, "start_soc_pct": 5.0}
    params, src, why = br.resolve({"capacity_kwh": "13.5", "power_kw": "",
                                   "export_allowed": "false"}, est)
    assert why == ""
    assert params["capacity_kwh"] == 13.5 and src["capacity_kwh"] == "setting"
    assert params["power_kw"] == 10.0 and src["power_kw"] == "records"
    assert params["round_trip_pct"] == 90.0 and src["round_trip_pct"] == "default"
    assert params["export_allowed"] is False
    assert params["start_soc_pct"] == 15.0      # raised to the reserve
    params, src, _ = br.resolve({"capacity_kwh": "5000", "power_kw": "3"},
                                {"capacity_kwh": None, "power_kw": None,
                                 "reserve_pct": None, "start_soc_pct": None})
    assert params is None                       # 5000 kWh is refused, nothing to fall back on


def test_resolve_explains_a_missing_battery():
    params, _src, why = br.resolve({}, {"capacity_kwh": None, "power_kw": None,
                                        "reserve_pct": None, "start_soc_pct": None})
    assert params is None and "size" in why
    params, src, _ = br.resolve({"capacity_kwh": "10", "power_kw": "5"},
                                {"capacity_kwh": None, "power_kw": None,
                                 "reserve_pct": None, "start_soc_pct": None})
    assert params["reserve_pct"] == br.DEFAULT_RESERVE_PCT and src["reserve_pct"] == "default"


def test_flat_export_days():
    rec = {"2026-07-01": 15.0, "2026-07-02": 15.0, "2026-07-03": 21.4, "2026-07-04": 19.8}
    assert te.flat_export_days(rec) == {"2026-07-01", "2026-07-02"}


# ---------------------------------------------------------------------------
# The comparison
# ---------------------------------------------------------------------------

def _timeseries(tmp):
    """One July day: solar at midday, house use evening and night, battery
    moving 0.1 kWh per percent (a 10 kWh battery) between 30% and 80%."""
    path = os.path.join(tmp, "ts.db")
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE halfhourly (
        slot_start TEXT, slot_end TEXT, grid_import_kwh REAL, grid_export_kwh REAL,
        pv_kwh REAL, home_kwh REAL, battery_soc_start_pct REAL, battery_soc_end_pct REAL,
        battery_net_kwh REAL, tracker_price_p REAL, manager_action TEXT)""")
    soc = 30.0
    for h in range(24):
        for m in (0, 30):
            s = f"2026-07-01T{h:02d}:{m:02d}:00"
            e = f"2026-07-01T{h:02d}:{m + 29:02d}:59"
            pv = 1.5 if 9 <= h < 15 else 0.0
            home = 0.6
            net = 0.5 if 9 <= h < 14 else (-0.5 if 17 <= h < 22 else 0.0)
            grid = home + net - pv
            soc1 = soc + net * 10.0
            con.execute("INSERT INTO halfhourly VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (s, e, max(0, grid), max(0, -grid), pv, home, soc, soc1, net,
                         25.0, ""))
            soc = soc1
    con.commit()
    con.close()
    return path


@pytest.fixture
def tmp():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _compare(tmp, battery):
    return te.run_comparison(_timeseries(tmp), "", "F", date(2026, 7, 1), date(2026, 7, 1),
                             import_tariff_keys=["tracker", "go", "cosy", "ofgem_cap"],
                             recorded_export={}, battery=battery)


def test_no_battery_setting_leaves_the_comparison_as_it_was(tmp):
    c = _compare(tmp, None)
    assert c["replan"] is None
    assert all(r.get("replan_total_p") is None for r in c["results"])


def test_switched_off_says_so(tmp):
    c = _compare(tmp, {"enabled": False})
    assert c["replan"]["available"] is False
    assert "switched off" in c["replan"]["reason"]
    assert all(r.get("replan_total_p") is None for r in c["results"])


def test_re_plan_adds_figures_to_every_priced_row(tmp):
    c = _compare(tmp, {"enabled": True, "power_kw": "1", "round_trip_pct": "100"})
    rp = c["replan"]
    assert rp["available"] is True
    assert rp["params"]["capacity_kwh"] == pytest.approx(10.0, abs=0.1)
    assert rp["sources"]["capacity_kwh"] == "records"
    assert rp["sources"]["power_kw"] == "setting"
    rows = {r["tariff_key"]: r for r in c["results"] if r.get("replan_total_p") is not None}
    assert {"go", "cosy", "ofgem_cap", "tracker"} <= set(rows)
    for r in rows.values():
        assert r["replan_change_p"] == pytest.approx(r["replan_total_p"] - r["total_cost_p"],
                                                     abs=0.01)
    # The recorded plan is one the model could have chosen (no losses, within
    # the power and size), so re-planning can only make each row cheaper.
    for r in rows.values():
        assert r["replan_total_p"] <= r["total_cost_p"] + 0.01
    # Go's cheap night is worth more to a re-planned battery than to a flat tariff.
    assert rows["go"]["replan_change_p"] < rows["ofgem_cap"]["replan_change_p"] + 1e-6
    assert rp["own_gap_p"] == pytest.approx(rows["tracker"]["replan_change_p"], abs=0.01)


def test_own_row_export_follows_the_flux_pairing(tmp):
    c = te.run_comparison(_timeseries(tmp), "", "F", date(2026, 7, 1), date(2026, 7, 1),
                          import_tariff_keys=["tracker", "flux"],
                          current_tariff_name="Octopus Flux",
                          recorded_export={"2026-07-01": 99.0}, battery={"enabled": True})
    assert c["replan"]["own_export_key"] == "flux_export"
    assert c["replan"]["own_export_flat_days"] == []
    # The day's 99p is an average, so the re-plan of your row does not sell
    # at it: Flux Export pays well under that in every band.
    own = next(r for r in c["results"] if r["tariff_key"] == "tracker")
    kwh = own["replan_kwh"]["export_kwh"]
    assert kwh > 0 and own["replan_export_p"] / kwh < 60


def test_a_day_near_a_band_price_is_not_taken_as_flat(tmp):
    # The plugin's own peak price can be a little behind what was recorded.
    peak = te.EXPORT_TARIFFS["flux_export"]["peak_p"] * 1.03
    c = te.run_comparison(_timeseries(tmp), "", "F", date(2026, 7, 1), date(2026, 7, 1),
                          import_tariff_keys=["tracker"], current_tariff_name="Octopus Flux",
                          recorded_export={"2026-06-30": peak, "2026-07-01": peak},
                          battery={"enabled": True})
    assert c["replan"]["own_export_flat_days"] == []


def test_a_day_at_a_band_price_is_not_taken_as_flat(tmp):
    # Two Flux days that only sold in the peak band both record the peak
    # price; that is not a flat export tariff.
    peak = te.EXPORT_TARIFFS["flux_export"]["peak_p"]
    c = te.run_comparison(_timeseries(tmp), "", "F", date(2026, 7, 1), date(2026, 7, 1),
                          import_tariff_keys=["tracker"], current_tariff_name="Octopus Flux",
                          recorded_export={"2026-06-30": peak, "2026-07-01": peak},
                          battery={"enabled": True})
    assert c["replan"]["own_export_flat_days"] == []
    own = next(r for r in c["results"] if r["tariff_key"] == "tracker")
    assert own["replan_export_p"] / own["replan_kwh"]["export_kwh"] < peak - 1


def test_a_plan_that_breaks_its_rules_is_left_out(tmp, monkeypatch):
    def broken(*a, **k):
        raise br.PlanError("test")
    monkeypatch.setattr(br, "plan", broken)
    c = _compare(tmp, {"enabled": True})
    assert c["replan"]["available"] is False
    assert set(c["replan"]["failed"]) >= {"go", "cosy"}
    assert "within the rules" in c["replan"]["reason"]
    assert all(r.get("replan_total_p") is None for r in c["results"])


def test_own_row_keeps_a_flat_recorded_export_price(tmp):
    c = te.run_comparison(_timeseries(tmp), "", "F", date(2026, 7, 1), date(2026, 7, 1),
                          import_tariff_keys=["tracker"], current_tariff_name="Octopus Flux",
                          recorded_export={"2026-06-30": 15.0, "2026-07-01": 15.0},
                          battery={"enabled": True})
    assert c["replan"]["own_export_flat_days"] == ["2026-07-01"]
    own = next(r for r in c["results"] if r["tariff_key"] == "tracker")
    kwh = own["replan_kwh"]["export_kwh"]
    assert kwh > 0 and own["replan_export_p"] / kwh == pytest.approx(15.0, abs=0.01)


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def test_report_section_shows_the_table_and_where_figures_came_from(tmp):
    c = _compare(tmp, {"enabled": True, "power_kw": "1", "wear_p": "2"})
    html = rg.replan_section_html(c)
    assert "With the battery re-planned for each tariff" in html
    assert "best case" in html
    assert "estimated from your records" in html and "your setting" in html
    assert "in wear" in html
    assert "Octopus Go" in html


def test_report_section_explains_why_it_is_missing(tmp):
    html = rg.replan_section_html(_compare(tmp, {"enabled": False}))
    assert "was not re-planned" in html and "switched off" in html
    assert rg.replan_section_html(_compare(tmp, None)) == ""


def test_whole_report_carries_the_section_and_the_right_battery_note(tmp):
    out = os.path.join(tmp, "out")
    for battery, want, unwanted in (
            ({"enabled": True}, "re-plans it for each tariff", "Tick \"Re-plan"),
            (None, "Tick \"Re-plan the battery", "re-plans it for each tariff")):
        c = _compare(tmp, battery)
        path, err = rg.generate_report(c, date(2026, 7, 1), date(2026, 7, 1), out,
                                       "Octopus Outgoing 12p")
        assert err is None
        html = open(path, encoding="utf-8").read()
        assert want in html and unwanted not in html


def test_dearer_own_row_points_at_a_battery_that_ended_low(tmp):
    c = _compare(tmp, {"enabled": True, "power_kw": "1"})
    c["replan"]["recorded_end_soc_pct"] = 20.0
    c["replan"]["params"]["start_soc_pct"] = 30.0
    c["replan"]["own_gap_p"] = 50.0
    html = rg.replan_section_html(c)
    assert "ended the period at 20%" in html
    c["replan"]["recorded_end_soc_pct"] = 30.0
    assert "battery figures below is wrong" in rg.replan_section_html(c)


def test_start_wording_follows_the_records():
    rp = {"params": {"start_soc_pct": 15.0}, "estimate": {"start_soc_pct": 15.0}}
    assert rg.started_as(rp) == ", as yours did"
    rp = {"params": {"start_soc_pct": 20.0}, "estimate": {"start_soc_pct": 5.0}}
    assert "below the lowest" in rg.started_as(rp)
    rp = {"params": {"start_soc_pct": 10.0}, "estimate": {"start_soc_pct": None}}
    assert "do not say" in rg.started_as(rp)


def test_assumption_sentences_cover_export_rules():
    rp = {"params": _params(export_allowed=False, export_limit_kw=0.0, reserve_pct=10.0,
                            start_soc_pct=50.0),
          "sources": {"capacity_kwh": "setting", "power_kw": "records",
                      "reserve_pct": "default", "round_trip_pct": "default"}}
    text = " ".join(rg.replan_assumptions(rp))
    assert "never sells stored energy" in text
    assert "Nothing can be exported" in text
    assert "the plugin's default" in text
