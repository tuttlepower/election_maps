# Muddy Maps

US election results by county on one page: <https://tuttlepower.github.io/election_maps/>

- President, 1992–2024
- Senate, 1990–2026
- House, 1990–2026 (all districts in a county added together)

Hue is the winner, saturation is the lead over second place (counting the strongest single independent or third-party candidate, not all of them together), and opacity is the number of votes, capped at each election's upper fence (Q3 + 1.5 × IQR). Link to an election with `/?senate=2026`; `/?senate` shows the latest one. The old `2016.html`-style pages redirect.

## Run locally

The page fetches JSON, so it needs a web server:

    python -m http.server

## Rebuild the data

    python scripts/fetch_2026.py                             # data/callthemap_2026.csv, to refresh 2026
    python scripts/fetch_heideman.py                         # data/heideman_1990-2024.csv.gz (rarely needed; also needs pyarrow)
    python scripts/build_results.py                          # data/results/*.json (needs pandas)
    cd scripts && npm install && node build_geometry.js      # data/counties.json (rarely needed)

To add an election, load it in `scripts/build_results.py`, then extend `OFFICES` (and `TICKETS` for president) in `js/map.js`. If a source uses a county code the map doesn't have, the build stops; add the code to `CROSSWALK`.

## How the data is built

`scripts/build_results.py` reads the source files in `data/` and, for each election:

1. adds up Democratic, Republican and total votes per county (districts, wards and vote types are combined)
2. moves old or non-county codes to today's county using `CROSSWALK`, and stops on any code it can't place
3. applies the corrections listed under [Data notes](#data-notes)
4. works out the upper fence, and flags counties whose turnout looks wrong
5. writes `data/results/{office}-{year}.json`, which the map is drawn from, and `data/candidates/{office}-{year}.json`, the names and votes for the popups, loaded afterwards

## Sources

| Elections | Source | File in `data/` |
|---|---|---|
| President 2000–2020 | [MIT Election Data and Science Lab](https://doi.org/10.7910/DVN/VOQCHQ) | `countypres_2000-2020.csv` |
| President 2024; Vermont 2020 | [Tony McGovern](https://github.com/tonmcg/US_County_Level_Election_Results_08-24) (MIT License), collected from news sites | `2024_US_County_Level_Presidential_Results.csv`, `2020_…csv` |
| President 1992–1996; Senate and House 1990–2024 | Paul Heideman, [U.S. county-level election results, 1990–2024, v1.0.0](https://doi.org/10.5281/zenodo.22976553) (CC BY 4.0), built from state records, MIT, OpenElections and others | `heideman_1990-2024.csv.gz`, the candidate-level table with names tidied, written by `scripts/fetch_heideman.py` |
| Senate and House 2026 | [Call the Map](https://www.callthemap.com/results/data) (CC BY 4.0), read from state election offices, with some states via [civicAPI](https://civicapi.org) | `callthemap_2026.csv` (Senate and House rows, columns trimmed), written by `scripts/fetch_2026.py` |

- County shapes (`counties.json`) are Census Bureau boundaries, via [us-atlas](https://github.com/topojson/us-atlas) and [us-atlas-2023](https://github.com/severo/us-atlas-2023).
- Two Alaska figures are typed into the script: the [2004 statewide result](https://en.wikipedia.org/wiki/2004_United_States_presidential_election_in_Alaska) and the [2024 total](https://ballotpedia.org/Alaska_election_results,_2024).
- Kansas City's 2024 Senate votes, also typed in, are from [MIT's 2024 returns](https://github.com/MEDSL/2024-elections-official).
- [Original inspiration](https://twitter.com/BCKesso/status/1184979464847007744?s=20)

### What was checked

- President 2024 against MIT's official state totals. After the Oregon fix, every state is within about 500 votes for the two parties combined, except Virginia (about 2,600).
- President 2000–2024, county by county, between Heideman and the source used here. Most of the corrections below came from this.
- Senate 2026, county by county, against [MIT's 2026 returns](https://github.com/MEDSL/2026-elections-official) in 7 states and [OpenElections](https://github.com/openelections) in 9. Ten states match exactly and Idaho and New Mexico are within 60 votes. New Jersey differs by about 100. Kansas, Kentucky and Michigan differ more, where the comparison files were incomplete or the counts were from different dates.
- Senate and House 1990–2024 were only screened for odd turnout and vote patterns, not compared with official results.

## Data notes

Coverage

- 2026 results cover every Senate and House race, but not every state has certified. Kansas county figures and Alaska's Senate figures are from an earlier count, 2% and under 1% short of the certified totals (see `count_note` in `callthemap_2026.csv`). County figures for Connecticut's 2nd and 3rd House districts are 3% and 8% below the district totals.
- House 2026 is low in Livingston and West Carroll parishes, LA, and Childress County, TX. Orange County, FL is low because one seat was uncontested.
- Alaska, Hawaii and DC are missing before 2000 and from the Senate and House, except in 2026.
- Senate special elections are left out, except Florida and Ohio in 2026.
- House results are missing for a few states in the 1990s (Pennsylvania 1990 and 1992, Texas 1990, Michigan and Mississippi 1996, Ohio 1998) and wherever an unopposed seat had no ballot.

- Senate and House 2026 name only the top two candidates per race in each county. Lower-placed major-party candidates are therefore in Other: Alani Bankhead (D) in Montana's Senate race (12%), and several in Louisiana's 1st, 3rd and 4th House districts.
- Some sources don't list minor candidates separately. There, Other is ranked as if it were one candidate. For president that includes Ross Perot (1992 and 1996), Gary Johnson and Jill Stein (2012 and 2016), among others.
- Popups leave Senate and House candidates under 1% of their race in Other. They show party totals only where the names don't add up to the county's result.

Geography

- Alaska reports by State House district, so it is one statewide shape. Its opacity uses average votes per district.
- Connecticut uses planning regions instead of counties for president in 2024 and House in 2026.
- Renamed and merged counties are mapped to today's county by `CROSSWALK`.

Corrections, in `scripts/build_results.py` unless noted

- Senate and House, mainly New York and Connecticut: votes on a candidate's minor party lines (such as Schumer's Working Families votes) count for their major party. Heideman's own summary table puts them in Other. Done in `fetch_heideman.py`, only where the source lists the lines separately.
- House 2026: Alaska uses the certified statewide result.
- President 2004: Alaska uses the statewide result; Maine and Mississippi come from Heideman.
- President 2012: Tolland County, CT comes from Heideman.
- President 2020: Vermont comes from McGovern.
- President 2024: Oregon comes from Heideman, and Alaska uses the certified total.
- President 1992 and 1996: St. Louis County, MO had doubled totals, so third-party votes there are unknown.
- Senate and House 2016: King County, WA is regrouped by candidate because party labels were missing.
- Senate and House 2018: New Castle County, DE is blank because only write-ins were recorded.
- Senate 2024: Kansas City is added to Jackson County, MO. Other Senate races from 2004 and House races from 2000 leave the city out.

The popup warns when a county's vote count is out of line with its usual turnout. Those rows are shown as published.
