"""Sources for the joint replacement story: where Medicare's knee and hip replacements happen, and what each setting is paid.

    python ingest/fetch_joint_sources.py

-> $HC_DATA_DIR/raw/joint/
  ppas_{year}.json  Medicare Physician & Other Practitioners by Provider and Service, every row for CPT 27447 (total knee)
                    and 27130 (total hip), 2016 to 2024. Two kinds of rows: surgeons (Place_Of_Srvc F = any facility),
                    whose national total counts every traditional Medicare replacement in every setting; and ambulatory
                    surgery centers (Rndrng_Prvdr_Type "Ambulatory Surgical Center"), whose facility claims are billed
                    to Medicare like a physician's and so are absent from the hospital files. Rows under 11 are suppressed.
  ipps_t5_2027.zip  FY2027 IPPS final rule Table 5 (MS-DRG relative weights).
  ipps_t1_2027.zip  FY2027 IPPS final rule Tables 1A-1E (standardized amounts).
  asc_2027.zip      CY2027 ASC final rule Addendum AA (ASC payment rates).
Each file is logged in the download manifest with URL, date and hash.
"""
import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

OUT = DATA / "raw" / "joint"
CODES = ("27447", "27130")
PPAS = {  # data.cms.gov dataset ids, Medicare Physician & Other Practitioners - by Provider and Service
    2016: "7918e22a-fbfb-4a07-9f59-f8aab2b757d4", 2017: "85bf3c9c-2244-490d-ad7d-c34e4c28f8ea",
    2018: "fb6d9fe8-38c1-4d24-83d4-0b7b291000b2", 2019: "867b8ac7-ccb7-4cc9-873d-b24340d89e32",
    2020: "c957b49e-1323-49e7-8678-c09da387551d", 2021: "31dc2c47-f297-4948-bfb4-075e1bec3a02",
    2022: "e650987d-01b7-4f09-b75e-b0b075afbf98", 2023: "0e9f2f2b-7bf9-451a-912c-e02e654dd725",
    2024: "92396110-2aed-4d63-a6a2-5d6207d46a29",
}
FILES = {
    "ipps_t5_2027.zip": "https://www.cms.gov/files/zip/fy2027-ipps-fr-table-5.zip",
    "ipps_t1_2027.zip": "https://www.cms.gov/files/zip/fy2027-ipps-fr-table-1a-1e.zip",
    "asc_2027.zip": "https://www.cms.gov/files/zip/2027-fr-addendum-aa-bb-dd1-dd2-ee-ff-updated-11-10-2026.zip",
}
KEEP = ("Rndrng_NPI", "Rndrng_Prvdr_Type", "Rndrng_Prvdr_State_Abrvtn", "HCPCS_Cd", "Place_Of_Srvc", "Tot_Benes", "Tot_Srvcs",
        "Avg_Mdcr_Alowd_Amt", "Avg_Mdcr_Pymt_Amt")


def rows(dataset, code):
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"filter[HCPCS_Cd]": code, "size": 5000, "offset": offset})
        with urllib.request.urlopen(f"https://data.cms.gov/data-api/v1/dataset/{dataset}/data?{q}", timeout=120) as r:
            page = json.load(r)
        out += [{k: p.get(k) for k in KEEP} for p in page]
        if len(page) < 5000:
            return out
        offset += 5000
        time.sleep(0.5)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    m = load_manifest()
    for y, ds in PPAS.items():
        dest = OUT / f"ppas_{y}.json"
        if not dest.exists():
            data = [r for c in CODES for r in rows(ds, c)]
            dest.write_text(json.dumps(data), encoding="utf-8")
            m[f"joint/ppas_{y}"] = {"url": f"https://data.cms.gov/data-api/v1/dataset/{ds}/data?filter[HCPCS_Cd]=27447|27130",
                                    "retrieved": time.strftime("%Y-%m-%d"), "rows": len(data)}
        print(y, dest.name, len(json.loads(dest.read_text(encoding="utf-8"))), "rows")
    for name, url in FILES.items():
        dest = OUT / name
        if not dest.exists():
            m[f"joint/{name}"] = download(url, dest)
        with zipfile.ZipFile(dest) as z:
            z.extractall(OUT / dest.stem)
        print(name, [p.name for p in (OUT / dest.stem).rglob("*")][:8])
    save_manifest(m)


if __name__ == "__main__":
    main()
