"""Build the per-year files in data/results/ that index.html loads.

    python scripts/build_results.py

Each file holds {"fence": float, "national": [dem, rep, total],
"counties": {fips: [dem, rep, total]}}. `fence` is the Tukey upper fence
(Q3 + 1.5 * IQR) of total votes per county, which sets full opacity on the map.

Sources
  MIT Election Lab, 2000-2020: data/countypres_2000-2020.csv
  Tony McGovern, 2020 and 2024: data/20*_US_County_Level_Presidential_Results.csv
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
COLS = ["dem", "rep", "total"]
ALASKA = "02000"

# Reporting units whose code is not that of the county they are drawn on.
RECODE = {
    "36000": "29095",  # Kansas City, MO reports apart from Jackson County
    "46113": "46102",  # Shannon County, SD was renamed Oglala Lakota in 2015
    "51515": "51019",  # Bedford city, VA merged into Bedford County in 2013
}


def load_mit() -> pd.DataFrame:
    raw = pd.read_csv(DATA / "countypres_2000-2020.csv", dtype={"county_fips": str})
    raw["fips"] = raw["county_fips"].str.zfill(5)
    raw.loc[raw["state_po"] == "DC", "fips"] = "11001"  # blank in 2020
    raw["dem"] = raw["candidatevotes"].where(raw["party"] == "DEMOCRAT", 0)
    raw["rep"] = raw["candidatevotes"].where(raw["party"] == "REPUBLICAN", 0)
    raw["total"] = raw["candidatevotes"]
    # Write-in and overseas rows have no county; keep them for the national sum.
    raw["fips"] = raw["fips"].fillna("")
    return raw[["year", "state_po", "fips", *COLS]]


def load_mcgovern(year: int) -> pd.DataFrame:
    raw = pd.read_csv(
        DATA / f"{year}_US_County_Level_Presidential_Results.csv",
        dtype={"county_fips": str},
    ).rename(columns={"county_fips": "fips", "votes_dem": "dem",
                      "votes_gop": "rep", "total_votes": "total"})
    raw.loc[raw["state_name"] == "District of Columbia", "fips"] = "11001"  # wards
    return raw[["state_name", "fips", *COLS]]


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    """Sum to map units. Alaska's district codes collide with real borough FIPS
    codes, so the state is always collapsed to a single unit."""
    fips = df["fips"].replace(RECODE)
    fips = fips.mask(fips.str.startswith("02"), ALASKA)
    return df.groupby(fips)[COLS].sum()


def build() -> dict[int, pd.DataFrame]:
    mit = load_mit()
    # Alaska rows without a district code still belong to the statewide unit.
    mit.loc[mit["state_po"] == "AK", "fips"] = ALASKA
    years = {int(y): aggregate(g) for y, g in mit.groupby("year")}

    # MIT's 2004 Alaska districts sum to 488,693 votes against 312,598 cast.
    years[2004].loc[ALASKA, COLS] = [111_025, 190_889, 312_598]

    # MIT's 2020 Vermont counties are scrambled (Essex County jumps from 2,925
    # votes to 4,237), so take that state from the other source.
    alt = load_mcgovern(2020)
    alt = aggregate(alt[alt["state_name"] == "Vermont"])
    years[2020].loc[alt.index, COLS] = alt

    years[2024] = aggregate(load_mcgovern(2024))
    # The 2024 source omits Alaska's third-party votes; use the certified total.
    years[2024].loc[ALASKA, "total"] = 338_177
    return years


def main() -> None:
    topo = json.loads((DATA / "counties.json").read_text())
    ids = {k: {g["id"] for g in o["geometries"]} for k, o in topo["objects"].items()}
    out = DATA / "results"
    out.mkdir(exist_ok=True)

    for year, df in build().items():
        shapes = ids["counties"]
        if year >= 2024:
            shapes = {i for i in shapes if not i.startswith("09")} | ids["ct2024"]
        mapped = df[df.index.isin(shapes) & (df["total"] > 0)].astype(int)
        q1, q3 = mapped["total"].drop(ALASKA).quantile([0.25, 0.75])
        payload = {
            "fence": float(q3 + 1.5 * (q3 - q1)),
            "national": [int(v) for v in df[COLS].sum()],
            "counties": {k: list(map(int, v)) for k, v in zip(mapped.index, mapped.values)},
        }
        (out / f"{year}.json").write_text(json.dumps(payload, separators=(",", ":")))
        print(year, "fence", payload["fence"], "national", payload["national"],
              "no data:", sorted(shapes - set(mapped.index)),
              "unmapped:", {k: int(v) for k, v in df.loc[~df.index.isin(mapped.index), "total"].items()})


if __name__ == "__main__":
    main()
