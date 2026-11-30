"""Download CMS's hospital-level impact file for the CY2027 OPPS final rule.

    python ingest/fetch_opps_impact.py

CMS-1850-FC (published 6 November 2026), "2027 FR OPPS Facility Specific Impacts":
one row per hospital with estimated CY2026 and CY2027 Medicare outpatient (OPPS)
payments, program and beneficiary, under the final rule. Saved and extracted to
$HC_DATA_DIR/raw/opps_impact/, logged in sources/manifest.json, and the workbook
written to opps_impact_2027.csv (UTF-8) for dbt. The file layout (PDF) is in the zip.
"""
import csv
import pathlib
import sys
import zipfile

import openpyxl

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

URL = "https://www.cms.gov/files/zip/2027-fr-opps-facility-specific-impacts.zip"


def main():
    out = DATA / "raw" / "opps_impact"
    manifest = load_manifest()
    z = out / "2027" / "2027-fr-opps-facility-specific-impacts.zip"
    manifest["opps_impact/2027_final"] = download(URL, z)
    save_manifest(manifest)
    unz = out / "2027_unzipped"
    with zipfile.ZipFile(z) as f:
        f.extractall(unz)
    book = next(p for p in unz.glob("*.xlsx") if "Impact File" in p.name)
    ws = openpyxl.load_workbook(book, read_only=True, data_only=True).worksheets[0]
    with open(out / "opps_impact_2027.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        n = 0
        for row in ws.iter_rows(values_only=True):
            w.writerow(row)
            n += 1
    print(f"{book.name}: {n - 1} hospitals")


if __name__ == "__main__":
    main()
