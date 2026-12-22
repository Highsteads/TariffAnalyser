---
title: Version history
nav_order: 10
---

# Version history

The newest version is at the top.

## 1.14.2 - 22 December 2026

Nothing changes in how the plugin works.

- It no longer downloads three code libraries (openpyxl, xlrd and et_xmlfile) when you first install it. They were only there to read a daily export file from the Sigenergy app, and the menu item for that went in version 1.2. The code that used them has gone as well.
- Any days you brought in from such a file are still in the energy database, and the nightly collection goes on keeping them.
- A day with no half-hourly record could end up marked in the database as brought in from a file when it was not. That no longer happens. Days already marked that way keep the mark, which makes no difference to their figures.

## 1.14.1 - 10 December 2026

- Where a re-planned tariff sells energy bought from the grid, the note now says that Octopus encourages this but its export terms say it is not obliged to pay for it, so those figures rely on being paid. No figure changes.

## 1.14.0 - 10 December 2026

- The Tariff Comparison has a second table, **With the battery re-planned for each tariff**. For each tariff it works out the cheapest way the battery could have charged and discharged on that tariff's prices, with the solar you had and the electricity the house used, and prices the result over the same half-hours and standing charges as the first table. It is a best case: the plan knows every half-hour's solar and use in advance, which no real controller does.
- The plan starts where your battery started, never goes below its lowest charge, and ends the period with at least as much stored, so no tariff gains by emptying the battery.
- New **Battery Re-plan** settings: switch the re-plan on or off (on to start with), the battery's usable size, power and lowest charge (blank to read them from your records), the round trip (90% to start with), whether the battery may sell stored energy to the grid, an export limit, and a wear cost per kWh.
- The table says where each battery figure came from, warns when a re-planned tariff sells more than the spare solar (some export tariffs do not pay for energy bought from the grid), and says so when your own re-planned figure comes out dearer than what you paid, which usually means a battery setting is wrong.
- Your own row is re-planned with Flux Export's half-hourly prices when you are on Flux, because SigenEnergyManager records one export price a day, an average on a banded tariff. A flat export price is used as recorded.
- In a half-hour left out of the comparison, because some tariff has no price for it, the re-planned battery stands still, so no tariff can gain from a price that is not counted.
- The first table, the actions, the existing settings and the report file names are unchanged. On my server the 223 days of records I have, with my 35 kWh battery, took about eleven seconds more to compare; a full year would take about seventeen. A battery that charges very fast for its size takes longer.

## 1.13.2 - 2 December 2026

Octopus has moved its price and account service to a new web address, api.oegb-kraken.energy. The old address had started refusing some requests with the message that it had changed. The plugin now uses the new address for everything it reads from Octopus. Nothing else changes.

## 1.13.1 - 30 November 2026

Housekeeping only: nothing changes in how the plugin works. The test files moved out of the plugin bundle into the repository's tests folder, so the bundle holds only what Indigo runs.

## 1.13 - 26 October 2026

- Standing charges use the covered elapsed time within each UK calendar day. A complete 23-hour or 25-hour day costs one daily charge; gaps and overlaps no longer become whole extra half-hours.
- Illustrative fixed-supplier and price-cap examples remain visible but are not ranked or highlighted as the cheapest tariff.
- Reports explain that battery operation stays unchanged, so the cost order is not a recommendation to switch tariffs. Eligibility and export compatibility still need checking.
- Missing readings and missing prices are shown separately. Clock-change timestamps without offsets are flagged because their exact timing cannot be recovered.
- No tariff is ranked at zero cost when its priced records have no overlap with the others. Comparisons without an actual-cost baseline say it is unavailable.
- Removed the comparison's self-sufficiency percentage: grid import includes battery charging, so subtracting it from home use did not measure self-sufficiency.
- Existing action IDs, settings, report filenames, comparison result keys and the shared daily-summary database remain compatible. Import and export energy calculations are unchanged for existing naive timestamps.

## 1.12 — 5 October 2026

The prices in the comparison are now Octopus's own, and the Energy Summary keeps solar and grid-charged battery energy apart.

- Octopus Flux, Go and Cosy used prices typed into the plugin in May. Flux's cheap rate was 7.01p against a real 13.92p, so Flux looked far cheaper than it is. Each now uses the prices Octopus published for your region, as they stood on each day, fetched no more than once a day for a period already held. If Octopus cannot be reached the Event Log says so, the plugin uses its own figures, now Octopus's prices for North East England on 5 October 2026, and the report says which tariff and how much of the period that covered.
- Cosy was missing its third cheap window, from 10pm to midnight.
- Economy 7 is now Octopus's Flexible tariff on a two-rate meter, at Octopus's day and night prices for your region, with the night rate from 12:30am to 7:30am. It used typical prices of 15p and 30p.
- Every tariff was paid 12p for export. Flux is now paid at Octopus Flux Export prices, because Octopus sells the two only as a pair, and your own row is paid at the export price SigenEnergyManager recorded for each day, so the days on Outgoing count at 12p and the days on Flux Export at what you really earned. Octopus Flux Export is also a new choice for the export setting.
- The two Smart Export Guarantee choices are now called illustrative rates. Ofgem sets no minimum export price, so calling 1.63p "the Ofgem floor" was wrong.
- Agile always showed as short of prices, because the plugin looked its prices up by the exact start of each half-hour and SigenEnergyManager's half-hours start a few minutes either side. Each half-hour is now split between the prices it spans, in proportion to time, for every tariff, so a half-hour that starts at 3:56pm on Flux is mostly charged at the peak rate rather than all at the day rate. A missing Agile export price now leaves that half-hour out instead of counting it at 0p.
- A price recorded as 0p was treated as missing and replaced with 24.5p. It is now kept.
- The Energy Summary counted every unit the battery gave the house as solar, including the energy it had charged from the grid at night. It now keeps track of how much of the battery is solar and how much is grid, and shows the saving from the grid part separately as time-shifting. The total saved is now exactly what you would have paid minus what you did pay.
- The nightly collection prices Go and Flux at Octopus's prices for each half-hour, and your export at the price recorded for each day, instead of today's Flux prices and 12p for every day.
- A check on the saved Agile prices no longer reads the whole table.

## 1.11 — 27 September 2026

The standing charges in the comparison are now the real ones.

- The row for the prices you actually paid used the Tracker standing charge of 61.64p a day, whatever tariff you were on. It now uses the standing charge SigenEnergyManager recorded for each day, which is what you paid. For a day it has no figure for, which happens with older records, it uses Octopus's figure for the tariff you were on, and the report says which days those were.
- Octopus Go, Agile, Cosy and Flux all had the same standing charge of 53.35p a day, which was not right for any of them. Each now uses the standing charge Octopus publishes for your region. The plugin fetches them no more than once a day, and if Octopus cannot be reached it says so in the Event Log and uses its own figures, which are now Octopus's figures for North East England on 27 September 2026.
- Octopus Go Faster is no longer in the comparison. Octopus does not sell it, so it had no real standing charge, and the made-up one put it at the top of the ranking.
- The nightly collection uses the same figures, for your electricity and gas and for its Go and Flux comparison.
- The nightly collection reads SigenEnergyManager's energy database from the **Timeseries DB path** setting, as the reports do. Before, it always looked in the usual place, whatever the setting said.
- The notes at the foot of the comparison say where each standing charge came from, instead of saying they may differ from your contract.

## 1.10 — 27 September 2026

Put right the things that came to light while I was writing this guide.

- The region menu gives the right areas for K to P. K is South Wales, L South West England, M Yorkshire, N South Scotland and P North Scotland. Before, K to N were each one letter out, and P was listed as North Wales and Mersey, which is D.
- The setting that opens a scheduled report is now called **Open report in the browser when generated by a schedule/action**, because that is what it does. It used to mention LibreOffice.
- The Tariff Comparison box lists the tariffs it really compares. It used to name Flexible, Intelligent Go and Intelligent Flux, which are not in the comparison.
- The **Generate Tariff Comparison Report** action now fetches any Agile prices it is missing before it makes the report, as the menu item always did, so a scheduled report no longer shows Agile as short of prices. If the prices cannot be fetched, the Event Log says so and the report is made with the prices already saved. Running a comparison when the prices are already saved no longer asks Octopus at all.
- The Energy Summary names your chosen export tariff and its real price. Before, it always said Octopus Outgoing and rounded the price, so the Smart Export Guarantee minimum of 1.63p showed as 2p.
- The row for the prices you actually paid is named after the tariff you were on, such as **Octopus Flux (actual)**, instead of always being called Tracker. The plugin works this out from the pattern of the prices SigenEnergyManager recorded, and when your tariff changed during the period the report says when. The column that compares each tariff with yours is now headed **vs actual**.
- The nightly collection had my house's solar install date and Tracker tariff built in. Both are now optional settings, **Solar install date** and **Octopus Tracker product code**. Left blank, every day with solar data counts towards the savings, and the collection uses the prices SigenEnergyManager recorded.
- `IndigoSecrets.py` counts line by line. Before, a file missing any one of the seven Octopus lines was ignored altogether.

## 1.9.5 — 23 September 2026

The plugin no longer fails to start when Indigo's server is slow to answer. It used to ask the server where its folders are the moment it loaded, and when six plugins were restarted together the server did not answer in time, so Tariff Analyser did not start at all. It now asks once it is running, keeps trying until it gets an answer, and logs one warning in the meantime. Nothing changes when the server answers straight away.

## 1.9.4 — 11 September 2026

The note inside the plugin of where its code lives on GitHub uses the same spelling as other Indigo plugins. Nothing else changed.

## 1.9.3 — 8 August 2026

The **About** item in the Plugins menu opens this project's page. It went nowhere before.

## 1.9.2 — 21 July 2026

Log lines no longer come out with the time printed twice, and a setting saved as the word "false" is read as off.

## 1.9.1 — 21 July 2026

Warnings and errors appear in the Event Log as warnings and errors. Before, they all appeared as ordinary lines.

## 1.9 — 18 July 2026

- New **Test Octopus API Connection** menu item, which checks the plugin can find the Agile prices for your region before you run a comparison.
- The comparison report gives the date the typical tariff prices were last checked, and says that Tracker and Agile use real prices.

## 1.8 — 18 July 2026

More automatic tests, covering the time bands, the gas sums and the change to and from British Summer Time. Nothing changed in what you see.

## 1.7 — 18 July 2026

- **Tariffs are compared fairly.** Every tariff is priced over the same half-hours, with the standing charge for those half-hours only. Before, a tariff with gaps in its prices could come out cheapest because some of your use was never counted.
- A tariff with prices for less than half the period is shown as **insufficient price data to rank** instead of being ranked at £0.
- In the nightly collection, a day with no Tracker price is left blank instead of being recorded as costing nothing, the Go and Flux savings include their standing charges, and the first half-hours of each day are no longer lost in British Summer Time.
- The Energy Summary uses the export tariff chosen in the settings instead of always 12p.
- The first automatic tests.

## 1.6 — 10 June 2026

Tidying of the code, and an automatic check on every change. Nothing changed in what you see.

## 1.5 — 5 June 2026

**Open report in LibreOffice when generated by a schedule/action** works. Before, the report failed to open every time that setting was ticked.

## 1.4 — 23 May 2026

Every log line starts with the time to the thousandth of a second, with a menu item to turn that off.

## 1.3 — 23 May 2026

The Octopus details can be typed into the plugin's settings, for anyone who does not keep them in `IndigoSecrets.py`. When both have a value, the file wins.

## 1.2 — 10 May 2026

- The Plugins menu is down to the Energy Summary, the Tariff Comparison and Show Plugin Info. The separate daily, weekly, monthly, yearly and custom reports became the Energy Summary.
- The Tariff Comparison asks for a single period, such as the last 30 days, instead of two dates.
- The Energy Summary shows yesterday as well, and this week runs from Monday.
- Reports are web pages that open in your browser. The spreadsheet files are gone.

## 1.1 — 6 May 2026

The nightly collection of Octopus meter readings at 2am, with one line per day in the energy database, and an energy dashboard page.

## 1.0 — 2 May 2026

First version: a comparison of UK tariffs against the energy SigenEnergyManager recorded, saved as a spreadsheet file to open in LibreOffice or Numbers.
