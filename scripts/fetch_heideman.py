"""Rebuild data/heideman_1990-2024.csv.gz from Paul Heideman's candidate-level release.

    python scripts/fetch_heideman.py       (needs pandas and pyarrow)

Votes are unchanged. Names are tidied, and in New York, Connecticut and a few
other places, where a candidate can run on several party lines, votes on the
minor lines are counted under the candidate's major party.
"""
import hashlib
import io
import re
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

URL = ("https://github.com/pmheideman/us-county-election-results/releases/download/"
       "v1.0.0/us_county_results_long.parquet")
SHA256 = "83b6da0d93958720f5d5822fc440f477791ef13757e66f3179a3653022fbca8a"
OUT = Path(__file__).resolve().parent.parent / "data" / "heideman_1990-2024.csv.gz"
RACE = ["year", "office", "state_po", "district", "stage"]

NOT_A_NAME = re.compile(r"write-?\s?ins?\b|scatter|^(all )?others?\b|^misc|unnamed|itemized|blank|void", re.I)
SUFFIX = re.compile(r"^(jr|sr|ii|iii|iv|v|md|m\.d)\.?$", re.I)
INDEPENDENT = {"independent", "no party affiliation", "nonpartisan", "unenrolled", "none", "npp",
               "no political party", "no affiliation", "unaffiliated", "nominated by petition",
               "independent nomination", "no party preference", "no party"}


def clean_name(name: str) -> str:
    """Return "First Last", or "" for write-ins and other lumped votes."""
    name = re.sub(r"\(write.?in\)|\bincumbent\b", "", name, flags=re.I)
    if NOT_A_NAME.search(name):
        return ""
    name = re.sub(r'\\+([^\\]+)\\+', lambda m: f'"{m[1].title()}"', name)
    last, comma, first = (part.strip() for part in name.partition(","))
    if comma and not SUFFIX.match(first):
        name = f"{first.replace(',', '')} {last}"
    name = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), name)
    return re.sub(r"\s+", " ", name).strip(" ,*")


def person(name: str) -> str:
    """First and last name only, to match "Mia Love" with "Mia B Love"."""
    words = [w for w in re.sub(r'"[^"]*"|\([^)]*\)|,', " ", name).lower().split() if not SUFFIX.match(w)]
    return f"{words[0]} {words[-1]}" if words else name


def short_party(group: str, party: str) -> str:
    if group in ("DEM", "REP"):
        return group[0]
    lower = party.lower().removesuffix(" party")
    if lower in INDEPENDENT:
        return "I"
    if lower in ("libertarian", "green"):
        return lower[0].upper()
    # Skip abbreviations and catch-alls that would not mean anything to a reader.
    return "" if len(lower) < 6 or "write" in lower or lower == "scattering" else party


def tidy(long: pd.DataFrame) -> pd.DataFrame:
    long = long.fillna({"district": "", "party": ""})
    unique = pd.Series(long["candidate"].unique())
    long["candidate"] = long["candidate"].map(dict(zip(unique, unique.map(clean_name))))
    long["person"] = long["candidate"].map({n: person(n) for n in long["candidate"].unique()})
    same = [*RACE, "person"]

    # The major party each candidate ran for anywhere in the race, if exactly one.
    group = long["party_group"]
    named = long["candidate"] != ""
    major = long[named & (group != "OTHER")].groupby(same)["party_group"].agg(
        lambda g: g.iloc[0] if g.nunique() == 1 else "OTHER").rename("major")
    long = long.join(major, on=same)
    long["group"] = group.where(group != "OTHER", long["major"].fillna("OTHER"))

    # One spelling and one party label per person in each race: the most common.
    keys = [*same, "group"]
    for column in ("candidate", "party"):
        top = (long.groupby([*keys, column])["votes"].sum().reset_index()
               .sort_values("votes").drop_duplicates(keys, keep="last").set_index(keys)[column])
        long = long.drop(columns=column).join(top, on=keys)
    pairs = long[["group", "party"]].drop_duplicates()
    labels = {(g, p): short_party(g, p) for g, p in pairs.itertuples(index=False)}
    long["party"] = [labels[pair] for pair in zip(long["group"], long["party"])]
    long.loc[~named & (long["group"] == "OTHER"), "party"] = ""
    columns = ["year", "office", "state_po", "district", "stage", "county_fips", "candidate", "party"]
    return long.groupby(columns, as_index=False)["votes"].sum()


def main() -> None:
    with urlopen(URL, timeout=120) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError("the download does not match its published checksum")
    long = pd.read_parquet(io.BytesIO(content))
    result = tidy(long)
    assert result["votes"].sum() == long["votes"].sum()
    result.to_csv(OUT, index=False, compression={"method": "gzip", "mtime": 0})
    print(len(result), "rows")


if __name__ == "__main__":
    main()
