---
title: How it works
nav_order: 5
---

# How it works

You do not need to know any of this to use the plugin. It is here for anyone who likes to know what is going on.

## Where the numbers come from

SigenEnergyManager writes a line to its energy database every half hour: what the house bought from the grid, sold to it, made from the panels and used, and the price you paid for that half-hour on whatever tariff you were on. Tariff Analyser reads those lines. It never talks to the inverter or the battery itself, and it changes nothing in your system.

For each tariff, it takes every half-hour in the period, works out that tariff's price for that half-hour, and multiplies it by what you bought. It does the same for what you sold, at that tariff's export price, then adds the standing charge.

SigenEnergyManager's half-hours do not start exactly on the hour or half hour — 10:04pm to 10:34pm is typical — while prices change at :00 and :30. So the plugin splits each half-hour between the prices it spans, in proportion to time. A record from 3:56pm to 4:26pm on Flux is four minutes at the day rate and twenty-six at the peak rate. That assumes the energy was used evenly through the record, which can be inaccurate when charging or export deliberately changes at the price boundary. A record that spans a moment with no price is left unpriced, never counted at 0p.

SigenEnergyManager also keeps a line for each day, with the standing charge you paid that day. The row for your own tariff uses that. For the Octopus tariffs the plugin fetches the standing charge Octopus publishes for your region, with the dates each figure applies, so each day is charged at the figure in force that day. The [tariffs page](tariffs.md) says what happens when a figure is missing.

## What this comparison can tell you

The first table keeps battery operation exactly as recorded. The second table re-plans the battery for each tariff, as the next section explains. Neither lowest figure is a recommendation to switch. Illustrative supplier prices are kept as examples, outside the ranking.

## Re-planning the battery

A battery run for one tariff is the wrong battery for another: on Go it would fill up in the cheap hours after midnight, on a flat tariff it has no reason to. So for each tariff the plugin works out the cheapest way the battery could have run over the period, and prices that.

It keeps what does not depend on the tariff: each half-hour's solar and the house's use, as recorded. What it chooses is how much the battery charges or discharges in each half-hour. It splits the energy between the battery's lowest charge and full into steps of about a quarter of a kWh, at most a hundred of them, and works backwards from the end of the period, finding for every half-hour and every level of charge the cheapest cost from there to the end. Then it follows the cheapest choices forward from where your battery really started. Besides whole steps, it tries the moves a best plan is mostly made of, such as full power or soaking up exactly the spare solar. On my own records the result came within about half a penny a day of the exact optimum, checked with a solver that finds the true cheapest plan, and never below it. Where a half-hour is left out of the comparison because some tariff has no price for it, the battery stands still, so no tariff can gain from a price that is not counted.

The rules it keeps to:

- the battery never charges or discharges faster than its power, and never goes below its lowest charge;
- a share of the energy is lost on the way in and the same share on the way out, so the two together make the round trip;
- it ends the period with at least as much stored as it started with, so no tariff gains by emptying it;
- if the battery may not sell to the grid, it only supplies the house, though spare solar is still exported;
- export above the export limit is lost;
- a wear cost, if set, is charged on each kWh the battery delivers.

The size, power and lowest charge come from your settings, or if those are blank from your records: the size from how much energy moved the battery's charge by how much, the power from the fastest charging and discharging seen (leaving out the odd record), and the lowest charge from the bottom of the readings, never more than 20%. The report says which.

The plan knows every half-hour's solar and use in advance, which no real controller does, so each figure is the best the battery could have done. Comparing your own tariff's re-planned figure with what you paid shows roughly what that knowledge is worth, and the report says so. A gap between two tariffs smaller than that should be read with care.

The report separately shows how much of the requested calendar period has readings. Price coverage refers only to those readings. Timestamps without a UTC offset in the repeated autumn hour cannot distinguish its two occurrences; the report warns when such records are present.

## Keeping the comparison fair

A tariff can only be priced for a half-hour if the plugin has a price for it. Agile prices might not have been fetched for part of the period, and SigenEnergyManager might not have recorded a price for a half-hour.

If each tariff were simply added up over the half-hours it has prices for, a tariff with gaps would look cheaper, because some of your use would never be counted. So the plugin prices every tariff over the same half-hours — the ones where every ranked tariff has a price — and charges standing for the covered time within each UK calendar day. A day may have 23, 24 or 25 hours. Overlapping intervals count only once; gaps do not count. A complete day costs one daily charge.

- A tariff with prices for less than half the period is left out of the ranking and shown below it as **insufficient price data to rank**, so one tariff with few prices cannot shrink the comparison for all the others.
- When the half-hours compared are less than the whole period, the report says so and gives the share, and each tariff's **Coverage** column shows how much of the period it had prices for on its own.

## Agile prices

Octopus publishes Agile prices on its public price list, which needs no account or key. The plugin finds the current Agile tariff for your region, fetches the prices for the half-hours it does not already have, and keeps them in a small database in its own folder inside Indigo's Preferences folder. The unit prices for Go, Cosy, Flux, Economy 7 and Flux Export, and the standing charges for every Octopus tariff, come from the same list and go in the same database, fetched again at most once a day. A published Agile price never changes, so a price once saved is kept, and later reports only fetch what is new.

Every comparison, from the Plugins menu or the **Generate Tariff Comparison Report** action, first checks the saved Agile prices cover its period and fetches any that are missing. If Octopus cannot be reached, the Event Log says so and the comparison uses the prices already saved. Nothing fetches Agile prices at night, so a comparison over a long period may take a moment the first time.

## The nightly collection

If the plugin has an Octopus API key, then at 2am each night it collects the last seven days, ending yesterday, and writes one line per day into a daily summary in SigenEnergyManager's energy database. Octopus can take a few days to publish readings, particularly for export and gas, which is why it goes back a week each time. The day's price comes from Octopus's published Tracker price if you have set an **Octopus Tracker product code**, and otherwise from what SigenEnergyManager recorded. Each line holds:

- the day's energy from SigenEnergyManager's half-hourly record
- the readings from your Octopus meters, where you have given the plugin their details
- the day's cost at the prices you paid, with your export at the price SigenEnergyManager recorded for that day, and what it would have been on Go and Flux at Octopus's prices for each half-hour, each with its own standing charge for that day (Flux sells its export at Flux Export prices when your export meter's readings are there)
- the saving your solar made that day, counted from the **Solar install date** if you have set one
- your gas use and its cost, if you have given it your gas meter's details, with the gas standing charge SigenEnergyManager recorded

The two reports do not use this daily summary. It is there for anything else that reads the energy database. If you do not give the plugin an API key, it logs a warning at 2am and skips the collection, and the reports work as before.

## What goes in the log

Each comparison writes a short table of the ranking to the Indigo Event Log, along with the totals and where the report was saved. The nightly collection says when it starts and finishes, and a warning appears if it cannot find the energy database or an Octopus API key.

Every line the plugin writes starts with the time to the thousandth of a second, which helps when lining up events with other plugins. **Toggle Timestamps in Log (on/off)** in the plugin menu turns that off or on.

## How the Energy Summary splits the saving

The total saved is what the house's use would have cost if you had bought every unit from the grid, with no solar and no battery, minus what you actually paid. Part of that is not solar at all: on a tariff such as Flux the battery charges from the grid in the cheap hours and the house uses that energy, or sells it, when electricity is dear. So the plugin keeps track of what is in the battery as two parts, solar and grid. Charge from solar the house did not need goes into the solar part; charge while the house is importing goes into the grid part; each discharge takes from both in proportion; and after each half-hour both are scaled to the battery's real state of charge, so losses come out of both. Only the solar part counts as solar saving. The grid part is shown as **time-shifting**: what that energy was worth when it was used or sold, less what it cost to buy.

The plugin starts tracking two days before each period, so the mix is already realistic on the first day.
