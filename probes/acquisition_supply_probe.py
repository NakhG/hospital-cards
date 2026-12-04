"""Thesis T13: do acquisitions cut supply spend by a large amount?

    HC_DATA_DIR=<data folder> python probes/acquisition_supply_probe.py

Sales: CMS change-of-ownership records (type CHANGE OF OWNERSHIP, provider number kept), effective 2016 to 2022,
general acute hospitals. t = calendar year of the sale; before = mean of t-2, t-1; after = mean of t+1, t+2.
Controls: never sold 2016-2026, same t, bed band, census region, home-office status at t-1. Outcomes per adjusted
discharge x Medicare case mix index: site measure (Worksheet A col 7 supplies, implants, drugs) and booking-proof
non-salary clinical cost (Worksheet A col 2, lines 14, 15, 50-117). Tests fixed in THESIS_LOG.md T13.
"""
import os, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
REGION = {s: r for r, ss in {
    "NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "S": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items()
    for s in ss.split()}
H = collections.defaultdict(dict)
for c, y, sup, drg, ad, cmi, beds, st, ho in con.sql("""
    select s.ccn, s.file_year, s.supplies_implants_cost, s.drugs_cost, s.adjusted_discharges, s.case_mix_index, s.beds,
           s.state, h.home_office_number
    from fct_supply_spend s join fct_hospital_year h on h.ccn = s.ccn and h.file_year = s.file_year
    where s.facility_type = 'STH' and not s.is_partial_year and s.adjusted_discharges > 0""").fetchall():
    H[c][y] = dict(m1=(sup or 0) + (drg or 0), den=ad * cmi if cmi else None, beds=beds or 0, state=st, ho=ho)
for c, y, v in con.sql("""
    with r as (select ccn, file_year, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2)
    select r.ccn, r.file_year, sum(n.value) from r join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
    where n.wksht_cd = 'A000000' and n.clmn_num = '00200'
      and (substr(n.line_num, 1, 3) in ('014', '015') or substr(n.line_num, 1, 3) between '050' and '117')
    group by 1, 2""").fetchall():
    if c in H and y in H[c]: H[c][y]["m2"] = v
sales = {c: d for c, d in con.sql("""select seller_ccn, min(effective_date) from stg_hospital_chow
    where chow_type = 'CHANGE OF OWNERSHIP' group by 1""").fetchall()}
ever = set(con.sql("select seller_ccn from stg_hospital_chow union select buyer_ccn from stg_hospital_chow where buyer_ccn is not null").fetchall())
ever = {x[0] for x in ever}
band = lambda b: 0 if b < 100 else 1 if b < 300 else 2
cell = lambda v, t: (t, band(v["beds"]), REGION.get(v["state"], "?"), bool(v["ho"]))
# home office -> states with a general acute hospital, by year
hos = collections.defaultdict(set)
for c, ys in H.items():
    for y, v in ys.items():
        if v["ho"]: hos[(v["ho"], y)].add((c, v["state"]))


def unit(v, k):
    if k.endswith("$"):                                   # total dollars, no denominator
        x = v.get(k[:-1]); return x if x and x > 0 else None
    if k == "den": return v["den"] if v["den"] and v["den"] > 0 else None
    x = v.get(k)
    return x / v["den"] if x and x > 0 and v["den"] and v["den"] > 0 else None


def change(ys, t, k, pre=(-2, -1), post=(1, 2)):
    try: a = [unit(ys[t + d], k) for d in pre]; b = [unit(ys[t + d], k) for d in post]
    except KeyError: return None
    if None in a or None in b: return None
    return np.log(np.mean(b)) - np.log(np.mean(a))


def events(shift=0):
    out = []
    for c, d in sales.items():
        if c not in H or not 2016 <= d.year <= 2022: continue
        t = d.year - shift; ys = H[c]
        if t - 1 not in ys: continue
        v0 = ys[t - 1]; after = ys.get(t + 1, {})
        ho1 = after.get("ho")
        inmkt = bool(ho1) and any(s == v0["state"] and cc != c for cc, s in hos.get((ho1, t - 1), ()))
        out.append(dict(c=c, t=t, cell=cell(v0, t), sys_after=bool(ho1), inmkt=inmkt, sys_before=bool(v0["ho"])))
    return out


def controls():
    out = collections.defaultdict(list)
    for c, ys in H.items():
        if c in ever: continue
        for t in range(2016, 2023):
            if t - 1 in ys: out[cell(ys[t - 1], t)].append(c)
    return out


CTL = controls()


def effects(ev, k, pre=(-2, -1), post=(1, 2)):
    cm = {}
    res = []
    for e in ev:
        d = change(H[e["c"]], e["t"], k, pre, post)
        if d is None: continue
        if e["cell"] not in cm:
            v = [x for x in (change(H[c], e["t"], k, pre, post) for c in CTL.get(e["cell"], ())) if x is not None]
            cm[e["cell"]] = np.median(v) if len(v) >= 10 else None
        if cm[e["cell"]] is not None: res.append(d - cm[e["cell"]])
    return np.array(res)


def show(lab, ev, k, **kw):
    e = effects(ev, k, **kw)
    if len(e) < 5: print(f"  {lab}: n {len(e)}"); return
    rng = np.random.default_rng(1); bs = [np.median(rng.choice(e, len(e))) for _ in range(2000)]
    print(f"  {lab}: n {len(e)}, median {np.expm1(np.median(e)):+.1%} (95% {np.expm1(np.percentile(bs, 2.5)):+.1%} to {np.expm1(np.percentile(bs, 97.5)):+.1%}), middle half {np.expm1(np.percentile(e, 25)):+.1%} to {np.expm1(np.percentile(e, 75)):+.1%}")


EV = events()
print(f"sold general acute hospitals 2016-2022 with a report at t-1: {len(EV)}")
for k, lab in (("m1", "site measure (supplies, implants, drugs)"), ("m2", "booking-proof non-salary clinical cost")):
    print(f"\n== {lab}")
    show("all sales", EV, k)
    show("pre-trend (t-4,t-3 to t-2,t-1)", EV, k, pre=(-4, -3), post=(-2, -1))
    show("persistence (to t+3, t+4)", EV, k, post=(3, 4))
    show("placebo, sale year moved 3 years earlier", events(3), k)
    show("buyer is a system (home office after)", [e for e in EV if e["sys_after"]], k)
    show("no home office after", [e for e in EV if not e["sys_after"]], k)
    show("in-market buyer", [e for e in EV if e["inmkt"]], k)
    show("out-of-market system buyer", [e for e in EV if e["sys_after"] and not e["inmkt"]], k)
    show("independent before", [e for e in EV if not e["sys_before"]], k)
    show("system before", [e for e in EV if e["sys_before"]], k)
print("\n== denominator and total-dollar checks (all sales; independent before)")
for k, lab in (("den", "adjusted discharges x case mix"), ("m1$", "site measure, total dollars"), ("m2$", "booking-proof, total dollars")):
    show(f"{lab}, all", EV, k); show(f"{lab}, independent before", [e for e in EV if not e["sys_before"]], k)
