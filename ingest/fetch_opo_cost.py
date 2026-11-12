"""Download the cost reports of independent organ procurement organizations.

    python ingest/fetch_opo_cost.py

CMS publishes form CMS-216-94 as an HCRIS dataset ("OPO94"), cost reporting
periods beginning on or after 1 October 2018, in one all-years zip of rpt, nmrc
and alpha CSV files. Saved and extracted to $HC_DATA_DIR/raw/opo_cost/ and logged
in sources/manifest.json. The form instructions (Provider Reimbursement Manual
Part II, chapter 33) are saved alongside in manual/.
"""
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

DATA_URL = "https://downloads.cms.gov/Files/hcris/OPO94-ALL-YEARS.zip"
MANUAL_URL = "https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/p152_33zip.zip"


def main():
    out = DATA / "raw" / "opo_cost"
    manifest = load_manifest()
    z = out / "OPO94-ALL-YEARS.zip"
    manifest["opo_cost/opo94_all_years"] = download(DATA_URL, z)
    with zipfile.ZipFile(z) as f:
        f.extractall(out)
    m = out / "manual" / "p152_33.zip"
    manifest["opo_cost/prm2_chapter33"] = download(MANUAL_URL, m)
    with zipfile.ZipFile(m) as f:
        f.extractall(m.parent)
    save_manifest(manifest)
    print(sorted(p.name for p in out.glob("OPO94_*_rpt.csv")))


if __name__ == "__main__":
    main()
