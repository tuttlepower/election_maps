"""Build the per-election files in data/results/ that index.html loads.

    python scripts/build_results.py

Each {office}-{year}.json holds {"fence": float, "national": [dem, rep, total],
"counties": {fips: [dem, rep, total]}, "check": [fips]}. `fence` is the Tukey upper fence
(Q3 + 1.5 * IQR) of total votes per county, which sets full opacity on the map.
`check` lists counties whose vote count is out of line with their usual turnout.

See README.md for the sources. The build fails if a source uses a county code
that is neither on the map nor in CROSSWALK.
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
COLS = ["dem", "rep", "total"]
ALASKA = "02000"
Results = dict[tuple[str, int], pd.DataFrame]

# Reporting units whose code is not that of the county they are drawn on.
CROSSWALK = {
    "15005": "15009",  # Kalawao County, HI is counted with Maui
    "36000": "29095",  # Kansas City, MO reports apart from Jackson County
    "46113": "46102",  # Shannon County, SD was renamed Oglala Lakota in 2015
    "51515": "51019",  # Bedford city, VA merged into Bedford County in 2013
    "51560": "51005",  # Clifton Forge city, VA merged into Alleghany in 2001
    "51780": "51083",  # South Boston city, VA merged into Halifax in 1995
}


def load_mit() -> pd.DataFrame:
    raw = pd.read_csv(DATA / "countypres_2000-2020.csv", dtype={"county_fips": str})
    raw["fips"] = raw["county_fips"].str.zfill(5)
    raw.loc[raw["state_po"] == "DC", "fips"] = "11001"  # blank in 2020
    raw.loc[raw["state_po"] == "AK", "fips"] = ALASKA  # one row has no district
    raw["dem"] = raw["candidatevotes"].where(raw["party"] == "DEMOCRAT", 0)
    raw["rep"] = raw["candidatevotes"].where(raw["party"] == "REPUBLICAN", 0)
    raw["total"] = raw["candidatevotes"]
    # Write-in and overseas rows have no county; keep them for the national sum.
    raw["fips"] = raw["fips"].fillna("")
    return raw[["year", "fips", *COLS]]


def load_mcgovern(year: int) -> pd.DataFrame:
    raw = pd.read_csv(
        DATA / f"{year}_US_County_Level_Presidential_Results.csv",
        dtype={"county_fips": str},
    ).rename(columns={"county_fips": "fips", "votes_dem": "dem",
                      "votes_gop": "rep", "total_votes": "total"})
    raw.loc[raw["state_name"] == "District of Columbia", "fips"] = "11001"  # wards
    return raw[["fips", *COLS]]


def load_heideman() -> pd.DataFrame:
    return pd.read_csv(DATA / "heideman_1990-2024.csv.gz", dtype={"county_fips": str}).rename(
        columns={"county_fips": "fips", "dem_votes": "dem",
                 "rep_votes": "rep", "total_votes": "total"})


def load_2026(office: str) -> pd.DataFrame:
    """Each row names a race's two leading candidates, who can share a party."""
    raw = pd.read_csv(DATA / "callthemap_2026.csv", dtype={"fips": str})
    raw = raw[raw["office"] == office].fillna({"votes_b": 0}).rename(columns={"total_votes": "total"})
    for column, party in (("dem", "D"), ("rep", "R")):
        raw[column] = (raw["votes_a"].where(raw["party_a"] == party, 0)
                       + raw["votes_b"].where(raw["party_b"] == party, 0))
    # The strongest candidate outside the two parties: one of the two named, if any.
    named = pd.Series(0, index=raw.index)
    for side in "ab":
        named = named + raw[f"votes_{side}"].where(~raw[f"party_{side}"].isin(["D", "R"]), 0)
    raw["best_other"] = named.where(named > 0, raw["total"] - raw["votes_a"] - raw["votes_b"])
    return raw[["fips", *COLS, "best_other"]]


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    """Sum to map units. Alaska's district codes collide with real borough FIPS
    codes, so the state is always collapsed to a single unit."""
    fips = df["fips"].replace(CROSSWALK)
    fips = fips.mask(fips.str.startswith("02"), ALASKA)
    return df.groupby(fips)[[c for c in (*COLS, "best_other") if c in df]].sum()


def patch(target: pd.DataFrame, source: pd.DataFrame, prefix: str) -> None:
    """Replace every county whose FIPS code starts with `prefix`."""
    rows = source[source.index.str.startswith(prefix)]
    target.loc[rows.index, COLS] = rows[COLS]


def build() -> Results:
    heideman = load_heideman()
    results = {(office, int(year)): aggregate(g)
               for (office, year), g in heideman.groupby(["office", "year"])}

    # MIT and McGovern also cover Alaska, Hawaii, DC and Kansas City, so they are
    # the base for president from 2000. Known errors are patched below.
    alt = {y: df for (office, y), df in results.items() if office == "president"}
    for year, g in load_mit().groupby("year"):
        results["president", int(year)] = aggregate(g)
    results["president", 2024] = aggregate(load_mcgovern(2024))

    pres = {year: df for (office, year), df in results.items() if office == "president"}
    # MIT's 2004 Alaska districts sum to 488,693 votes against 312,598 cast.
    pres[2004].loc[ALASKA, COLS] = [111_025, 190_889, 312_598]
    patch(pres[2004], alt[2004], "23")  # Maine: MIT is short of the certified total
    patch(pres[2004], alt[2004], "28")  # Mississippi: likewise
    patch(pres[2012], alt[2012], "09013")  # Tolland County, CT: towns missing
    # MIT's 2020 Vermont counties disagree with every other year.
    patch(pres[2020], aggregate(load_mcgovern(2020)), "50")
    patch(pres[2024], alt[2024], "41")  # Oregon: McGovern predates the final count
    # McGovern's 2024 file omits Alaska's third-party votes; use the certified total.
    pres[2024].loc[ALASKA, "total"] = 338_177

    # Heideman: St. Louis County's totals are doubled, so third-party votes are unknown.
    for year in (1992, 1996):
        county = pres[year].loc["29189"]
        pres[year].loc["29189", "total"] = county["dem"] + county["rep"]
    # King County, WA: every candidate but one lacks a party, so these are regrouped by name.
    results["senate", 2016].loc["53033", COLS] = [728_113, 273_410, 1_001_523]
    results["house", 2016].loc["53033", COLS] = [726_366, 228_246, 954_612]
    # New Castle County, DE: only write-ins survive.
    for office in ("senate", "house"):
        results[office, 2018] = results[office, 2018].drop("10003")
    # Jackson County, MO: add the Kansas City votes, from MIT's 2024 Senate file.
    results["senate", 2024].loc["29095", COLS] += [95_675, 24_524, 123_940]

    results["senate", 2026] = aggregate(load_2026("Senate"))
    results["house", 2026] = aggregate(load_2026("House"))
    # The county rows name only the top two candidates, which hides Alaska's
    # third-placed Democrat. These are the certified statewide totals.
    results["house", 2026].loc[ALASKA] = [22_734, 136_402, 287_018, 119_899]

    for (office, year), df in results.items():
        if office == "president" and "best_other" not in df:
            df["best_other"] = alt[year]["best_other"]
        other = df["total"] - df["dem"] - df["rep"]
        # Where candidates are not itemized, treat "other" as one candidate.
        df["best_other"] = df["best_other"].fillna(other).clip(upper=other)
    return results


def find_suspect(results: Results) -> dict[tuple[str, int], list[str]]:
    """Flag counties whose turnout, relative to nearby presidential elections and
    to the rest of their state, is under 60% or over 145% of what is expected."""
    pres = pd.DataFrame({y: df["total"] for (o, y), df in results.items() if o == "president"})
    suspect = {}
    for (office, year), df in results.items():
        near = [y for y in pres if y != year and abs(y - year) <= 4]
        ratio = (df["total"] / pres[near].mean(axis=1)).dropna()
        relative = ratio / ratio.groupby(ratio.index.str[:2]).transform("median")
        odd = relative[(relative < 0.6) | (relative > 1.45)].index
        suspect[office, year] = sorted(odd)
    return suspect


def county_row(row) -> list[int]:
    """[dem, rep, total], plus the best other candidate where that affects the
    ranking and differs from the sum of all others."""
    other = row.total - row.dem - row.rep
    votes = [row.dem, row.rep, row.total]
    return votes + [row.best_other] if other > max(row.best_other, min(row.dem, row.rep)) else votes


def main() -> None:
    topo = json.loads((DATA / "counties.json").read_text())
    shapes = {g["id"] for o in topo["objects"].values() for g in o["geometries"]}
    out = DATA / "results"
    out.mkdir(exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()

    results = build()
    suspect = find_suspect(results)
    for (office, year), df in sorted(results.items()):
        unknown = sorted(set(df.index) - shapes - {""})
        if unknown:
            raise ValueError(f"{office} {year}: codes missing from the map and CROSSWALK: {unknown}")
        mapped = df[(df.index != "") & (df["total"] > 0)].astype(int)
        q1, q3 = mapped["total"].drop(ALASKA, errors="ignore").quantile([0.25, 0.75])
        payload = {
            "fence": float(q3 + 1.5 * (q3 - q1)),
            "national": [int(v) for v in df[COLS].sum()],
            "counties": {row.Index: county_row(row) for row in mapped.itertuples()},
            "check": [f for f in suspect[office, year] if f in mapped.index],
        }
        (out / f"{office}-{year}.json").write_text(json.dumps(payload, separators=(",", ":")))
        print(office, year, f"{len(mapped)} counties", payload["national"], f"{len(payload['check'])} to check")


if __name__ == "__main__":
    main()
