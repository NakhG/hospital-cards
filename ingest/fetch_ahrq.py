"""Register AHRQ's Compendium of U.S. Health Systems (2023), downloaded by hand.

    python ingest/fetch_ahrq.py

ahrq.gov refuses scripted downloads (HTTP 403), so the files are downloaded in a
browser from https://www.ahrq.gov/chsp/data-resources/compendium-2023.html into
$HC_DATA_DIR/raw/ahrq/:

    chsp-compendium-2023-rev.csv       system file (one row per health system)
    chsp-hospital-linkage-2023.csv     hospital linkage file (one row per hospital, with CCN)

This script checks they are there, logs them in sources/manifest.json, and writes
UTF-8 copies (*.utf8.csv) with newline endings: AHRQ ships cp1252 text with
carriage-return line endings, which DuckDB misreads.
"""
import datetime
import hashlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, load_manifest, save_manifest  # noqa: E402

PAGE = "https://www.ahrq.gov/chsp/data-resources/compendium-2023.html"
FILES = {
    "ahrq/compendium_2023_systems": "chsp-compendium-2023-rev.csv",
    "ahrq/compendium_2023_hospital_linkage": "chsp-hospital-linkage-2023.csv",
}
CR, LF = chr(13), chr(10)


def main():
    folder = DATA / "raw" / "ahrq"
    missing = [n for n in FILES.values() if not (folder / n).exists()]
    if missing:
        raise SystemExit(f"Download these from {PAGE} into {folder}: {', '.join(missing)}")
    manifest = load_manifest()
    for key, name in FILES.items():
        body = (folder / name).read_bytes()
        manifest[key] = {"url": f"{PAGE} ({name}, downloaded by hand)", "bytes": len(body),
                         "sha256": hashlib.sha256(body).hexdigest(), "last_modified": None,
                         "retrieved": datetime.date.today().isoformat()}
        text = body.decode("cp1252").replace(CR + LF, LF).replace(CR, LF)
        (folder / name.replace(".csv", ".utf8.csv")).write_text(text, encoding="utf-8", newline=LF)
        print(name, len(body))
    save_manifest(manifest)


if __name__ == "__main__":
    main()
