"""Build data/senate_2026.csv from public sources, best available per state.

    pip install pandas pyarrow && python scripts/fetch_senate_2026.py

In order of preference:
  mit            MIT Election Data and Science Lab precinct returns
  openelections  OpenElections county or precinct files
  state_feed     Pushbuild's snapshot of state election-office feeds (unofficial)

To refresh, update the commits below. States with no county results in any
source are left out.
"""
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
CACHE = Path(__file__).resolve().parent / ".cache"  # downloads, safe to delete

# (repository, commit, files)
MIT = ("MEDSL/2026-elections-official", "34c36a33edfae614c85b94fb5bac163d28c48212", ["individual_states"])
FEED = ("pushbuild/us-2026-election-results", "6bc4020986834665b90ababf889bd2cb5ce17bcd", ["data"])
OPENELECTIONS = {
    "AL": "e75af582f297bcda7c8c9a8c42f8be6825f0a26c",
    "KS": "d7f44ccf2f49a5fc54827abfaec34cb91561a290",
    "KY": "c183782d94502e24bdc9fe14669e3081e0cf29c4",
    "MI": "eb841b402b153a0f731923c9c06df0bda305c081",
    "MN": "18bdd9746fbe912803cb058192eca5a447797cd5",
    "MS": "7a79e75f176516b0f8f26bcca210afad27eb3d23",
    "NJ": "61f22a1b9db899f8aa6dccbe6f314100877cf104",
    "SD": "c4c04fa0ca784603258117f23c95b5160ed725c4",
    "TX": "56d11bf4093b6751770e14a94f2475aca53cbee4",
}

# state: (source, Democrat, Republican). Party labels differ between files and are
# sometimes blank, so nominees are matched by name
# (a regular expression, for misspellings). Idaho and South Dakota had no
# Democrat; their main challengers were independents.
NOMINEES = {
    "DE": ("mit", "COONS", "KATZ"),
    "ID": ("mit", None, "RISCH"),
    "LA": ("mit", "DAVIS", "LETLOW"),
    "NM": ("mit", "LUJAN", "MARKER"),
    "OK": ("mit", "THOMAS", "HERN"),
    "SC": ("mit", "ANDREWS", "GRAHAM"),
    "WY": ("mit", "BYRD", "HAGEMAN"),
    "AL": ("openelections", "WESS", "MOORE"),
    "KS": ("openelections", "HAMILTON", "MARSHALL"),
    "KY": ("openelections", "BOOKER", "BARR"),
    "MI": ("openelections", r"EL-? ?SAY[AE]D", "ROGERS"),
    "MN": ("openelections", "FLANAGAN", "TAFOYA"),
    "MS": ("openelections", "COLOM", "HYDE-SMITH"),
    "NJ": ("openelections", "BOOKER", "MURPHY"),
    "SD": ("openelections", None, "ROUNDS"),
    "TX": ("openelections", "TALARICO", "PAXTON"),
    "AK": ("state_feed", "PELTOLA", "SULLIVAN, DAN S"),
    "AR": ("state_feed", "SHOFFNER", "COTTON"),
    "CO": ("state_feed", "HICKENLOOPER", "BAISLEY"),
    "FL": ("state_feed", "NIXON", "MOODY"),
    "GA": ("state_feed", "OSSOFF", "COLLINS"),
    "IA": ("state_feed", "TUREK", "HINSON"),
    "NC": ("state_feed", "COOPER", "WHATLEY"),
    "OH": ("state_feed", "BROWN", "HUSTED"),
    "RI": ("state_feed", "REED", "MCKAY"),
    "VA": ("state_feed", "WARNER", "MIZUSAWA"),
}
# Rhode Island reports by town. Towns not listed here are in Providence County (44007).
RI_COUNTIES = {
    "44001": ["BARRINGTON", "BRISTOL", "WARREN"],
    "44003": ["COVENTRY", "EAST GREENWICH", "WARWICK", "WEST GREENWICH", "WEST WARWICK"],
    "44005": ["JAMESTOWN", "LITTLE COMPTON", "MIDDLETOWN", "NEWPORT", "PORTSMOUTH", "TIVERTON"],
    "44009": ["CHARLESTOWN", "EXETER", "HOPKINTON", "NARRAGANSETT", "NEW SHOREHAM",
              "NORTH KINGSTOWN", "RICHMOND", "SOUTH KINGSTOWN", "WESTERLY"],
}
# The feed shifts these four names by one. The results only fit the counties' 2024
# margins and turnout when they are shifted back.
NC_MISLABELED = {"Macon": "Madison", "Madison": "Martin", "Martin": "McDowell", "McDowell": "Macon"}
# Robertson County, KY: the general-election file holds primary results.
EXCLUDE = ["21201"]
SENATE = r"senator in congress|united states senat|\bu\.? *s\.? *senat"
NOT_A_CANDIDATE = r"^(?:total|ballots? cast|(?:under|over) ?votes?|registered|contest total|times cast)"


def checkout(repo: str, commit: str, files: list[str]) -> Path:
    path = CACHE / f"{repo.split('/')[1]}-{commit[:12]}"
    done = path / ".git" / "complete"
    if not done.exists():
        git = ["git", "-C", str(path), "-c", "gc.auto=0"]
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        subprocess.run([*git, "fetch", "-q", "--depth=1", "--filter=blob:none",
                        f"https://github.com/{repo}", commit], check=True)
        subprocess.run([*git, "checkout", "-q", "FETCH_HEAD", "--", *files], check=True)
        done.touch()
    return path


def read_openelections(folder: Path) -> pd.DataFrame:
    """Use one statewide file if there is one, else one file per county."""
    for pattern in ("2026/20261103*general__county.csv", "2026/20261103*general__precinct.csv",
                    "2026/counties/20261103*__county.csv", "2026/counties/20261103*__precinct.csv"):
        files = sorted(folder.glob(pattern))
        if files:
            break
    df = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    df = df[df["office"].fillna("").str.contains(SENATE, case=False)]
    if "precinct" in df:
        df = df[~df["precinct"].fillna("").str.fullmatch(r"\s*(?:county )?totals?:?\s*", case=False)]
    return df[["county", "candidate", "votes"]]


def read_feed(folder: Path, state: str) -> pd.DataFrame:
    df = pd.read_csv(folder / "data" / f"{state.lower()}.csv", dtype=str)
    keep = (df["level"] == "county") & df["contest"].fillna("").str.contains(SENATE, case=False)
    df = df.loc[keep, ["county", "candidate", "votes"]]
    if state == "NC":
        df["county"] = df["county"].replace(NC_MISLABELED)
    return df


def read_mit(folder: Path, state: str) -> pd.DataFrame:
    df = pd.read_parquet(folder / "individual_states" / f"{state.lower()}26.parquet")
    df = df[(df["office"] == "US SENATE") & (df["stage"] == "GEN")]
    return df.rename(columns={"county_fips": "fips"})[["fips", "candidate", "votes"]]


def normalize(name: pd.Series) -> pd.Series:
    name = name.str.upper().str.replace(r"\s+(?:COUNTY|PARISH)$", "", regex=True)
    return name.str.replace(r"^ST\.? ", "SAINT ", regex=True).str.replace(r"[^A-Z]", "", regex=True)


def county_codes() -> pd.Series:
    """FIPS code by (state, normalized name), using the latest name in Heideman's table."""
    df = pd.read_csv(DATA / "heideman_1990-2024.csv.gz", dtype=str)
    df = df[(df["office"] == "president") & (df["year"] == "2020")]
    codes = df.assign(key=normalize(df["county_name"])).set_index(["state_po", "key"])["county_fips"]
    if codes.index.has_duplicates:
        raise ValueError(f"ambiguous county names: {codes[codes.index.duplicated()].index.tolist()}")
    return codes


def summarize(rows: pd.DataFrame, state: str, codes: pd.Series) -> pd.DataFrame:
    source, dem, rep = NOMINEES[state]
    name = rows["candidate"].fillna("").str.strip().str.upper()
    rows = rows[~name.str.contains(NOT_A_CANDIDATE, case=False)].copy()
    name = name[rows.index]
    # Small precincts are masked as "*" in some states; they count as zero.
    rows["total"] = pd.to_numeric(rows["votes"].astype(str).str.replace(",", ""), errors="coerce").fillna(0)
    for column, nominee in (("dem", dem), ("rep", rep)):
        rows[column] = rows["total"].where(name.str.contains(nominee), 0) if nominee else 0
    if state == "AK":
        rows["fips"] = "02000"
    elif state == "RI":
        towns = {town: fips for fips, names in RI_COUNTIES.items() for town in names}
        rows["fips"] = rows["county"].str.upper().map(towns).fillna("44007")
    elif "fips" not in rows:
        # Mississippi's file shortens Jefferson Davis County (Georgia and Texas have a Jeff Davis).
        full = rows["county"].replace("Jeff Davis", "Jefferson Davis") if state == "MS" else rows["county"]
        key = normalize(full)
        rows["fips"] = [codes.get((state, k)) for k in key]
        if rows["fips"].isna().any():
            raise ValueError(f"{state}: unknown counties {rows.loc[rows['fips'].isna(), 'county'].unique()}")
    rows = rows[~rows["fips"].isin(EXCLUDE)]
    out = rows.groupby("fips")[["dem", "rep", "total"]].sum().astype(int).reset_index()
    for column, nominee in (("dem", dem), ("rep", rep)):
        if nominee and (out[column] == 0).any():
            raise ValueError(f"{state}: no votes for {nominee} in {out.loc[out[column] == 0, 'fips'].tolist()}")
    return out.assign(state=state, source=source)[["state", "fips", "dem", "rep", "total", "source"]]


def main() -> None:
    codes = county_codes()
    general = ["2026/*20261103*.csv"]
    jobs = {"mit": MIT, "state_feed": FEED} | {
        state: (f"openelections/openelections-data-{state.lower()}", commit, general)
        for state, commit in OPENELECTIONS.items()}
    with ThreadPoolExecutor(6) as pool:
        folders = dict(zip(jobs, pool.map(lambda job: checkout(*job), jobs.values())))

    parts = []
    for state, (source, *_) in NOMINEES.items():
        if source == "mit":
            rows = read_mit(folders["mit"], state)
        elif source == "openelections":
            rows = read_openelections(folders[state])
        else:
            rows = read_feed(folders["state_feed"], state)
        part = summarize(rows, state, codes)
        print(state, source, len(part), "counties", part[["dem", "rep", "total"]].sum().tolist())
        parts.append(part)
    pd.concat(parts).sort_values("fips").to_csv(DATA / "senate_2026.csv", index=False)


if __name__ == "__main__":
    main()
