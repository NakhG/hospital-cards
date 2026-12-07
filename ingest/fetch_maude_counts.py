"""Monthly counts of FDA MAUDE device adverse-event reports by product code, from the openFDA count API (T26).

    python ingest/fetch_maude_counts.py [first_year]

-> $HC_DATA_DIR/raw/maude/counts_<kind>_<YYYY-MM>.json, and maude_counts.csv (kind, month, product_code, reports)
kind: 'serious' = event type death or injury; 'all' = every report.
Counts by date received. Without an API key openFDA returns at most 500 product codes per query; the share of each
month's reports those 500 codes hold is written to maude_coverage.csv. Months already on disk are kept, except the
latest two, which are re-fetched (late reports keep arriving).
"""
import csv
import datetime
import json
import pathlib
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, UA  # noqa: E402

OUT = DATA / "raw" / "maude"
BASE = "https://api.fda.gov/device/event.json?search=date_received:%5B{a}%20TO%20{b}%5D{extra}"
KINDS = {"serious": "+AND+event_type:(Injury+OR+Death)", "all": ""}


def get(url):
    for attempt in range(5):
        try:
            time.sleep(0.4)
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read())
        except urllib.error.HTTPError as e:
            if e.code == 404:  # openFDA answers 404 when nothing matches
                return {"results": [], "meta": {"results": {"total": 0}}}
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(url)


def main(first=2013):
    OUT.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today()
    months = [(y, m) for y in range(first, today.year + 1) for m in range(1, 13) if (y, m) < (today.year, today.month)]
    rows, cov = [], []
    for kind, extra in KINDS.items():
        for i, (y, m) in enumerate(months):
            f = OUT / f"counts_{kind}_{y}-{m:02d}.json"
            last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).strftime("%Y%m%d")
            if not f.exists() or i >= len(months) - 2:
                a = f"{y}{m:02d}01"
                counts = get(BASE.format(a=a, b=last, extra=extra) + "&count=device.device_report_product_code.exact&limit=500")
                total = get(BASE.format(a=a, b=last, extra=extra) + "&limit=1")["meta"]["results"]["total"]
                f.write_text(json.dumps({"total": total, "results": counts.get("results", [])}), encoding="utf-8")
            d = json.loads(f.read_text(encoding="utf-8"))
            got = sum(r["count"] for r in d["results"])
            cov.append((kind, f"{y}-{m:02d}", d["total"], got))
            rows += [(kind, f"{y}-{m:02d}", r["term"], r["count"]) for r in d["results"]]
    for name, hdr, data in (("maude_counts.csv", ["kind", "month", "product_code", "reports"], rows),
                            ("maude_coverage.csv", ["kind", "month", "total_reports", "reports_in_top_500_codes"], cov)):
        with open(OUT / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(hdr)
            w.writerows(data)
    print(f"{len(rows):,} code-month rows; months {months[0]} to {months[-1]}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2013)
