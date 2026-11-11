"""Questions a healthcare PE operating partner and an operations lead would ask of the benchmark.

    python probes/persona_probe.py

Uses the supply benchmark (export/benchmark.py) on general acute hospitals,
peers matched on case mix, 2013 onward. Gap = (unit cost - peer median) x volume,
for supplies and implants plus drugs (the two lines that carry the dollars).
Gaps beyond the booking-difference bounds are excluded throughout.

  A. Is a gap chronic or noise?   Persistence of gap rank over 1, 3 and 5 years.
  B. Does closing the gap matter?  Hospitals where the supply gap is larger than
                                   their operating loss.
  C. Within-system standardization: for health systems (home office) with 5+
                                   hospitals, the dollars if each hospital matched the
                                   system's own best-quartile performance against peers.
  D. Do acquisitions close gaps?   Gap trajectory of hospitals after a change of
                                   ownership, against similar hospitals with no change.
  E. What did turnarounds have in common? Ownership change, system membership,
                                   volume growth, among closers against non-closers.
"""
import collections
import os
import pathlib
import sys

import duckdb
import numpy as np

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "export"))
import benchmark as bm  # noqa: E402

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
con = duckdb.connect(str(WAREHOUSE), read_only=True)
B, R, _ = bm.compute(con, types=("STH",))
extra = {(r[0], int(r[1])): r[2:] for r in con.sql("""
    select f.ccn, f.file_year, f.home_office_number, f.home_office_name, f.operating_income, f.net_patient_revenue,
           f.discharges, f.state, f.hospital_name
    from fct_hospital_year f where f.facility_type = 'STH'""").fetchall()}
chow = con.sql("""select seller_ccn, buyer_ccn, chow_type, effective_date from stg_hospital_chow
                  where effective_date is not null""").fetchall()
con.close()

n = len(B["ccn"])
ccn, year = B["ccn"], B["year"]
mode = "cmi"
gap_d = np.zeros(n)
gap_p = np.full(n, np.nan)
valid = np.zeros(n, dtype=bool)
for k in ("supplies", "drugs"):
    cat = bm.CATEGORIES[k]
    pm = R[mode][k]["peer_med"]
    g = B["unit_" + k] / pm - 1
    ok = B["ok_" + k] & np.isfinite(g) & (g >= bm.EXTREME_LOW) & (g <= bm.EXTREME_HIGH)
    d = np.where(ok, (B["unit_" + k] - pm) * B[cat["denom"]], np.nan)
    gap_d = np.where(ok, np.nan_to_num(gap_d) + d, gap_d)
    valid |= ok
# combined gap % of combined peer spend
peer_spend = np.zeros(n)
own_spend = np.zeros(n)
both = np.ones(n, dtype=bool)
for k in ("supplies", "drugs"):
    cat = bm.CATEGORIES[k]
    pm = R[mode][k]["peer_med"]
    g = B["unit_" + k] / pm - 1
    ok = B["ok_" + k] & np.isfinite(g) & (g >= bm.EXTREME_LOW) & (g <= bm.EXTREME_HIGH)
    both &= ok
    peer_spend += np.where(ok, pm * B[cat["denom"]], 0)
    own_spend += np.where(ok, B["unit_" + k] * B[cat["denom"]], 0)
gap_p = np.where(both, own_spend / peer_spend - 1, np.nan)
gap_d = np.where(both, own_spend - peer_spend, np.nan)
use = both & ~B["partial"] & (year >= 2013)
pos = {(c, int(y)): i for i, (c, y) in enumerate(zip(ccn, year))}


def at(c, y):
    i = pos.get((c, y))
    return i if i is not None and use[i] else None


print("A. Is a gap chronic? Rank correlation of the combined supply+drug gap with the same hospital later")
for lag in (1, 3, 5):
    a, b = [], []
    for i in np.where(use)[0]:
        j = at(ccn[i], int(year[i]) + lag)
        if j is not None:
            a.append(gap_p[i]); b.append(gap_p[j])
    a, b = np.array(a), np.array(b)
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    top = a >= np.quantile(a, 0.8)
    print(f"  {lag} yr: rank corr {np.corrcoef(ra, rb)[0, 1]:.2f}; of hospitals in the top fifth (most above peers), "
          f"{100 * np.mean(b[top] >= np.quantile(b, 0.8)):.0f}% still in the top fifth, "
          f"{100 * np.mean(b[top] <= np.quantile(b, 0.5)):.0f}% at or below the median ({len(a):,} pairs)")

print("\nB. Does the gap matter to the P&L? 2023")
y23 = use & (year == 2023)
opi = np.array([extra.get((c, int(y)), (None,) * 7)[2] or np.nan for c, y in zip(ccn, year)], dtype=float)
npr = np.array([extra.get((c, int(y)), (None,) * 7)[3] or np.nan for c, y in zip(ccn, year)], dtype=float)
m = y23 & np.isfinite(opi) & np.isfinite(npr) & (npr > 0)
losing = m & (opi < 0)
flip = losing & (gap_d > -opi)
half_flip = losing & (0.5 * gap_d > -opi)
print(f"  {m.sum():,} hospitals; {losing.sum():,} lose money on patient services; for {flip.sum():,} of them the supply+drug gap "
      f"exceeds the loss, for {half_flip.sum():,} half the gap does")
above = m & (gap_d > 0)
print(f"  median gap among hospitals above peers: {np.median(gap_d[above]) / 1e6:.1f}M, "
      f"{np.median(100 * gap_d[above] / npr[above]):.1f} points of margin")

print("\nC. Within-system standardization, 2023: systems with 5+ benchmarked hospitals")
sysmap = collections.defaultdict(list)
sys_names = {}   # one name per home office number; filers spell names differently
for i in np.where(y23)[0]:
    e = extra.get((ccn[i], 2023))
    if e and e[0]:
        sysmap[(e[0], sys_names.setdefault(e[0], e[1]))].append(i)
rows = []
for (num, name), idx in sysmap.items():
    if len(idx) < 5:
        continue
    g = gap_p[idx]
    q25 = np.quantile(g, 0.25)
    # dollars if every hospital above the system's best-quartile gap moved to it
    opp = sum(max(0.0, (gap_p[i] - q25)) * peer_spend[i] for i in idx)
    rows.append((opp, name, num, len(idx), q25, np.quantile(g, 0.75), np.median(g)))
rows.sort(reverse=True)
tot = sum(r[0] for r in rows)
print(f"  {len(rows)} systems, {sum(r[3] for r in rows):,} hospitals; moving each to its own system's best quartile: ${tot / 1e9:.2f}B")
spread = np.array([r[5] - r[4] for r in rows])
print(f"  median spread between a system's 25th and 75th percentile hospital: {100 * np.median(spread):.0f} points of gap")
for opp, name, num, k, q25, q75, med in rows[:8]:
    print(f"  ${opp / 1e6:,.0f}M  {name[:40]} ({num}), {k} hospitals; best quartile {100 * q25:+.0f}%, worst quartile {100 * q75:+.0f}%")

print("\nD. Do ownership changes close gaps? Hospitals sold (seller = buyer number kept), gap 1 yr before vs 3 yrs after")
sold = {}
for seller, buyer, typ, eff in chow:
    if seller and seller == buyer:
        sold.setdefault(seller, eff.year)
d_sold, g0_sold = [], []
for c, y in sold.items():
    i, j = at(c, y - 1), at(c, y + 3)
    if i is not None and j is not None:
        d_sold.append(gap_p[j] - gap_p[i]); g0_sold.append(gap_p[i])
d_sold, g0_sold = np.array(d_sold), np.array(g0_sold)
# comparison: hospitals never sold, same starting years, matched on starting gap decile
never = set(ccn) - set(sold)
comp = collections.defaultdict(list)
for i in np.where(use & (year >= 2015) & (year <= 2020))[0]:
    if ccn[i] in never:
        j = at(ccn[i], int(year[i]) + 4)
        if j is not None:
            comp[min(9, int((gap_p[i] + 0.6) / 0.21))].append(gap_p[j] - gap_p[i])
exp = np.array([np.mean(comp[min(9, int((g + 0.6) / 0.21))]) if comp[min(9, int((g + 0.6) / 0.21))] else np.nan for g in g0_sold])
ok = np.isfinite(exp)
print(f"  {len(d_sold)} sold hospitals with data: mean change {100 * d_sold.mean():+.1f} points; "
      f"expected from similar starting gaps among unsold hospitals {100 * np.nanmean(exp):+.1f}; "
      f"difference {100 * np.mean(d_sold[ok] - exp[ok]):+.1f} points")
hi = g0_sold >= 0.15
if hi.sum() >= 5:
    print(f"  among sold hospitals starting 15%+ above peers ({hi.sum()}): mean change {100 * d_sold[hi].mean():+.1f}, "
          f"expected {100 * np.nanmean(exp[hi]):+.1f}")

print("\nE. What did hospitals that closed a supply gap have in common?")
ep = bm.episodes(B, R, mode, "supplies", int(year.max()))
feat = collections.defaultdict(list)
for i, j, g0, g1 in ep:
    c, y0 = ccn[i], int(year[i])
    closed = g1 <= bm.CLOSED
    e0, e1 = extra.get((c, y0)), extra.get((c, y0 + bm.HORIZON))
    if not e0 or not e1:
        continue
    joined = (not e0[0]) and bool(e1[0])
    changed_sys = bool(e0[0]) and bool(e1[0]) and e0[0] != e1[0]
    was_sold = c in sold and y0 < sold[c] <= y0 + bm.HORIZON
    vol = (e1[4] or 0) / (e0[4] or np.nan) - 1 if e0[4] else np.nan
    feat[closed].append((joined, changed_sys, was_sold, vol, bool(e0[0])))
for closed in (True, False):
    f = feat[closed]
    arr = lambda k: np.array([x[k] for x in f], dtype=float)
    print(f"  {'closed' if closed else 'did not close'} ({len(f):,}): sold in window {100 * arr(2).mean():.0f}%, "
          f"joined a system {100 * arr(0).mean():.1f}%, changed system {100 * arr(1).mean():.1f}%, "
          f"in a system at start {100 * arr(4).mean():.0f}%, median discharge growth {100 * np.nanmedian(arr(3)):+.0f}%")
