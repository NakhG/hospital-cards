"""Download CMS Monthly Enrollment by Plan files (Medicare Advantage and Part D enrollment by contract and plan,
with each contract's parent organization), one zip per month.

    python ingest/fetch_ma_enrollment.py [first_year]

-> $HC_DATA_DIR/raw/ma_enrollment/YYYY-MM.zip, with the CSV extracted to raw/ma_enrollment/csv/YYYY-MM.csv

File names vary by year. From August 2023 on, each month has a page under
cms.gov/data-research/.../monthly-enrollment-plan/monthly-enrollment-plan-YYYY-MM that links the zip; earlier
files sit at /files/zip/monthly-enrollment-plan-<month>-<year>.zip. Both are tried. Files already on disk are kept.
CMS posts each month's file around the 15th.
"""
import datetime
import pathlib
import re
import sys
import urllib.request
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

PAGE = ("https://www.cms.gov/data-research/statistics-trends-and-reports/"
        "medicare-advantagepart-d-contract-and-enrollment-data/monthly-enrollment-plan/monthly-enrollment-plan-{ym}")
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
UA = {"User-Agent": "Mozilla/5.0"}


def zip_link(y, mo):
    """The month's zip URL, from its page if it has one, else the older file-name pattern."""
    for slug in (f"{y}-{mo:02d}", f"{MONTHS[mo - 1]}-{y}"):
        try:
            html = urllib.request.urlopen(urllib.request.Request(PAGE.format(ym=slug), headers=UA), timeout=60).read()
        except Exception:
            continue
        m = re.search(rb'href="(/files/zip/[^"]+\.zip)"', html)
        if m:
            return "https://www.cms.gov" + m.group(1).decode()
    return f"https://www.cms.gov/files/zip/monthly-enrollment-plan-{MONTHS[mo - 1]}-{y}.zip"


def main(first=2018):
    out = DATA / "raw" / "ma_enrollment"
    out.mkdir(parents=True, exist_ok=True)
    m = load_manifest()
    today = datetime.date.today()
    got, missing = 0, []
    for y in range(first, today.year + 1):
        for mo in range(1, 13):
            if (y, mo) > (today.year, today.month):
                break
            dest = out / f"{y}-{mo:02d}.zip"
            if dest.exists() and dest.stat().st_size > 0:
                got += 1
                continue
            url = zip_link(y, mo)
            try:
                m[f"ma_enrollment/{y}-{mo:02d}"] = download(url, dest)
                got += 1
            except Exception as e:
                if dest.exists():
                    dest.unlink()
                missing.append(f"{y}-{mo:02d}")
                print(f"missing {y}-{mo:02d}: {e}")
    save_manifest(m)
    csv_dir = out / "csv"
    csv_dir.mkdir(exist_ok=True)
    for z in sorted(out.glob("*.zip")):
        dest = csv_dir / f"{z.stem}.csv"
        if dest.exists():
            continue
        with zipfile.ZipFile(z) as zf:
            name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            raw = zf.read(name)
        # some months are UTF-8, some Windows-1252; store all as UTF-8
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        dest.write_text(text, encoding="utf-8", newline="")
    print(f"{got} months on disk; missing: {', '.join(missing) or 'none'}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2018)
