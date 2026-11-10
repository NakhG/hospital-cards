"""Search the CMS data catalog for datasets by keyword.

Usage:
    curl -L -o data.json https://data.cms.gov/data.json
    python find_cms.py data.json "cost report" "spending by drug"

Prints each matching dataset family once, with its landing page, number of
published versions, last modified date and the newest CSV link.
"""
import collections
import json
import sys


def main(path, keywords):
    with open(path, encoding="utf-8") as f:
        catalog = json.load(f)

    families = collections.defaultdict(list)
    for ds in catalog["dataset"]:
        base = ds.get("title", "").split(" : ")[0]
        if any(k.lower() in base.lower() for k in keywords):
            families[base].append(ds)

    for base, versions in sorted(families.items()):
        versions.sort(key=lambda d: d.get("title", ""))
        latest = versions[-1]
        landing = (latest.get("landingPage") or {}).get("accessURL")
        csvs = [
            d.get("downloadURL")
            for d in latest.get("distribution", [])
            if (d.get("downloadURL") or "").endswith(".csv")
        ]
        print(base)
        print(f"  versions: {len(versions)}  modified: {latest.get('modified')}")
        print(f"  landing:  {landing}")
        print(f"  latest:   {csvs[0] if csvs else None}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
