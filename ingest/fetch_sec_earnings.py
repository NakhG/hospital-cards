"""Download insurers' quarterly earnings releases (8-K item 2.02, exhibit 99) from SEC EDGAR, 2020 on.

    python ingest/fetch_sec_earnings.py [TICKER ...]

-> $HC_DATA_DIR/raw/sec_earnings/<TICKER>/<filing date>_<accession>_<exhibit file name>
plus index.json per ticker listing filing date, accession and the files kept.
EDGAR asks for no more than 10 requests a second; this sleeps between requests. Files already on disk are kept.
"""
import json
import pathlib
import re
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, UA  # noqa: E402

CIK = {"UNH": 731766, "HUM": 49071, "CVS": 64803, "ELV": 1156039, "CNC": 1071739, "MOH": 1179929,
       "ALHC": 1832466, "CLOV": 1801170}
FIRST = "2020-01-01"


def get(url):
    time.sleep(0.2)
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()


def fetch(ticker):
    cik = CIK[ticker]
    out = DATA / "raw" / "sec_earnings" / ticker
    out.mkdir(parents=True, exist_ok=True)
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    r = {k: list(v) for k, v in sub["filings"]["recent"].items()}
    # older filings sit in extra pages once a company has more than about 1,000
    for page in sub["filings"].get("files", []):
        if page["filingTo"] >= FIRST:
            more = json.loads(get("https://data.sec.gov/submissions/" + page["name"]))
            for k in r:
                r[k] += more.get(k, [])
    index = []
    for i, form in enumerate(r["form"]):
        if form != "8-K" or "2.02" not in r["items"][i] or r["filingDate"][i] < FIRST:
            continue
        acc = r["accessionNumber"][i]
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
        files = json.loads(get(base + "index.json"))["directory"]["item"]
        # exhibit 99 documents: names vary (ex99, ex-99, exhibit991, q1earnings...), so keep every htm except the 8-K itself
        keep = [f["name"] for f in files if f["name"].lower().endswith((".htm", ".html"))
                and f["name"] != r["primaryDocument"][i] and "-index.htm" not in f["name"]
                and not re.search(r"index-headers|R\d+\.htm", f["name"])]
        saved = []
        for name in keep:
            dest = out / f"{r['filingDate'][i]}_{acc}_{name}"
            if not dest.exists():
                dest.write_bytes(get(base + name))
            saved.append(dest.name)
        index.append({"filing_date": r["filingDate"][i], "accession": acc, "report_date": r["reportDate"][i],
                      "files": saved})
    (out / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{ticker}: {len(index)} earnings 8-Ks, {sum(len(x['files']) for x in index)} exhibit files")


if __name__ == "__main__":
    for t in sys.argv[1:] or CIK:
        fetch(t)
