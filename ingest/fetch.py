"""Download CMS hospital cost report data and record what was fetched.

Usage (from the repo root, with the project virtualenv's python):
    python ingest/fetch.py summary
    python ingest/fetch.py hcris 2011 2024
    python ingest/fetch.py provider
    python ingest/fetch.py convert 2011 2024   # rebuild Parquet from kept zips

Data lands in HC_DATA_DIR (default: ~/hc-data), outside the repo.
Every file fetched is recorded in sources/manifest.json with its URL,
size, sha256, server last-modified date and retrieval date.

summary: the CMS "Hospital Provider Cost Report" file, one CSV per year.
         URLs are resolved from the CMS catalog, so they survive reissues.
hcris:   raw cost report worksheets. Each year's zip is kept; the report,
         numeric and text tables are converted to Parquet and the CSVs removed.
provider: the Provider of Services hospital file (termination status and
         date) and the Hospital Change of Ownership file. URLs come from the
         CMS catalog. Both are re-encoded to UTF-8 under fixed names.
convert: redo the Parquet conversion from zips already on disk, no download.
"""
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import sys
import urllib.request
import zipfile

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
MANIFEST = REPO / "sources" / "manifest.json"
CATALOG_URL = "https://data.cms.gov/data.json"
HCRIS_URL = "https://downloads.cms.gov/FILES/HCRIS/HOSP10FY{year}.ZIP"
UA = {"User-Agent": "healthcare-side-projects-fetch/0.1"}

RPT_COLS = [
    "rpt_rec_num", "prvdr_ctrl_type_cd", "prvdr_num", "npi", "rpt_stus_cd",
    "fy_bgn_dt", "fy_end_dt", "proc_dt", "initl_rpt_sw", "last_rpt_sw",
    "trnsmtl_num", "fi_num", "adr_vndr_cd", "fi_creat_dt", "util_cd",
    "npr_dt", "spec_ind", "fi_rcpt_dt",
]


def load_manifest():
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {}


def save_manifest(m):
    MANIFEST.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# Record the address, size, fingerprint and date of every file. The government reissues files under the
# same name, and the fingerprint shows when that has happened.
def download(url, dest):
    """Stream url to dest. Returns manifest metadata for the file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256()
    size = 0
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
        last_modified = r.headers.get("Last-Modified")
        while chunk := r.read(1 << 20):
            f.write(chunk)
            sha.update(chunk)
            size += len(chunk)
    return {
        "url": url,
        "bytes": size,
        "sha256": sha.hexdigest(),
        "last_modified": last_modified,
        "retrieved": datetime.date.today().isoformat(),
    }


def fetch_summary():
    manifest = load_manifest()
    out_dir = DATA / "raw" / "cost_report_summary"
    catalog_path = DATA / "raw" / "cms_catalog.json"
    download(CATALOG_URL, catalog_path)
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

    for ds in catalog["dataset"]:
        if ds.get("title", "").split(" : ")[0] != "Hospital Provider Cost Report":
            continue
        year = ds["temporal"].split("/")[0][:4] if isinstance(ds["temporal"], str) \
            else ds["temporal"][0]["startDate"][:4]
        urls = [
            d["downloadURL"] for d in ds.get("distribution", [])
            if (d.get("downloadURL") or "").endswith(".csv")
        ]
        if not urls:
            print(f"summary {year}: no CSV link in catalog, skipped")
            continue
        dest = out_dir / f"cost_report_summary_{year}.csv"
        meta = download(urls[0], dest)
        manifest[f"cost_report_summary/{year}"] = meta
        print(f"summary {year}: {meta['bytes']:,} bytes")
        save_manifest(manifest)


# Convert once to a compact columnar format, keeping codes as text because leading zeros carry meaning.
# Every later step then reads only the columns it needs.
def convert_hcris(year, zip_path):
    """Unzip one year and write rpt, nmrc and alpha Parquet files. Returns row counts."""
    out_dir = zip_path.parent
    tmp = out_dir / f"_tmp_{year}"
    if tmp.exists():
        shutil.rmtree(tmp)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)
    files = {p.name.lower(): p for p in tmp.rglob("*") if p.is_file()}
    rpt = next(p for n, p in files.items() if n.endswith("_rpt.csv"))
    nmrc = next(p for n, p in files.items() if n.endswith("_nmrc.csv"))
    alpha = next(p for n, p in files.items() if n.endswith("_alpha.csv"))

    cell_cols = "'rpt_rec_num':'VARCHAR','wksht_cd':'VARCHAR','line_num':'VARCHAR','clmn_num':'VARCHAR'"
    jobs = {
        "rpt": (rpt, f"header=false, all_varchar=true, names={RPT_COLS!r}"),
        "nmrc": (nmrc, f"header=false, columns={{{cell_cols},'itm_val_num':'DOUBLE'}}"),
        "alpha": (alpha, f"header=false, columns={{{cell_cols},'itm_txt':'VARCHAR'}}, "
                         "encoding='latin-1', quote='\"', escape='\"', null_padding=true"),
    }
    rows = {}
    con = duckdb.connect()
    for name, (src, opts) in jobs.items():
        out = out_dir / f"{name}_{year}.parquet"
        con.execute(
            f"""copy (select *, {year} as file_year from read_csv(?, {opts}))
                to '{out.as_posix()}' (format parquet, compression zstd)""",
            [src.as_posix()],
        )
        rows[f"rows_{name}"] = con.execute(
            f"select count(*) from '{out.as_posix()}'").fetchone()[0]
    con.close()
    shutil.rmtree(tmp)
    return rows


def fetch_hcris(first, last, download_files=True):
    manifest = load_manifest()
    out_dir = DATA / "raw" / "hcris"
    for year in range(first, last + 1):
        zip_path = out_dir / f"HOSP10FY{year}.ZIP"
        key = f"hcris_hosp10/{year}"
        if download_files:
            meta = download(HCRIS_URL.format(year=year), zip_path)
        else:
            meta = manifest[key]
        meta.update(convert_hcris(year, zip_path))
        manifest[key] = meta
        save_manifest(manifest)
        print(f"hcris {year}: {meta['bytes']:,} bytes, {meta['rows_rpt']:,} reports, "
              f"{meta['rows_nmrc']:,} numeric cells, {meta['rows_alpha']:,} text cells",
              flush=True)


def fetch_drg():
    """Medicare inpatient discharges by hospital and DRG, every year CMS publishes.

    Used to estimate a case mix index per hospital (see dbt int_case_mix).
    URLs come from the CMS catalog. Each year is converted to Parquet.
    """
    manifest = load_manifest()
    out_dir = DATA / "raw" / "drg"
    catalog_path = DATA / "raw" / "cms_catalog.json"
    download(CATALOG_URL, catalog_path)
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    for ds in catalog["dataset"]:
        if ds.get("title", "").split(" : ")[0] != "Medicare Inpatient Hospitals - by Provider and Service":
            continue
        tm = ds["temporal"]
        year = (tm[0]["startDate"] if isinstance(tm, list) else tm.split("/")[0])[:4]
        url = next((x["downloadURL"] for x in ds.get("distribution", [])
                    if (x.get("downloadURL") or "").lower().endswith(".csv")), None)
        if not url:
            print(f"drg {year}: no CSV in catalog, skipped")
            continue
        csv_path = out_dir / f"_drg_{year}.csv"
        meta = download(url, csv_path)
        text = csv_path.read_bytes().decode("cp1252", errors="replace")
        csv_path.write_text(text, encoding="utf-8", newline="")
        pq = out_dir / f"drg_{year}.parquet"
        con = duckdb.connect()
        con.execute(
            f"""copy (select *, {year} as data_year from read_csv(?, all_varchar=true, header=true))
                to '{pq.as_posix()}' (format parquet, compression zstd)""",
            [csv_path.as_posix()])
        meta["rows"] = con.execute(f"select count(*) from '{pq.as_posix()}'").fetchall()[0][0]
        con.close()
        csv_path.unlink()
        manifest[f"drg/{year}"] = meta
        save_manifest(manifest)
        print(f"drg {year}: {meta['rows']:,} hospital-DRG rows", flush=True)



def fetch_opps():
    """Medicare outpatient hospital services by hospital and APC, every year CMS publishes.

    Used for service-line volume that inpatient case mix misses: drug administration
    (APCs 5691-5694) and radiation therapy (5611-5627) services per hospital. Volumes,
    not dollars, so peers matched on them are not matched on the spending compared.
    """
    manifest = load_manifest()
    out_dir = DATA / "raw" / "opps"
    catalog_path = DATA / "raw" / "cms_catalog.json"
    download(CATALOG_URL, catalog_path)
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    for ds in catalog["dataset"]:
        if ds.get("title", "").split(" : ")[0] != "Medicare Outpatient Hospitals - by Provider and Service":
            continue
        tm = ds["temporal"]
        year = (tm[0]["startDate"] if isinstance(tm, list) else tm.split("/")[0])[:4]
        url = next((x["downloadURL"] for x in ds.get("distribution", [])
                    if (x.get("downloadURL") or "").lower().endswith(".csv")), None)
        if not url:
            print(f"opps {year}: no CSV in catalog, skipped")
            continue
        csv_path = out_dir / f"_opps_{year}.csv"
        meta = download(url, csv_path)
        text = csv_path.read_bytes().decode("cp1252", errors="replace")
        csv_path.write_text(text, encoding="utf-8", newline="")
        pq = out_dir / f"opps_{year}.parquet"
        con = duckdb.connect()
        con.execute(
            f"""copy (select *, {year} as data_year from read_csv(?, all_varchar=true, header=true))
                to '{pq.as_posix()}' (format parquet, compression zstd)""",
            [csv_path.as_posix()])
        meta["rows"] = con.execute(f"select count(*) from '{pq.as_posix()}'").fetchall()[0][0]
        con.close()
        csv_path.unlink()
        manifest[f"opps/{year}"] = meta
        save_manifest(manifest)
        print(f"opps {year}: {meta['rows']:,} hospital-APC rows", flush=True)


PROVIDER_FILES = {
    # catalog title -> fixed local name
    "Provider of Services File - Quality Improvement and Evaluation System": "pos_hospital.csv",
    "Hospital Change of Ownership": "hospital_chow.csv",
}


def fetch_provider():
    manifest = load_manifest()
    out_dir = DATA / "raw" / "provider"
    catalog_path = DATA / "raw" / "cms_catalog.json"
    download(CATALOG_URL, catalog_path)
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

    for title, local in PROVIDER_FILES.items():
        versions = [d for d in catalog["dataset"] if d.get("title", "").split(" : ")[0] == title]
        latest = max(versions, key=lambda d: d.get("title", ""))
        url = next(x["downloadURL"] for x in latest["distribution"]
                   if (x.get("downloadURL") or "").endswith(".csv"))
        original = out_dir / ("_original_" + local)
        meta = download(url, original)
        # The files are Windows-1252 with a few stray bytes; normalize once here.
        text = original.read_bytes().decode("cp1252", errors="replace")
        (out_dir / local).write_text(text, encoding="utf-8", newline="")
        original.unlink()
        meta["catalog_title"] = latest["title"]
        manifest[f"provider/{local}"] = meta
        save_manifest(manifest)
        print(f"provider {local}: {meta['bytes']:,} bytes from {latest['title']}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "summary":
        fetch_summary()
    elif len(sys.argv) == 4 and sys.argv[1] == "hcris":
        fetch_hcris(int(sys.argv[2]), int(sys.argv[3]))
    elif len(sys.argv) >= 2 and sys.argv[1] == "provider":
        fetch_provider()
    elif len(sys.argv) >= 2 and sys.argv[1] == "drg":
        fetch_drg()
    elif len(sys.argv) >= 2 and sys.argv[1] == "opps":
        fetch_opps()
    elif len(sys.argv) == 4 and sys.argv[1] == "convert":
        fetch_hcris(int(sys.argv[2]), int(sys.argv[3]), download_files=False)
    else:
        sys.exit(__doc__)
