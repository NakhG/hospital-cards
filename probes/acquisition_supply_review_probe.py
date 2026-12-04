"""Thesis T13, review version: fiscal-aligned windows, internal transfers dropped, two-level bootstrap.

    HC_DATA_DIR=<data folder> python probes/acquisition_supply_review_probe.py

Written by the methods review of probes/acquisition_supply_probe.py. Windows: last two full-year reports ending before
the sale and first two beginning on or after it. "Real sales" drop events whose home office is the same before and
after (internal transfers and formalized ties). Intervals resample sold hospitals and controls within each cell.
Also rebuilds acquisitions/mergers that retire a provider number as seller plus buyer before against buyer after.
"""
import os, pathlib, collections, datetime as dt
import duckdb, numpy as np
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
REGION = {s: r for r, ss in {
    "NE": "CT ME MA NH RI VT NJ NY PA", "MW": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "S": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX PR", "W": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items()
    for s in ss.split()}
H = collections.defaultdict(dict)
ALL = collections.defaultdict(dict)  # including partial
for c, y, sup, drg, ad, cmi, beds, st, ho, part, fb, fe, osh, dis, ctl in con.sql("""
    select s.ccn, s.file_year, s.supplies_implants_cost, s.drugs_cost, s.adjusted_discharges, s.case_mix_index, s.beds,
           s.state, h.home_office_number, s.is_partial_year, h.fy_begin_date, h.fy_end_date, s.outpatient_share, s.discharges, h.control_type_code
    from fct_supply_spend s join fct_hospital_year h on h.ccn = s.ccn and h.file_year = s.file_year
    where s.facility_type = 'STH' and s.adjusted_discharges > 0""").fetchall():
    d = dict(m1=(sup or 0) + (drg or 0), den=ad * cmi if cmi else None, ad=ad, cmi=cmi, dis=dis, beds=beds or 0, state=st, ho=ho,
             fb=fb, fe=fe, osh=osh, ctl=ctl)
    ALL[c][y] = dict(d, part=part)
    if not part: H[c][y] = d
for c, y, v in con.sql("""
    with r as (select ccn, file_year, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2)
    select r.ccn, r.file_year, sum(n.value) from r join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
    where n.wksht_cd = 'A000000' and n.clmn_num = '00200'
      and (substr(n.line_num, 1, 3) in ('014', '015') or substr(n.line_num, 1, 3) between '050' and '117')
    group by 1, 2""").fetchall():
    if c in H and y in H[c]: H[c][y]["m2"] = v
sales = {c: d for c, d in con.sql("""select seller_ccn, min(effective_date) from stg_hospital_chow
    where chow_type = 'CHANGE OF OWNERSHIP' group by 1""").fetchall()}
chowdates = collections.defaultdict(list)
for c, d in con.sql("select seller_ccn, effective_date from stg_hospital_chow").fetchall(): chowdates[c].append(d)
for c, d in con.sql("select buyer_ccn, effective_date from stg_hospital_chow where buyer_ccn is not null").fetchall(): chowdates[c].append(d)
ever = set(chowdates)
band = lambda b: 0 if b < 100 else 1 if b < 300 else 2
cell = lambda v, t: (t, band(v["beds"]), REGION.get(v["state"], "?"), bool(v["ho"]))
hos = collections.defaultdict(set)
for c, ys in H.items():
    for y, v in ys.items():
        if v["ho"]: hos[(v["ho"], y)].add((c, v["state"]))

def unit(v, k):
    if k.endswith("$"):
        x = v.get(k[:-1]); return x if x and x > 0 else None
    if k in ("den", "ad", "cmi", "dis"): x = v.get(k); return x if x and x > 0 else None
    x = v.get(k)
    return x / v["den"] if x and x > 0 and v["den"] and v["den"] > 0 else None

def change_y(ys, pre, post, k):
    try: a = [unit(ys[y], k) for y in pre]; b = [unit(ys[y], k) for y in post]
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
        out.append(dict(c=c, t=t, d=d, cell=cell(v0, t), sys_after=bool(ho1), inmkt=inmkt, sys_before=bool(v0["ho"]),
                        ho0=v0["ho"], ho1=ho1, pre=(t-2, t-1), post=(t+1, t+2)))
    return out

def controls(excl):
    out = collections.defaultdict(list)
    for c, ys in H.items():
        for t in range(2012, 2023):
            if excl(c, t) : continue
            if t - 1 in ys: out[cell(ys[t - 1], t)].append(c)
    return out

never = lambda c, t: c in ever
notnear = lambda c, t: any(abs(d.year - t) <= 3 for d in chowdates.get(c, []))
CTL = {"never": controls(never), "notnear": controls(notnear)}

def effects(ev, k, ctl="never", fy=False, offs=None, keepfn=None, ret_ids=False):
    res, ids = [], []
    for e in ev:
        pre, post = (e["fpre"], e["fpost"]) if fy else e["pre"], e["post"]
        if fy: pre, post = e["fpre"], e["fpost"]
        if offs: pre, post = tuple(e["t"] + o for o in offs[0]), tuple(e["t"] + o for o in offs[1])
        if pre is None or post is None: continue
        if keepfn and not keepfn(e, pre, post): continue
        d = change_y(H[e["c"]], pre, post, k)
        if d is None: continue
        v = [x for x in (change_y(H[c], pre, post, k) for c in CTL[ctl].get(e["cell"], ())) if x is not None]
        if len(v) < 10: continue
        res.append(d - np.median(v)); ids.append(e["c"])
    return (np.array(res), ids) if ret_ids else np.array(res)

def show(lab, ev, k, **kw):
    e = effects(ev, k, **kw)
    if len(e) < 5: print(f"  {lab}: n {len(e)}"); return
    rng = np.random.default_rng(1); bs = [np.median(rng.choice(e, len(e))) for _ in range(2000)]
    print(f"  {lab}: n {len(e)}, median {np.expm1(np.median(e)):+.1%} (95% {np.expm1(np.percentile(bs, 2.5)):+.1%} to {np.expm1(np.percentile(bs, 97.5)):+.1%})")

EV = events()
# ---- 1. fiscal timing
cont = collections.Counter()
for e in EV:
    ys = ALL[e["c"]]
    for lab, yy in (("pre", e["pre"]), ("post", e["post"])):
        for y in yy:
            v = ys.get(y)
            if v is None: cont[lab+" missing"] += 1; continue
            if v["fb"] <= e["d"] <= v["fe"]: cont[f"{lab} y{y-e['t']:+d} contains sale"] += 1
            elif lab == "pre" and v["fb"] > e["d"]: cont[f"pre y{y-e['t']:+d} starts after sale"] += 1
            elif lab == "post" and v["fe"] < e["d"]: cont[f"post y{y-e['t']:+d} ends before sale"] += 1
print("1. timing contamination (138 events):", dict(cont))
# fiscal-aligned windows
for e in EV:
    ys = H[e["c"]]
    pre = sorted(y for y, v in ys.items() if v["fe"] < e["d"])[-2:]
    post = sorted(y for y, v in ys.items() if v["fb"] >= e["d"])[:2]
    e["fpre"] = tuple(pre) if len(pre) == 2 and pre[1]-pre[0] == 1 else None
    e["fpost"] = tuple(post) if len(post) == 2 and post[1]-post[0] == 1 else None
    e["clean"] = all(not (H[e["c"]].get(y, {}).get("fb", dt.date(1900,1,1)) <= e["d"] <= H[e["c"]].get(y, {}).get("fe", dt.date(1900,1,1))) for y in e["pre"]+e["post"])
    e["fyem"] = ys[e["t"]-1]["fe"].month
print("   events with fiscal-aligned windows:", sum(1 for e in EV if e["fpre"] and e["fpost"]), " original windows clean:", sum(e["clean"] for e in EV))
print("   FYE month at t-1 of events:", collections.Counter(e["fyem"] for e in EV).most_common(6))
for k, lab in (("m1", "site"), ("m2", "booking-proof")):
    print(f"== {lab}")
    show("original", EV, k)
    show("original, drop events whose window report contains the sale", EV, k, keepfn=lambda e, a, b: e["clean"])
    show("fiscal-aligned windows (last 2 full FYs ending before sale, first 2 starting on/after)", EV, k, fy=True)
    show("controls: no ownership change within +/-3 yrs (allows later-sold)", EV, k, ctl="notnear")
    show("fiscal-aligned + notnear controls", EV, k, fy=True, ctl="notnear")
# ---- survivorship / losses
lost = collections.Counter()
for e in EV:
    ys = H[e["c"]]; a = ALL[e["c"]]
    for y in e["post"]:
        if y not in ys: lost["post year missing: " + ("partial" if y in a else ("no report" if y <= 2023 else "beyond data"))] += 1
    for y in e["pre"]:
        if y not in ys: lost["pre year missing: " + ("partial" if y in a else "no report")] += 1
print("losses:", dict(lost))
# ---- intra-system 'sales'
same = [e for e in EV if e["ho0"] and e["ho1"] and e["ho0"] == e["ho1"]]
print("events with same home office before and after:", len(same), "of sys_before", sum(e["sys_before"] for e in EV))
print("inmkt n:", sum(e["inmkt"] for e in EV), " inmkt with same HO before/after:", sum(1 for e in same if e["inmkt"]))
for k in ("m1", "m2"):
    show(f"{k} excluding same-HO 'sales'", [e for e in EV if not (e["ho0"] and e["ho0"] == e["ho1"])], k)
    show(f"{k} same-HO only", same, k)
    show(f"{k} in-market excluding same-HO", [e for e in EV if e["inmkt"] and not (e["ho0"] and e["ho0"] == e["ho1"])], k)
# ---- independents: denominator decomposition and outpatient share jumps
ind = [e for e in EV if not e["sys_before"]]
def jump(e, pre, post):
    ys = H[e["c"]]; yy = sorted(set(pre + post + (e["t"],)) )
    vals = [ys[y]["osh"] for y in range(min(yy), max(yy)+1) if y in ys and ys[y]["osh"] is not None]
    return all(abs(b - a) <= 0.15 for a, b in zip(vals, vals[1:]))
for lab, ev in (("all", EV), ("independent before", ind)):
    print(f"== {lab}")
    for k in ("m1", "m2", "den", "ad", "cmi", "m1$", "m2$"):
        show(k, ev, k)
    for k in ("m1", "m2", "den", "m1$", "m2$"): show(k + " | no 15-pt outpatient-share jump in window", ev, k, keepfn=jump)
# same-sample decomposition for independents
r1, i1 = effects(ind, "m1", ret_ids=True); rd, idd = effects(ind, "den", ret_ids=True); rt, it = effects(ind, "m1$", ret_ids=True)
common = set(i1) & set(idd) & set(it)
f = lambda r, i: np.array([x for x, c in zip(r, i) if c in common])
print("same-sample independents n", len(common), "per case", np.expm1(np.median(f(r1, i1))).round(3), "den", np.expm1(np.median(f(rd, idd))).round(3), "total", np.expm1(np.median(f(rt, it))).round(3), "mean log per-case", f(r1,i1).mean().round(3), "mean log den", f(rd,idd).mean().round(3), "mean log total", f(rt,it).mean().round(3))
nj = sum(1 for e in ind if not jump(e, e["pre"], e["post"]))
print("independents with a >15pt outpatient-share jump in window:", nj, "of", len(ind))
# for independents, list largest per-case drops with components
rows = []
for e in ind:
    ys = H[e["c"]]
    if not all(y in ys for y in e["pre"] + e["post"]): continue
    g = lambda k: change_y(ys, e["pre"], e["post"], k)
    rows.append((g("m1"), g("m1$"), g("ad"), g("cmi"), g("dis"), [round(ys[y]["osh"] or -1, 2) for y in range(e["t"]-2, e["t"]+3) if y in ys], e["c"], e["t"], ys[e["t"]-1]["ctl"], H[e["c"]].get(e["t"]+1, {}).get("ctl")))
rows.sort(key=lambda r: r[0] if r[0] is not None else 9)
print("independents, raw log changes (per case, total, adj disch, CMI, discharges), outpatient share t-2..t+2, ccn, t, control type before/after")
for r in rows[:15]: print("  ", [None if x is None else round(x, 2) for x in r[:5]], r[5:])
# controls type changes for independents: public takeovers
print("independents control type before->after:", collections.Counter((r[8], r[9]) for r in rows).most_common(10))

# ---- headline runs (review) ----
import numpy as np
same = {e["c"] for e in EV if e["ho0"] and e["ho0"] == e["ho1"]}
real = [e for e in EV if e["c"] not in same]
nm = {r[0]: r[1:] for r in con.sql("select seller_ccn, seller_name, buyer_name, effective_date from stg_hospital_chow where chow_type='CHANGE OF OWNERSHIP'").fetchall()}
print("same-HO events, seller -> buyer names:")
for c in sorted(same): print("  ", c, nm[c][0][:40], "->", nm[c][1][:40])
# funnel
cs = [c for c, d in sales.items() if 2016 <= d.year <= 2022]
sth = {r[0] for r in con.sql("select distinct ccn from fct_hospital_year where facility_type='STH'").fetchall()}
print("funnel: CHOW sellers 2016-22", len(cs), "| general acute", sum(c in sth for c in cs), "| full-year t-1", len(EV),
      "| t-1 partial only", sum(1 for c in cs if c in ALL and (sales[c].year-1) in ALL[c] and (sales[c].year-1) not in H[c]))
print("control type before->after, all events:", collections.Counter(((H[e['c']][e['t']-1]['ctl']), H[e['c']].get(e['t']+1,{}).get('ctl')) for e in EV).most_common(12))
# bootstrap with controls resampled within cell
def boot(ev, k, fy=False, ctl="never", B=1000):
    rows = []
    for e in ev:
        pre, post = (e["fpre"], e["fpost"]) if fy else (e["pre"], e["post"])
        if pre is None or post is None: continue
        d = change_y(H[e["c"]], pre, post, k)
        if d is None: continue
        v = np.array([x for x in (change_y(H[c], pre, post, k) for c in CTL[ctl].get(e["cell"], ())) if x is not None])
        if len(v) < 10: continue
        rows.append((d, v))
    rng = np.random.default_rng(2); n = len(rows); bs = []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        bs.append(np.median([rows[i][0] - np.median(rng.choice(rows[i][1], len(rows[i][1]))) for i in idx]))
    pt = np.median([d - np.median(v) for d, v in rows])
    return f"n {n}, median {np.expm1(pt):+.1%} (95% {np.expm1(np.percentile(bs,2.5)):+.1%} to {np.expm1(np.percentile(bs,97.5)):+.1%})"
for k in ("m1", "m2"):
    print(k, "all, original, two-level bootstrap:", boot(EV, k))
    print(k, "real sales, fiscal-aligned, two-level:", boot(real, k, fy=True))
    print(k, "real sales, original windows, two-level:", boot(real, k))
# booking-proof on lines 30-117
for c, y, v in con.sql("""
    with r as (select ccn, file_year, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2)
    select r.ccn, r.file_year, sum(n.value) from r join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
    where n.wksht_cd = 'A000000' and n.clmn_num = '00200'
      and (substr(n.line_num, 1, 3) in ('014', '015') or substr(n.line_num, 1, 3) between '030' and '117')
    group by 1, 2""").fetchall():
    if c in H and y in H[c]: H[c][y]["m3"] = v
print("m3 (lines 30-117) real sales, fiscal-aligned, two-level:", boot(real, "m3", fy=True))
show("m3 all original", EV, "m3")
# acquisition/merger: combined entity
am = con.sql("select seller_ccn, buyer_ccn, effective_date from stg_hospital_chow where chow_type='ACQUISITION/MERGER' and year(effective_date) between 2016 and 2022").fetchall()
am_sth = [r for r in am if r[0] in H and r[1] in H]
print("A/M 2016-22:", len(am), "both CCNs general acute with reports:", len(am_sth))
res = {"m1": [], "m2": []}
for s, b, d in am_sth:
    t = d.year
    if not all(y in H[s] for y in (t-2, t-1)) or not all(y in H[b] for y in (t-2, t-1, t+1, t+2)): continue
    cl = cell(H[b][t-1], t)
    for k in res:
        def comb(ys):
            num = sum(H[c][y].get(k) or 0 for c in ys[0] for y in [ys[1]]); den = sum(H[c][ys[1]]["den"] or 0 for c in ys[0])
            return num/den if num > 0 and den > 0 else None
        a = [comb(((s, b), y)) for y in (t-2, t-1)]; p = [comb(((b,), y)) for y in (t+1, t+2)]
        if None in a or None in p: continue
        v = [x for x in (change_y(H[c], (t-2,t-1), (t+1,t+2), k) for c in CTL["never"].get(cl, ())) if x is not None]
        if len(v) < 10: continue
        res[k].append(np.log(np.mean(p)) - np.log(np.mean(a)) - np.median(v))
for k, r in res.items():
    r = np.array(r)
    if len(r): print(f"A/M combined entity {k}: n {len(r)}, median {np.expm1(np.median(r)):+.1%}, middle half {np.expm1(np.percentile(r,25)):+.1%} to {np.expm1(np.percentile(r,75)):+.1%}")
