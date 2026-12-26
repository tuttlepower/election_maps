# Muddy Maps

US election results by county on one page: <https://tuttlepower.github.io/election_maps/>

- President, 1992–2024
- Senate, 1990–2026
- House, 1990–2024 (all districts in a county added together)

Hue is the winner, saturation is the lead over second place, and opacity is the number of votes, capped at each election's upper fence (Q3 + 1.5 × IQR). Link to an election with `/?senate=2026`; `/?senate` shows the latest one. The old `2016.html`-style pages redirect.

## Run locally

The page fetches JSON, so it needs a web server:

    python -m http.server

## Rebuild the data

    python scripts/build_results.py                          # data/results/*.json (needs pandas)
    cd scripts && npm install && node build_geometry.js      # data/counties.json (rarely needed)

To add an election, load it in `scripts/build_results.py`, then extend `OFFICES` (and `TICKETS` for president) in `js/map.js`. If a source uses a county code the map doesn't have, the build stops; add the code to `CROSSWALK`.

## How the data is built

`scripts/build_results.py` reads the source files in `data/` and, for each election:

1. adds up Democratic, Republican and total votes per county (districts, wards, towns and vote types are combined)
2. moves old or non-county codes to today's county using `CROSSWALK`, and stops on any code it can't place
3. applies the corrections listed under [Data notes](#data-notes)
4. works out the upper fence, and flags counties whose turnout looks wrong
5. writes `data/results/{office}-{year}.json`, which is all the page loads besides the county shapes

## Sources

| Elections | Source | File in `data/` |
|---|---|---|
| President 2000–2020 | [MIT Election Data and Science Lab](https://doi.org/10.7910/DVN/VOQCHQ) | `countypres_2000-2020.csv` |
| President 2024; Vermont 2020 | [Tony McGovern](https://github.com/tonmcg/US_County_Level_Election_Results_08-24) (MIT License), collected from news sites | `2024_US_County_Level_Presidential_Results.csv`, `2020_…csv` |
| President 1992–1996; Senate and House 1990–2024 | Paul Heideman, [U.S. county-level election results, 1990–2024, v1.0.0](https://doi.org/10.5281/zenodo.22976553) (CC BY 4.0), built from state records, MIT, OpenElections and others | `heideman_1990-2024.csv.gz` (summary table, columns trimmed) |
| Senate 2026 | [senate-2026-county-shifts](https://github.com/brysonkloesel-cmyk/senate-2026-county-shifts) at commit `0aacd76`, a student project built from state election offices, MIT, OpenElections and unofficial feeds. No license stated. | `2026_US_Senate_County_Results.csv` (`source_type` says how final each county is) |

- `ma_town_county.csv`, which places Massachusetts towns in counties, and the copy of Heideman's table also come from senate-2026-county-shifts.
- County shapes (`counties.json`) are Census Bureau boundaries, via [us-atlas](https://github.com/topojson/us-atlas) and [us-atlas-2023](https://github.com/severo/us-atlas-2023).
- Two Alaska figures are typed into the script: the [2004 statewide result](https://en.wikipedia.org/wiki/2004_United_States_presidential_election_in_Alaska) and the [2024 total](https://ballotpedia.org/Alaska_election_results,_2024).
- Kansas City's 2024 Senate votes, also typed in, are from [MIT's 2024 returns](https://github.com/MEDSL/2024-elections-official).
- [Original inspiration](https://twitter.com/BCKesso/status/1184979464847007744?s=20)

The other files in `data/` belong to earlier versions of the map and are not used by the main page.

### What was checked

- President 2024 against MIT's official state totals. After the Oregon fix, every state is within about 500 votes for the two parties combined, except Virginia (about 2,600).
- President 2000–2024, county by county, between Heideman and the source used here. Most of the corrections below came from this.
- Senate 2026 against a separate feed of state results, for the states where one was available.
- Senate and House 1990–2024 were only screened for odd turnout and vote patterns, not compared with official results.

## Data notes

Coverage

- 2026 Senate results are preliminary. Illinois has 24 of 102 counties.
- Alaska, Hawaii and DC are missing before 2000 and from the Senate and House, except Alaska in the 2026 Senate race.
- Senate special elections are left out, except Florida and Ohio in 2026.
- House results are missing for a few states in the 1990s (Pennsylvania 1990 and 1992, Texas 1990, Michigan and Mississippi 1996, Ohio 1998) and wherever an unopposed seat had no ballot.

Geography

- Alaska reports by State House district, so it is one statewide shape. Its opacity uses average votes per district.
- Connecticut uses planning regions instead of counties for president in 2024.
- Renamed and merged counties are mapped to today's county by `CROSSWALK`.

Corrections, all in `scripts/build_results.py`

- President 2004: Alaska uses the statewide result; Maine and Mississippi come from Heideman.
- President 2012: Tolland County, CT comes from Heideman.
- President 2020: Vermont comes from McGovern.
- President 2024: Oregon comes from Heideman, and Alaska uses the certified total.
- President 1992 and 1996: St. Louis County, MO had doubled totals, so third-party votes there are unknown.
- Senate and House 2016: King County, WA is regrouped by candidate because party labels were missing.
- Senate and House 2018: New Castle County, DE is blank because only write-ins were recorded.
- Senate 2024: Kansas City is added to Jackson County, MO. Other Senate races from 2004 and House races from 2000 leave the city out.

The popup warns when a county's vote count is out of line with its usual turnout. Those rows are shown as published.
