"""Organ procurement organizations: performance tiers, service areas, cost reports.

    python ingest/fetch_opo.py

Sources
  CMS OPO Annual Public Aggregated Performance Report (QCOR), an Excel workbook
  with each OPO's tier and rate categories by assessment year and the "CMS DSA
  County List" assigning every county to one OPO's donation service area.
  CMS OPO cost reports (form CMS-216-94), all years in one HCRIS zip.

Writes to HC_DATA_DIR/raw/opo/:
  opo_tiers.csv           one row per OPO: code, name, tier by data year, 2023 rates
  opo_dsa_counties.csv    one row per county: state, county, OPO code
  opo94_{rpt,nmrc,alpha}.parquet  cost report tables, all years
and logs each download in sources/manifest.json.
"""
import csv
import json
import shutil
import sys
import zipfile

import duckdb
import openpyxl

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

OUT = DATA / "raw" / "opo"
QCOR = "https://qcor.cms.gov/documents/Public%202024%20&%202025%20OPO%20Report%20-%20July%202025.xlsx"
COSTS = "https://downloads.cms.gov/Files/hcris/OPO94-ALL-YEARS.zip"
PROVIDERS = "https://downloads.cms.gov/Files/hcris/OPO94-REPORTS.zip"
TIER_YEARS = [2019, 2020, 2021, 2022, 2023]     # data years; the report labels them assessments 2021 to 2025


def parse_workbook(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    tiers = {}
    for row in wb["Summary"].iter_rows(min_row=13, values_only=True):
        if not row[1] or not str(row[1]).strip().isalpha():
            continue
        code = str(row[1]).strip().upper()
        tiers[code] = {"opo_code": code, "opo_name": str(row[0]).strip(),
                       **{f"tier_{y}": row[2 + k] for k, y in enumerate(TIER_YEARS)}}

    # 2025 assessment (data year 2023): donation rate in column 3, transplant rate in column 8.
    for row in wb["2025 Assessment"].iter_rows(min_row=40, values_only=True):
        code = str(row[1] or "").strip().upper()
        if code in tiers:
            tiers[code]["donation_rate_2023"] = row[2]
            tiers[code]["transplant_rate_2023"] = row[7]

    counties = []
    for row in wb["CMS DSA County List"].iter_rows(min_row=6, values_only=True):
        if row[0] and row[1] and row[2]:
            counties.append({"state": str(row[0]).strip(), "county": str(row[1]).strip(),
                             "opo_code": str(row[2]).strip().upper()})
    return list(tiers.values()), counties


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()

    xlsx = OUT / "opo_performance_2024_2025.xlsx"
    manifest["opo/performance_report"] = download(QCOR, xlsx)
    tiers, counties = parse_workbook(xlsx)
    write_csv(OUT / "opo_tiers.csv", tiers)
    write_csv(OUT / "opo_dsa_counties.csv", counties)
    print(f"opo: {len(tiers)} OPOs with tiers, {len(counties):,} counties assigned")

    for key, url in (("opo/cost_reports", COSTS), ("opo/cost_report_providers", PROVIDERS)):
        z = OUT / url.rsplit("/", 1)[1]
        manifest[key] = download(url, z)
        tmp = OUT / "_tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(tmp)
        con = duckdb.connect()
        for part, opts in (("rpt", "all_varchar=true"),
                           ("nmrc", "columns={'rpt_rec_num':'VARCHAR','wksht_cd':'VARCHAR','line_num':'VARCHAR','clmn_num':'VARCHAR','itm_val_num':'DOUBLE'}"),
                           ("alpha", "columns={'rpt_rec_num':'VARCHAR','wksht_cd':'VARCHAR','line_num':'VARCHAR','clmn_num':'VARCHAR','itm_txt':'VARCHAR'}, encoding='latin-1'")):
            files = sorted(tmp.glob(f"OPO94_*_{part}.csv"))
            if not files:
                continue
            con.execute(f"""copy (select *, cast(regexp_extract(filename, 'OPO94_(\\d{{4}})_', 1) as integer) as file_year
                             from read_csv({[f.as_posix() for f in files]!r}, header=false, filename=true, {opts}))
                             to '{(OUT / f"opo94_{part}.parquet").as_posix()}' (format parquet, compression zstd)""")
        info = tmp / "OPO94_PRVDR_ID_INFO.CSV"
        if info.exists():
            shutil.copy(info, OUT / "opo94_providers.csv")
        con.close()
        shutil.rmtree(tmp, ignore_errors=True)
    save_manifest(manifest)
    print("opo: cost reports converted")


if __name__ == "__main__":
    main()
