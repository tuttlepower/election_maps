# Muddy Maps

US presidential results by county, 2000–2024, on one page: <https://tuttlepower.github.io/election_maps/>

Hue is the winner, saturation is the margin, and opacity is the number of votes, capped at each year's upper fence (Q3 + 1.5 × IQR). Link to a year with a hash, such as `/#2016`. The old `2016.html`-style pages redirect there.

## Run locally

The page fetches JSON, so it needs a web server:

    python -m http.server

## Rebuild the data

    python scripts/build_results.py                          # data/results/*.json (needs pandas)
    cd scripts && npm install && node build_geometry.js      # data/counties.json (rarely needed)

To add an election, load it in `scripts/build_results.py` and add the year and candidates to `ELECTIONS` in `js/map.js`.

## Sources

- 2000–2020: [MIT Election Data and Science Lab](https://doi.org/10.7910/DVN/VOQCHQ)
- 2024, and Vermont in 2020: [Tony McGovern](https://github.com/tonmcg/US_County_Level_Election_Results_08-24) (MIT License), compiled from news sites and not authoritative
- Boundaries: Census Bureau, via [us-atlas](https://github.com/topojson/us-atlas) and [us-atlas-2023](https://github.com/severo/us-atlas-2023)
- [Original inspiration](https://twitter.com/BCKesso/status/1184979464847007744?s=20)

## Data notes

- Alaska reports by State House district, so it is one statewide shape. Its opacity uses average votes per district. Its 2004 result and 2024 total are the statewide figures, because the source rows are wrong or incomplete.
- Connecticut uses planning regions instead of counties from 2024.
- MIT's 2020 Vermont county rows are inconsistent with every other year, so that state comes from the 2024 source's 2020 file.
- Kansas City, MO is included in Jackson County, Bedford city, VA in Bedford County, and Kalawao County, HI in Maui.
- MIT's 2012 votes for Tolland County, CT look too low (46,588, against about 75,000 in 2008 and 2016). They are shown as published.
- Votes with no county, such as statewide write-ins, count in the national totals only.
