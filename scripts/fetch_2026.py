"""Download the 2026 Senate and House results by county from Call the Map.

    python scripts/fetch_2026.py

Writes data/callthemap_2026.csv. Rerun it as more states certify, then run
build_results.py. Results are CC BY 4.0: credit Call the Map, and civicAPI for
the rows it supplied.
"""
import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

BASE = "https://www.callthemap.com/results/data/2026"
OUT = Path(__file__).resolve().parent.parent / "data" / "callthemap_2026.csv"
KEEP = ["race_id", "state", "office", "fips", "candidate_a", "party_a", "votes_a",
        "candidate_b", "party_b", "votes_b",
        "total_votes", "finished", "count_updated_utc", "count_note"]


def get(name: str) -> bytes:
    request = Request(f"{BASE}/{name}", headers={"User-Agent": "Mozilla/5.0 (compatible; election-maps)"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def get_verified(name: str, attempts: int = 3) -> bytes:
    """Files are republished often, so retry if one changes between the two reads."""
    for _ in range(attempts):
        content = get(name)
        files = {f["path"]: f["sha256"] for f in json.loads(get("manifest.json"))["files"]}
        if hashlib.sha256(content).hexdigest() == files[name]:
            return content
    raise ValueError(f"{name} does not match its published checksum")


def main() -> None:
    raw = pd.read_csv(io.BytesIO(get_verified("counties.csv")), dtype=str)
    raw = raw[raw["office"].isin(["Senate", "House"])]
    raw[KEEP].to_csv(OUT, index=False)
    print(raw.groupby("office")["race_id"].nunique().to_dict(), "races,", len(raw), "rows")


if __name__ == "__main__":
    main()
