"""Rebuild data/heideman_1990-2024.csv.gz from Paul Heideman's candidate-level release.

    python scripts/fetch_heideman.py       (needs pandas and pyarrow)

Two things differ from the release's own summary table:
- In New York, Connecticut and a few other places a candidate can run on several
  party lines. Votes on the minor lines count for the candidate's major party.
- `best_other` is the strongest single candidate outside the two parties in each
  race, so that minor candidates are not ranked as if they were one person.
"""
import hashlib
import io
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

URL = ("https://github.com/pmheideman/us-county-election-results/releases/download/"
       "v1.0.0/us_county_results_long.parquet")
SHA256 = "83b6da0d93958720f5d5822fc440f477791ef13757e66f3179a3653022fbca8a"
OUT = Path(__file__).resolve().parent.parent / "data" / "heideman_1990-2024.csv.gz"
RACE = ["year", "office", "state_po", "district", "stage"]
COUNTY = ["year", "office", "state_po", "county_fips", "county_name"]


def summarize(long: pd.DataFrame) -> pd.DataFrame:
    long = long.fillna({"district": ""})
    party = long["party_group"]
    # The major party each candidate ran for anywhere in the race, if exactly one.
    named = ~long["candidate"].str.contains("write-?in", case=False, na=True)
    major = long[named & (party != "OTHER")].groupby([*RACE, "candidate"])["party_group"].agg(
        lambda p: p.iloc[0] if p.nunique() == 1 else "OTHER").rename("major")
    long = long.join(major, on=[*RACE, "candidate"])
    long["party_group"] = party.where(party != "OTHER", long["major"].fillna("OTHER"))

    votes = long.groupby([*COUNTY, "party_group"])["votes"].sum().unstack(fill_value=0)
    other = long[long["party_group"] == "OTHER"]
    best = (other.groupby([*COUNTY, "district", "stage", "candidate"])["votes"].sum()
            .groupby([*COUNTY, "district", "stage"]).max()
            .groupby(COUNTY).sum())
    return pd.DataFrame({
        "dem_votes": votes["DEM"],
        "rep_votes": votes["REP"],
        "best_other": best.reindex(votes.index, fill_value=0),
        "total_votes": votes.sum(axis=1),
    }).reset_index()


def main() -> None:
    with urlopen(URL, timeout=120) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError("the download does not match its published checksum")
    summary = summarize(pd.read_parquet(io.BytesIO(content)))
    summary.to_csv(OUT, index=False, compression={"method": "gzip", "mtime": 0})
    print(len(summary), "rows")


if __name__ == "__main__":
    main()
