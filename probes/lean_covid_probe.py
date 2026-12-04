"""Thesis T8: did hospitals that ran lean on inventory before COVID pay more for supplies and drugs through it?

    HC_DATA_DIR=<data folder> python probes/lean_covid_probe.py

Exposure: inventory days at the end of the base year = inventory / (prior-year supplies, implants and drugs cost / days).
Outcome: log change in (supplies + implants + drugs) per case-mix-adjusted adjusted discharge, base year to base+2
(the shock year base+1 is skipped). Effect: lean-quarter median change minus middle-half median change inside cells
of bed band x home office x census region, pooled by lean count. Tests fixed in THESIS_LOG.md T8.
"""
import os, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
REGION = {s: r for r, ss in {
    "NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "S": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items()
    for s in ss.split()}
rows = con.sql("""
  select s.ccn, s.file_year, s.supplies_implants_cost, s.drugs_cost, s.adjusted_discharges, s.case_mix_index, s.beds,
         s.residents_per_bed, s.state, h.inventory, h.period_days, h.has_home_office
  from fct_supply_spend s join fct_hospital_year h on h.ccn = s.ccn and h.file_year = s.file_year
  where s.facility_type = 'STH' and not s.is_partial_year and s.adjusted_discharges > 0""").fetchall()
H = collections.defaultdict(dict)
for c, y, sup, drg, ad, cmi, beds, rpb, st, inv, pdays, ho in rows:
    H[c][y] = dict(sup=sup or 0.0, drg=drg or 0.0, ad=ad, cmi=cmi, beds=beds or 0, teach=(rpb or 0) > 0.1,
                   reg=REGION.get(st, "?"), inv=inv, days=pdays or 365, ho=bool(ho))
band = lambda b: 0 if b < 100 else 1 if b < 300 else 2


def unit(v, k="all"):
    num = {"all": v["sup"] + v["drg"], "sup": v["sup"], "drg": v["drg"]}[k]
    return num / (v["ad"] * v["cmi"]) if num > 0 and v["cmi"] and v["cmi"] > 0 else None


def build(base, end, k="all"):
    """Per hospital: inventory days at base (prior-year spend), log change base -> end, cell, base cost level."""
    out = []
    for c, ys in H.items():
        if not all(y in ys for y in (base - 1, base, end)): continue
        p, b, e = ys[base - 1], ys[base], ys[end]
        spend = (p["sup"] + p["drg"]) / p["days"]
        if not b["inv"] or b["inv"] <= 0 or spend <= 0: continue
        invd = b["inv"] / spend
        if not 1 <= invd <= 365: continue
        u0, u1 = unit(b, k), unit(e, k)
        if not u0 or not u1: continue
        out.append(dict(c=c, invd=invd, d=np.log(u1 / u0), cell=(band(b["beds"]), b["ho"], b["reg"]), u0=unit(b),
                        beds=b["beds"], teach=b["teach"]))
    if not out: return out
    q1, q3 = np.percentile([x["invd"] for x in out], [25, 75])
    for x in out: x["grp"] = "lean" if x["invd"] <= q1 else "stocked" if x["invd"] >= q3 else "mid"
    # cost level against cell peers at base, tercile
    byc = collections.defaultdict(list)
    for x in out: byc[x["cell"]].append(np.log(x["u0"]))
    for x in out:
        m = np.median(byc[x["cell"]]); x["lvl"] = np.log(x["u0"]) - m
    t1, t2 = np.percentile([x["lvl"] for x in out], [33.3, 66.7])
    for x in out: x["ter"] = 0 if x["lvl"] <= t1 else 1 if x["lvl"] <= t2 else 2
    return out


def effect(xs, grp="lean", rng=None):
    cells = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in xs: cells[x["cell"]][x["grp"]].append(x["d"])
    num = den = 0.0
    for cl, g in cells.items():
        if len(g[grp]) >= 5 and len(g["mid"]) >= 10:
            n = len(g[grp]); num += n * (np.median(g[grp]) - np.median(g["mid"])); den += n
    return num / den if den else np.nan, int(den)


def boot(xs, grp="lean", draws=1000):
    rng = np.random.default_rng(1); v = []
    for _ in range(draws):
        s = [xs[i] for i in rng.integers(0, len(xs), len(xs))]
        e, _ = effect(s, grp)
        if not np.isnan(e): v.append(e)
    return np.percentile(v, 2.5), np.percentile(v, 97.5)


pp = lambda v: f"{np.expm1(v):+.1%}" if not np.isnan(v) else "n/a"


def report(label, xs, grp="lean", ci=True):
    e, n = effect(xs, grp)
    s = f"  {label}: {pp(e)} (n {n} in cells)"
    if ci and n: lo, hi = boot(xs, grp); s += f", 95% {pp(lo)} to {pp(hi)}"
    print(s)


main = build(2019, 2021)
print(f"hospitals with 2018, 2019 and 2021: {len(main):,}")
iv = [x["invd"] for x in main]
print("inventory days p1 p5 p25 p50 p75 p95 p99:", np.round(np.percentile(iv, [1, 5, 25, 50, 75, 95, 99]), 1))
for g in ("lean", "mid", "stocked"):
    d = [x["d"] for x in main if x["grp"] == g]
    print(f"  raw median change {g}: {pp(np.median(d))} (n {len(d)})")
print("\nMain: FY2019 inventory, FY2019 -> FY2021")
report("lean quarter vs middle half", main)
report("mirror, most-stocked quarter vs middle half", main, "stocked")
print("\nPre-trend and placebo")
report("pre-trend, FY2019 inventory, FY2017 -> FY2019",
       [dict(x, d=np.log(unit(H[x["c"]][2019]) / unit(H[x["c"]][2017]))) for x in main
        if 2017 in H[x["c"]] and unit(H[x["c"]][2017])])
report("placebo, FY2015 inventory, FY2015 -> FY2017", build(2015, 2017))
print("\nPersistence")
report("FY2019 -> FY2022", build(2019, 2022))
report("FY2019 -> FY2023", build(2019, 2023))
report("FY2019 -> FY2020 (shock year, volume collapse)", build(2019, 2020), ci=False)
print("\nFalsifiers")
for t in range(3):
    report(f"FY2019 cost tercile {t} (0 = lowest against peers)", [x for x in main if x["ter"] == t], ci=False)
report("supplies and implants only", build(2019, 2021, "sup"))
report("drugs only", build(2019, 2021, "drg"))
print("\nBias")
for b, lab in ((0, "under 100 beds"), (1, "100 to 299"), (2, "300+")):
    report(lab, [x for x in main if x["cell"][0] == b], ci=False)
report("teaching", [x for x in main if x["teach"]], ci=False)
report("non-teaching", [x for x in main if not x["teach"]], ci=False)
report("system (home office)", [x for x in main if x["cell"][1]], ci=False)
report("independent", [x for x in main if not x["cell"][1]], ci=False)
