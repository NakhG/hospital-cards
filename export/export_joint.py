"""Follow the dollar, third story: one total knee replacement (CPT 27447), what Medicare pays in each setting, and how
much of that is the implant.

    HC_DATA_DIR=<data folder> python -I export/export_joint.py

Writes site/data/dollar/joint.json. Sources (ingest/fetch_joint_sources.py, ingest/fetch_opps_addenda.py):
- Payment in 2027, national, before each area's wage adjustment:
    hospital stay: FY2027 IPPS Table 5 weight for MS-DRG 470 times the FY2027 operating standardized amount (Tables 1A/1B,
      full update, wage index 1) plus the capital federal rate (Table 1D). No teaching, low-income or outlier add-ons.
    hospital outpatient: CY2027 OPPS Addendum P payment rate for 27447 (APC 5115).
    surgery center: CY2027 ASC Addendum AA payment rate for 27447 (payment indicator J8, device-intensive).
- Implant: CY2027 Addendum P device offset for 27447 (CMS's device cost from 2025 hospital outpatient claims), used for
  the hospital stay and outpatient rates; surgery center: CY2027 ASC Addendum FF device offset amount, which CMS carries
  into the device-intensive (J8) ASC rate. ASC rates are set from OPPS weights without the comprehensive-APC method, so
  Addendum FF shows a different OPPS rate for 27447 ($13,887) and a slightly different device amount. Cross-check: FY2025 IPPS AOR device charges for DRG 470 times the national implant cost-to-charge ratio.
- Device share by rule year 2023 to 2027: Addendum P for 27447 and 27130.
- Volume: Medicare Physician & Other Practitioners by Provider and Service, 2016 to 2024. Surgeons' claims (physician
  specialties only; physician assistants and nurse practitioners bill the same code when they assist) count every
  traditional Medicare knee and hip replacement; surgery-center facility claims count those done in a surgery center.
  Rows under 11 services are suppressed, so surgery-center counts are a floor. Hospital outpatient count: CY2027 two-
  times file, CY2025 claims January to September, times 4/3.
Traditional Medicare only.
"""
import csv
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from export_ablation import OFFSETS, offsets, twotimes  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
J = DATA / "raw" / "joint"
OUT = ROOT / "site" / "data" / "dollar" / "joint.json"
CODE, HIP, DRG = "27447", "27130", "470"
ASSISTS = {"Physician Assistant", "Nurse Practitioner", "Certified Clinical Nurse Specialist", "Ambulatory Surgical Center"}
SRC = {
    "addp": ("CMS, OPPS final rules, Addendum P (device offsets), 2023 to 2027", "https://www.cms.gov/medicare/payment/prospective-payment-systems/hospital-outpatient/regulations-notices"),
    "ipps": ("CMS, FY2027 IPPS final rule, Tables 1A-1E and 5", "https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2027-ipps-final-rule-home-page"),
    "asc": ("CMS, CY2027 ASC final rule, Addendum AA", "https://www.cms.gov/medicare/payment/prospective-payment-systems/ambulatory-surgical-center-asc/asc-regulations-and-notices/cms-1850-fc"),
    "ppas": ("CMS, Medicare Physician & Other Practitioners by Provider and Service, 2016 to 2024",
             "https://data.cms.gov/provider-summary-by-type-of-service/medicare-physician-other-practitioners/medicare-physician-other-practitioners-by-provider-and-service"),
    "twotimes": ("CMS, CY2027 two-times file (CY2025 claims, January to September)",
                 "https://www.cms.gov/files/document/cy-2027-opps-preliminary-ratesetting-data-two-times-file-january-september-2025-data.pdf"),
}


def money(s):
    return float(re.sub(r"[$,\"\s]", "", s))


# The inpatient payment built from its published parts, before local wage adjustment. An average of
# actual payments would mix in teaching and outlier money and stop being comparable with the other two
# settings.
def ipps_2027():
    t1 = open(J / "ipps_t1_2027" / "CMS-1849-F Tables 1A - 1E.txt", encoding="latin-1").read().splitlines()
    i = next(k for k, l in enumerate(t1) if l.startswith('"TABLE 1B'))
    row = next(l for l in t1[i:] if l.startswith('"$'))
    std = sum(money(v) for v in row.split("\t")[:2])                  # full update, labor plus nonlabor, wage index 1
    cap = money(next(l for l in t1 if l.startswith("National\t$")).split("\t")[1])
    w = next(float(l.split("\t")[6]) for l in open(J / "ipps_t5_2027" / "CMS-1849-FR Table 5.txt", encoding="latin-1") if l.startswith(DRG + "\t"))
    return dict(weight=w, standardized=round(std, 2), capital=round(cap, 2), payment=round(w * (std + cap), 2))


# Surgery centers have their own published device amount, so that is used rather than borrowing the
# hospital figure.
def asc_2027():
    f = J / "asc_2027" / "508 Version 2027 FR ASC Addenda" / "2027 FR ASC Addenda AA.csv"
    for r in csv.reader(open(f, encoding="utf-8-sig", errors="replace")):
        if r and r[0] == CODE:
            rate = dict(indicator=r[5], payment=money(r[7]))
    ff = J / "asc_2027" / "508 Version 2027 FR ASC Addenda" / "2027 FR ASC Addenda FF.csv"
    for r in csv.reader(open(ff, encoding="utf-8-sig", errors="replace")):
        if r and r[0] == CODE:
            return dict(rate, device=money(r[8]), device_pct=r[7])
    raise SystemExit("27447 not in ASC Addendum AA/FF")


# Count each operation once: assistants bill for the same surgery, so their rows are left out.
def volumes():
    out = []
    for y in range(2016, 2025):
        rows = json.load(open(J / f"ppas_{y}.json", encoding="utf-8"))
        n = lambda keep: round(sum(float(r["Tot_Srvcs"] or 0) for r in rows if keep(r)))
        out.append(dict(year=y,
                        knee=n(lambda r: r["HCPCS_Cd"] == CODE and r["Rndrng_Prvdr_Type"] not in ASSISTS),
                        hip=n(lambda r: r["HCPCS_Cd"] == HIP and r["Rndrng_Prvdr_Type"] not in ASSISTS),
                        knee_asc=n(lambda r: r["HCPCS_Cd"] == CODE and r["Rndrng_Prvdr_Type"] == "Ambulatory Surgical Center"),
                        hip_asc=n(lambda r: r["HCPCS_Cd"] == HIP and r["Rndrng_Prvdr_Type"] == "Ambulatory Surgical Center")))
    return out


def main():
    years = sorted(OFFSETS)
    share = []
    for y in years:
        o = offsets(y)
        share.append(dict(rule_year=y, claims_year=y - 2, **{k: dict(rate=round(o[c]["rate"], 2), pct=round(o[c]["pct"], 4), device=round(o[c]["dev"], 2))
                                                           for k, c in (("knee", CODE), ("hip", HIP))}))
    # Intent: the same operation in three places, with the implant separated from what is left for
    # everything else. What is left matters more to a hospital than the headline payment.
    ip, asc, op = ipps_2027(), asc_2027(), share[-1]["knee"]
    implant = op["device"]
    tt = twotimes()
    vol = volumes()
    v = vol[-1]
    out = dict(
        code=CODE, as_of="December 2026",
        implant=implant,
        settings=[
            dict(key="stay", label="Hospital stay", payment=ip["payment"], note=f"MS-DRG {DRG}, weight {ip['weight']}"),
            dict(key="outpatient", label="Hospital outpatient", payment=op["rate"], note="APC 5115"),
            dict(key="asc", label="Surgery center", payment=asc["payment"], note=f"payment indicator {asc['indicator']}", implant=asc["device"]),
        ],
        ipps=ip, share=share, volume=vol,
        outpatient_2025=round(sum(tt[c][1] for c in (CODE, HIP)) * 4 / 3),
        asc_share_2024=round((v["knee_asc"] + v["hip_asc"]) / (v["knee"] + v["hip"]), 3),
        sources={k: dict(label=a, url=b) for k, (a, b) in SRC.items()})
    for s in out["settings"]:
        s.setdefault("implant", implant)
        s["implant_share"] = round(s["implant"] / s["payment"], 3)
        s["rest"] = round(s["payment"] - s["implant"], 2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for s in out["settings"]:
        print(f"  {s['label']:20} ${s['payment']:>9,.0f}  implant {s['implant_share']:.0%}  left ${s['rest']:>8,.0f}")
    print("  implant", implant, "ipps", ip)
    print("  share", [(s["rule_year"], s["knee"]["pct"], s["knee"]["device"], s["knee"]["rate"]) for s in share])
    print("  volume", [(x["year"], x["knee"] + x["hip"], x["knee_asc"] + x["hip_asc"]) for x in vol])
    print("  asc share 2024", out["asc_share_2024"], "outpatient 2025", out["outpatient_2025"])
    print("wrote", OUT)


if __name__ == "__main__":
    main()
