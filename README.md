# Tariff Analyser for Indigo

**See what your own half-hourly electricity use would have cost on ten UK tariffs, from inside Indigo.**

**Version:** 1.14.2 | **Author:** CliveS & Claude | **Needs:** Indigo 2022.1 or later and SigenEnergyManager 4.6 or later

**[Read the full guide](https://highsteads.github.io/TariffAnalyser/)** — setting up, what the reports show, and what to do when something goes wrong.

---

## What it does

This plugin lets [Indigo](https://www.indigodomo.com) price the energy your house really bought, sold and made, half an hour at a time, on each of ten UK tariffs, and shows you the answer as a web page in your browser. It reads the record of your home's energy that my [SigenEnergyManager](https://github.com/Highsteads/SigenEnergyManager) plugin keeps for a Sigenergy solar and battery system.

- **Compares recorded electricity flows** — the prices you actually paid, named after the tariff you were on, against Octopus Go, Agile, Cosy and Flux, Economy 7, the Ofgem price cap, and typical fixed deals from E.ON Next, EDF and Scottish Power — over the last 7 to 365 days, with a month-by-month breakdown. Illustrative prices remain visible but are not ranked. This first table keeps the battery doing exactly what it did.
- **Re-plans the battery for each tariff.** A second table works out the cheapest way the battery could have charged and discharged on each tariff, with the solar you had and the electricity the house used, so a tariff with a cheap night rate gets a battery that charges in the cheap hours. It is a best case, because the plan knows the weather and the house's use in advance, and neither table is a recommendation to switch. The battery's size, power and lowest charge are read from your records unless you set them. *Status: checked against made-up cases with known answers, and against an exact solver on my own records; not yet compared with a house that really changed tariff.*
- **Compares them fairly.** Every tariff is priced over the same half-hours, with standing charges for the covered share of each calendar day, including clock changes, so a tariff with gaps in its prices cannot come out cheapest just because some of your use was never counted.
- **Uses Octopus's real prices** for Agile, Go, Cosy, Flux and Economy 7, fetched for your region from Octopus's public price list, which needs no account.
- **Prices your exports** at what you were really paid each day for your own tariff, at Flux Export for Flux, and at Octopus Outgoing 12p, Agile Outgoing, Flux Export or an illustrative Smart Export Guarantee rate, whichever you choose, for the rest.
- **Shows what your solar has saved** today, yesterday, this week, this month and this year, with a projection for a whole year, and keeps the saving from charging the battery off the grid in the cheap hours separate from the solar saving.
- **Runs from a schedule** as well as the Plugins menu, so a report can be ready each morning.
- **Collects your Octopus meter readings each night** at 2am, if you give it your Octopus details, and keeps one line per day, gas included, in the energy database.

## What it works with

It needs [SigenEnergyManager](https://github.com/Highsteads/SigenEnergyManager) 4.6 or later, running on the same Mac, because that is where the half-hourly record of your energy comes from. The reports need no Octopus account. The nightly collection of meter readings needs an Octopus API key and your meter numbers.

## Installing

1. Go to the [Releases page](https://github.com/Highsteads/TariffAnalyser/releases/latest) and download `TariffAnalyser.indigoPlugin.zip`
2. Unzip the downloaded file — you will get `TariffAnalyser.indigoPlugin`
3. Double-click `TariffAnalyser.indigoPlugin` — Indigo will install it automatically

## Setting it up

1. Open **Plugins → Tariff Analyser → Configure**, set **Octopus region (for Agile prices)** to your area's letter and **Export tariff to use in comparisons** to your export tariff, and click **Save**. The guide's [Settings](https://highsteads.github.io/TariffAnalyser/settings.html) page has the table of region letters.
2. Choose **Plugins → Tariff Analyser → Tariff Comparison (which tariff would be cheapest?)**, pick a period and click **Run Comparison**. The report opens in your browser.
3. If you want the nightly collection of your meter readings, fill in your Octopus API key and meter numbers in the same settings, or in `IndigoSecrets.py` as the guide explains.

The [full guide](https://highsteads.github.io/TariffAnalyser/) goes through each step, explains every setting and every figure in the reports, and covers what to do if something does not work.

## What's new

**v1.14.2** — Nothing changes in how the plugin works. It no longer downloads three code libraries when you first install it. They were only there to read an export file from the Sigenergy app. The menu item for that went in version 1.2, and now the code behind it has gone too. Any days you brought in that way are still in your records.

**v1.14.1** — Where a re-planned tariff sells energy bought from the grid, the note now says that Octopus encourages this but is not obliged by its export terms to pay for it. No figure changes.

**v1.14.0** — The Tariff Comparison gains a second table with the battery re-planned for each tariff: the cheapest way it could have charged and discharged on that tariff's prices, with the solar and house use you really had. Your battery's size, power and lowest charge are read from your records unless you set them in the new **Battery Re-plan** settings, where you can also set the round trip, whether the battery may sell to the grid, an export limit and a wear cost. The first table, with the battery as it was, is unchanged. It is a best case, not a forecast.

**v1.13.2** — Octopus has moved its price and account service to a new web address, api.oegb-kraken.energy. The old address had started refusing some requests with the message that it had changed. The plugin now uses the new address for everything it reads from Octopus. Nothing else changes.

**v1.13.1** — Housekeeping only: nothing changes in how the plugin works. The test files moved out of the plugin bundle into the repository's tests folder, so the bundle holds only what Indigo runs.

**v1.13** — Standing charges follow the covered time in each UK calendar day, including clock changes and irregular intervals. Illustrative prices are shown without a rank. Reports distinguish missing readings from missing prices and warn about ambiguous timestamps and unchanged battery operation. Existing actions, settings and shared daily summaries stay compatible.

**v1.12** — Octopus Flux, Go, Cosy and Economy 7 use the prices Octopus published for your region instead of figures typed in last May, which had Flux's cheap rate at half its real price. Flux is paired with Flux Export, your own row is paid for export at what you really earned each day, and Agile is priced at last, where before it always showed as short of prices. The Energy Summary no longer counts battery energy bought from the grid as solar saving: it shows it on its own line as time-shifting.

**v1.11** — The standing charges are the real ones. The row for the prices you paid uses the standing charge SigenEnergyManager recorded for each day, and Octopus Go, Agile, Cosy and Flux use the figure Octopus publishes for your region, where before they all shared one made-up 53.35p a day. Go Faster is gone from the comparison, because Octopus no longer sells it, and the nightly collection uses the same figures and your **Timeseries DB path** setting.

**v1.10** — The region menu gives the right areas for K to P, a scheduled comparison fetches the Agile prices it needs first, and the reports name the tariff you were really on instead of always calling it Tracker. The Energy Summary shows your export tariff at its real price, the nightly collection no longer assumes my house's install date and Tracker tariff, and `IndigoSecrets.py` still counts when one of its Octopus lines is missing.

Every version is listed in the [version history](https://highsteads.github.io/TariffAnalyser/changelog.html).

## Authors & licence

Vibed into existence by **CliveS**, who knew what he wanted, argued until he got it, and tested it on a real house. Typed at inhuman speed by **Claude** (Anthropic), who mostly did as it was told.

© 2026 CliveS · [MIT licence](LICENSE) — copy it, fork it, bend it, break it, fix it, ship it. If it breaks, you get to keep both pieces.
