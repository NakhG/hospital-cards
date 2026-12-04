"""Thesis T11: who the essential-medicines buffer-stock payment reaches.

    HC_DATA_DIR=<data folder> python probes/buffer_stock_probe.py

CMS pays IPPS hospitals with 100 beds or fewer that are not part of a chain for the IPPS share of keeping a six-month
stock of 86 essential medicines (cost reporting periods beginning on or after 1 October 2024). Eligible here: in the
benchmark (general acute IPPS hospitals, latest full-year report), beds <= 100, no home office on the cost report;
stricter: also not in an AHRQ system. Least inventory: lowest quarter of days of the hospital's own supply and drug
spend (the Inputs page basis, computed for every hospital that reports inventory, benchmarked or not). Medicare share: Medicare days over total days on the same report.
"""
import os, json, pathlib
import duckdb, numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
t = json.loads((ROOT / "site" / "data" / "squeeze" / "hospitals.json").read_text(encoding="utf-8"))
H = [dict(zip(t["columns"], r)) for r in t["rows"]]
md = {(c, y): (m / d if d and m is not None else None, dr, ip / g if g and ip is not None else None)
      for c, y, m, d, dr, ip, g in con.sql("select ccn, file_year, medicare_days, patient_days, drug_cost, inpatient_revenue, gross_patient_revenue from fct_hospital_year").fetchall()}
for h in H:
    sd = (h["s"] or 0) + (h["d"] or 0)          # own supplies and drugs spend; matches invd / (1 + gap) where both exist
    h["own_days"] = h["inv"] / sd * 365 if h["inv"] and sd > 0 else None
    h["mcr"], h["drug"], h["ipsh"] = md.get((h["ccn"], h["year"]), (None, None, None))
    h["ipps"] = h["mcr"] * h["ipsh"] if h["mcr"] is not None and h["ipsh"] is not None else None   # Medicare inpatient share of charges
    h["elig"] = (h["beds"] or 999) <= 100 and not h["sys"]
    h["strict"] = h["elig"] and not h["asys"]
print(f"benchmarked general acute IPPS hospitals: {len(H):,}")
small = [h for h in H if (h["beds"] or 999) <= 100]
print(f"100 beds or fewer: {len(small):,}; of those with no home office (eligible): {sum(h['elig'] for h in small):,}; "
      f"also not in an AHRQ system: {sum(h['strict'] for h in small):,}")
print(f"eligible share of all: {np.mean([h['elig'] for h in H]):.1%}")
inv = [h for h in H if h["own_days"] and 0 < h["own_days"] <= 365]
q1 = np.percentile([h["own_days"] for h in inv], 25)
lean = [h for h in inv if h["own_days"] <= q1]
print(f"\nwith inventory days: {len(inv):,}; lowest quarter at or below {q1:.1f} days: {len(lean)}")
print(f"  eligible among the lowest quarter: {sum(h['elig'] for h in lean)} ({np.mean([h['elig'] for h in lean]):.1%}); strict {sum(h['strict'] for h in lean)}")
print(f"  of the lowest quarter, system (home office) {np.mean([bool(h['sys']) for h in lean]):.1%}; over 100 beds {np.mean([(h['beds'] or 0) > 100 for h in lean]):.1%}")
e = [h for h in inv if h["elig"]]
print(f"  eligible hospitals with inventory days: {len(e)}; median days {np.median([h['own_days'] for h in e]):.1f} vs all {np.median([h['own_days'] for h in inv]):.1f}; "
      f"in lowest quarter {np.mean([h['own_days'] <= q1 for h in e]):.1%}")
for lab, g in (("eligible", [h for h in H if h["elig"]]), ("all", H), ("lowest-inventory quarter", lean)):
    m = [h["mcr"] for h in g if h["mcr"] is not None]
    print(f"Medicare share of days, {lab}: median {np.median(m):.1%}, middle half {np.percentile(m, 25):.1%} to {np.percentile(m, 75):.1%} (n {len(m)})")
for lab, g in (("eligible", [h for h in H if h["elig"]]), ("all", H)):
    m = [h["ipps"] for h in g if h["ipps"] is not None]
    print(f"Medicare inpatient share of charges (days share x inpatient charge share), {lab}: median {np.median(m):.1%}, middle half {np.percentile(m, 25):.1%} to {np.percentile(m, 75):.1%} (n {len(m)})")
for lab, g in (("100 beds or fewer, home office", [h for h in H if (h["beds"] or 999) <= 100 and h["sys"]]), ("eligible", [h for h in H if h["elig"]]), ("over 100 beds", [h for h in H if (h["beds"] or 0) > 100])):
    v = [h["own_days"] for h in g if h["own_days"] and h["own_days"] <= 365]
    print(f"inventory days, {lab}: median {np.median(v):.1f} (n {len(v)})")
print("report years:", sorted({h["year"] for h in H}))
dr = [h["drug"] for h in H if h["elig"] and h["drug"]]
print(f"eligible hospitals' drug cost: median ${np.median(dr) / 1e6:.2f}M a year")
print("eligible by state, top 8:", sorted(((s, sum(1 for h in H if h['elig'] and h['state'] == s)) for s in {h['state'] for h in H}), key=lambda x: -x[1])[:8])
print("eligible rural share:", f"{np.mean([bool(h['rural']) for h in H if h['elig']]):.1%}")
cah = con.sql("select count(*) from fct_supply_spend where facility_type = 'CAH' and file_year = 2024 and not is_partial_year").fetchall()[0][0]
print(f"critical access hospitals (outside IPPS, not covered), 2024 reports: {cah:,}")
