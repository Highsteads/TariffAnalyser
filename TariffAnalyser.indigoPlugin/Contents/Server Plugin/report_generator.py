#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    report_generator.py
# Description: Generates HTML tariff comparison + savings reports and opens
#              them in the default browser.  CSV output was removed in v1.2.
# Author:      CliveS & Codex
# Date:        26-10-2026 15:40 UK
# Version:     1.4

import os
import subprocess
from datetime import date, datetime, timedelta
from collections import Counter

import tariff_engine


def format_pence(p):
    """A price in pence as a person writes it: 12p, 7.5p, 1.63p — never a
    rounded figure that changes the price (the SEG minimum showed as "2p")."""
    try:
        value = float(p)
    except (TypeError, ValueError):
        return "?p"
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text}p"


def export_tariff_label(export_tariff_name, rate_p, flat_rate_known=True):
    """Header text for the export tariff: its real name and the price used.

    flat_rate_known is False for a tariff with no single flat rate (Agile
    Outgoing), which the Energy Summary prices at a stand-in flat rate."""
    price = format_pence(rate_p)
    if not flat_rate_known:
        return (f"{export_tariff_name}, counted at a flat {price} "
                f"(it has no single rate)")
    if price in export_tariff_name:
        return export_tariff_name
    return f"{export_tariff_name} at {price}"


def _join_names(names):
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _uk_date(iso):
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
        return f"{d.day} {d.strftime('%b %Y')}"
    except (TypeError, ValueError):
        return str(iso)


def standing_notes(comparison, actual_label):
    """The report's notes on where each standing charge came from (v1.11),
    as plain sentences. Until v1.11 a single line said standing charges "use
    published rates and may differ", while the actual row used a fixed Tracker
    figure and every Octopus tariff a fixed 53.35p."""
    sources = comparison.get("standing_sources") or {}
    names   = {r["tariff_key"]: r["tariff_name"]
               for r in comparison.get("results", []) if not r.get("insufficient_data")}
    notes = []

    if "tracker" in sources:
        text = (f"{actual_label} uses the standing charge SigenEnergyManager "
                f"recorded for each day, which is what you paid.")
        missing = comparison.get("recorded_standing_fallback_days") or []
        if missing:
            table = format_pence(tariff_engine.IMPORT_TARIFFS["tracker"]["standing_p_day"])
            live_name = comparison.get("recorded_standing_live_name", "")
            used = sources["tracker"]
            if "octopus" in used and "table" in used:
                src = (f"Octopus's published figure for {live_name} where it had one, "
                       f"and the plugin's own figure of {table} a day otherwise")
            elif "octopus" in used:
                src = f"Octopus's published figure for {live_name}"
            else:
                src = f"the plugin's own figure of {table} a day"
            text += (f" It recorded none for {tariff_engine.format_day_ranges(missing)}, "
                     f"so those days use {src}.")
        notes.append(text)

    live_ok, live_short, others = [], [], []
    for key, used in sources.items():
        if key == "tracker" or key not in names:
            continue
        tariff = tariff_engine.IMPORT_TARIFFS.get(key, {})
        if tariff.get("octopus_name"):
            (live_short if "table" in used else live_ok).append(names[key])
        else:
            others.append(names[key])
    if live_ok:
        verb = "uses" if len(live_ok) == 1 else "use"
        notes.append(f"{_join_names(live_ok)} {verb} the standing charge Octopus "
                     f"publishes for your region.")
    if live_short:
        verb = "uses" if len(live_short) == 1 else "use"
        notes.append(f"{_join_names(live_short)} {verb} the plugin's own standing "
                     f"charge, Octopus's figure for North East England on "
                     f"{_uk_date(tariff_engine.OCTOPUS_STANDING_UPDATED)}, wherever "
                     f"Octopus's figure for your region could not be fetched. The "
                     f"Event Log says why.")
    if others:
        verb = "uses a typical standing charge" if len(others) == 1 else "use typical standing charges"
        notes.append(f"{_join_names(others)} {verb} last checked "
                     f"{_uk_date(tariff_engine.REFERENCE_RATES_UPDATED)}.")
    return notes


def _share(n, total):
    pct = 100.0 * n / total if total else 0.0
    if pct >= 99.5:
        return "all"
    if pct < 1:
        return "under 1%"
    return f"{pct:.0f}%"


def rate_notes(comparison):
    """Plain sentences saying where each tariff's unit and export prices came
    from (v1.12): Octopus's published prices, the plugin's own dated
    figures where Octopus's could not be fetched, or recorded prices."""
    sources  = comparison.get("rate_sources") or {}
    exports  = comparison.get("export_sources") or {}
    ekeys    = comparison.get("export_keys") or {}
    chosen   = comparison.get("export_tariff_key") or "outgoing_12p"
    names    = {r["tariff_key"]: r["tariff_name"] for r in comparison.get("results", [])}
    table_on = _uk_date(tariff_engine.OCTOPUS_RATES_UPDATED)
    notes = []

    live_ok, live_part = [], []
    for key, used in sources.items():
        tariff = tariff_engine.IMPORT_TARIFFS.get(key, {})
        if not tariff.get("octopus_name") or tariff.get("type") not in ("tou", "tou_multi"):
            continue
        total = sum(used.values())
        table = used.get("table", 0)
        if not total:
            continue
        if table:
            share = _share(table, total)
            name = names.get(key, key)
            live_part.append(name if share == "all" else f"{name} ({share} of its half-hours)")
        else:
            live_ok.append(names.get(key, key))
    if live_ok:
        verb = "uses" if len(live_ok) == 1 else "use"
        notes.append(f"{_join_names(live_ok)} {verb} the unit prices Octopus published "
                     f"for your region, as they stood on each day.")
    if live_part:
        notes.append(f"Octopus's prices could not be fetched for {_join_names(live_part)}, "
                     f"so those half-hours use the plugin's own figures: Octopus's prices "
                     f"for North East England on {table_on}. The Event Log says why.")
    if "economy7" in sources:
        notes.append("Economy 7 assumes night hours of 12:30am to 7:30am; your meter's "
                     "hours may differ.")

    if "tracker" in exports:
        used = exports["tracker"]
        total = sum(used.values())
        actual = names.get("tracker", tariff_engine.GENERIC_RECORDED_NAME)
        chosen_name = tariff_engine.EXPORT_TARIFFS.get(chosen, {}).get("name", chosen)
        text = (f"{actual} is paid for export at the price SigenEnergyManager recorded "
                f"for each day.")
        if used.get("chosen"):
            text += (f" It recorded none for {_share(used['chosen'], total)} of the "
                     f"half-hours that exported, so those use {chosen_name}.")
        notes.append(text)
    flux_export = [names.get(k, k) for k, ek in ekeys.items() if ek == "flux_export"
                   and k in names]
    if flux_export and chosen != "flux_export":
        verb = "is" if len(flux_export) == 1 else "are"
        notes.append(f"{_join_names(flux_export)} {verb} paid for export at Octopus Flux "
                     f"Export prices, because Octopus sells Flux import only with Flux Export.")
    others = [names[k] for k, ek in ekeys.items() if ek == chosen and k in names]
    if others:
        chosen_name = tariff_engine.EXPORT_TARIFFS.get(chosen, {}).get("name", chosen)
        notes.append(f"Every other tariff is paid for export at {chosen_name}, the export "
                     f"tariff chosen in the plugin settings.")
    fe_used = Counter()
    for k, ek in ekeys.items():
        if ek == "flux_export" or (ek == "recorded" and chosen == "flux_export"):
            fe_used.update(exports.get(k, {}))
    if fe_used.get("table"):
        notes.append(f"Octopus's Flux Export prices could not be fetched for some "
                     f"half-hours, which use Octopus's North East England prices on "
                     f"{table_on}.")
    notes.append("Prices change on the hour and half hour, but SigenEnergyManager's "
                 "half-hourly records start a few minutes either side. A record that "
                 "spans a price change is split between the two prices in proportion to "
                 "time, which assumes the energy was used evenly through it.")
    return notes


_SOURCE_WORDS = {
    "setting": "your setting",
    "records": "estimated from your records",
    "default": "the plugin's default",
}


def _num(x):
    """35.0 -> "35", 8.25 -> "8.3": a figure as a person writes it."""
    return f"{float(x):.1f}".rstrip("0").rstrip(".")


def _gbp_signed(pence):
    return f"£{pence / 100.0:.2f}" if pence >= 0 else f"-£{-pence / 100.0:.2f}"


def started_as(replan):
    """", as yours did" when the plan starts where the records say the
    battery started, else a short reason it does not."""
    est = (replan.get("estimate") or {}).get("start_soc_pct")
    start = (replan.get("params") or {}).get("start_soc_pct")
    if est is None:
        return " (your records do not say where the battery started, so at its lowest)"
    if start is not None and abs(start - est) <= 1.0:
        return ", as yours did"
    if start is not None and start > est:
        return f" (yours started at {_num(est)}%, below the lowest it is allowed)"
    return ""


def replan_assumptions(replan):
    """The battery the re-plan used, as plain sentences."""
    p   = replan.get("params") or {}
    src = replan.get("sources") or {}

    def said(name):
        return _SOURCE_WORDS.get(src.get(name), "the plugin's default")

    out = [
        f"A battery of {_num(p['capacity_kwh'])} kWh usable ({said('capacity_kwh')}), "
        f"charging and discharging at up to {_num(p['power_kw'])} kW ({said('power_kw')}).",
        f"{_num(p['round_trip_pct'])}% of the energy that goes in comes back out "
        f"({said('round_trip_pct')}).",
        f"It never goes below {_num(p['reserve_pct'])}% ({said('reserve_pct')}), starts at "
        f"{_num(p['start_soc_pct'])}%{started_as(replan)}, and must end the period with at "
        f"least as much stored, so no tariff gains from emptying it.",
    ]
    if p.get("export_allowed", True):
        out.append("It may sell stored energy to the grid when that pays.")
    else:
        out.append("It only supplies the house and never sells stored energy, as set in "
                   "Configure.")
    if p.get("export_limit_kw") is not None:
        if p["export_limit_kw"] <= 0:
            out.append("Nothing can be exported, as set in Configure, so spare solar is lost "
                       "unless the battery takes it.")
        else:
            out.append(f"Exports are capped at {_num(p['export_limit_kw'])} kW, as set in "
                       f"Configure; anything over that is lost.")
    if p.get("wear_p"):
        out.append(f"Each kWh the battery delivers costs {format_pence(p['wear_p'])} in wear, "
                   f"which is counted in the re-planned figures.")
    return out


def replan_notes(replan, results):
    """Plain sentences on where the re-planned figures need care."""
    notes = []
    names = {r["tariff_key"]: r["tariff_name"] for r in results}
    own = names.get("tracker")
    if own:
        ekey  = replan.get("own_export_key") or "outgoing_12p"
        ename = tariff_engine.EXPORT_TARIFFS.get(ekey, {}).get("name", ekey)
        flat  = replan.get("own_export_flat_days") or []
        text = (f"{own} is re-planned with the import prices SigenEnergyManager recorded. "
                f"It records only one export price a day, so for the re-plan your exports "
                f"are paid at {ename} prices half-hour by half-hour")
        if flat:
            days = len(flat)
            text += (f", except on {days} day{'s' if days != 1 else ''} whose recorded price "
                     f"matched the day before or after, which is a flat export price and is "
                     f"used as it is")
        notes.append(text + ".")

    resold = [(names[r["tariff_key"]], (r.get("replan_kwh") or {}).get("resold_kwh", 0.0))
              for r in results if r.get("replan_total_p") is not None]
    resold = [(n, k) for n, k in resold if k >= 1.0]
    if resold:
        parts = _join_names(f"{n} (about {k:.0f} kWh)" for n, k in resold)
        notes.append(f"On {parts}, the re-plan sells more than the solar the house had spare, "
                     f"so it buys from the grid to sell back. Octopus encourages this, but its "
                     f"export terms say it is not obliged to pay for energy bought from the "
                     f"grid, and some other export tariffs do not pay for it, so these figures "
                     f"rely on being paid. If you would not be, untick \"Let the battery sell "
                     f"to the grid\" in Configure.")

    filled = replan.get("export_prices_filled") or {}
    gaps = [(names.get(k, k), n) for k, n in filled.items() if n and k in names]
    for name, n in gaps:
        notes.append(f"{name} had no export price for {n} half-hour{'s' if n != 1 else ''} "
                     f"in which nothing was exported in reality. The plan used the price "
                     f"from the half-hour before.")
    failed = [names.get(k, k) for k in replan.get("failed") or []]
    if failed:
        notes.append(f"{_join_names(failed)} could not be re-planned within the rules, so "
                     f"{'it has' if len(failed) == 1 else 'they have'} no re-planned figure. "
                     f"Please report this, with the period chosen.")
    step = replan.get("step_kwh")
    step_txt = f"steps of {_num(step)} kWh" if step else "small steps"
    notes.append(f"The plan is worked out in {step_txt} of stored energy, so it can be a few "
                 f"pence a day dearer than the very best plan, never cheaper.")
    return notes


def replan_section_html(comparison):
    """The "battery re-planned for each tariff" part of the report (v1.14),
    or "" when no re-plan was asked for."""
    replan = comparison.get("replan")
    if not replan:
        return ""
    head = "<h2>With the battery re-planned for each tariff</h2>"
    if not replan.get("available"):
        return (f'{head}\n  <p class="note warn">The battery was not re-planned, because '
                f'{replan.get("reason") or "it could not be"}.</p>')

    results = [r for r in comparison.get("results", [])
               if r.get("replan_total_p") is not None]
    ranked = sorted((r for r in results if r.get("ranking_eligible", True)),
                    key=lambda r: r["replan_total_p"])
    examples = sorted((r for r in results if not r.get("ranking_eligible", True)),
                      key=lambda r: r["replan_total_p"])
    own = next((r for r in results if r["tariff_key"] == "tracker"), None)
    base = own["replan_total_p"] if own else None

    def gbp(p):
        return _gbp_signed(p)

    rows = []
    for i, r in enumerate(ranked + examples, 1):
        eligible = r.get("ranking_eligible", True)
        rank = (f"{i} ★" if i == 1 else str(i)) if eligible else "Example"
        name = r["tariff_name"] + ("" if eligible else " (illustrative, not ranked)")
        change = r["replan_change_p"]
        change_txt = ("no change" if abs(change) < 0.5 else
                      f"{gbp(-change)} less" if change < 0 else f"{gbp(change)} more")
        if r["tariff_key"] == "tracker":
            vs = '<span class="vs current">yours</span>'
        elif base is None:
            vs = '<span class="vs">no baseline</span>'
        else:
            diff = r["replan_total_p"] - base
            if abs(diff) < 0.5:
                vs = '<span class="vs">same</span>'
            elif diff < 0:
                vs = f'<span class="vs cheaper">cheaper by {gbp(-diff)}</span>'
            else:
                vs = f'<span class="vs dearer">more by {gbp(diff)}</span>'
        best = " rank-best" if eligible and i == 1 else ""
        rows.append(f"""
        <tr class="rank-row{best}">
          <td class="rank">{rank}</td>
          <td class="name">{name}</td>
          <td class="cost total">{gbp(r['replan_total_p'])}</td>
          <td class="cost">{gbp(r['total_cost_p'])}</td>
          <td class="cost">{change_txt}</td>
          <td class="vs-cell">{vs}</td>
        </tr>""")

    gap_html = ""
    if own is not None and replan.get("own_gap_p") is not None:
        gap = replan["own_gap_p"]
        if gap < 0:
            gap_html = (f'<p class="note">On your own prices the re-plan comes to '
                        f'{gbp(own["replan_total_p"])}, {gbp(-gap)} less than the '
                        f'{gbp(own["total_cost_p"])} you paid. Much of that gap is what knowing '
                        f'the weather and the house\'s use in advance is worth, so treat a '
                        f'difference between two tariffs smaller than {gbp(-gap)} with care.</p>')
        else:
            start = (replan.get("params") or {}).get("start_soc_pct")
            end = replan.get("recorded_end_soc_pct")
            if start is not None and end is not None and end < start - 1.0:
                why = (f'Your battery ended the period at {_num(end)}%, below the '
                       f'{_num(start)}% it started at, which the model does not allow, so '
                       f'that may explain it. If not, one of the battery figures below may '
                       f'be wrong for your system.')
            else:
                why = ('That usually means one of the battery figures below is wrong for '
                       'your system, such as the lowest charge kept or the round trip. '
                       'Check them in Configure.')
            gap_html = (f'<p class="note warn">On your own prices the re-plan comes to '
                        f'{gbp(own["replan_total_p"])}, {gbp(gap)} more than the '
                        f'{gbp(own["total_cost_p"])} you paid: your battery did better than '
                        f'the model. {why}</p>')

    assumptions = "\n    ".join(f"<li>{a}</li>" for a in replan_assumptions(replan))
    notes = "\n    ".join(f"<li>{n}</li>" for n in replan_notes(replan, results))
    return f"""{head}
  <p class="note">The table above keeps your battery doing exactly what it did. This one
  works out the cheapest way the battery could have charged and discharged on each tariff,
  with the solar you had and the electricity the house used, and prices that. It is a model,
  not a measurement: the plan knows every half-hour's solar and use in advance, which no
  real battery controller does, so every figure here is a best case. The same half-hours
  and standing charges are used as above, so the two tables differ only in what the battery
  did, and for your own row in the export price, as the notes below explain. The lowest figure is still not a recommendation to switch: check eligibility and
  which export tariffs each one allows first.</p>
  {gap_html}
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Tariff</th>
        <th>Re-planned</th>
        <th>As recorded</th>
        <th>Re-planning</th>
        <th>vs yours re-planned</th>
      </tr>
    </thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="note">The battery in the model:</p>
  <ul class="notes">
    {assumptions}
  </ul>
  <ul class="notes">
    {notes}
  </ul>"""


def generate_report(comparison, date_from, date_to, output_dir, export_tariff_name):
    """Write the tariff comparison as an HTML page (replaces v1.0 CSV output).

    The page ranks every tariff in tariff_engine.IMPORT_TARIFFS by total cost
    over the chosen period, highlights the prices actually paid (the row named
    from the recorded data by tariff_engine.recorded_tariff_label), and breaks down each
    tariff's import cost / export revenue / standing charge / coverage.

    Returns (path, error_string).  error_string is None on success.
    """
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename  = f"tariff_comparison_{date_from}_{date_to}_{timestamp}.html"
    path      = os.path.join(output_dir, filename)

    results        = comparison.get("results", [])
    monthly        = comparison.get("monthly", {})
    monthly_common = comparison.get("monthly_common", {})
    totals         = comparison.get("raw_totals", {})
    slots          = comparison.get("slots", 0)
    days           = comparison.get("days", 0)
    coverage_pct   = comparison.get("coverage_pct", 100.0)
    actual_label   = comparison.get("recorded_tariff_label",
                                    tariff_engine.GENERIC_RECORDED_NAME)
    actual_note    = comparison.get("recorded_tariff_note", "")

    # Ranked tariffs (had enough data to compare); insufficient ones are shown
    # separately below, never mixed into the ranking.
    ranked_results = [r for r in results if not r.get("insufficient_data")]
    insufficient   = [r for r in results if r.get("insufficient_data")]

    tracker_row = next((r for r in ranked_results if r["tariff_key"] == "tracker"), None)
    baseline    = tracker_row["total_cost_p"] if tracker_row else None

    # engine already returns ranked_results cheapest-first; keep that order
    ranked = [r for r in ranked_results if r.get("ranking_eligible", True)]
    illustrative = [r for r in ranked_results if not r.get("ranking_eligible", True)]

    def gbp(pence):
        return f"£{pence / 100.0:.2f}"

    from_uk      = date_from.strftime("%d %b %Y")
    to_uk        = date_to.strftime("%d %b %Y")
    generated_at = datetime.now().strftime("%d/%m/%Y %H:%M")
    slots_per_day = slots / days if days else 0

    # --- summary rows ---------------------------------------------------
    summary_rows = []
    for i, r in enumerate(ranked + illustrative, 1):
        vs_tracker_p = r["total_cost_p"] - baseline if baseline is not None else None
        if r["tariff_key"] == "tracker":
            vs = '<span class="vs current">current</span>'
        elif vs_tracker_p is None:
            vs = '<span class="vs">actual cost unavailable</span>'
        elif vs_tracker_p < 0:
            vs = f'<span class="vs cheaper">cheaper by {gbp(-vs_tracker_p)}</span>'
        elif vs_tracker_p > 0:
            vs = f'<span class="vs dearer">more by {gbp(vs_tracker_p)}</span>'
        else:
            vs = '<span class="vs">same</span>'
        eligible = r.get("ranking_eligible", True)
        rank_class = " rank-best" if eligible and i == 1 else ""
        marker = " ★" if eligible and i == 1 else ""
        rank_label = f"{i}{marker}" if eligible else "Example"
        row_name = r['tariff_name'] + (" (illustrative, not ranked)" if not eligible else "")
        summary_rows.append(f"""
        <tr class="rank-row{rank_class}">
          <td class="rank">{rank_label}</td>
          <td class="name">{row_name}</td>
          <td class="cost total">{gbp(r['total_cost_p'])}</td>
          <td class="cost">{gbp(r['import_cost_p'])}</td>
          <td class="cost">{gbp(r['export_revenue_p'])}</td>
          <td class="cost">{gbp(r['standing_charge_p'])}</td>
          <td class="vs-cell">{vs}</td>
          <td class="coverage">{r.get('own_coverage_pct', r['coverage_pct']):.0f}%</td>
        </tr>""")

    # Insufficient-data tariffs — shown greyed below the ranking with their own
    # coverage, so a tariff with too little price data (e.g. Agile not yet
    # fetched) is surfaced honestly rather than silently dropped or ranked £0.
    for r in insufficient:
        summary_rows.append(f"""
        <tr class="rank-row insufficient">
          <td class="rank">—</td>
          <td class="name">{r['tariff_name']}</td>
          <td class="cost total" colspan="5">insufficient price data to rank</td>
          <td class="coverage">{r.get('own_coverage_pct', 0):.0f}%</td>
        </tr>""")

    # Coverage caveat — when the common priced slot set is < 100% of the period
    # (e.g. Agile has gaps in its API prices), every tariff is priced over the
    # SAME reduced set so the ranking stays fair, but the £ totals are for that
    # covered fraction, not the whole period. Surface it prominently.
    coverage_note = ""
    if coverage_pct < 99.5:
        coverage_note = (
            f'<p class="note warn">Note: all tariffs were compared over the '
            f'{coverage_pct:.0f}% of half-hourly slots for which every selected '
            f'tariff had a price. The £ totals are for that covered portion of '
            f'the period (the ranking is like-for-like). The Coverage column '
            f'shows each tariff\'s own data availability.</p>'
        )

    # The recorded prices changed tariff part-way through the period — say so,
    # so the actual-prices row is not read as one tariff for the whole period.
    if actual_note:
        coverage_note += f'<p class="note warn">{actual_note}</p>'

    data_coverage = comparison.get("data_coverage_pct")
    if data_coverage is not None:
        coverage_note += (f'<p class="note">Recorded intervals cover {data_coverage:.1f}% '
                          'of the requested calendar days. Price coverage is measured '
                          'against those records, not against missing readings.</p>')
    if comparison.get("ambiguous_time_rows", 0):
        coverage_note += ('<p class="note warn">Some records fall in the clock-change '
                          'hour without a UTC offset. Their exact timing cannot be '
                          'recovered from this data; treat the costs as estimates.</p>')

    # --- monthly breakdown ----------------------------------------------
    monthly_html = ""
    if monthly and ranked:
        tariff_keys  = [r["tariff_key"]  for r in ranked]
        tariff_names = [r["tariff_name"] for r in ranked]
        header_cells = "".join(f"<th>{n}</th>" for n in tariff_names)
        rows = []
        for month in sorted(monthly.keys()):
            try:
                m_label = datetime.strptime(month, "%Y-%m").strftime("%b %Y")
            except ValueError:
                m_label = month
            m_data = monthly[month]
            # Skip months with no common priced slots — every tariff would show
            # £0.00 and one would be spuriously highlighted as "cheapest".
            if monthly_common.get(month, 1) <= 0:
                cells = "".join('<td class="nodata">—</td>' for _ in tariff_keys)
                rows.append(f'<tr><td class="month">{m_label}</td>{cells}'
                            f'<td class="cheapest">— no data —</td></tr>')
                continue
            min_key = min(tariff_keys, key=lambda k: m_data.get(k, 0.0))
            cells = []
            for k in tariff_keys:
                v = m_data.get(k, 0.0) / 100.0
                cls = "best" if k == min_key else ""
                cells.append(f'<td class="{cls}">£{v:.2f}</td>')
            cheapest_name = tariff_names[tariff_keys.index(min_key)]
            rows.append(f'<tr><td class="month">{m_label}</td>' + "".join(cells) +
                        f'<td class="cheapest">{cheapest_name}</td></tr>')
        monthly_html = f"""
        <h2>Monthly net energy cost breakdown</h2>
        <p class="note">Energy cost only — standing charges excluded.  Cheapest tariff each month is highlighted.</p>
        <div class="table-scroll">
          <table class="monthly">
            <thead><tr><th>Month</th>{header_cells}<th>Cheapest</th></tr></thead>
            <tbody>{''.join(rows)}</tbody>
          </table>
        </div>"""

    # --- energy totals ---------------------------------------------------
    home_kwh = totals.get("home_kwh", 0) or 0
    self_suff_str = ""  # Grid import includes battery charging, not just home supply.

    standing_html = "\n    ".join(f"<li>{n}</li>" for n in standing_notes(comparison, actual_label))
    rates_html    = "\n    ".join(f"<li>{n}</li>" for n in rate_notes(comparison))
    replan_html   = replan_section_html(comparison)
    replanned     = bool((comparison.get("replan") or {}).get("available"))
    if replanned:
        battery_intro = ("This re-prices what the house actually imported and exported, with "
                         "the battery doing exactly what it did. The next table re-plans the "
                         "battery for each tariff. Neither lowest figure is a recommendation to "
                         "switch: eligibility and export compatibility must also be checked "
                         "before choosing a tariff.")
        battery_note = ("Battery operation is held unchanged in the first table. The second "
                        "table re-plans it for each tariff, as a best case.")
    else:
        battery_intro = ("This re-prices what the house actually imported and exported. It "
                         "does not simulate how the battery would charge or discharge on "
                         "another tariff, so the lowest figure is not a recommendation to "
                         "switch. Eligibility and export compatibility must also be checked "
                         "before choosing a tariff.")
        battery_note = ("Battery operation is held unchanged. A different battery schedule "
                        "could change the order of the tariffs; this report does not predict "
                        "that outcome. Tick \"Re-plan the battery for each tariff\" in "
                        "Configure to see it.")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Tariff Comparison · {from_uk} - {to_uk}</title>
<style>
  body {{ font: 14px/1.4 -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
          margin: 0; padding: 20px 30px; color: #222; background: #f6f7f9; }}
  h1   {{ margin: 0 0 4px; font-size: 22px; }}
  h2   {{ margin: 28px 0 8px; font-size: 17px; color: #444; }}
  .meta {{ color: #666; font-size: 12px; margin-bottom: 18px; }}
  .totals {{ background: #fff; border-radius: 10px; padding: 16px 20px;
             box-shadow: 0 1px 3px rgba(0,0,0,.08); margin-bottom: 20px; }}
  .totalrow {{ display: flex; justify-content: space-between; padding: 4px 0;
               border-bottom: 1px solid #eee; }}
  .totalrow:last-child {{ border-bottom: 0; }}
  .totalrow span:last-child {{ font-weight: 600; font-variant-numeric: tabular-nums; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff;
           border-radius: 10px; overflow: hidden;
           box-shadow: 0 1px 3px rgba(0,0,0,.08); font-variant-numeric: tabular-nums; }}
  thead th {{ background: #eef1f5; font-weight: 600; color: #333;
              padding: 10px 8px; text-align: right; border-bottom: 2px solid #d8dde3; }}
  thead th:first-child, thead th:nth-child(2) {{ text-align: left; }}
  td {{ padding: 9px 8px; border-bottom: 1px solid #f0f1f4; text-align: right; }}
  td.rank, td.name, td.month {{ text-align: left; }}
  td.rank {{ font-weight: 700; color: #888; width: 50px; }}
  td.name {{ font-weight: 500; }}
  td.cost.total {{ font-weight: 700; }}
  td.coverage {{ color: #888; }}
  tr.rank-best td {{ background: #e8f5e9; }}
  tr.rank-best td.rank {{ color: #2e7d32; }}
  tr.rank-worst td {{ background: #fbe9e7; }}
  tr.rank-worst td.rank {{ color: #c0392b; }}
  .vs {{ font-size: 12px; padding: 2px 8px; border-radius: 12px; background: #eef0f3; }}
  .vs.cheaper {{ background: #c8e6c9; color: #1b5e20; }}
  .vs.dearer  {{ background: #ffccbc; color: #b71c1c; }}
  .vs.current {{ background: #1976d2; color: #fff; font-weight: 600; }}
  .table-scroll {{ overflow-x: auto; }}
  table.monthly th, table.monthly td {{ font-size: 12.5px; padding: 6px 8px; }}
  table.monthly td.best {{ background: #c8e6c9; font-weight: 600; }}
  table.monthly td.cheapest {{ font-style: italic; color: #555; }}
  .note {{ color: #666; font-size: 12px; margin: 4px 0 12px; }}
  ul.notes {{ font-size: 12px; color: #555; line-height: 1.6; padding-left: 20px; }}
</style>
</head>
<body>
  <h1>Tariff Comparison</h1>
  <div class="meta">
    {from_uk} - {to_uk} · {days} day{'s' if days != 1 else ''} · {slots} slots ({slots_per_day:.1f}/day)
    · Export tariff for the comparison: {export_tariff_name} · Generated {generated_at}
  </div>

  <div class="totals">
    <div class="totalrow"><span>Grid import</span><span>{totals.get('grid_import_kwh', 0):.1f} kWh</span></div>
    <div class="totalrow"><span>Grid export</span><span>{totals.get('grid_export_kwh', 0):.1f} kWh</span></div>
    <div class="totalrow"><span>Solar generated</span><span>{totals.get('pv_kwh', 0):.1f} kWh</span></div>
    <div class="totalrow"><span>Home load</span><span>{home_kwh:.1f} kWh</span></div>
    {self_suff_str}
  </div>

  <h2>Costs with the same recorded electricity flows</h2>
  <p class="note warn">{battery_intro}</p>
  <p class="note">Intervals crossing a price change assume energy flowed evenly.
  Deliberate charging or export at a tariff boundary can make that estimate inaccurate.
  The original records do not contain enough detail to recover the exact split.</p>
  <p class="note">★ lowest modelled cost among non-illustrative rows. Illustrative examples are not ranked. Cost = import - export + standing charges.  Compared against the prices you actually paid ({actual_label}).</p>
  {coverage_note}
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Tariff</th>
        <th>Total cost</th>
        <th>Import</th>
        <th>Export</th>
        <th>Standing</th>
        <th>vs actual</th>
        <th>Coverage</th>
      </tr>
    </thead>
    <tbody>{''.join(summary_rows)}</tbody>
  </table>

  {replan_html}

  {monthly_html}

  <h2>Notes</h2>
  <ul class="notes">
    <li>{battery_note}</li>
    <li>Every tariff is priced over the same set of half-hourly slots — those where all selected tariffs had a price — so the ranking is like-for-like.  The Coverage column shows each tariff's own data availability; when it is below 100% the £ totals are for the covered portion of the period.</li>
    <li>{actual_label} uses the prices SigenEnergyManager recorded for each half-hour, and Agile uses Octopus's published prices.  The Ofgem cap and the fixed suppliers use illustrative "typical" unit prices last checked {_uk_date(tariff_engine.REFERENCE_RATES_UPDATED)} — treat them as a guide, not your exact contract.</li>
    {rates_html}
    {standing_html}
    <li>All costs include VAT at 5%.</li>
  </ul>
</body>
</html>"""

    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)
    except Exception as exc:
        return None, str(exc)
    return path, None


def open_in_browser(filepath, log_fn=None):
    """Open an HTML file in the system default browser."""
    def _log(msg, level="INFO"):
        if log_fn:
            log_fn(msg, level=level)
    try:
        subprocess.Popen(["open", filepath])
        _log(f"[Daily] Opened in browser: {filepath}")
        return True
    except Exception as exc:
        _log(f"[Daily] Could not open browser: {exc}", level="WARNING")
        return False


def _gbp(p):
    """Pence as pounds: £1.90, or -£0.40 for a credit or a loss."""
    sign = "-" if p < 0 else ""
    return f"{sign}£{abs(p) / 100:.2f}"


def savings_card_html(label, d_from, d_to, s):
    """One period's card on the Solar Savings Summary. The parts listed under
    the total always add up to it, and so does would-have-paid minus paid."""
    if s is None:
        return f"""
        <div class="period-card">
          <div class="period-header">{label}</div>
          <div class="period-dates">{d_from.strftime('%-d %b')} – {d_to.strftime('%-d %b %Y')}</div>
          <div class="no-data">No data available</div>
        </div>"""

    # Share of the house's use met by solar, directly or stored. Not a share of
    # the period's generation: solar stored yesterday can be used today.
    solar_share = (s["pv_to_home_kwh"] / s["home_kwh"] * 100) if s["home_kwh"] >= 0.01 else 0.0
    days_span   = (d_to - d_from).days + 1
    actual_days = max(1.0, s["slots"] / 48.0)   # real days with data, not calendar span
    daily_avg   = s["total_savings_p"] / actual_days
    annual_proj = daily_avg * 365
    data_note   = (f"based on {actual_days:.0f} day{'s' if actual_days != 1 else ''} of data"
                   if actual_days < days_span else "")
    paid        = s["cost_with_solar_p"]
    paid_label  = "Actually paid" if paid >= 0 else "Actually earned"

    return f"""
        <div class="period-card">
          <div class="period-header">{label}</div>
          <div class="period-dates">{d_from.strftime('%-d %b')} – {d_to.strftime('%-d %b %Y')}</div>
          <div class="saving-total">{_gbp(s['total_savings_p'])}</div>
          <div class="saving-label">total saved</div>
          <div class="breakdown">
            <div class="brow">
              <span>Solar generated</span>
              <span class="pv">{s['pv_kwh']:.1f} kWh</span>
            </div>
            <div class="brow">
              <span>Solar used at home</span>
              <span class="pv">{s['pv_to_home_kwh']:.1f} kWh ({solar_share:.0f}% of the house's use)</span>
            </div>
            <div class="brow">
              <span>Exported</span>
              <span class="exp">{s['export_kwh']:.1f} kWh</span>
            </div>
            <div class="brow">
              <span>Battery charged from the grid</span>
              <span>{s.get('grid_charged_kwh', 0.0):.1f} kWh</span>
            </div>
            <div class="brow divider"></div>
            <div class="brow">
              <span>Solar used at home</span>
              <span class="exp">{_gbp(s['avoided_import_p'])}</span>
            </div>
            <div class="brow">
              <span>Solar exported</span>
              <span class="exp">{_gbp(s.get('solar_export_p', 0.0))}</span>
            </div>
            <div class="brow">
              <span>Time-shifting (battery charged from the grid)</span>
              <span class="exp">{_gbp(s.get('timeshift_p', 0.0))}</span>
            </div>
            <div class="brow divider"></div>
            <div class="brow">
              <span>Would have paid</span>
              <span class="imp">{_gbp(s['cost_without_solar_p'])}</span>
            </div>
            <div class="brow">
              <span>{paid_label}</span>
              <span>{_gbp(abs(paid))}</span>
            </div>
            <div class="brow divider"></div>
            <div class="brow">
              <span>Daily average saving</span>
              <span class="exp">{_gbp(daily_avg)}/day</span>
            </div>
            <div class="brow">
              <span>Projected annual{f' <span class="note">({data_note})</span>' if data_note else ''}</span>
              <span class="exp"><strong>{_gbp(annual_proj)}/year</strong></span>
            </div>
          </div>
        </div>"""


def generate_savings_summary(db_path, output_dir, export_rate_p=12.0, log_fn=None,
                             export_label=None, tariff_label=None, tariff_note=""):
    """Generate a standalone HTML page showing solar savings for today, this
    week, this month, this year, and all time.

    export_label: header text naming the export tariff and its price (see
                  export_tariff_label()); defaults to the bare price.
    tariff_label: name of the tariff whose recorded prices the savings use
                  (see tariff_engine.recorded_tariff_label()).
    tariff_note:  shown under the header when that tariff changed.

    Returns (path, error_string).
    """

    def _log(msg, level="INFO"):
        if log_fn:
            log_fn(msg, level=level)

    today       = date.today()
    yesterday   = today - timedelta(days=1)
    # Period boundaries — calendar-aligned, not rolling
    # Week: Monday of the current week through today
    week_start  = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    year_start  = today.replace(month=1, day=1)

    periods = [
        ("Today",       today,       today),
        ("Yesterday",   yesterday,   yesterday),
        ("This week",   week_start,  today),
        ("This month",  month_start, today),
        ("This year",   year_start,  today),
    ]

    sections = []
    for label, d_from, d_to in periods:
        s = tariff_engine.calculate_savings(db_path, export_rate_p, d_from, d_to)
        if s["slots"] == 0:
            sections.append((label, d_from, d_to, None))
        else:
            sections.append((label, d_from, d_to, s))

    generated_at = datetime.now().strftime("%d/%m/%Y %H:%M")
    if not export_label:
        export_label = f"flat {format_pence(export_rate_p)}"
    if not tariff_label:
        tariff_label = tariff_engine.GENERIC_RECORDED_NAME
    tariff_note_html = (f'<p class="tariff-note">{tariff_note}</p>'
                        if tariff_note else "")

    cards_html = "\n".join(savings_card_html(l, f, t, s) for l, f, t, s in sections)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Solar Savings Summary</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
         background: #f0f4f0; color: #333; padding: 24px; font-size: 15px; }}
  .container {{ max-width: 960px; margin: 0 auto; }}

  .header {{ background: #1b5e20; color: #fff; padding: 22px 28px;
             border-radius: 10px 10px 0 0; }}
  .header h1 {{ font-size: 1.45em; font-weight: 700; letter-spacing: -0.3px; }}
  .header p  {{ opacity: 0.75; font-size: 0.85em; margin-top: 4px; }}

  .subtitle {{ background: #fff; padding: 14px 20px; border-radius: 0;
               font-size: 0.88em; color: #666; border-bottom: 1px solid #e0e0e0; }}

  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-top: 14px; }}

  .period-card {{ background: #fff; border-radius: 10px;
                  box-shadow: 0 2px 6px rgba(0,0,0,.08); padding: 22px 24px; }}
  .period-header {{ font-size: 1.05em; font-weight: 700; color: #1b5e20;
                    text-transform: uppercase; letter-spacing: 0.5px; }}
  .period-dates  {{ font-size: 0.82em; color: #999; margin-top: 2px; margin-bottom: 14px; }}
  .saving-total  {{ font-size: 3em; font-weight: 800; color: #1b5e20; line-height: 1; }}
  .saving-label  {{ font-size: 0.8em; color: #888; text-transform: uppercase;
                    letter-spacing: 0.5px; margin-bottom: 16px; }}
  .no-data       {{ color: #bbb; font-style: italic; padding: 20px 0; }}

  .breakdown {{ margin-top: 14px; border-top: 1px solid #eee; padding-top: 12px; }}
  .brow      {{ display: flex; justify-content: space-between;
                padding: 5px 0; font-size: 0.9em; border-bottom: 1px solid #f5f5f5; }}
  .brow:last-child {{ border-bottom: none; }}
  .brow.divider {{ border-bottom: 2px solid #e0e0e0; margin: 4px 0; padding: 0; }}

  .imp  {{ color: #b71c1c; }}
  .exp  {{ color: #1b5e20; }}
  .pv   {{ color: #e65100; }}
  .note {{ color: #999; font-size: 0.82em; font-weight: 400; }}

  .tariff-note {{ margin-top: 6px; }}

  .footer {{ text-align: center; color: #aaa; font-size: 0.78em; margin-top: 20px; }}
</style>
</head>
<body>
<div class="container">

  <div class="header">
    <h1>Solar Savings Summary</h1>
    <p>Generated {generated_at} &nbsp;&bull;&nbsp; Export: the price SigenEnergyManager recorded for each day, or {export_label} on any day without one
       &nbsp;&bull;&nbsp; Savings calculated against the prices you actually paid: {tariff_label}</p>
  </div>

  <div class="subtitle">
    <strong>How this is calculated:</strong> &ldquo;Without solar&rdquo; assumes all home
    consumption would have been purchased from the grid at the price you actually paid
    for each half-hour, with no battery either. Total saved = what that would have cost minus
    what you actually paid, and it has three parts: solar used at home (directly, or through
    the battery), solar exported, and time-shifting &mdash; battery energy charged from the
    grid when it was cheap and used or sold when it was dearer. The battery&rsquo;s contents
    are tracked as a solar part and a grid part, and each discharge draws on both in
    proportion.
    {tariff_note_html}
  </div>

  <div class="grid">
    {cards_html}
  </div>

  <div class="footer">Tariff Analyser &bull; Sigenergy Home Energy System &bull; {generated_at}</div>

</div>
</body>
</html>"""

    os.makedirs(output_dir, exist_ok=True)
    filename = f"savings_summary_{today.isoformat()}.html"
    path     = os.path.join(output_dir, filename)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)
    except Exception as exc:
        return None, str(exc)

    _log(f"[Savings] Summary written: {path}")
    return path, None


