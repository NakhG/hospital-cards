"""Multi-drug table for Follow the dollar: the top Medicare Part B drugs that the 2027 340B payment cut reaches, with the
columns that differ from drug to drug.

    HC_DATA_DIR=<data folder> python -I probes/drug_table_probe.py

Per HCPCS code, top 30 by 2024 Part B spending among separately paid drugs (2027 OPPS Addendum B status K):
  spend_2024      Medicare Part B drug spending dashboard, 2024, all settings (raw/drugs/partb).
  office_share    share of that spending allowed in physician offices (Place_Of_Srvc O), national rows of the 2024
                  Physician & Other Practitioners by Geography and Service file (data.cms.gov API, cached in
                  raw/drugs/geo2024). Allowed amounts against dashboard spending, so approximate. The rest is mostly
                  hospital outpatient departments (also dialysis facilities and others).
  limit_growth    payment limit per billing unit, October 2026 file against January 2020, with the billing unit text
                  compared; set blank when the unit text differs. CPI-U over the same span: 30.2% (export_dollar.py).
  coins_2026q4    coinsurance percentage in the October 2026 file; under 20 means CMS found the drug's price rose
                  faster than inflation this quarter (Inflation Reduction Act Part B rebate).
  biosimilars     Q5xxx codes in the October 2026 file whose description names the same molecule.
Not shown per drug because it is the same for all: the 2027 cut for 340B-acquired drugs (ASP+6% to ASP-28%).
"""
import csv, json, os, pathlib, re, sys
import openpyxl

sys.stdout.reconfigure(encoding="utf-8")
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
D = DATA / "raw" / "drugs"
F26 = D / "asp_x" / "october-2026-medicare-part-b-payment-limit-files-final" / "section 508 version of October 2026 Medicare Part B Payment Limit File 091626.csv"
F20 = D / "asp_x" / "january-2020-asp-pricing-file" / "section 508 version of January 2020 ASP Pricing File updated 112420.csv"
ADDB = DATA / "raw" / "opps_rule" / "f2027" / "2027-fr-opps-addenda-updated-11-10-2026" / "2027 FR Addendum B.11.10.26.xlsx"
CPI = 0.302


def limits(path):
    out, head = {}, None
    for r in csv.reader(open(path, encoding="latin-1")):
        if r and r[0] == "HCPCS Code":
            head = r; continue
        if head and r and re.fullmatch(r"[0-9A-Z]{5}", r[0]):
            c = dict(zip(head, r))
            try: out[r[0]] = dict(desc=c["Short Description"], unit=c["HCPCS Code Dosage"].strip().upper(),
                                  limit=float(c["Payment Limit"]), coins=float(c.get("Co-insurance Percentage") or 20))
            except ValueError: pass
    return out


si = {str(r[0]): r[3] for r in openpyxl.load_workbook(ADDB, read_only=True).worksheets[0].iter_rows(values_only=True) if r and r[0]}
spend = {}
for r in csv.DictReader(open(D / "partb" / "partb_spending_2024.csv", encoding="utf-8")):
    try: spend[r["HCPCS_Cd"]] = (float(r["Tot_Spndng_2024"]), r["Brnd_Name"].rstrip("*"), r["Gnrc_Name"].rstrip("*"))
    except ValueError: pass
GEO = D / "geo2024"; GEO.mkdir(exist_ok=True)
GEO_API = "https://data.cms.gov/data-api/v1/dataset/6fea9d79-0129-4e4c-b1b8-23cd86a4f435/data"


def office_allowed(code):
    f = GEO / f"{code}.json"
    if not f.exists():
        import urllib.parse, urllib.request
        q = urllib.parse.urlencode({"filter[HCPCS_Cd]": code, "filter[Rndrng_Prvdr_Geo_Lvl]": "National"})
        with urllib.request.urlopen(f"{GEO_API}?{q}", timeout=120) as r: f.write_bytes(r.read())
    rows = json.loads(f.read_text(encoding="utf-8"))
    return sum(float(r["Tot_Srvcs"]) * float(r["Avg_Mdcr_Alowd_Amt"]) for r in rows if r["Place_Of_Srvc"] == "O")


l26, l20 = limits(F26), limits(F20)
q5 = {k: v["desc"].lower() for k, v in l26.items() if k.startswith("Q5")}

rows = sorted(((s, h, b, g) for h, (s, b, g) in spend.items() if si.get(h) == "K"), reverse=True)[:30]
print(f"{'code':6} {'brand':20} {'$B 2024':>8} {'office':>7} {'limit chg':>9} {'coins':>6}  biosimilars")
out = []
for s, h, b, g in rows:
    a, z = l26.get(h), l20.get(h)
    growth = (a["limit"] / z["limit"] - 1) if a and z and a["unit"] == z["unit"] else None
    stem = re.split(r"[-/ ,(]", g.lower())[0][:8]
    bios = sorted(k for k, d in q5.items() if stem and stem in d)
    row = dict(code=h, brand=b, generic=g, spend=round(s), office_share=round(office_allowed(h) / s, 3),
               limit_growth=None if growth is None else round(growth, 3), unit_2026=a["unit"] if a else None,
               unit_2020=z["unit"] if z else None, coins=a["coins"] if a else None, biosimilars=bios)
    out.append(row)
    print(f"{h:6} {b[:20]:20} {s / 1e9:8.2f} {row['office_share']:7.0%} {('' if growth is None else f'{growth:+.0%}'):>9} {row['coins'] if a else '':>6}  {','.join(bios)}"
          + ("" if growth is not None or not (a and z) else f"  [unit {z['unit']} -> {a['unit']}]"))
pathlib.Path(DATA / "derived").mkdir(exist_ok=True)
json.dump(out, open(DATA / "derived" / "drug_table_probe.json", "w"), indent=1)
print(f"\nCPI-U Jan 2020 to Oct 2026 file span: +{CPI:.0%}. Coinsurance under 20 = IRA inflation rebate this quarter.")
