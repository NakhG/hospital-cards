"""Download HRSA's 340B covered entity daily export.

    python ingest/fetch_340b.py

The OPAIS reports page (https://340bopais.hrsa.gov/Reports) is a Blazor Server
app: the export is produced by a button, with no static URL and no form postback
to replay. This script drives a headless Chromium (Playwright) to click
"Covered Entity Daily Export (JSON)". HRSA serves a zip holding
OPA_CE_DAILY_PUBLIC.JSON; it is saved to $HC_DATA_DIR/raw/340b/ and extracted
there as covered_entities.json, and logged in sources/manifest.json.

Setup, once: pip install playwright && python -m playwright install chromium
"""
import datetime
import hashlib
import pathlib
import sys
import zipfile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, load_manifest, save_manifest  # noqa: E402

URL = "https://340bopais.hrsa.gov/Reports"
LINK = "Covered Entity Daily Export (JSON)"


def main():
    out = DATA / "raw" / "340b" / "covered_entities.zip"
    js = out.with_suffix(".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto(URL, wait_until="networkidle", timeout=120000)
        page.wait_for_timeout(3000)
        with page.expect_download(timeout=600000) as info:
            page.get_by_text(LINK, exact=True).click()
        dl = info.value
        dl.save_as(out)
        browser.close()
    data = out.read_bytes()
    manifest = load_manifest()
    manifest["340b/covered_entities"] = {
        "url": f"{URL} ({LINK} button)",
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "last_modified": None,
        "retrieved": datetime.date.today().isoformat(),
    }
    save_manifest(manifest)
    with zipfile.ZipFile(out) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".json")]
        if len(names) != 1:
            raise SystemExit(f"expected one JSON file in the export, found {z.namelist()}")
        js.write_bytes(z.read(names[0]))
    print(f"{out}: {len(data) / 1e6:.1f} MB; {js}: {js.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
