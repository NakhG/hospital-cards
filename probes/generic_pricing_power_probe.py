"""Thesis T15: when a generic injectable loses a maker, does its net price rise?

    HC_DATA_DIR=<data folder> python probes/generic_pricing_power_probe.py

Reuses the molecule, maker and file readers of probes/drug_fragility_probe.py. Makers per molecule per quarter from
each quarterly CMS ASP NDC-HCPCS crosswalk; price = ASP payment limit per billing unit of the molecule's main HCPCS
code (106% of the manufacturers' average sales price net of discounts, all US purchasers; reflects sales two quarters
earlier). Exit at q: makers at q below q-1 and still below at q+1 and q+2. Outcome: log price change q-1 -> q+4 minus
the median change of molecules with an unchanged maker count over q-1..q+4 in the same quarter. Tests in THESIS_LOG T15.
"""
import sys, pathlib, collections, re
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import drug_fragility_probe as F

rng = np.random.default_rng(15)
apps, inj_anda = F.load_ob()
ndc = F.load_ndc()
xfiles, pfiles = F.asp_dirs("x"), F.asp_dirs("p")
Q = sorted(set(xfiles) & set(pfiles))
qi = {q: i for i, q in enumerate(Q)}
print(f"quarters with both crosswalk and price file: {len(Q)} ({Q[0]} to {Q[-1]}); missing crosswalks fill nothing")

makers, labelers, gen, code = {}, {}, {}, {}
for q in Q:
    rows = F.crosswalk(xfiles[q])
    votes = collections.defaultdict(collections.Counter); ccount = collections.defaultdict(collections.Counter)
    for r in rows:
        nd = ndc.get(r["ndc9"]); r["ai"] = None; r["bla"] = bool(nd and nd["bla"])
        if nd and nd["app"] and nd["app"] in apps:
            a = apps[nd["app"]]; r["ai"] = (nd["app"], a)
            for k in a["keys"]: votes[r["code"]][k] += 1
    cm = {c: v.most_common(1)[0][0] for c, v in votes.items()}
    M = collections.defaultdict(set); L = collections.defaultdict(set); G = set()
    for r in rows:
        k = cm.get(r["code"])
        if not k or k not in inj_anda or r["bla"]: continue
        if r["ai"]:
            (at, ano), a = r["ai"]
            if k not in a["keys"] or not a["inj"]: continue
            src = F.parent(a["full"] or a["applicant"])
            if at == "A": G.add(k)
        else:
            src = F.parent(r["labeler"])
        M[k].add(src); L[k].add(r["ndc"][:5]); ccount[k][r["code"]] += 1
    makers[q] = {k: len(v) for k, v in M.items()}; labelers[q] = {k: len(v) for k, v in L.items()}; gen[q] = G
    code[q] = {k: c.most_common(1)[0][0] for k, c in ccount.items()}
price = {q: F.prices(pfiles[q]) for q in Q}

# main code per molecule: the most common main code across quarters, so the price series is one code
mc = collections.defaultdict(collections.Counter)
for q in Q:
    for k, c in code[q].items(): mc[k][c] += 1
main = {k: c.most_common(1)[0][0] for k, c in mc.items()}


def lp(k, q):
    p = price.get(q, {}).get(main.get(k))
    return (np.log(p["limit"]), p["dose"].upper()) if p and p["limit"] > 0 else None


def chg(k, a, b):
    if a not in qi or b not in qi: return None
    pa, pb = lp(k, a), lp(k, b)
    if not pa or not pb or pa[1] != pb[1]: return None
    return pb[0] - pa[0]


def at(i): return Q[i] if 0 <= i < len(Q) else None


snaps = F.snapshots()
short_q = collections.defaultdict(set)
for d, cur in snaps.items():
    for k, forms in cur.items():
        if {f for f, _ in forms} & {"inj", "unk"}: short_q[k].add((d.year, (d.month - 1) // 3 * 3 + 1))
qmonth = lambda q: (q[0], (q[1] - 1) // 3 * 3 + 1)


def events(cnt=makers, h=4, pre=False):
    """Exit and entry events and same-quarter comparison changes. Returns dict kind -> list of (k, q, n_before, n_after, d)."""
    out = collections.defaultdict(list); comp = collections.defaultdict(list)
    for i in range(1, len(Q)):
        q0, q = Q[i - 1], Q[i]
        a, b = (at(i - 5), q0) if pre else (q0, at(i - 1 + h))
        if a is None or b is None: continue
        for k, n0 in cnt[q0].items():
            if k not in gen[q0]: continue
            seq = [cnt.get(at(i + j), {}).get(k) for j in range(0, 3)]
            if None in seq: continue
            d = chg(k, a, b)
            if d is None: continue
            if seq[0] < n0 and all(s < n0 for s in seq): out["exit"].append((k, q, n0, seq[0], d))
            elif seq[0] > n0 and all(s > n0 for s in seq): out["entry"].append((k, q, n0, seq[0], d))
            else:
                span = [cnt.get(at(i - 1 + j), {}).get(k) for j in range(0, h + 1)]
                if all(s == n0 for s in span): comp[q].append(d)
    cmed = {q: np.median(v) for q, v in comp.items() if len(v) >= 10}
    return {kind: [(k, q, n0, n1, d - cmed[q]) for k, q, n0, n1, d in v if q in cmed] for kind, v in out.items()}, cmed


def summ(lab, ev, B=2000):
    if len(ev) < 5: print(f"  {lab}: n {len(ev)}"); return None
    e = np.array([x[4] for x in ev]); by = collections.defaultdict(list)
    for x in ev: by[x[0]].append(x[4])
    ks = list(by); bs = [np.median([v for k in rng.choice(ks, len(ks)) for v in by[k]]) for _ in range(B)]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    print(f"  {lab}: n {len(e)} ({len(ks)} molecules), median {np.expm1(np.median(e)):+.1%} (95% {np.expm1(lo):+.1%} to {np.expm1(hi):+.1%}), "
          f"mean {np.expm1(np.mean(e)):+.1%}, share up {np.mean(e > 0):.0%}, middle half {np.expm1(np.percentile(e, 25)):+.1%} to {np.expm1(np.percentile(e, 75)):+.1%}")
    return np.median(e)


E, cmed = events()
ex, en = E["exit"], E["entry"]
print(f"\nexit events {len(ex)}, entry events {len(en)}, comparison quarters {len(cmed)}")
print("  exits by year:", dict(sorted(collections.Counter(q[0] for k, q, *_ in ex).items())))
print("  exits by makers before:", dict(sorted(collections.Counter(min(n0, 6) for k, q, n0, *_ in ex).items())))
print("\nMain, q-1 -> q+4 against unchanged-maker molecules the same quarter")
summ("exit", ex)
print("Gradient by makers after exit")
summ("  1 maker left", [x for x in ex if x[3] == 1]); summ("  2 makers left", [x for x in ex if x[3] == 2]); summ("  3+ left", [x for x in ex if x[3] >= 3])
print("Mirror")
summ("entry", en)
summ("  entry from 1 or 2 makers", [x for x in en if x[2] <= 2]); summ("  entry from 3+", [x for x in en if x[2] >= 3])
print("Pre-trend, q-5 -> q-1")
P, _ = events(pre=True); summ("exit", P["exit"]); summ("entry", P["entry"])
print("Persistence, q-1 -> q+8")
L8, _ = events(h=8); summ("exit", L8["exit"]); summ("entry", L8["entry"])
print("Falsifier 6a: no FDA shortage listing at q-1 or q")
ns = lambda ev: [x for x in ev if not ({qmonth(Q[qi[x[1]] - 1]), qmonth(x[1])} & short_q.get(x[0], set()))]
summ("exit", ns(ex)); summ("entry", ns(en))
print("Falsifier 6b: raw labeler counts")
EL, _ = events(cnt=labelers); summ("exit", EL["exit"]); summ("entry", EL["entry"])
print("Falsifier 6c: leave one year out (exit median)")
print("  " + ", ".join(f"-{y}: {np.expm1(np.median([x[4] for x in ex if x[1][0] != y])):+.1%}" for y in sorted({x[1][0] for x in ex})))
print("Bias: price-per-unit tercile at q-1")
pv = {x: lp(x[0], Q[qi[x[1]] - 1]) for x in ex}
vals = [v[0] for v in pv.values() if v]
t1, t2 = np.percentile(vals, [33.3, 66.7])
for lab, f in (("cheapest third", lambda v: v <= t1), ("middle", lambda v: t1 < v <= t2), ("dearest third", lambda v: v > t2)):
    summ(lab, [x for x in ex if pv[x] and f(pv[x][0])], B=500)
print("\nAnomalies: 10 largest and 10 smallest exit effects")
for x in sorted(ex, key=lambda x: x[4])[:10] + sorted(ex, key=lambda x: -x[4])[:10]:
    k, q, n0, n1, d = x
    print(f"  {k:36s} {q} makers {n0}->{n1} code {main.get(k)} effect {np.expm1(d):+.0%}")
