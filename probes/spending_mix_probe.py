"""Thesis T19: where hospital operating expense growth went, 2011 to 2024.

    python probes/spending_mix_probe.py [--write]

Built on the dbt marts: fct_hospital_year (salaries, contract labor, depreciation, operating
expense, employee benefits, central supply and pharmacy salaries, Worksheet A total) and
fct_supply_spend (supplies and implants, implants, drugs; Worksheet A column 7).
General acute hospitals (STH), full-year reports.

Buckets, as a share of operating expense (Worksheet G-3):
  salaries          Worksheet A column 1, all lines
  benefits          Worksheet A line 4 column 7 (employee benefits department)
  contract labor    S-3 Part II, direct patient care
  supplies          Worksheet A col 7 lines 14, 71, 72, less central supply salaries; implants inside it.
                    Supplies charged to patients plus central supply: floor stock and most supplies not
                    charged to patients stay in department lines, inside everything else
  drugs             Worksheet A col 7 lines 15, 73, less salaries on both lines
  depreciation      cost report summary
  everything else   operating expense less all of the above: purchased services, utilities,
                    insurance, IT, rent, interest and other costs
Main view: the same hospitals in 2011, 2015, 2019 and 2024.
"""
import json
import os
import pathlib
import sys

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = list(range(2011, 2025))
CHECK = (2011, 2015, 2019, 2024)
B = ["salaries", "benefits", "contract_labor", "supplies", "drugs", "depreciation", "other"]
NAMES = {"salaries": "Salaries", "benefits": "Employee benefits", "contract_labor": "Contract labor (patient care)",
         "supplies": "Supplies and implants", "drugs": "Drugs", "depreciation": "Depreciation", "other": "Everything else"}

rows = con.sql("""
  select f.ccn, f.file_year, f.operating_expense::double, f.salaries::double, f.employee_benefits_cost,
         f.contract_labor::double, s.supplies_implants_cost, s.implant_cost, s.drugs_cost, f.depreciation::double,
         f.central_supply_salaries, f.pharmacy_salaries, f.wksht_a_total_cost, f.ag_nonsalary_cost, f.drug_line_salaries, f.beds, coalesce(f.has_home_office, false), s.adjusted_discharges
  from fct_hospital_year f join fct_supply_spend s using (hospital_year_id)
  where f.facility_type = 'STH' and not f.is_partial_year and f.reports_in_year = 1
    and f.file_year between 2011 and 2024""").fetchall()
print(f"STH full-year single-report hospital-years 2011-2024: {len(rows):,}")

drop = {"no operating expense": 0, "no salaries": 0, "no supplies or drugs": 0, "no depreciation": 0}
H = {}
CLEAN = os.environ.get("CLEAN") == "1"
drop["cleaning (CLEAN=1)"] = 0
for ccn, y, opex, sal, ben, cl, sup, imp, drg, dep, css, phs, atot, ag, dls, beds, ho, adj in rows:
    if not opex or opex <= 0: drop["no operating expense"] += 1; continue
    if not sal or sal <= 0: drop["no salaries"] += 1; continue
    if sup is None or drg is None: drop["no supplies or drugs"] += 1; continue
    if dep is None: drop["no depreciation"] += 1; continue
    r = {"opex": opex, "salaries": sal, "benefits": ben or 0.0, "contract_labor": max(cl or 0.0, 0.0),
         "supplies": sup - (css or 0.0), "implants": imp or 0.0, "drugs": drg - (phs or 0.0) - (dls or 0.0), "depreciation": dep,
         "atot": atot, "beds": beds or 0, "system": bool(ho), "adj": adj}
    r["other"] = opex - sum(r[k] for k in B[:-1])
    r["admin_other"] = max(ag or 0.0, 0.0)
    r["rest"] = r["other"] - r["admin_other"]
    if CLEAN and (not atot or abs(atot / opex - 1) > 0.10 or r["other"] < 0 or r["benefits"] < 0 or r["rest"] < 0
                  or any(r[k] > opex for k in B)):
        drop["cleaning (CLEAN=1)"] += 1; continue
    H[(ccn, y)] = r
print("Dropped:", drop, f"kept {len(H):,}")

# Test 2: reconciliation and the remainder
gap = [abs(r["atot"] / r["opex"] - 1) for r in H.values() if r["atot"]]
neg = np.mean([r["other"] < 0 for r in H.values()])
print(f"\nReconciliation: median |Worksheet A total / operating expense - 1| = {np.median(gap):.1%} (n {len(gap):,}); "
      f"remainder negative in {neg:.1%} of hospital-years")
q = lambda xs: " ".join(f"p{p} {np.percentile(xs, p):.3f}" for p in (1, 5, 25, 50, 75, 95, 99))
for k in B + ["implants", "admin_other", "rest"]:
    print(f"  share {k:15s} {q([r[k] / r['opex'] for r in H.values()])}")

# Anomaly look: extremes of the remainder share
ext = sorted(H.items(), key=lambda kv: kv[1]["other"] / kv[1]["opex"])
names = dict(con.sql("select ccn, any_value(hospital_name) from fct_hospital_year group by 1").fetchall())
for lab, part in (("lowest", ext[:10]), ("highest", ext[-10:])):
    print(f"  remainder share, {lab} 10:")
    for (ccn, y), r in part:
        print(f"    {ccn} {y} {names.get(ccn, '')[:34]:34s} opex ${r['opex'] / 1e6:,.0f}M other {r['other'] / r['opex']:+.2f} "
              f"sal {r['salaries'] / r['opex']:.2f} ben {r['benefits'] / r['opex']:.2f} sup {r['supplies'] / r['opex']:.2f} drg {r['drugs'] / r['opex']:.2f} A/opex {r['atot'] / r['opex'] if r['atot'] else 0:.2f}")

# Totals by year (all kept hospitals)
print("\nAll kept hospitals, share of operating expense by year")
by_year = []
for y in YEARS:
    rs = [r for (c, yy), r in H.items() if yy == y]
    tot = {k: sum(r[k] for r in rs) for k in B + ["implants", "admin_other", "rest", "opex"]}
    by_year.append({"year": y, "hospitals": len(rs), **{k: tot[k] / tot["opex"] for k in B + ["implants", "admin_other", "rest"]}, "opex": tot["opex"]})
    print(f"  {y}: n {len(rs):5d} opex ${tot['opex'] / 1e9:6.0f}B  " + "  ".join(f"{k[:5]} {tot[k] / tot['opex']:.3f}" for k in B))

# Same-hospital panel (test 1)
panel = [c for c in {c for c, _ in H} if all((c, y) in H for y in CHECK)]
print(f"\nPanel: hospitals with usable reports in {CHECK}: {len(panel):,}")


def growth(cs, a, b, k):
    ta = sum(H[(c, a)][k] for c in cs); tb = sum(H[(c, b)][k] for c in cs)
    return tb / ta - 1 if ta > 0 else float("nan")


def medgrowth(cs, a, b, k):
    v = [H[(c, b)][k] / H[(c, a)][k] - 1 for c in cs if H[(c, a)][k] > 0 and H[(c, b)][k] > 0]
    return float(np.median(v)) if v else float("nan")


def table(cs, a, b, label):
    print(f"  {label}: {len(cs)} hospitals, {a} to {b}")
    out = {}
    for k in ["opex"] + B + ["implants", "admin_other", "rest"]:
        g, m = growth(cs, a, b, k), medgrowth(cs, a, b, k)
        sa = sum(H[(c, a)][k] for c in cs) / sum(H[(c, a)]["opex"] for c in cs)
        sb = sum(H[(c, b)][k] for c in cs) / sum(H[(c, b)]["opex"] for c in cs)
        out[k] = {"growth": g, "median_growth": m, "share_a": sa, "share_b": sb}
        print(f"    {k:15s} total {g:+7.1%}  median hospital {m:+7.1%}  share {sa:.3f} -> {sb:.3f}")
    return out


print("\nTest 3: growth by bucket")
main = table(panel, 2011, 2024, "panel")
halves = {"2011-2019": table(panel, 2011, 2019, "first half"), "2019-2024": table(panel, 2019, 2024, "second half")}
sysg = table([c for c in panel if H[(c, 2011)]["system"]], 2011, 2024, "system (home office in 2011)")
indg = table([c for c in panel if not H[(c, 2011)]["system"]], 2011, 2024, "independent in 2011")
mb = np.median([H[(c, 2011)]["beds"] for c in panel])
big = table([c for c in panel if H[(c, 2011)]["beds"] >= mb], 2011, 2024, "larger half by beds")
small = table([c for c in panel if H[(c, 2011)]["beds"] < mb], 2011, 2024, "smaller half by beds")

# After review: 340B (participating as a disproportionate share hospital since 2011 or earlier) against never listed
b340 = {c: (p, since) for c, et, p, since in con.sql("select ccn, entity_type, participating, participating_since from stg_340b_hospital").fetchall()}
early = [c for c in panel if c in b340 and b340[c][0] and b340[c][1] and b340[c][1].year <= 2011]
never = [c for c in panel if c not in b340]
t340 = table(early, 2011, 2024, "340B since 2011 or earlier (current list)")
tno = table(never, 2011, 2024, "not on the current 340B list")
# Per adjusted discharge, nominal: hospitals with adjusted discharges both years
pa = [c for c in panel if (H[(c, 2011)]["adj"] or 0) > 0 and (H[(c, 2024)]["adj"] or 0) > 0]
per = {}
for k in ["opex", "drugs", "supplies", "salaries", "other"]:
    v = [(H[(c, 2024)][k] / H[(c, 2024)]["adj"]) / (H[(c, 2011)][k] / H[(c, 2011)]["adj"]) - 1 for c in pa if H[(c, 2011)][k] > 0 and H[(c, 2024)][k] > 0]
    tot = (sum(H[(c, 2024)][k] for c in pa) / sum(H[(c, 2024)]["adj"] for c in pa)) / (sum(H[(c, 2011)][k] for c in pa) / sum(H[(c, 2011)]["adj"] for c in pa)) - 1
    per[k] = {"total": tot, "median": float(np.median(v))}
    print(f"  per adjusted discharge, nominal, {k:9s}: pooled {tot:+.1%}, median hospital {float(np.median(v)):+.1%} (n {len(v)})")

# Concentration of the drug increase (after methods review)
inc = sorted(((H[(c, 2024)]["drugs"] - H[(c, 2011)]["drugs"]) for c in panel), reverse=True)
tenth = sum(inc[: len(inc) // 10]) / sum(inc)
print(f"\nDrug increase 2011-2024: ${sum(inc) / 1e9:.1f}B; top 10% of hospitals {tenth:.0%}")

# Test 4: labor all in
lab = lambda c, y: H[(c, y)]["salaries"] + H[(c, y)]["benefits"] + H[(c, y)]["contract_labor"]
la = sum(lab(c, 2011) for c in panel); lb = sum(lab(c, 2024) for c in panel)
oa = sum(H[(c, 2011)]["opex"] for c in panel); ob = sum(H[(c, 2024)]["opex"] for c in panel)
print(f"\nTest 4: salaries + benefits + contract labor {la / oa:.3f} -> {lb / ob:.3f} of operating expense; growth {lb / la - 1:+.1%}")

named = ["salaries", "benefits", "contract_labor", "supplies", "drugs", "depreciation"]
fast = max(named, key=lambda k: main[k]["growth"])
print(f"\nFastest-growing named bucket (panel total): {fast}; drugs {main['drugs']['growth']:+.1%}")
for h, t in halves.items():
    print(f"  {h}: fastest named {max(named, key=lambda k: t[k]['growth'])}")

if "--write" in sys.argv:
    out = ROOT / "site" / "data" / "inputs" / "spending_mix.json"
    json.dump({"years": by_year, "panel_n": len(panel), "panel_years": CHECK, "main": main, "halves": halves,
               "system": sysg, "independent": indg, "b340_early": t340, "b340_never": tno, "per_adjusted_discharge": per, "drug_increase": sum(inc), "drug_top_tenth": tenth, "larger": big, "smaller": small,
               "labor_all_in": {"share_a": la / oa, "share_b": lb / ob, "growth": lb / la - 1},
               "clean": CLEAN, "dropped": drop, "reconciliation": {"median_gap": float(np.median(gap)), "negative_remainder": float(neg)},
               "names": NAMES}, open(out, "w"), indent=1, default=float)
    print("wrote", out.relative_to(ROOT))
