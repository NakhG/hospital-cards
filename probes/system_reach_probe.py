"""Thesis T12 (restated after methods review): do hospitals in multi-state health systems run higher or lower cost?

    HC_DATA_DIR=<data folder> python probes/system_reach_probe.py      (run from the repository folder)

Membership and ownership come from AHRQ's Compendium (stg_ahrq_hospital), not the cost report's home office field,
which splits some systems across regional home offices (DATA_QUIRKS). Reach = states a system's hospitals span.
Residuals come from the normalization in probes/normalization_probe.py (case mix, services, size, teaching, programs,
340B, region). Gaps compare systems spanning 5+ states with single-state systems, by ownership, on several cost bases
(clinical non-salary, reimbursable cost after adjustments, all Worksheet A cost, operating expense); intervals resample
whole systems; LOO = leave one system out. Then dollars per adjusted discharge by where cost is booked, and the
spread of hospitals within systems against random groups, on residuals with state effects.
"""
import pathlib, collections, io, contextlib
import numpy as np
src = pathlib.Path("probes/normalization_probe.py").read_text(encoding="utf-8")
with contextlib.redirect_stdout(io.StringIO()):
    exec(src.split("\nrng = np.random.default_rng(11)")[0])
ctl = {(c, y): t for c, y, t in con.sql("select ccn, file_year, control_type_code from fct_hospital_year").fetchall()}
opx = {(c, y): o for c, y, o in con.sql("select ccn, file_year, operating_expense from fct_hospital_year").fetchall()}
ah = {c: (s, n, o) for c, s, n, o in con.sql("select ccn, ahrq_system_id, ahrq_system_name, ahrq_system_ownership from stg_ahrq_hospital").fetchall()}
stt = dict(con.sql("select ccn, any_value(state) from fct_hospital_year group by 1").fetchall())
sysst = collections.defaultdict(set)
for c, (s, n, o) in ah.items():
    if s and stt.get(c): sysst[s].add(stt[c])
def info(k):
    s, n, o = ah.get(k[0], (None, None, None))
    if not s: return 0, None, "NP" if ctl.get(k) not in (3, 4, 5, 6) else "FP"
    return len(sysst[s]), n, "FP" if o == "Investor-owned" else "NP"
rows = con.sql(f"""
  select f.ccn, f.file_year, n.wksht_cd, n.line_num, n.clmn_num, sum(n.value) v
  from fct_hospital_year f
  join (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1,2,3) r
    on r.ccn=f.ccn and r.fy_begin_date=f.fy_begin_date and r.fy_end_date=f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num=r.rr
  where f.file_year in (2023, 2024) and ((n.wksht_cd='A000000' and n.clmn_num in ('00100','00200','00600','00700'))
     or (n.wksht_cd='A800000' and n.line_num='01200' and n.clmn_num='00200')
     or (n.wksht_cd='A810000' and n.clmn_num in ('00400','00500') and n.line_num < '00500'))
  group by 1,2,3,4,5""").fetchall()
W = collections.defaultdict(collections.Counter)
for c, y, w, l, col, v in rows:
    k = (c, y); v = v or 0
    if w == "A800000": W[k]["a8_relorg"] += v; continue
    if w == "A810000": W[k]["a81_" + col] += v; continue
    L = int(l[:3]); g = "ag" if L == 5 else "oh" if L <= 23 else "rout" if 30 <= L <= 46 else "clin" if 50 <= L <= 117 else "nr" if 190 <= L <= 199 else "x"
    if L in (14, 15): g = "clin"
    W[k][(g, col)] += v
def resid(year, getv, log=True):
    keys, X, y = [], [], []
    for k, h in H.items():
        if k[1] != year or k not in W: continue
        f = features(h, k)
        v = getv(k) if f else None
        if v is None or (log and v <= 0): continue
        keys.append(k); X.append(f + [1.0 * bool(p340.get(k[0]))]); y.append(np.log(v / h["adj"]) if log else v / h["adj"])
    X = np.column_stack([np.ones(len(X)), np.array(X)]); y = np.array(y)
    lo, hi = np.percentile(y, [1, 99]); keep = (y > lo) & (y < hi)
    b, *_ = np.linalg.lstsq(X[keep], y[keep], rcond=None); res = y - X @ b
    return {k: r for k, r, ok in zip(keys, res, keep) if ok}
rng = np.random.default_rng(7)
def gap(r, own, log=True, verbose=False):
    a = collections.defaultdict(list); b = []
    for k, v in r.items():
        n, s, o = info(k)
        if o != own: continue
        if n >= 5: a[s].append(v)
        elif n == 1: b.append(v)
    b = np.array(b); gs = list(a.values()); d0 = np.concatenate(gs).mean() - b.mean(); ds = []
    for _ in range(1000):
        aa = np.concatenate([gs[i] for i in rng.integers(0, len(gs), len(gs))]); ds.append(aa.mean() - rng.choice(b, len(b)).mean())
    lo, hi = np.percentile(ds, [2.5, 97.5]); fx = np.expm1 if log else (lambda x: x)
    loo = [np.concatenate([g for t, g in a.items() if t != s]).mean() - b.mean() for s in a]
    fmt = (lambda x: f"{x:+.1%}") if log else (lambda x: f"{x:+.0f}")
    out = f"{fmt(fx(d0))} ({fmt(fx(lo))} to {fmt(fx(hi))}) LOO {fmt(fx(min(loo)))}..{fmt(fx(max(loo)))} n {sum(map(len, gs))}/{len(gs)} sys vs {len(b)}"
    if verbose: out += "\n      " + "; ".join(f"{s[:14]} {len(g)} {fmt(fx(np.mean(g)-b.mean()))}" for s, g in sorted(a.items(), key=lambda x: -len(x[1])))
    return out
S2 = lambda k, gs, col: sum(W[k][(g, col)] for g in gs)
R = ("ag", "oh", "rout", "clin")
meas = {"M2 clinical col2": lambda k: W[k][("clin", "00200")] or None,
        "reimb col7 (1-117, after A-8)": lambda k: S2(k, R, "00700") or None,
        "reimb col7 less A-8-1 net": lambda k: (S2(k, R, "00700") - W[k]["a8_relorg"]) or None,
        "all col7 incl NR": lambda k: sum(v for kk, v in W[k].items() if isinstance(kk, tuple) and kk[1] == "00700") or None,
        "opex G-3": lambda k: opx.get(k)}
for year in (2023, 2024):
    for own in ("NP", "FP"):
        print(f"== {year} {own} (AHRQ system), 5+ states minus 1 state")
        for n, g in meas.items(): print(f"   {n:32s} {gap(resid(year, g), own, verbose=(n.startswith('M2') and year == 2024))}")
    print(f"  dollars per adj discharge, {year}, linear residual (trimmed 1/99)")
    for n, g in {"A&G line5 col2": lambda k: W[k][("ag", "00200")], "A&G line5 col6": lambda k: W[k][("ag", "00600")],
                 "A-8 line12 related-org net": lambda k: W[k]["a8_relorg"], "A-8-1 col4 related-org cost": lambda k: W[k]["a81_00400"],
                 "clinical col2": lambda k: W[k][("clin", "00200")], "NR 190-199 col1+2": lambda k: S2(k, ("nr",), "00100") + S2(k, ("nr",), "00200")}.items():
        r = resid(year, g, log=False)
        print(f"   {n:30s} NP {gap(r, 'NP', log=False)}\n   {'':30s} FP {gap(r, 'FP', log=False)}")
# spread on state-FE residuals
iqr = lambda g: np.subtract(*np.quantile(g, [.75, .25]))
for year in (2023, 2024):
    keys, X, y = [], [], []
    sts = sorted({h["state"] for k, h in H.items() if k[1] == year})
    for k, h in H.items():
        if k[1] != year or k not in anc: continue
        f = features(h, k)
        if not f or not anc[k] or anc[k] <= 0: continue
        keys.append(k); X.append(f[:-3] + [1.0 * bool(p340.get(k[0]))] + [1.0 * (h["state"] == s) for s in sts[1:]]); y.append(np.log(anc[k] / h["adj"]))
    X = np.column_stack([np.ones(len(X)), np.array(X)]); y = np.array(y); lo, hi = np.percentile(y, [1, 99]); keep = (y > lo) & (y < hi)
    b, *_ = np.linalg.lstsq(X[keep], y[keep], rcond=None); res = y - X @ b
    r = {k: v for k, v, ok in zip(keys, res, keep) if ok}
    for lab, src_ in (("home office", lambda k: H[k]["ho"]), ("AHRQ", lambda k: ah.get(k[0], (None,))[0])):
        sysm = collections.defaultdict(list)
        for k, v in r.items():
            s = src_(k)
            if s: sysm[s].append(v)
        for bl, lo_, hi_ in (("5-20", 5, 20), ("21+", 21, 10**6)):
            gs = [np.array(g) for g in sysm.values() if lo_ <= len(g) <= hi_]; pool = np.concatenate(gs); real = np.median([iqr(g) for g in gs]); sim = []
            for _ in range(300):
                p = rng.permutation(pool); k0 = 0; s_ = []
                for g in gs: s_.append(iqr(p[k0:k0+len(g)])); k0 += len(g)
                sim.append(np.median(s_))
            print(f"spread stateFE {year} {lab:11s} {bl:5s} {len(gs):3d} sys: real {real:.3f} random {np.median(sim):.3f} p {np.mean(np.array(sim) <= real):.3f}")
