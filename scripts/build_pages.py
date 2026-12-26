"""Write a page for every election, so each has a URL such as /senate/2026/.

    python scripts/build_pages.py

Pages are copies of index.html with their own title, description and asset
paths. Run this after changing index.html or adding an election.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OFFICES = {"president": "President", "senate": "Senate", "house": "House"}


def sub(pattern: str, replacement: str, html: str) -> str:
    html, count = re.subn(pattern, lambda _: replacement, html)
    if count != 1:
        raise ValueError(f"expected one match for {pattern!r} in index.html, found {count}")
    return html


def render(template: str, office: str, year: int, depth: int) -> str:
    up = "../" * depth
    name = f"{year} {OFFICES[office]}"
    results = f"data/results/{office}-{year}.json"
    html = sub(r"<title>.*?</title>", f"<title>{name} results by county | Muddy Maps</title>", template)
    html = sub(r'<meta name="description"[^>]*>',
               f'<meta name="description" content="{name} election results for every US county, '
               'shaded by margin and number of votes.">', html)
    html = sub(r'href="data/results/[^"]*"', f'href="{results}"', html)
    return re.sub(r'(href|src)="(css|data|js|vendor)/', rf'\1="{up}\2/', html)


def main() -> None:
    template = (ROOT / "index.html").read_text()
    for office in OFFICES:
        years = sorted(int(p.stem.split("-")[1]) for p in (ROOT / "data/results").glob(f"{office}-*.json"))
        pages = {f"{office}/{year}": (year, 2) for year in years}
        pages[office] = (years[-1], 1)  # /senate/ shows the latest Senate election
        for path, (year, depth) in pages.items():
            folder = ROOT / path
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(render(template, office, year, depth))
        print(office, len(pages), "pages")


if __name__ == "__main__":
    main()
