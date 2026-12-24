"""Follow the dollar: where the money for one 200 mg dose of Keytruda (pembrolizumab, HCPCS J9271) goes, by who pays.

    HC_DATA_DIR=<data folder> python -I export/export_dollar.py

Writes site/data/dollar/keytruda.json. Every amount carries a tier:
  measured    read from a published price, rule or posted rate (Merck list price, CMS payment limit, Medicare's 20%
              coinsurance and 2% sequestration, the 2027 340B rate, hospitals' posted commercial rates)
  estimate    derived from published figures with a stated assumption (what a hospital pays for the drug)
  not_public  exists but no public source gives it (distributor and GPO fees, one hospital's contract price)

What a hospital pays for Keytruda is not public, so cost is always a range:
  outside 340B  from ASP (CMS's 2026 survey average of ASP plus 2.7% across all drugs is cited, not used)
                to the list price (a sole-source brand has little room for group discounts)
  340B          the legal ceiling price, AMP minus the Medicaid rebate, which is at least 23.1% of AMP for a brand
                drug. AMP (average manufacturer price) is not public; it is taken to lie between ASP and list. If list
                increases have outpaced inflation the rebate is larger and the ceiling lower. CMS's all-drug survey
                average (ASP minus 33.4%) is reported as a reference, not used: it is driven by generics and older drugs.

Commercial rates come from hospital price files (raw/hpt/drug_markup_rows.csv, written by probes/drug_markup_probe.py,
which keeps a rate only when exactly one unit reading lands between 0.3x and 40x ASP). Here per-vial rows under 1x ASP
and rows over 10x (per-mL misreads) are also dropped, and contracts are counted once per system, payer and plan, since
a system posts the same contract at every hospital.
"""
import collections
import csv
import json
import os
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
OUT = ROOT / "site" / "data" / "dollar" / "keytruda.json"

HCPCS, DOSE_MG = "J9271", 200
ASP_FILE = DATA / "raw" / "drugs" / "asp_x" / "october-2026-medicare-part-b-payment-limit-files-final" / \
    "section 508 version of October 2026 Medicare Part B Payment Limit File 091626.csv"
ROWS = DATA / "raw" / "hpt" / "drug_markup_rows.csv"
WAC_DOSE = 12517.44           # Merck list price per 200 mg dose every 3 weeks, keytruda.com, "current as of September 2026"
COINS = 0.20                  # Medicare Part B coinsurance
SEQ = 0.02                    # sequestration: cuts Medicare's share, not the patient's
COINS_CAP = 1736.0            # OPPS caps coinsurance per service line at the inpatient deductible (Addendum B notes, CY2026-2027)
R340_2027 = -0.28             # 340B-acquired drugs from January 2027, CY2027 OPPS final rule
SURVEY_340B = -0.334          # CMS 2026 acquisition cost survey, 340B drugs, aggregate margin to ASP (all drugs)
SURVEY_NON = 0.027            # same survey, drugs bought outside 340B (reference only)
PROMPT_PAY = 0.02             # assumed wholesaler prompt-payment discount on a non-GPO (WAC) account
MIN_REBATE = 0.231            # basic Medicaid rebate for brand drugs, share of AMP

SRC = {
    "wac": ("Merck, Keytruda cost information (list price, current as of September 2026)", "https://www.keytruda.com/financial-support/"),
    "qlex": ("Merck, Keytruda Qlex cost information", "https://www.keytruda.com/qlex/cost/"),
    "asp": ("CMS, Medicare Part B drug payment limit files (October 2026)", "https://www.cms.gov/medicare/payment/part-b-drugs/asp-pricing-files"),
    "asp6": ("CMS, average sales price: Part B payment limit is ASP plus 6%", "https://www.cms.gov/medicare/payment/fee-for-service-providers/part-b-drugs/average-drug-sales-price"),
    "coins": ("Medicare.gov, Part B costs: usually 20% coinsurance after the deductible", "https://www.medicare.gov/basics/costs/medicare-costs"),
    "cap": ("CMS, CY2027 outpatient final rule Addendum B: copayment for one service capped at the inpatient deductible of $1,736", "https://www.cms.gov/medicare/payment/prospective-payment-systems/hospital-outpatient/regulations-notices"),
    "seq": ("American College of Physicians, how the 2% sequestration cut applies (Medicare's share only)", "https://www.acponline.org/running_practice/payment_coding/medicare/sequestration_rules_medicare.htm"),
    "rule2027": ("CMS, CY2027 outpatient payment final rule fact sheet (November 4, 2026)",
                 "https://www.cms.gov/newsroom/fact-sheets/calendar-year-2027-hospital-outpatient-prospective-payment-system-opps-ambulatory-surgical-center-0"),
    "survey": ("CMS, outpatient drug acquisition cost survey, technical report (Table 7)", "https://www.cms.gov/files/document/opps-drug-acquisition-cost-survey-technical-report.pdf"),
    "ceiling": ("42 U.S.C. 256b (340B ceiling price) and 1396r-8(c) (Medicaid rebate of at least 23.1% of AMP)", "https://www.law.cornell.edu/uscode/text/42/256b"),
    "fr2027": ("CY2027 outpatient payment final rule, Federal Register 91 FR 70284 (November 6, 2026)", "https://www.federalregister.gov/d/2026-22739"),
    "ipay2028": ("CMS, drugs selected for Medicare price negotiation, initial price applicability year 2028", "https://www.cms.gov/files/document/factsheet-medicare-negotiation-selected-drug-list-ipay-2028.pdf"),
    "cpi": ("BLS, consumer price index for all urban consumers (CUUR0000SA0)", "https://data.bls.gov/timeseries/CUUR0000SA0"),
    "merck10k": ("Merck, 2025 annual report (Form 10-K): patent table and biosimilar risk", "https://www.merck.com/wp-content/uploads/sites/124/2026/02/MRK-12.31.2025-10K-FINAL.pdf"),
    "hpt": ("Hospital price files posted under the federal price transparency rule (two large nonprofit systems)", None),
}


def payment_limit():
    with open(ASP_FILE, encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.reader(fh):
            if row and row[0].strip() == HCPCS:
                return float(row[3])
    raise SystemExit(f"{HCPCS} not in {ASP_FILE}")


# Count a contract once. Counting every hospital's copy would let the largest system set the median.
def contracts(rows):
    """One rate per system, payer and plan: a system posts the same contract at each of its hospitals."""
    con = collections.defaultdict(list)
    for r in rows:
        con[(r["sys"], r["payer"], r["plan"])].append(float(r["m"]))
    return con


def q(con):
    m = np.array([np.median(v) for v in con.values()])
    return [round(float(x), 3) for x in np.percentile(m, [25, 50, 75])]


# The commercial rate, with the median recomputed under six other cleaning choices. The page can then
# show how far the answer moves when those choices change.
def commercial():
    rows = [r for r in csv.DictReader(open(ROWS, encoding="utf-8"))
            if r["hc"] == HCPCS and r["ptype"] == "commercial" and "algorithm" not in (r["meth"] + r["plan"]).lower()]
    clean = [r for r in rows if not (r["basis"] == "package" and float(r["m"]) < 1) and float(r["m"]) <= 10]
    con = contracts(clean)
    p25, p50, p75 = q(con)
    hosp = collections.defaultdict(list)
    for r in clean:
        hosp[(r["hosp"], r["payer"], r["plan"])].append(float(r["m"]))
    systems = sorted({r["sys"] for r in clean})
    syspay = collections.defaultdict(list)
    for r in clean:
        syspay[(r["sys"], r["payer"])].append(float(r["m"]))
    sens = {
        "one rate per system, payer and plan (used)": p50,
        "one rate per system and payer": q(syspay)[1],
        "every hospital's copy counted": q(hosp)[1],
        "no cleaning beyond the unit rule": q(contracts(rows))[1],
        "rates posted per billing unit only": q(contracts([r for r in clean if r["basis"] == "unit"]))[1],
        "first system only": q(contracts([r for r in clean if r["sys"] == systems[0]]))[1],
        "second system only": q(contracts([r for r in clean if r["sys"] == systems[1]]))[1],
    }
    # Rows typed "medicare" in these files are Medicare Advantage plans' contracts (Aetna, Humana and others), not traditional Medicare.
    ma = contracts([r for r in csv.DictReader(open(ROWS, encoding="utf-8")) if r["hc"] == HCPCS and r["ptype"] == "medicare"])
    return dict(contracts=len(con), hospitals=len({r["hosp"] for r in clean}), systems=len(systems), rows=len(clean), dropped=len(rows) - len(clean),
                p25=p25, p50=p50, p75=p75, sensitivity=sens, median_range=[min(sens.values()), max(sens.values())],
                ma_check=q(ma)[1], ma_contracts=len(ma))


def inflation():
    """Keytruda's Medicare payment limit against consumer prices over the same span. Each quarterly ASP file reflects sales
    two quarters earlier: the January 2020 file covers July to September 2019, the October 2026 file April to June 2026."""
    first, last = 50.264, payment_limit()                # J9271 payment limit per mg, January 2020 and October 2026 files (raw/drugs/asp_zip)
    cpi0 = (256.571 + 256.558 + 256.759) / 3             # CPI-U NSA, July to September 2019 (BLS)
    cpi1 = (333.020 + 335.123 + 333.952) / 3             # April to June 2026
    return dict(asp_growth=round(last / first - 1, 3), cpi_growth=round(cpi1 / cpi0 - 1, 3), since="2019", to="2026", src="cpi")


def r2(x):
    return round(float(x), 2)


# One dose, one payer. What a hospital pays is never public, so cost is a low and a high, and margin
# inherits both ends. A single midpoint would look like a fact.
def scenario(sid, label, allowed, buy, buy_note, medicare=True, note=None, year=2026, allowed_range=None, via="wholesaler"):
    """One dose, one payer. buy is (low, high): what the hospital pays for the drug."""
    if medicare:
        pat = min(allowed * COINS, COINS_CAP)
        med_full = allowed - pat
        med = med_full * (1 - SEQ)
        inflow = [dict(id="medicare", label="Medicare", value=r2(med), tier="measured", src="seq"),
                  dict(id="patient", label="Patient or supplemental plan (20%, capped at the inpatient deductible)" if pat >= COINS_CAP else "Patient or supplemental plan (20%)", value=r2(pat), tier="measured", src="cap" if pat >= COINS_CAP else "coins")]
        withheld = r2(med_full - med)
    else:
        inflow = [dict(id="insurer", label="Insurer and patient (posted rate)", value=r2(allowed), tier="measured", src="hpt")]
        withheld = 0
    received = sum(f["value"] for f in inflow)
    lo, hi = buy
    return dict(id=sid, label=label, year=year, allowed=r2(allowed), allowed_range=allowed_range, inflow=inflow, received=r2(received),
                withheld=withheld, buy=dict(low=r2(lo), high=r2(hi), tier="estimate", note=buy_note, via=via),
                margin=dict(low=r2(received - hi), high=r2(received - lo), tier="estimate"), note=note)


def main():
    pl = payment_limit()                      # ASP + 6%, per mg
    asp = pl / 1.06
    asp_dose, pl_dose = asp * DOSE_MG, pl * DOSE_MG
    com = commercial()
    non = (asp_dose, WAC_DOSE)
    out = (WAC_DOSE * (1 - PROMPT_PAY), WAC_DOSE)
    ceil = (asp_dose * (1 - MIN_REBATE), WAC_DOSE * (1 - MIN_REBATE))
    non_note = ("Not public. From ASP, the average that buyers outside 340B pay after discounts and rebates, to the list price. "
                "A single hospital's price depends on its GPO and wholesaler terms.")
    c_note = ("Not public. Assumed: about the legal ceiling price, with no deeper discount for Keytruda. The ceiling is at least 23.1% below "
              "the maker's average manufacturer price (AMP), taken to lie between ASP and list. Lower if Keytruda's price rose faster than inflation.")
    out_note = ("Not public. The 340B law bars disproportionate share, children's and free-standing cancer hospitals from buying these drugs "
                "through a group purchasing organization (GPO), so doses they buy outside 340B come at about list price, or up to about 2% less with prompt-payment terms (assumed).")
    allowed_com = asp_dose * com["p50"]
    rng = [r2(asp_dose * com["p25"]), r2(asp_dose * com["p75"])]
    # The same dose under each payer and buying route, side by side, so the only thing that changes
    # between rows is the rule being shown.
    sc = [
        scenario("medicare", "Medicare, hospital outside 340B", pl_dose, non, non_note),
        scenario("commercial", "Commercial, hospital outside 340B", allowed_com, non, non_note, medicare=False, allowed_range=rng),
        scenario("medicare340", "Medicare, 340B hospital, 2026", pl_dose, ceil, c_note, via="340B"),
        scenario("medicare340_2027", "Medicare, 340B hospital, 2027, bought through 340B", asp_dose * (1 + R340_2027), ceil, c_note, year=2027, via="340B",
                 note="From January 2027 Medicare pays ASP minus 28% for drugs a hospital bought through 340B. CMS raises payment for other "
                      "outpatient services by the same total amount, spread across all hospitals."),
        scenario("medicare340_2027_out", "Medicare, 340B hospital, 2027, bought outside 340B", pl_dose, out, out_note, year=2027,
                 note="The final rule pays drugs bought outside 340B at ASP plus 6%, for 340B and other hospitals alike. The claim carries a new ND modifier instead of the JG modifier that marks a 340B dose."),
        scenario("commercial340", "Commercial, 340B hospital", allowed_com, ceil, c_note, medicare=False, allowed_range=rng, via="340B",
                 note="Commercial rates are set in each insurer's contract. Some insurers pay less for claims marked as 340B; this assumes the same posted rate."),
    ]
    S = {x["id"]: x for x in sc}
    choice = dict(y2026=S["medicare340"]["margin"], through=S["medicare340_2027"]["margin"], outside=S["medicare340_2027_out"]["margin"],
                  stay_loss=r2(S["medicare340"]["received"] - S["medicare340_2027"]["received"]),
                  lost=[r2(S["medicare340"]["margin"]["low"] - S["medicare340_2027_out"]["margin"]["high"]),
                        r2(S["medicare340"]["margin"]["high"] - S["medicare340_2027_out"]["margin"]["low"])],
                  # Staying in 340B beats buying outside when 8,322 - c340 > 12,251 - c_out, i.e. c340 < c_out - 3,930.
                  breakeven=[r2(out[0] - (S["medicare340_2027_out"]["received"] - S["medicare340_2027"]["received"])),
                             r2(out[1] - (S["medicare340_2027_out"]["received"] - S["medicare340_2027"]["received"]))],
                  advantage=[r2(S["medicare340_2027_out"]["margin"]["low"] - S["medicare340_2027"]["margin"]["high"]),
                             r2(S["medicare340_2027_out"]["margin"]["high"] - S["medicare340_2027"]["margin"]["low"])])
    up = dict(
        wac=dict(value=r2(WAC_DOSE), tier="measured", src="wac"),
        asp=dict(value=r2(asp_dose), tier="measured", src="asp"),
        payment_limit=dict(value=r2(pl_dose), tier="measured", src="asp6"),
        rate340_2027=dict(value=r2(asp_dose * (1 + R340_2027)), tier="measured", src="rule2027"),
        cost_non=dict(low=r2(non[0]), high=r2(non[1]), tier="estimate", src="asp"),
        cost340=dict(low=r2(ceil[0]), high=r2(ceil[1]), tier="estimate", src="ceiling"),
        survey340=dict(value=r2(asp_dose * (1 + SURVEY_340B)), tier="estimate", src="survey"),
        discounts=dict(value=r2(WAC_DOSE - asp_dose), tier="measured", src="asp"),
    )
    changes = [
        dict(date="2027", what="Medicare pays ASP minus 28% for drugs a hospital bought through 340B, down from ASP plus 6%, and ASP plus 6% for drugs bought outside it. Rural sole community hospitals, children's hospitals and cancer hospitals paid outside the usual outpatient system are exempt. Payment for other outpatient services rises an estimated 7.5% to keep total spending level.", src="fr2027"),
        dict(date="2028", what="Merck's annual report lists 2028 for Keytruda's key U.S. patent and expects biosimilar competition from then. "
                               "Keytruda Qlex, the version injected under the skin, has U.S. patent protection listed to 2043 and the same list price per dose.", src="merck10k"),
        dict(date="2028", what="Keytruda is not among the 15 drugs CMS selected in January 2026 for Medicare price negotiation, with prices taking effect in 2028.", src="ipay2028"),
    ]
    out = dict(drug=dict(name="Keytruda", generic="pembrolizumab", maker="Merck", hcpcs=HCPCS, dose_mg=DOSE_MG,
                         dose_label="one 200 mg infusion, given every three weeks"),
               per_mg=dict(payment_limit=round(pl, 4), asp=round(asp, 4)),
               upstream=up, commercial=com, scenarios=sc, choice2027=choice, changes=changes,
               inflation=inflation(),
               survey=dict(response_340b=0.286, note="28.6% of eligible 340B hospitals reported costs"),
               sources={k: dict(label=v[0], url=v[1]) for k, v in SRC.items()},
               as_of="December 2026")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"ASP ${asp_dose:,.0f}; limit ${pl_dose:,.0f}; list ${WAC_DOSE:,.0f}; non-340B cost ${non[0]:,.0f}-{non[1]:,.0f}; ceiling ${ceil[0]:,.0f}-{ceil[1]:,.0f}")
    print("commercial", {k: com[k] for k in ("contracts", "hospitals", "rows", "dropped", "p25", "p50", "p75", "median_range", "ma_check")})
    print("sens", com["sensitivity"])
    for x in sc:
        print(f"  {x['id']:22} paid ${x['received']:>9,.0f}  margin ${x['margin']['low']:>8,.0f} to ${x['margin']['high']:>8,.0f}")
    print("2027 choice", choice)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
