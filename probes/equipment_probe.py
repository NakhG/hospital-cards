"""Thesis T18: how much movable equipment hospitals buy, and whether purchases follow last year's operating margin.

    HC_DATA_DIR=<data folder> python probes/equipment_probe.py [--export site/data/inputs/equipment.json]

Field: Worksheet A-7 Part I line 6 (major movable equipment): col 2 purchases, col 4 total acquisitions, begin and end
balances; Part III line 2 col 9 depreciation and col 10 lease cost. Movable equipment covers medical equipment and also
IT hardware, furniture and vehicles; health IT designated assets (line 7) are not in it.
Cleaning (fixed in THESIS_LOG.md T18 before results): IPPS hospitals, full-year reports; drop hospital-years where
purchases exceed total acquisitions by over 1%, purchases exceed 3x the opening balance, the opening balance is under
10% of the ending one (equipment taken on at a change of owner, booked as purchases), or a change of ownership falls
within a year either side.
Test: purchases in t and t+1 over operating expense in t-1, on operating margin in t-1, hospital and year fixed effects,
2012-2019, hospital-cluster bootstrap. Pass rules in THESIS_LOG.md T18.
"""
import os, sys, json, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)

rows = con.execute("""
  select ccn, file_year, movable_equip_purchases p, movable_equip_acquisitions acq, movable_equip_begin b, movable_equip_end e,
         movable_equip_depreciation dep, movable_equip_lease_cost lease, operating_expense opex, operating_income oi,
         net_patient_revenue npr, beds, has_home_office sys, movable_equip_balance_sheet gross, abs(movable_equip_accum_depreciation) accum
  from fct_hospital_year
  where substr(ccn,3,2) between '00' and '08' and not is_partial_year and file_year between 2011 and 2024""").fetchall()
cols = ["ccn", "y", "p", "acq", "b", "e", "dep", "lease", "opex", "oi", "npr", "beds", "sys", "gross", "accum"]
H = {(r[0], r[1]): dict(zip(cols, r)) for r in rows}
chow = collections.defaultdict(set)
for s, b, d in con.execute("select seller_ccn, buyer_ccn, effective_date from stg_hospital_chow where effective_date is not null").fetchall():
    for c in (s, b):
        if c: chow[c].add(d.year)

# ---- cleaning -----------------------------------------------------------------------------------------------
drop = collections.Counter()
for k, h in H.items():
    why = None
    if h["p"] is None: why = "purchases blank"
    elif h["acq"] is not None and h["p"] > 1.01 * h["acq"] + 1: why = "purchases above total acquisitions"
    elif h["b"] and h["p"] > 3 * h["b"]: why = "purchases over 3x opening balance"
    elif h["e"] and (h["b"] or 0) < 0.1 * h["e"]: why = "opening balance under 10% of ending"
    elif any(abs(h["y"] - yy) <= 1 for yy in chow.get(h["ccn"], ())): why = "change of owner within a year"
    h["ok"] = why is None
    drop[why or "kept"] += 1
print("Cleaning, IPPS full-year reports 2011-2024:", dict(drop))

# ---- descriptive --------------------------------------------------------------------------------------------
years = list(range(2011, 2025))
desc = []
print("\nMovable equipment purchases, cleaned (same rules each year)")
for y in years:
    ok = [h for (c, yy), h in H.items() if yy == y and h["ok"] and h["opex"] and h["opex"] > 1e7]
    allp = [h for (c, yy), h in H.items() if yy == y and h["p"] is not None]
    sh = np.array([h["p"] / h["opex"] for h in ok])
    tot = sum(h["p"] for h in ok); ox = sum(h["opex"] for h in ok)
    lease = sum(h["lease"] or 0 for h in ok); dep = sum(h["dep"] or 0 for h in ok)
    ob = [h for h in ok if h["b"] and h["b"] > 0]
    replace = sum(h["p"] for h in ob) / sum(h["b"] for h in ob)          # purchases over opening equipment cost
    ag = [h for h in ok if h["gross"] and h["accum"] and 0 < h["accum"] <= 1.2 * h["gross"]]
    age = sum(h["accum"] for h in ag) / sum(h["gross"] for h in ag)        # accumulated depreciation over cost (balance sheet)
    desc.append(dict(year=y, hospitals=len(ok), purchases=round(tot), opex=round(ox), share=tot / ox, median_share=float(np.median(sh)),
                     lease=round(lease), depreciation=round(dep), raw_purchases=round(sum(h["p"] for h in allp)),
                     replacement=replace, worn=age, per_hospital=tot / len(ok), opex_per_hospital=ox / len(ok)))
    print(f"  {y}: n {len(ok):5d}  purchases ${tot / 1e9:5.1f}B ({tot / ox:.2%} of opex; median {np.median(sh):.2%})  "
          f"lease ${lease / 1e9:4.1f}B  purchases/depreciation {tot / dep:.2f}  purchases/opening cost {replace:.3f}  worn {age:.2f}  raw ${sum(h['p'] for h in allp) / 1e9:5.1f}B")

# same hospitals: clean in 2011, 2015, 2019 and 2024
P_ = [c for c in {c for c, _ in H} if all(H.get((c, y)) and H[c, y]["ok"] and (H[c, y]["opex"] or 0) > 1e7 for y in (2011, 2015, 2019, 2024))]
panel = []
for y in (2011, 2015, 2019, 2024):
    hs = [H[c, y] for c in P_]
    t, o = sum(h["p"] for h in hs), sum(h["opex"] for h in hs)
    panel.append(dict(year=y, share=t / o, median_share=float(np.median([h["p"] / h["opex"] for h in hs])), purchases=round(t), opex=round(o)))
print(f"Same {len(P_):,} hospitals: " + "  ".join(f"{r['year']} {r['share']:.2%} (median {r['median_share']:.2%})" for r in panel)
      + f"; purchases x{panel[-1]['purchases'] / panel[0]['purchases']:.2f}, operating expense x{panel[-1]['opex'] / panel[0]['opex']:.2f}")

# ---- test ---------------------------------------------------------------------------------------------------
def margin(h):
    return h["oi"] / h["npr"] if h and h["npr"] and h["npr"] > 1e7 and h["oi"] is not None else None


_mo = collections.defaultdict(list)
for (c, y), h in H.items():
    if 2011 <= y <= 2019 and h["opex"] and h["opex"] > 1e7: _mo[c].append(h["opex"])
mean_opex = {c: float(np.mean(v)) for c, v in _mo.items()}  # neutral scale: no shared term with the margin
obs = []
for (c, y), h in H.items():
    if not (2012 <= y <= 2019): continue
    h0, h1, h2 = H.get((c, y - 1)), H.get((c, y + 1)), H.get((c, y + 2))
    if not (h["ok"] and h1 and h1["ok"] and h0 and h0["opex"] and h0["opex"] > 1e7): continue
    m0, m2 = margin(h0), margin(h2)
    if m0 is None: continue
    dep2 = (h["dep"] or 0) + (h1["dep"] or 0)
    obs.append(dict(c=c, y=y, Y=(h["p"] + h1["p"]) / h0["opex"], m=m0, lead=m2, Yn=(h["p"] + h1["p"]) / mean_opex[c] if mean_opex.get(c) else None,
                    lag2=margin(H.get((c, y - 3))), Yd=(h["p"] + h1["p"]) / dep2 if dep2 > 0 else None,
                    sys=bool(h["sys"]), beds=h["beds"] or 0))
base_n = sum(1 for (c, y), h in H.items() if 2012 <= y <= 2019)
print(f"\nTest sample: {len(obs):,} hospital-years of {base_n:,} IPPS full-year reports 2012-2019 ({len(obs) / base_n:.0%})")
lo, hi = np.percentile([o["m"] for o in obs], [1, 99])
ylo, yhi = np.percentile([o["Y"] for o in obs], [1, 99])
dlo, dhi = np.percentile([o["Yd"] for o in obs if o["Yd"] is not None], [1, 99])
nlo, nhi = np.percentile([o["Yn"] for o in obs if o["Yn"] is not None], [1, 99])
for o in obs:
    o["Y_raw"], o["m_raw"] = o["Y"], o["m"]
    if o["Yn"] is not None: o["Yn"] = min(max(o["Yn"], nlo), nhi)
    if o["lag2"] is not None: o["lag2"] = min(max(o["lag2"], lo), hi)
    o["m"] = min(max(o["m"], lo), hi); o["Y"] = min(max(o["Y"], ylo), yhi)
    if o["Yd"] is not None: o["Yd"] = min(max(o["Yd"], dlo), dhi)
    if o["lead"] is not None: o["lead"] = min(max(o["lead"], lo), hi)
bed_med = float(np.median([o["beds"] for o in obs]))


def twfe(sample, x="m", yk="Y", iters=30):
    """Slope of yk on x with hospital and year fixed effects (alternating demeaning)."""
    s = [o for o in sample if o[x] is not None and o[yk] is not None]
    if len(s) < 200: return None
    X = np.array([o[x] for o in s], float); Y = np.array([o[yk] for o in s], float)
    hi_ = np.unique([o["c"] for o in s], return_inverse=True)[1]; yi = np.unique([o["y"] for o in s], return_inverse=True)[1]
    for _ in range(iters):
        for g in (hi_, yi):
            for v in (X, Y):
                v -= (np.bincount(g, v) / np.bincount(g))[g]
    return float(X @ Y / (X @ X)), float(np.mean([o[yk] for o in s]))


rng = np.random.default_rng(18)


def boot(sample, f, B=300):
    """Hospital-cluster bootstrap over the given sample (not the full one)."""
    byc = collections.defaultdict(list)
    for o in sample: byc[o["c"]].append(o)
    keys = sorted(byc); out = []
    for _ in range(B):
        samp = []
        for i, k in enumerate(rng.choice(keys, len(keys))):
            samp += [dict(o, c=f"{o['c']}_{i}") for o in byc[k]]
        r = f(samp)
        if r is not None: out.append(r)
    return np.percentile(out, [2.5, 97.5])


res = {}
def report(name, sample, x="m", yk="Y", ci=True):
    r = twfe(sample, x, yk)
    if r is None: print(f"  {name}: too few"); return None
    b, mean = r
    c = boot(sample, lambda s: (twfe(s, x, yk) or (None,))[0]) if ci else (np.nan, np.nan)
    # effect of a 1-point margin fall on purchases, as a share of mean purchases
    print(f"  {name}: slope {b:+.4f} (95% {c[0]:+.4f} to {c[1]:+.4f})  mean {mean:.4f}  1-point margin fall -> {-0.01 * b / mean:+.1%} of purchases")
    res[name] = dict(slope=b, lo=float(c[0]), hi=float(c[1]), mean=mean, per_point=-0.01 * b / mean)
    return b

print("\nPurchases (t, t+1) over opex (t-1) on operating margin (t-1); hospital and year fixed effects")
b = report("pooled 2012-2019", obs)
report("reverse: margin t+2", obs, x="lead")
report("2012-2015", [o for o in obs if o["y"] <= 2015])
report("2016-2019", [o for o in obs if o["y"] >= 2016])
report("system hospitals", [o for o in obs if o["sys"]])
report("independent", [o for o in obs if not o["sys"]])
report("larger half by beds", [o for o in obs if o["beds"] >= bed_med])
report("smaller half by beds", [o for o in obs if o["beds"] < bed_med])
report("outcome purchases over depreciation", obs, yk="Yd")
print("After methods review (not pre-registered; reported as robustness)")
report("neutral scale: purchases over the hospital's mean 2011-19 opex", obs, yk="Yn")
report("neutral scale, independent", [o for o in obs if not o["sys"]], yk="Yn")
report("no winsorizing", obs, x="m_raw", yk="Y_raw")

# An instrumented check (margin in t-1 by margin in t-3) was unstable here (slope 2.7, 95% -5.1 to +5.3) and is not reported.

if "--export" in sys.argv:
    out = pathlib.Path(sys.argv[sys.argv.index("--export") + 1]); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(cleaning=dict(drop), years=desc, panel=panel, panel_n=len(P_), test=res, sample=len(obs), base=base_n), indent=1), encoding="utf-8")
    print(f"wrote {out}")
