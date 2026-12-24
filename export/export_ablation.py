"""Follow the dollar, second story: one outpatient atrial fibrillation ablation (CPT 93656), and how much of what Medicare
pays the hospital for it is the cost of the devices used.

    HC_DATA_DIR=<data folder> python -I export/export_ablation.py

Writes site/data/dollar/ablation.json.

Sources, all CMS:
- OPPS final rule Addendum P, "HCPCS Offsets", rule years 2023 to 2027 (raw/opps_rule/add2023, f2024 to f2027;
  ingest/fetch_opps_addenda.py). For each procedure code: the national payment rate and the device offset, the share of
  that rate CMS attributes to devices. CMS derives it from device costs on hospitals' claims two years before the rule
  year (the 2027 rule uses 2025 claims), so it is device cost as hospitals report it, after their cost-to-charge ratios.
- The CY2027 two-times file (raw/opps_rule/twotimes; CY2025 claims, January to September, preliminary): per code, the
  geometric mean cost CMS estimates from hospitals' claims and the claim count (TOT.FREQ column).
- OPPS final rule Addendum B, 2025 and 2027: the payment rate and the patient's copayment per code.
- Medicare outpatient spending by hospital and APC, 2016 to 2024 (raw/opps): traditional Medicare volume and allowed
  amounts for APC 5213, the payment group for ablation.

The device offset amount is the share times the APC payment rate, so it moves with CMS's general rate updates as well
as with device cost. The page therefore leads with the share, and ranks it by change in share points.

What the device offset is not: the price of one catheter. It is all device cost on the claim (ablation catheter, mapping
catheters, sheaths, intracardiac echo), so it moves with price and with how many devices a case uses.
"""
import csv
import json
import os
import pathlib
import re

import duckdb
import numpy as np
import openpyxl

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
RULE = DATA / "raw" / "opps_rule"
OUT = ROOT / "site" / "data" / "dollar" / "ablation.json"

FOCUS = "93656"                                # AF ablation with pulmonary vein isolation
PEERS = {"93653": "Ablation of supraventricular tachycardia", "93654": "Ablation of ventricular tachycardia"}
APC = "5213"
OFFSETS = {
    2023: RULE / "add2023" / "2023 NFRM Addendum P- HCPCS Offsets tab.11012022.txt",
    2024: RULE / "f2024" / "2024 NFRM Addendum P- HCPCS offset tab.11012023.txt",
    2025: RULE / "f2025" / "2025 NFRM Addendum P - HCPCS Offsets.11142024.txt",
    2026: RULE / "f2026" / "508 Version CY 2026 OPPS Addenda" / "2026 NFRM Addendum P - HCPCS Offsets.12.11.2025.csv",
    2027: RULE / "f2027" / "2027-fr-opps-addenda-updated-11-10-2026" / "2027 FR Addendum P.xlsx",
}
TWOTIMES = RULE / "twotimes" / "twotimes.txt"
ADDB_2025 = RULE / "f2025" / "2025 NFRM Addendum B.11122024.txt"
ADDB_2027 = RULE / "f2027" / "2027-fr-opps-addenda-updated-11-10-2026" / "2027 FR Addendum B.11.10.26.xlsx"
SRC = {
    "addp": ("CMS, OPPS final rule Addendum P (device offsets), rule years 2023 to 2027",
             "https://www.cms.gov/medicare/payment/prospective-payment-systems/hospital-outpatient/regulations-notices"),
    "twotimes": ("CMS, CY2027 two-times file (CY2025 claims, January to September)",
                 "https://www.cms.gov/files/document/cy-2027-opps-preliminary-ratesetting-data-two-times-file-january-september-2025-data.pdf"),
    "opps": ("CMS, Medicare outpatient hospitals by provider and service, 2016 to 2024",
             "https://data.cms.gov/provider-summary-by-type-of-service/medicare-outpatient-hospitals/medicare-outpatient-hospitals-by-provider-and-service"),
    "asc": ("ACC, highlights from the 2026 hospital outpatient final rule (ablation added to the ASC list)",
            "https://www.acc.org/latest-in-cardiology/articles/2025/12/04/11/10/highlights-from-the-2026-hospital-opps-final-rule"),
    "fda_pfa": ("ACC, FDA approves a pulsed field ablation system (January 2024)",
                "https://www.acc.org/latest-in-cardiology/articles/2024/01/31/17/59/fda-update-agency-approves-farapulse-pulsed-field-ablation-system"),
}


def num(s):
    try:
        return float(re.sub(r"[$,%\"\s]", "", str(s)))
    except ValueError:
        return None


# Each year's file has a different format and heading. They are read by column name into one shape, so a
# reordered column is harmless and a renamed one stops the run.
def offsets(year):
    """{hcpcs: dict(desc, apc, rate, pct, dev)} from one year's Addendum P offsets table."""
    p = OFFSETS[year]
    if p.suffix == ".xlsx":
        rows = openpyxl.load_workbook(p, read_only=True)[f"{year} FR HCPCS Offsets"].iter_rows(values_only=True)
    elif p.suffix == ".csv":
        rows = csv.reader(open(p, encoding="utf-8-sig", errors="replace"))
    else:
        rows = csv.reader(open(p, encoding="latin-1"), delimiter="\t")
    head, out = None, {}
    for r in rows:
        r = ["" if v is None else str(v).strip() for v in r]
        if r and r[0] == "HCPCS":
            head = r
            continue
        if not head or not r or not re.fullmatch(r"[0-9A-Z]{5}", r[0]):
            continue
        c = dict(zip(head, r))
        rate = num(next(v for k, v in c.items() if "Payment Rate" in k))
        pct = num(c["Device Offset Percentage"])
        dev = num(c["Device Offset Amount"])
        if rate is None or pct is None or dev is None:
            continue
        pct = pct / 100 if pct > 1 else pct                 # text files carry "47.46%", the 2027 workbook 0.4746
        out[r[0]] = dict(desc=c.get("Short Descriptor", ""), apc=c.get("APC", ""), rate=rate, pct=pct, dev=dev)
    if not out:
        raise SystemExit(f"no rows read from {p}")
    return out


def twotimes():
    """{hcpcs: (geometric mean cost, claim count)} from the CY2025 claims two-times file."""
    out = {}
    for line in open(TWOTIMES, encoding="utf-8"):
        m = re.match(r"\s*\*?([0-9A-Z]{5})\s+\S+\s+\S+\s+.*?\$([\d,.]+)\s+(\d+)\s+\d+\s+(\d+)\s*$", line)
        if m:
            out[m.group(1)] = (num(m.group(2)), int(m.group(4)))
    return out


def apc_twotimes():
    """{apc: (payment-group geometric mean cost, claim count)} from the APC header and TOTALS lines of the two-times file."""
    out, cur, cost = {}, None, None
    for line in open(TWOTIMES, encoding="utf-8"):
        m = re.match(r"\s+APC (\d{4})\S*\s+-", line)
        if m:
            cur, cost = m.group(1), None
            continue
        m = re.match(r"\s*GMEAN\s+COST \(TOTAL\) =\s*\$([\d,.]+)", line)
        if m and cur:
            cost = num(m.group(1))
            continue
        m = re.search(r"TOTALS:\s+(\d+)\s+(\d+)", line)
        if m and cur and cost:
            out[cur] = (cost, int(m.group(2)))
            cur = None
    return out


def rates_2025():
    """{hcpcs: (status indicator, payment rate)} from the 2025 final rule's Addendum B."""
    out = {}
    for c in csv.reader(open(ADDB_2025, encoding="latin-1"), delimiter="\t"):
        if len(c) > 7 and re.fullmatch(r"[0-9A-Z]{5}", c[0]) and num(c[6]):
            out[c[0]] = (c[3].strip(), num(c[6]), c[4].strip())
    return out


def copay_2027(code):
    for r in openpyxl.load_workbook(ADDB_2027, read_only=True).worksheets[0].iter_rows(values_only=True):
        if r and r[0] == code:
            return dict(rate=r[6], copay=r[10], note=r[12])
    raise SystemExit(f"{code} not in {ADDB_2027}")


def main():
    # Intent: show whether a higher payment stays with the hospital or passes through to the device.
    # Method: split each year's payment into device and everything else, using Medicare's own
    # percentages.
    years = sorted(OFFSETS)
    off = {y: offsets(y) for y in years}
    series = {}
    for code in [FOCUS, *PEERS]:
        series[code] = [dict(rule_year=y, claims_year=y - 2, rate=round(off[y][code]["rate"], 2),
                             device=round(off[y][code]["dev"], 2), pct=round(off[y][code]["pct"], 4),
                             other=round(off[y][code]["rate"] - off[y][code]["dev"], 2)) for y in years]
    f0, f1 = series[FOCUS][0], series[FOCUS][-1]
    peer_pts = {k: round(series[k][-1]["pct"] - series[k][0]["pct"], 4) for k in PEERS}

    # Mirror: change in device share, in points, across device-intensive codes that kept their payment group.
    a, b = off[years[0]], off[years[-1]]
    # Is this procedure unusual? Compare it with every similar device-heavy procedure that stayed in the
    # same payment group, so a reclassification isn't read as a change in cost.
    both = [k for k in a.keys() & b.keys() if b[k]["pct"] > 0.3 and b[k]["rate"] > 5000 and a[k]["dev"] > 1000 and a[k]["apc"] == b[k]["apc"]]
    pts = np.array([b[k]["pct"] - a[k]["pct"] for k in both])
    focus_pts = b[FOCUS]["pct"] - a[FOCUS]["pct"]

    # Lag: what hospitals' 2025 claims say an ablation cost, against what Medicare paid in 2025, beside every other
    # comprehensive outpatient procedure with at least 1,000 claims.
    # The rate is set per payment group (APC), so the like-for-like gap is the group's cost against the group's rate;
    # a single code's cost against the group rate also carries the code's place inside the group.
    tt, r25, at = twotimes(), rates_2025(), apc_twotimes()
    apc_rate = {v[2]: v[1] for v in r25.values() if v[0] == "J1" and v[2]}
    ratio = {k: at[k][0] / apc_rate[k] for k in at.keys() & apc_rate.keys() if at[k][1] >= 1000 and at[k][0] > 0}
    rv = np.array(list(ratio.values()))
    cp = copay_2027(FOCUS)

    # Traditional Medicare volume and spending in the ablation payment group, 2016 to 2024.
    trend = [dict(year=y, services=round(n), allowed=round(m), hospitals=h) for y, n, m, h in duckdb.sql(f"""
        select data_year, sum(CAPC_Srvcs::double), sum(CAPC_Srvcs::double * Avg_Mdcr_Alowd_Amt::double), count(distinct Rndrng_Prvdr_CCN)
        from read_parquet('{(DATA / 'raw' / 'opps' / 'opps_20*.parquet').as_posix()}') where APC_Cd = '{APC}' and data_year >= 2016
        group by 1 order by 1""").fetchall()]

    out = dict(
        code=FOCUS, label="Catheter ablation for atrial fibrillation, hospital outpatient", apc=APC,
        series=series, peers=PEERS, peer_pts=peer_pts,
        change=dict(rate=round(f1["rate"] - f0["rate"]), share_pts=round(focus_pts, 4),
                    # the rise split: the old share applied to the higher rate, and the share shift at the new rate
                    device=round(f1["device"] - f0["device"]),
                    from_rate=round(f0["pct"] * (f1["rate"] - f0["rate"])), from_share=round((f1["pct"] - f0["pct"]) * f1["rate"])),
        mirror=dict(codes=len(both), median_pts=round(float(np.median(pts)), 4), p90_pts=round(float(np.percentile(pts, 90)), 4),
                    focus_pts=round(focus_pts, 4), percentile=round(float((pts < focus_pts).mean()), 3)),
        lag=dict(cost_2025=round(at[APC][0]), paid_2025=round(apc_rate[APC]), ratio=round(ratio[APC], 3),
                 median_ratio=round(float(np.median(rv)), 3), percentile=round(float((rv < ratio[APC]).mean()), 3), groups=len(rv),
                 focus_cost_2025=round(tt[FOCUS][0]), focus_share=round(tt[FOCUS][1] / at[APC][1], 3),
                 claims_2025=round(tt[FOCUS][1] * 4 / 3), paid_2027=round(cp["rate"], 2),
                 cover_2027=round(cp["rate"] / at[APC][0] - 1, 3)),
        patient=dict(copay_cap=cp["copay"], medicare=round(cp["rate"] - cp["copay"], 2), note=cp["note"]),
        trend=trend,
        sources={k: dict(label=v[0], url=v[1]) for k, v in SRC.items()},
        as_of="December 2026")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for s in series[FOCUS]:
        print(f"  rule {s['rule_year']}: rate ${s['rate']:>9,.0f}  device ${s['device']:>9,.0f} ({s['pct']:.1%})  other ${s['other']:>9,.0f}")
    print("change", out["change"])
    print("mirror", out["mirror"])
    print("lag", out["lag"]); print("patient", out["patient"])
    print("trend", [(t["year"], t["services"], round(t["allowed"] / 1e6)) for t in trend])
    print("wrote", OUT)


if __name__ == "__main__":
    main()
