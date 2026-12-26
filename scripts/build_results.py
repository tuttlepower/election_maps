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
    """One row per candidate, race and county, written by fetch_heideman.py."""
    raw = pd.read_csv(DATA / "heideman_1990-2024.csv.gz",
                      dtype={"county_fips": str, "district": str},
                      keep_default_na=False).rename(columns={"county_fips": "fips"})
    raw["race"] = raw["state_po"] + raw["district"] + raw["stage"].map({"general": "", "runoff": "r"})
    return raw


def summarize(candidates: pd.DataFrame) -> pd.DataFrame:
    """County totals. `best_other` is the strongest candidate outside the two
    parties in each race, so that they are not ranked as if they were one."""
    votes, party = candidates["votes"], candidates["party"]
    columns = pd.DataFrame({
        "fips": candidates["fips"],
        "dem": votes.where(party == "D", 0),
        "rep": votes.where(party == "R", 0),
        "total": votes,
    })
    out = aggregate(columns)
    other = candidates[~party.isin(["D", "R"])]
    best = (other.groupby(["race", "fips", "candidate"])["votes"].sum()
            .groupby(["race", "fips"]).max().rename("best_other").reset_index())
    out["best_other"] = aggregate(best.assign(dem=0, rep=0, total=0))["best_other"]
    return out.fillna({"best_other": 0})


def load_2026(office: str) -> pd.DataFrame:
    """Like load_heideman. Each source row names a race's two leading candidates,
    who can share a party; everyone else is unnamed."""
    raw = pd.read_csv(DATA / "callthemap_2026.csv", dtype={"fips": str})
    raw = raw[raw["office"] == office].fillna({"votes_b": 0})
    named = [pd.DataFrame({"candidate": raw[f"candidate_{x}"], "party": raw[f"party_{x}"],
                           "votes": raw[f"votes_{x}"], "race": raw["race_id"], "fips": raw["fips"]})
             for x in "ab"]
    rest = raw["total_votes"] - raw["votes_a"] - raw["votes_b"]
    rows = pd.concat([*named, named[0].assign(candidate="", party="", votes=rest)])
    rows = rows.dropna(subset="candidate")
    rows["party"] = rows["party"].replace("O", "")
    if office == "House":
        # The third-placed Democrat is not named, so use the certified statewide result.
        alaska = pd.DataFrame({
            "candidate": ["Nick Begich III", "Bill Hill", "Eric Hafner", ""],
            "party": ["R", "I", "D", ""],
            "votes": [136_402, 119_899, 22_734, 7_983],
        }).assign(race="AK-AL", fips=ALASKA)
        rows = pd.concat([rows[rows["race"] != "AK-AL"], alaska])
    rows["district"] = rows["race"].str.extract(r"^\w\w-(\d+|AL)$")[0].replace("AL", "00").fillna("")
    return rows.assign(stage="general", votes=rows["votes"].astype(int))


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


def load_candidates() -> dict[tuple[str, int], pd.DataFrame]:
    candidates = {(office, int(year)): g
                  for (office, year), g in load_heideman().groupby(["office", "year"])}
    for office in ("senate", "house"):
        candidates[office, 2026] = load_2026(office.title())
    return candidates


def build(candidates: dict[tuple[str, int], pd.DataFrame]) -> Results:
    results = {key: summarize(g) for key, g in candidates.items()}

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


def ordinal(n: int) -> str:
    suffix = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def race_label(district: str, stage: str) -> str:
    label = "At large" if district == "00" else f"{ordinal(int(district))} District" if district else ""
    return f"{label} runoff".strip() if stage == "runoff" else label


def name_candidates(rows: pd.DataFrame, result: pd.DataFrame, office: str) -> dict:
    """Named candidates by race, and their votes in each county.

    Candidates under 1% of their race stay unnamed. A county is left out when its
    names do not add up to its result, because the result came from elsewhere."""
    rows = rows.assign(fips=rows["fips"].replace(CROSSWALK))
    rows.loc[rows["fips"].str.startswith("02"), "fips"] = ALASKA
    if office == "president":  # nominees are in map.js; other sources supply their votes
        rows = rows[~rows["party"].isin(["D", "R"])].assign(race="US")
    races, counties = [], {}
    totals = result[COLS].astype(int).to_dict("index")
    rows = rows.groupby(["race", "district", "stage", "fips", "candidate", "party"], as_index=False)["votes"].sum()
    for (_, district, stage), race in rows.groupby(["race", "district", "stage"]):
        everyone, by_county = {}, {}
        for fips, candidate, party, votes in zip(race["fips"], race["candidate"], race["party"], race["votes"].tolist()):
            everyone[candidate, party] = everyone.get((candidate, party), 0) + votes
            by_county.setdefault(fips, {})[candidate, party] = votes
        least = 0 if office == "president" else 0.01 * sum(everyone.values())
        names = sorted((k for k, v in everyone.items() if k[0] and v and v >= least), key=lambda k: -everyone[k])
        if not names:
            continue
        races.append([race_label(district, stage), [list(key) for key in names]])
        for fips, votes in by_county.items():
            total = sum(votes.values())
            if total and fips in totals:
                counties.setdefault(fips, []).append(
                    [len(races) - 1, *(votes.get(key, 0) for key in names), total])
    dropped = []
    for fips, entries in list(counties.items()):
        row = totals[fips]
        if office == "president":
            fits = sum(entries[0][1:-1]) <= row["total"] - row["dem"] - row["rep"]
        else:
            # A few states have stray votes with no district.
            spare = row["total"] - sum(e[-1] for e in entries)
            fits = 0 <= spare <= 0.01 * row["total"]
            if fits and len(entries) == 1:
                entries[0][-1] = row["total"]
        parties = [party for _, party in races[entries[0][0]][1]]
        if not fits and len(entries) == 1 and parties.count("D") == parties.count("R") == 1:
            # One Democrat and one Republican, so the result says who got what.
            votes = [row["dem"] if p == "D" else row["rep"] if p == "R" else 0 for p in parties]
            counties[fips] = [[entries[0][0], *votes, row["total"]]]
        elif not fits:
            dropped.append(fips)
            del counties[fips]
    if dropped:
        print("   no names:", " ".join(dropped))
    return {"races": races, "counties": counties}


def county_row(row) -> list[int]:
    """[dem, rep, total], plus the best other candidate where that affects the
    ranking and differs from the sum of all others."""
    other = row.total - row.dem - row.rep
    votes = [row.dem, row.rep, row.total]
    return votes + [row.best_other] if other > max(row.best_other, min(row.dem, row.rep)) else votes


def main() -> None:
    topo = json.loads((DATA / "counties.json").read_text())
    shapes = {g["id"] for o in topo["objects"].values() for g in o["geometries"]}
    folders = {name: DATA / name for name in ("results", "candidates")}
    for folder in folders.values():
        folder.mkdir(exist_ok=True)
        for stale in folder.glob("*.json"):
            stale.unlink()

    def write(folder: str, office: str, year: int, payload: dict) -> None:
        text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        (folders[folder] / f"{office}-{year}.json").write_text(text, encoding="utf-8")

    candidates = load_candidates()
    results = build(candidates)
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
        write("results", office, year, payload)
        write("candidates", office, year, name_candidates(candidates[office, year], df, office))
        print(office, year, f"{len(mapped)} counties", payload["national"], f"{len(payload['check'])} to check")


if __name__ == "__main__":
    main()
