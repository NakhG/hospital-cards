"""Download CMS's OPPS final rule addenda for CY2024 to CY2026 (the zip holding Addendum B rates and Addendum P
device offsets) and unpack them next to the CY2027 set already in raw/opps_rule/f2027/.

    python ingest/fetch_opps_addenda.py

-> $HC_DATA_DIR/raw/opps_rule/f{year}/ ; each zip is logged in the download manifest with URL, date and hash.
"""
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

YEARS = (2024, 2025, 2026)
URL = "https://www.cms.gov/files/zip/{y}-nfrm-opps-addenda.zip"


def main():
    m = load_manifest()
    for y in YEARS:
        dest = DATA / "raw" / "opps_rule" / f"addenda{y}.zip"
        if dest.exists() and dest.stat().st_size > 0:
            print(f"kept {dest.name}")
        else:
            m[f"opps_rule/addenda{y}"] = download(URL.format(y=y), dest)
        out = DATA / "raw" / "opps_rule" / f"f{y}"
        with zipfile.ZipFile(dest) as z:
            z.extractall(out)
        print(f"{y}: {len(list(out.rglob('*')))} files in {out}")
    save_manifest(m)


if __name__ == "__main__":
    main()
