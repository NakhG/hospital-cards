"""Read each insurer's Medicare Advantage membership, as first reported, out of its earnings release exhibits
(downloaded by ingest/fetch_sec_earnings.py) and write dbt/seeds/insurer_reported_ma.csv.

    python ingest/parse_sec_ma_membership.py

One row per company and quarter-end: the figure from the release for that quarter (not a later recast), with the
filing date and SEC accession number so every number can be traced. Each company formats its table differently,
so each has its own pattern; a release the pattern misses is listed, not guessed.
"""
import csv
import html
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch import DATA  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
NUM = r"([\d,]+\.\d)"


def text(path):
    t = path.read_text(encoding="utf-8", errors="replace")
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"\.{3,}", " ", t)  # dot leaders
    return re.sub(r"[\s\xa0​]+", " ", t)


def hum(t):
    """Humana 'Membership Detail' table, in thousands: individual plus group MA, first column = quarter-end."""
    m = re.search(r"Membership Detail.{0,400}?((?:March|June|September|December) 3\d, (20\d\d)).{0,300}?"
                  r"(?:Retail )?Individual Medicare Advantage\*? " + NUM +
                  r".{0,120}?Group Medicare Advantage(?: \([A-Z]\))? " + NUM, t)
    if not m:
        return None
    return round(1000 * (float(m.group(3).replace(",", "")) + float(m.group(4).replace(",", ""))))


def quarter_end(filing_date):
    """The last quarter-end before the release: the quarter the release reports."""
    y, m = int(filing_date[:4]), int(filing_date[5:7])
    q = (m - 1) // 3
    return f"{y - 1}-12-31" if q == 0 else f"{y}-{['03-31', '06-30', '09-30'][q - 1]}"


def num(s):
    return int(s.replace(",", ""))


def unh(t):
    """UnitedHealthcare customer profile, people served in thousands; first column = quarter-end."""
    m = re.search(r"People Served (?:March|June|September|December) 3\d, 20\d\d.{0,600}?Medicare Advantage ([\d,]+) ", t)
    return 1000 * num(m.group(1)) if m else None


def cvs(t):
    """CVS Health Care Benefits medical membership, thousands; first column = quarter-end, insured."""
    m = re.search(r"Medical membership:.{0,300}?Medicare Advantage ([\d,]+) ", t)
    return 1000 * num(m.group(1)) if m else None


def elv(t):
    """Elevance medical membership table, thousands; first column = quarter-end."""
    m = re.search(r"Medicare Advantage ([\d,]+) ([\d,]+) ([\d,]+) \(?-?[\d.]+ ?\)? ?%", t)
    return 1000 * num(m.group(1)) if m else None


def cnc(t):
    """Centene at-risk membership by line of business, members; 'Medicare' (MA incl. its Medicare-Medicaid plans)."""
    m = re.search(r"Medicare(?: \(\d\))* ([\d,]{6,}) [\d,]{6,} (?:Medicare PDP|Medicare Prescription Drug Plan|Medicare Part D)", t)
    return num(m.group(1)) if m else None


def moh(t):
    """Molina ending membership by segment, members; 'Medicare' includes its Medicare-Medicaid plans."""
    m = re.search(r"Ending Membership by Segment: .{0,60}?Medicare ([\d,]{6,}) ", t)
    return num(m.group(1)) if m else None


PARSERS = {"HUM": hum, "UNH": unh, "CVS": cvs, "ELV": elv, "CNC": cnc, "MOH": moh}


def main():
    rows, missed = [], []
    for ticker, parse in PARSERS.items():
        d = DATA / "raw" / "sec_earnings" / ticker
        found = {}
        for f in sorted(d.glob("*.htm")):
            n = parse(text(f))
            filing_date, accession = f.name.split("_")[:2]
            end = quarter_end(filing_date)
            if n and end not in found:
                found[end] = (filing_date, accession, n)
        dates = {f.name.split("_")[1] for f in d.glob("*.htm")}
        missed += [f"{ticker} {a}" for a in sorted(dates - {v[1] for v in found.values()})]
        for end, (fd, acc, n) in sorted(found.items()):
            rows.append({"ticker": ticker, "period_end": end, "filing_date": fd, "accession": acc, "ma_members": n})
    out = REPO / "dbt" / "seeds" / "insurer_reported_ma.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} company-quarters written to {out.name}; releases with no match: {', '.join(missed) or 'none'}")


if __name__ == "__main__":
    main()
