"""Download FDA compliance actions used by T25 (FDA action against injectable makers, then shortages).

    python ingest/fetch_fda_compliance.py

- FDA warning-letter listing (fda.gov, all centers), 1,000 letters per page as xlsx. Covers 2021 on only, and the
  pages are unsorted and repeat, so the result is incomplete (T25 amendment)
  -> $HC_DATA_DIR/raw/fda_compliance/wl/p<N>.xlsx and warning_letters.csv (deduplicated)
- openFDA drug enforcement reports (recalls), all of them, 1,000 per request
  -> $HC_DATA_DIR/raw/fda_compliance/drug_enforcement/e_<skip>.json and drug_enforcement.parquet
Pages already on disk are kept; delete them to refresh.
FDA's inspection classifications (Data Dashboard) export only through a browser and are not fetched here.
"""
import csv
import glob
import json
import pathlib
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, UA  # noqa: E402

OUT = DATA / "raw" / "fda_compliance"
WL = ("https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/compliance-actions-and-activities/"
      "warning-letters/datatables-data?order&page={p}&_format=xlsx")
ENF = "https://api.fda.gov/drug/enforcement.json?limit=1000&skip={s}"


def get(url):
    time.sleep(0.5)
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=300).read()


def warning_letters():
    import openpyxl
    d = OUT / "wl"
    d.mkdir(parents=True, exist_ok=True)
    p = 0
    while True:
        f = d / f"p{p}.xlsx"
        if not f.exists():
            f.write_bytes(get(WL.format(p=p)))
        try:
            rows = list(openpyxl.load_workbook(f, read_only=True).active.iter_rows(values_only=True))
        except Exception:  # FDA returns an HTML error page past the last page it will serve
            f.unlink()
            break
        if len(rows) < 1001 or p >= 9:  # pages repeat and are unsorted; ten pages gave all the unique letters seen
            break
        p += 1
    seen, out = set(), []
    for f in sorted(d.glob("p*.xlsx"), key=lambda x: int(x.stem[1:])):
        try:
            openpyxl.load_workbook(f, read_only=True)
        except Exception:
            continue
        rows = list(openpyxl.load_workbook(f, read_only=True).active.iter_rows(values_only=True))
        for r in rows[1:]:
            if r not in seen:
                seen.add(r)
                out.append(r)
    with open(OUT / "warning_letters.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["posted_date", "issue_date", "company_name", "issuing_office", "subject", "response_letter", "closeout_letter"])
        w.writerows(out)
    print(f"warning letters: {len(out):,} from {p + 1} pages")


def drug_enforcement():
    import duckdb
    d = OUT / "drug_enforcement"
    d.mkdir(parents=True, exist_ok=True)
    total = json.loads(get(ENF.format(s=0).replace("limit=1000", "limit=1")))["meta"]["results"]["total"]
    for s in range(0, total, 1000):
        f = d / f"e_{s}.json"
        if not f.exists():
            f.write_bytes(get(ENF.format(s=s)))
    keep = ["recall_number", "event_id", "classification", "status", "recalling_firm", "product_description",
            "reason_for_recall", "recall_initiation_date", "report_date", "center_classification_date",
            "product_type", "voluntary_mandated", "distribution_pattern", "country"]
    rows = []
    for f in glob.glob(str(d / "e_*.json")):
        for r in json.load(open(f, encoding="utf-8")).get("results", []):
            rows.append({k: r.get(k) for k in keep} | {"openfda_generic_name": "; ".join(r.get("openfda", {}).get("generic_name", [])),
                                                       "openfda_route": "; ".join(r.get("openfda", {}).get("route", []))})
    seen, uniq = set(), []
    for r in rows:
        if r["recall_number"] not in seen:
            seen.add(r["recall_number"])
            uniq.append(r)
    nd = OUT / "drug_enforcement.ndjson"
    nd.write_text(chr(10).join(json.dumps(r) for r in uniq) + chr(10), encoding="utf-8")
    duckdb.connect().execute(f"copy (select * from read_json_auto('{nd.as_posix()}', format='newline_delimited', "
                             f"columns={{{', '.join(repr(k) + ': ' + repr('VARCHAR') for k in uniq[0])}}})) "
                             f"to '{(OUT / 'drug_enforcement.parquet').as_posix()}' (format parquet)")
    nd.unlink()
    print(f"drug recalls: {len(uniq):,} (openFDA total {total:,})")


if __name__ == "__main__":
    warning_letters()
    drug_enforcement()
