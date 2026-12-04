"""Thesis T15 after methods review: generic injectable prices by maker count, and what happens when a maker enters.

    HC_DATA_DIR=<data folder> python probes/generic_pricing_power_review_probe.py [--export site/data/drugs/pricing_power.json]

Reruns probes/generic_pricing_power_probe.py quietly, then the reviewer's fixed specification: calendar-consecutive
quarters only, makers counted on the priced (main) HCPCS code, codes shared by several molecules and unit changes
(|log change| > ln 3) dropped, and comparison against unchanged molecules in the same maker bucket. Exits cannot be
dated from public files (the crosswalk keeps a maker a median nine quarters after its NDCs stop being marketed), so
the exit results are printed for the record and not published. See THESIS_LOG.md T15 and DECISIONS.md.
"""
import sys, io, runpy, collections, contextlib, datetime, pickle, os
import numpy as np

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(os.path.join(REPO, "generic_pricing_power_probe.py"))
F = G["F"]; Q = G["Q"]; qi = G["qi"]; makers = G["makers"]; gen = G["gen"]; price = G["price"]; main = G["main"]
apps = G["apps"]; ndc = G["ndc"]; inj_anda = G["inj_anda"]; xfiles = G["xfiles"]; short_q = G["short_q"]; qmonth = G["qmonth"]
rng = np.random.default_rng(1)

cq = lambda q: q[0] * 4 + (q[1] - 1) // 3
allq = list(range(cq(Q[0]), cq(Q[-1]) + 1))
missing = [(c // 4, c % 4 * 3 + 1) for c in allq if c not in {cq(q) for q in Q}]
print("missing calendar quarters:", missing)
byc = {cq(q): q for q in Q}

# makers on the main code only, plus shared-code flags and entrant NDC start dates
mmc, shared, first_start = {}, set(), {}
src_ndcs = {}
for q in Q:
    rows = F.crosswalk(xfiles[q])
    votes = collections.defaultdict(collections.Counter)
    for r in rows:
        nd = ndc.get(r["ndc9"]); r["ai"] = None; r["bla"] = bool(nd and nd["bla"])
        if nd and nd["app"] and nd["app"] in apps:
            a = apps[nd["app"]]; r["ai"] = (nd["app"], a)
            for k in a["keys"]: votes[r["code"]][k] += 1
    for c, v in votes.items():
        tot = sum(v.values()); top = v.most_common(1)[0][1]
        if top / tot < 0.9: shared.add(c)
    cm = {c: v.most_common(1)[0][0] for c, v in votes.items()}
    M = collections.defaultdict(set); S = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        k = cm.get(r["code"])
        if not k or k not in inj_anda or r["bla"] or main.get(k) != r["code"]: continue
        if r["ai"]:
            (at, ano), a = r["ai"]
            if k not in a["keys"] or not a["inj"]: continue
            src = F.parent(a["full"] or a["applicant"])
        else:
            src = F.parent(r["labeler"])
        M[k].add(src); S[k][src].append(r["ndc9"])
    mmc[q] = {k: len(v) for k, v in M.items()}; src_ndcs[q] = S
shared_main = {k for k, c in main.items() if c in shared}
print(f"molecules whose main code is shared (<90% NDC votes to one molecule in some quarter): {len(shared_main)}")


def lp(k, q):
    p = price.get(q, {}).get(main.get(k))
    return (np.log(p["limit"]), p["dose"].upper()) if p and p["limit"] > 0 else None


def chg(k, a, b):
    if a is None or b is None: return None
    pa, pb = lp(k, a), lp(k, b)
    if not pa or not pb or pa[1] != pb[1]: return None
    return pb[0] - pa[0]


def events(cnt=makers, h=4, cal=False, comp="all", clean=False, pre=False, horizon=None, before=False, calend=False):
    """cal: q-1, q..q+h must be consecutive calendar quarters. comp: 'all' or 'bucket' (unchanged molecules with same maker count
    bucket as makers after the event, 1, 2, 3-5, 6+). clean: no other maker change from q-5 to q-1."""
    out = collections.defaultdict(list); compd = collections.defaultdict(lambda: collections.defaultdict(list))
    bk = lambda n: 1 if n == 1 else 2 if n == 2 else 3 if n <= 5 else 6
    def at(i):
        if cal:
            c = cq(Q[0]) + i
            return byc.get(c)
        return Q[i] if 0 <= i < len(Q) else None
    idx = (lambda q: cq(q) - cq(Q[0])) if cal else (lambda q: qi[q])
    rng_i = range(1, (cq(Q[-1]) - cq(Q[0]) + 1) if cal else len(Q))
    for i in rng_i:
        q0, q = at(i - 1), at(i)
        if q0 is None or q is None: continue
        if horizon is not None: a, b = at(i - 1), at(i - 1 + horizon)
        elif pre: a, b = at(i - 5), q0
        else: a, b = q0, at(i - 1 + h)
        if calend:
            if cq(q) - cq(q0) != 1: continue
            a, b = (byc.get(cq(q0) - 4), q0) if pre else (q0, byc.get(cq(q0) + h))
        if a is None or b is None: continue
        if horizon is not None and horizon < 0: a, b = b, a
        for k, n0 in cnt[q0].items():
            if k not in gen[q0]: continue
            seq = [cnt.get(at(i + j), {}).get(k) if at(i + j) else None for j in range(0, 3)]
            if None in seq: continue
            d = chg(k, a, b)
            if d is None: continue
            if horizon is not None and horizon < 0: d = -d
            ev = None
            if seq[0] < n0 and all(s < n0 for s in seq): ev = "exit"
            elif seq[0] > n0 and all(s > n0 for s in seq): ev = "entry"
            if ev:
                if clean:
                    prior = [cnt.get(at(i - 1 - j), {}).get(k) if at(i - 1 - j) else None for j in range(1, 5)]
                    if any(p is not None and p != n0 for p in prior): continue
                out[ev].append((k, q, n0, seq[0], d))
            else:
                span = [cnt.get(at(i - 1 + j), {}).get(k) if at(i - 1 + j) else None for j in range(0, h + 1)]
                if all(s == n0 for s in span):
                    compd[q]["all"].append(d); compd[q][bk(n0)].append(d)
    res = {}
    for kind, v in out.items():
        lst = []
        for k, qq, n0, n1, d in v:
            key = "all" if comp == "all" else bk(n0 if (before or kind == "entry") else n1)
            pool = compd[qq][key]
            if comp == "bucket_or_all" and len(pool) < 5: pool = compd[qq]["all"]
            if len(pool) >= (10 if comp == "all" else 5): lst.append((k, qq, n0, n1, d - np.median(pool), d))
        res[kind] = lst
    cmed = {q: np.median(v["all"]) for q, v in compd.items() if len(v["all"]) >= 10}
    return res, cmed, compd


def boot(by, stat, B=2000):
    ks = list(by)
    return np.percentile([stat(np.array([v for k in rng.choice(ks, len(ks)) for v in by[k]])) for _ in range(B)], [2.5, 97.5])


def tmean(e, p=0.1):
    e = np.sort(e); n = int(len(e) * p); return e[n:len(e) - n].mean() if len(e) > 2 * n else e.mean()


OUT = {}


def summ(lab, ev, col=4):
    if len(ev) < 5: print(f"  {lab}: n {len(ev)}"); return
    e = np.array([x[col] for x in ev]); by = collections.defaultdict(list)
    for x in ev: by[x[0]].append(x[col])
    lo, hi = boot(by, np.median); tlo, thi = boot(by, tmean, 1000)
    # molecule-level median (one value per molecule)
    mm = np.median([np.median(v) for v in by.values()])
    OUT[lab] = dict(n=len(e), molecules=len(by), median=float(np.expm1(np.median(e))), lo=float(np.expm1(lo)), hi=float(np.expm1(hi)), share_down=float(np.mean(e < 0)))
    print(f"  {lab}: n {len(e)} ({len(by)} mol), median {np.expm1(np.median(e)):+.1%} ({np.expm1(lo):+.1%} to {np.expm1(hi):+.1%}), "
          f"10%-trimmed mean {np.expm1(tmean(e)):+.1%} ({np.expm1(tlo):+.1%} to {np.expm1(thi):+.1%}), mol-median {np.expm1(mm):+.1%}, up {np.mean(e > 0):.0%}")


def sole(ev): return [x for x in ev if x[3] == 1]
def two(ev): return [x for x in ev if x[3] == 2]
def three(ev): return [x for x in ev if x[3] >= 3]


print("\n== Baseline reproduction")
E, cmed, compd = events()
summ("exit", E["exit"]); summ("exit->1", sole(E["exit"])); summ("exit->2", two(E["exit"])); summ("exit->3+", three(E["exit"])); summ("entry", E["entry"])
print("  comparison drift per q-1->q+4 (median of quarter medians):", f"{np.expm1(np.median(list(cmed.values()))):+.1%}")
print("  raw (unadjusted) exit->1 median:", f"{np.expm1(np.median([x[5] for x in sole(E['exit'])])):+.1%}")
for b in (1, 2, 3, 6):
    meds = [np.median(v[b]) for q, v in compd.items() if len(v[b]) >= 5]
    print(f"  unchanged molecules with {b}{'+' if b == 6 else '-5' if b == 3 else ''} makers: median q-1->q+4 {np.expm1(np.median(meds)) if meds else float('nan'):+.1%} over {len(meds)} quarters, n per quarter ~{np.median([len(v[b]) for v in compd.values()]):.0f}")

print("\n== Sole-source events listed")
for x in sorted(sole(E["exit"]), key=lambda x: x[4]):
    k, q, n0, n1, d, raw = x
    print(f"  {k:32s} {q} {n0}->{n1} {main[k]} {'shared' if k in shared_main else '':6s} effect {np.expm1(d):+.0%} raw {np.expm1(raw):+.0%}")

print("\n== Leave one molecule out, exit->1 median")
s = sole(E["exit"]); mols = sorted({x[0] for x in s})
lomo = {m: np.expm1(np.median([x[4] for x in s if x[0] != m])) for m in mols}
print(f"  range {min(lomo.values()):+.1%} to {max(lomo.values()):+.1%}")

print("\n== Fixes")
print("A. calendar-consecutive quarters only")
EA, _, _ = events(cal=True); summ("exit->1", sole(EA["exit"])); summ("exit->2", two(EA["exit"])); summ("exit->3+", three(EA["exit"])); summ("entry", EA["entry"])
print("B. drop shared main codes and |raw log change| > ln 3 (unit artifacts)")
f = lambda ev: [x for x in ev if x[0] not in shared_main and abs(x[5]) < np.log(3)]
summ("exit->1", f(sole(E["exit"]))); summ("exit->2", f(two(E["exit"]))); summ("exit->3+", f(three(E["exit"]))); summ("entry", f(E["entry"]))
print("C. comparison = unchanged molecules in the same maker bucket (1, 2, 3-5, 6+) as after exit / before entry")
EC, _, _ = events(comp="bucket"); summ("exit->1", sole(EC["exit"])); summ("exit->2", two(EC["exit"])); summ("exit->3+", three(EC["exit"]))
summ("entry from 1-2", [x for x in EC["entry"] if x[2] <= 2]); summ("entry all", EC["entry"])
print("D. makers counted on the priced (main) code only")
ED, _, _ = events(cnt=mmc); summ("exit->1", sole(ED["exit"])); summ("exit->2", two(ED["exit"])); summ("exit->3+", three(ED["exit"])); summ("entry", ED["entry"])
print("E. clean events (no other maker change q-5..q-1)")
EE, _, _ = events(clean=True); summ("exit->1", sole(EE["exit"])); summ("exit->3+", three(EE["exit"])); summ("entry", EE["entry"])
PE, _, _ = events(clean=True, pre=True); summ("pre-trend entry, clean", PE["entry"]); summ("pre-trend exit->1, clean", sole(PE["exit"]))
print("F. all of A+B+C+D together")
EF, _, _ = events(cnt=mmc, cal=True, comp="bucket_or_all")
summ("exit->1", f(sole(EF["exit"]))); summ("exit->2", f(two(EF["exit"]))); summ("exit->3+", f(three(EF["exit"]))); summ("entry", f(EF["entry"]))
summ("entry from 1-2", f([x for x in EF["entry"] if x[2] <= 2]))
EF8, _, _ = events(cnt=mmc, cal=True, comp="bucket_or_all", h=8); summ("entry q+8", f(EF8["entry"])); summ("exit->1 q+8", f(sole(EF8["exit"])))
PF, _, _ = events(cnt=mmc, cal=True, comp="bucket_or_all", pre=True); summ("pre-trend entry", f(PF["entry"])); summ("pre-trend exit->1", f(sole(PF["exit"])))
print("F without shortage at q-1 or q")
ns = lambda ev: [x for x in ev if not ({qmonth(Q[qi[x[1]] - 1]), qmonth(x[1])} & short_q.get(x[0], set()))]
summ("exit->1", ns(f(sole(EF["exit"])))); summ("entry", ns(f(EF["entry"])))

print("\n== Event-time profile, raw log price change from q-1 (calendar), molecules' raw change minus all-comparison median at h")
for kind, sel in (("exit->1", sole), ("entry", lambda v: v)):
    row = []
    for hz in (-4, -2, 1, 2, 3, 4, 6, 8):
        Eh, _, _ = events(cal=True, horizon=hz, h=max(hz, 4))
        v = [x[4] for x in sel(Eh[kind])] if kind in Eh else []
        row.append(f"h{hz:+d}: {np.expm1(np.median(v)):+.0%} (n{len(v)})" if v else f"h{hz:+d}: -")
    print(f"  {kind}: " + ", ".join(row))

print("\n== Listing lag: entrant NDC start-marketing date vs crosswalk quarter of first listing (calendar-consecutive entries)")
lags = []
for k, q, n0, n1, d, raw in EA["entry"]:
    i = Q.index(q); q0 = Q[i - 1]
    new = set(src_ndcs[q].get(k, {})) - set(src_ndcs[q0].get(k, {}))
    st = []
    for s in new:
        for n9 in src_ndcs[q][k][s]:
            sd = ndc.get(n9, {}).get("start", "")
            if len(sd) == 8: st.append(datetime.date(int(sd[:4]), int(sd[4:6]), int(sd[6:])))
    if st:
        lags.append((cq(q) - cq((min(st).year, min(st).month))))
if lags:
    lags = np.array(lags); print(f"  n {len(lags)}, quarters from NDC start to first crosswalk listing: p25 {np.percentile(lags,25):.0f}, median {np.median(lags):.0f}, p75 {np.percentile(lags,75):.0f}; share >4 {np.mean(lags>4):.0%}")

print("C2. comparison = unchanged molecules in the maker bucket BEFORE the exit (counterfactual: nothing happened)")
EC2, _, _ = events(comp="bucket", before=True); summ("exit->1", sole(EC2["exit"])); summ("exit->2", two(EC2["exit"])); summ("exit->3+", three(EC2["exit"]))
print("G. exit dated within one calendar quarter, outcome exactly 4 calendar quarters later (gaps allowed in between)")
from math import comb
for lab, kw in (("all-comparison", {}), ("bucket after", dict(comp="bucket_or_all")), ("bucket before", dict(comp="bucket_or_all", before=True))):
    EG, _, _ = events(calend=True, **kw)
    print(" ", lab); summ("exit->1", f(sole(EG["exit"]))); summ("exit->2", f(two(EG["exit"]))); summ("exit->3+", f(three(EG["exit"]))); summ("entry", f(EG["entry"])); summ("entry from 1-2", f([x for x in EG["entry"] if x[2] <= 2]))
EG, _, _ = events(calend=True); PG, _, _ = events(calend=True, pre=True); EG8, _, _ = events(calend=True, h=8)
summ("pre exit->1", f(sole(PG["exit"]))); summ("pre entry", f(PG["entry"])); summ("q+8 exit->1", f(sole(EG8["exit"]))); summ("q+8 entry", f(EG8["entry"]))
EGc, _, _ = events(calend=True, clean=True); PGc, _, _ = events(calend=True, clean=True, pre=True); EG8c, _, _ = events(calend=True, clean=True, h=8)
summ("clean entry", f(EGc["entry"])); summ("clean pre entry", f(PGc["entry"])); summ("clean q+8 entry", f(EG8c["entry"])); summ("clean exit->1", f(sole(EGc["exit"])))
print("window length (calendar quarters q-1 -> q+4 by index) for baseline exit->1:", collections.Counter(cq(Q[min(qi[x[1]]+3, len(Q)-1)]) - cq(Q[qi[x[1]]-1]) for x in sole(E["exit"])))
print("window length for baseline entries:", sorted(collections.Counter(cq(Q[min(qi[x[1]]+3, len(Q)-1)]) - cq(Q[qi[x[1]]-1]) for x in E["entry"]).items()))
s1 = f(sole(EG["exit"])); k = sum(x[4] > 0 for x in s1); n = len(s1)
print(f"sign test exit->1 (G, all-comparison): {k}/{n} up, two-sided p {min(1, 2*sum(comb(n,j) for j in range(max(k,n-k), n+1))/2**n):.3f}")
for x in sorted(s1, key=lambda x: x[4]): print(f"   {x[0]:30s} {x[1]} {x[2]}->{x[3]} {main[x[0]]} effect {np.expm1(x[4]):+.0%} raw {np.expm1(x[5]):+.0%}")

cs = sorted(byc)
def mk(k, c): q = byc.get(c); return makers[q].get(k) if q else None
bk = lambda n: 1 if n == 1 else 2 if n == 2 else 3 if n <= 5 else 6
# 1. annual drift by maker count, calendar exact, unchanged makers in every available quarter of the window
pool = collections.defaultdict(lambda: collections.defaultdict(list))
for c in cs:
    if c + 4 not in byc: continue
    for k, n in makers[byc[c]].items():
        if k not in gen[byc[c]]: continue
        ns_ = [mk(k, c + j) for j in range(5) if c + j in byc]
        if any(x != n for x in ns_): continue
        d = chg(k, byc[c], byc[c + 4])
        if d is not None and abs(d) < np.log(3): pool[bk(n)][k].append(d)
print("1. annual price change, molecules with unchanged makers (calendar 4 quarters), molecule bootstrap")
for b in (1, 2, 3, 6):
    by = pool[b]; e = np.concatenate([np.array(v) for v in by.values()]); lo, hi = boot(by, np.median)
    OUT[f"drift {b}"] = dict(n=len(e), molecules=len(by), median=float(np.expm1(np.median(e))), lo=float(np.expm1(lo)), hi=float(np.expm1(hi)))
    print(f"  makers {b}{'-5' if b==3 else '+' if b==6 else ''}: n {len(e)} ({len(by)} mol), median {np.expm1(np.median(e)):+.1%} ({np.expm1(lo):+.1%} to {np.expm1(hi):+.1%}), mean {np.expm1(e.mean()):+.1%}")
# market index: median change of all generic-universe molecules for calendar window (a,b)
def mkt(a, b):
    if a not in byc or b not in byc: return None
    v = [chg(k, byc[a], byc[b]) for k in makers[byc[a]] if k in gen[byc[a]]]
    v = [x for x in v if x is not None and abs(x) < np.log(3)]
    return np.median(v) if len(v) >= 20 else None
MK = {}
def mkc(a, b):
    if (a, b) not in MK: MK[(a, b)] = mkt(a, b)
    return MK[(a, b)]
# entries, calendar dated (listed quarter q with q-1 adjacent, persistent per probe)
EG, _, _ = events(calend=True)
ents = [x for x in EG["entry"] if x[0] not in shared_main]
def newstart(k, q):
    q0 = Q[qi[q] - 1]; new = set(src_ndcs[q].get(k, {})) - set(src_ndcs[q0].get(k, {})); st = []
    for s_ in new:
        for n9 in src_ndcs[q][k][s_]:
            sd = ndc.get(n9, {}).get("start", "")
            if len(sd) == 8: st.append(cq((int(sd[:4]), int(sd[4:6]))))
    return min(st) if st else None
def profile(lab, evs):
    row = []
    for h in (-4, -2, 0, 2, 4, 6, 8):
        v = []
        for k, c0 in evs:
            a, b = c0 - 1, c0 - 1 + h
            if h == 0: continue
            lo_, hi_ = min(a, b), max(a, b)
            if lo_ not in byc or hi_ not in byc: continue
            d = chg(k, byc[lo_], byc[hi_]); m = mkc(lo_, hi_)
            if d is None or m is None or abs(d) > np.log(3): continue
            v.append((d - m) * (1 if b > a else -1))
        if h == 0: row.append("h0: 0"); continue
        row.append(f"h{h:+d}: {np.expm1(np.median(v)):+.0%} (n{len(v)})" if v else f"h{h:+d}: -")
    print(f"  {lab}: " + ", ".join(row))
print("2. entry event-time profile, price relative to q-1, minus market median (all generic molecules) same window")
L = [(x[0], cq(x[1])) for x in ents]
profile("listed date, all entries", L)
profile("listed date, from 1-2 makers", [(x[0], cq(x[1])) for x in ents if x[2] <= 2])
R = [(x[0], newstart(x[0], x[1]) + 2) for x in ents if newstart(x[0], x[1]) is not None]
R12 = [(x[0], newstart(x[0], x[1]) + 2) for x in ents if x[2] <= 2 and newstart(x[0], x[1]) is not None]
print(f"  re-dated to entrant NDC start + 2 quarters (earliest bound): {len(R)} of {len(ents)} entries have a start date")
profile("re-dated, all entries", R); profile("re-dated, from 1-2 makers", R12)
print("3. entry from 1-2 makers, calendar exact, comparison same bucket as before entry")
EGb, _, _ = events(calend=True, comp="bucket_or_all"); PGb, _, _ = events(calend=True, comp="bucket_or_all", pre=True); EG8b, _, _ = events(calend=True, comp="bucket_or_all", h=8)
g = lambda ev: [x for x in ev if x[0] not in shared_main and abs(x[5]) < np.log(3)]
for lab, E_ in (("q-1->q+4", EGb), ("pre q-5->q-1", PGb), ("q-1->q+8", EG8b)):
    summ("entry from 1-2 " + lab, g([x for x in E_["entry"] if x[2] <= 2])); summ("entry from 3+ " + lab, g([x for x in E_["entry"] if x[2] >= 3])); summ("entry all " + lab, g(E_["entry"]))
EGcb, _, _ = events(calend=True, comp="bucket_or_all", clean=True); PGcb, _, _ = events(calend=True, comp="bucket_or_all", clean=True, pre=True)
summ("clean entry from 1-2 post", g([x for x in EGcb["entry"] if x[2] <= 2])); summ("clean entry from 1-2 pre", g([x for x in PGcb["entry"] if x[2] <= 2]))
print("exits by (quarter) batch sizes top:", collections.Counter(x[1] for x in events()[0]["exit"]).most_common(5))
# codes for sizing: molecules with exactly 1 listed maker in latest quarter, and entry-from-1-2 codes
last = Q[-1]
one_now = sorted({main[k] for k, n in makers[last].items() if n == 1 and k in gen[last] and k in main})
print("codes with one listed maker in", last, ":", len(one_now))

if "--export" in sys.argv:
    import json, pathlib
    path = pathlib.Path(sys.argv[sys.argv.index("--export") + 1]); path.parent.mkdir(parents=True, exist_ok=True)
    keep = {"drift_1": "drift 1", "drift_2": "drift 2", "drift_3_5": "drift 3", "drift_6": "drift 6",
            "entry12_4q": "entry from 1-2 q-1->q+4", "entry12_8q": "entry from 1-2 q-1->q+8", "entry12_pre": "entry from 1-2 pre q-5->q-1",
            "entry12_clean_4q": "clean entry from 1-2 post", "entry3_4q": "entry from 3+ q-1->q+4", "entry_all_4q": "entry all q-1->q+4",
            "entry_all_8q": "entry all q-1->q+8"}
    json.dump(dict(first=f"{Q[0][0]}Q{(Q[0][1] - 1) // 3 + 1}", last=f"{Q[-1][0]}Q{(Q[-1][1] - 1) // 3 + 1}",
                   **{k: {a: (round(b, 4) if isinstance(b, float) else b) for a, b in OUT[v].items()} for k, v in keep.items()}),
              open(path, "w"), indent=1)
    print("wrote", path)
