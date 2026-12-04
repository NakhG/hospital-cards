"""Thesis T9: inventory snapshot dated against the March 2020 shock (follow-up to T8, probes/lean_covid_probe.py).

    HC_DATA_DIR=<data folder> python probes/lean_covid_timing_probe.py

Base = last full-year report ending before the shock date; inventory days = inventory / (the report before's supplies,
implants and drugs per day). Outcome = log change in supplies + implants + drugs per adjusted discharge x Medicare case
mix, base to the first full-year report beginning on or after the shock date. Effect = lean-quarter minus middle-half
median change inside bed band x home office x region cells. Placebo: shock date moved back one year.
"""
import os, pathlib, collections, datetime as dt
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
REGION = {s: r for r, ss in {
    "NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "S": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items()
    for s in ss.split()}
R = collections.defaultdict(list)
for c, b, e, sup, drg, ad, cmi, beds, st, inv, pdays, ho in con.sql("""
  select s.ccn, h.fy_begin_date, h.fy_end_date, s.supplies_implants_cost, s.drugs_cost, s.adjusted_discharges,
         s.case_mix_index, s.beds, s.state, h.inventory, h.period_days, h.has_home_office
  from fct_supply_spend s join fct_hospital_year h on h.ccn = s.ccn and h.file_year = s.file_year
  where s.facility_type = 'STH' and not s.is_partial_year and s.adjusted_discharges > 0""").fetchall():
    R[c].append(dict(b=b, e=e, sd=(sup or 0) + (drg or 0), den=ad * cmi if cmi else None, beds=beds or 0,
                     reg=REGION.get(st, "?"), inv=inv, days=pdays or 365, ho=bool(ho)))
for c in R: R[c].sort(key=lambda r: r["e"])
band = lambda b: 0 if b < 100 else 1 if b < 300 else 2
unit = lambda r: r["sd"] / r["den"] if r["sd"] > 0 and r["den"] and r["den"] > 0 else None


def build(shock):
    out = []
    for c, rs in R.items():
        before = [i for i, r in enumerate(rs) if r["e"] < shock]
        after = [r for r in rs if r["b"] >= shock]
        if not before or not after or before[-1] < 2: continue
        i = before[-1]; base, prev, prev2, post = rs[i], rs[i - 1], rs[i - 2], after[0]
        spend = prev["sd"] / prev["days"]
        if not base["inv"] or base["inv"] <= 0 or spend <= 0: continue
        invd = base["inv"] / spend
        u = [unit(x) for x in (prev, base, post)]
        if not 1 <= invd <= 365 or None in u: continue
        months = (shock.year - base["e"].year) * 12 + shock.month - base["e"].month
        out.append(dict(c=c, invd=invd, d=np.log(u[2] / u[1]), pre=np.log(u[1] / u[0]), months=months,
                        cell=(band(base["beds"]), base["ho"], base["reg"])))
    q1, q3 = np.percentile([x["invd"] for x in out], [25, 75])
    for x in out: x["grp"] = "lean" if x["invd"] <= q1 else "stocked" if x["invd"] >= q3 else "mid"
    return out


def effect(xs, key="d", grp="lean"):
    cells = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in xs: cells[x["cell"]][x["grp"]].append(x[key])
    num = den = 0.0
    for g in cells.values():
        if len(g[grp]) >= 5 and len(g["mid"]) >= 10:
            n = len(g[grp]); num += n * (np.median(g[grp]) - np.median(g["mid"])); den += n
    return (num / den if den else np.nan), int(den)


def report(lab, xs, key="d", grp="lean"):
    e, n = effect(xs, key, grp); rng = np.random.default_rng(1); v = []
    for _ in range(1000):
        s = [xs[i] for i in rng.integers(0, len(xs), len(xs))]; b, _ = effect(s, key, grp)
        if not np.isnan(b): v.append(b)
    print(f"  {lab}: {np.expm1(e):+.1%} (n {n}), 95% {np.expm1(np.percentile(v, 2.5)):+.1%} to {np.expm1(np.percentile(v, 97.5)):+.1%}")


for lab, shock in (("shock 2020-03-01", dt.date(2020, 3, 1)), ("placebo 2019-03-01", dt.date(2019, 3, 1))):
    xs = build(shock)
    print(f"\n== {lab}: {len(xs)} hospitals; months from base end to shock: {collections.Counter(min(x['months'], 12) for x in xs).most_common(6)}")
    report("lean quarter vs middle half", xs)
    report("pre-trend (report before base to base)", xs, "pre")
    report("mirror, most-stocked quarter", xs, grp="stocked")
    report("base ended 0-3 months before", [x for x in xs if x["months"] <= 3])
    report("base ended 4-9 months before", [x for x in xs if 4 <= x["months"] <= 9])
