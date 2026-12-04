"""Download the rule texts and rate-setting files behind the bundles memo (probes/bundle_implant_probe.py).

    python ingest/fetch_bundles.py

- CJR final rule (80 FR 73273, 24 November 2015), plain text from the Federal Register: Table 4 lists the 67 MSAs.
  -> $HC_DATA_DIR/raw/cjr/fr2015.txt
- CMS's CY2027 OPPS two-times file (CY2025 claims, January to September), PDF, with its text extracted:
  HCPCS frequencies and geometric mean costs by APC. -> $HC_DATA_DIR/raw/opps_rule/twotimes/twotimes.{pdf,txt}
Downloaded by hand, from CMS's TEAM page (cms.gov/priorities/innovation/innovation-models/team-model), into
$HC_DATA_DIR/raw/team/: team-participants.xlsx (participant list) and team-py1-prlim-target-prices.xlsx.
The CY2027 OPPS final rule addenda (Addendum P, device offsets) sit in raw/opps_rule/f2027/.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA, download, load_manifest, save_manifest  # noqa: E402

CJR = "https://www.federalregister.gov/documents/full_text/text/2015/11/24/2015-29438.txt"
TWO = "https://www.cms.gov/files/document/cy-2027-opps-preliminary-ratesetting-data-two-times-file-january-september-2025-data.pdf"


def main():
    m = load_manifest()
    cjr = DATA / "raw" / "cjr" / "fr2015.txt"
    pdf = DATA / "raw" / "opps_rule" / "twotimes" / "twotimes.pdf"
    # the Federal Register throttles repeat requests (HTTP 429), so files already on disk are kept
    for key, url, dest in (("cjr/fr2015", CJR, cjr), ("opps_rule/twotimes_cy2027", TWO, pdf)):
        if dest.exists() and dest.stat().st_size > 0:
            print(f"kept {dest.name}")
        else:
            m[key] = download(url, dest)
    save_manifest(m)
    import pypdf
    text = "\n".join(p.extract_text() for p in pypdf.PdfReader(pdf).pages)
    pdf.with_suffix(".txt").write_text(text, encoding="utf-8")
    print(f"CJR rule and two-times file saved; {len(text):,} characters of two-times text")


if __name__ == "__main__":
    main()
