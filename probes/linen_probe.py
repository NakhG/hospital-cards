"""Linen: in-house laundry against outsourced, and within-metro spread against random.

    python probes/linen_probe.py

General acute hospitals, 2023 reports. In-house means Worksheet A line 8 salaries are
a quarter or more of direct linen cost; outsourced means no linen salaries. Cost is
after overhead allocation (Worksheet B Part I, line 8, column 8), per adjusted patient
day, so an in-house plant carries its share of capital and benefits. Metro spread:
CBSAs with 5+ hospitals, (p75 - p25) / median, against 300 random regroupings.
"""
import collections, duckdb, numpy as np, statistics as st
c = duckdb.connect(str(__import__("pathlib").Path(__import__("os").environ.get("HC_DATA_DIR", __import__("pathlib").Path.home() / "hc-data")) / "warehouse.duckdb"), read_only=True)
# Worksheet A line 8 (laundry and linen): col 1 salaries, col 2 other, col 7 net. 2023 reports.
q = """
with r as (select rpt_rec_num, ccn from stg_hcris_rpt where file_year = 2023),
a as (select n.rpt_rec_num,
        sum(value) filter (where clmn_num = '00100') sal,
        sum(value) filter (where clmn_num = '00200') oth,
        sum(value) filter (where clmn_num = '00700') net_direct
      from stg_hcris_nmrc n where n.wksht_cd = 'A000000' and n.line_num like '008%' and n.file_year = 2023 group by 1),
b as (select rpt_rec_num, sum(value) as net from stg_hcris_nmrc
      where wksht_cd = 'B000001' and line_num = '00800' and clmn_num = '00800' and file_year = 2023 group by 1)
select r.ccn, a.sal, a.oth, b.net, s.adjusted_patient_days, f.cbsa, f.home_office_number, f.beds
from a join b using (rpt_rec_num) join r using (rpt_rec_num)
join fct_hospital_year f on f.ccn = r.ccn and f.file_year = 2023 and not f.is_partial_year and f.facility_type = 'STH'
join fct_supply_spend s using (hospital_year_id)
"""
rows = c.sql(q).fetchall()
print(len(rows), "hospitals with linen cost after overhead allocation (Worksheet B Part I)")
D = [(ccn, sal or 0, oth or 0, net, apd, cbsa, ho, b) for ccn, sal, oth, net, apd, cbsa, ho, b in rows if net and net > 0 and apd and apd > 0]
unit = lambda x: x[3] / x[4]
inh = [x for x in D if x[1] > 0.25 * (x[1] + x[2])]   # salaries a quarter or more of direct cost: own laundry
out = [x for x in D if x[1] == 0]
print(f"in-house (salaries >=25% of direct cost) n={len(inh)} median ${st.median(map(unit, inh)):.2f} per adj patient day; outsourced (no salaries) n={len(out)} median ${st.median(map(unit, out)):.2f}")
for lo, hi in ((0, 150), (150, 400), (400, 9999)):
    a = [unit(x) for x in inh if lo <= (x[7] or 0) < hi]; b = [unit(x) for x in out if lo <= (x[7] or 0) < hi]
    if a and b: print(f"  beds {lo}-{hi}: in-house n={len(a)} ${st.median(a):.2f}, outsourced n={len(b)} ${st.median(b):.2f}")
# within-metro spread vs random, linen per adj patient day (log)
v = {x[0]: np.log(unit(x)) for x in D}
by = collections.defaultdict(list)
for x in D:
    if x[5]: by[x[5]].append(x[0])
groups = [g for g in by.values() if len(g) >= 5]
spread = lambda arr: np.subtract(*np.quantile(np.expm1(np.array(arr)) if False else np.exp(np.array(arr)), [.75, .25])) / np.median(np.exp(np.array(arr)))
real = np.median([spread([v[c_] for c_ in g]) for g in groups])
pool = [c_ for g in groups for c_ in g]; sizes = [len(g) for g in groups]; rng = np.random.default_rng(0); sims = []
for _ in range(300):
    p = rng.permutation(pool); k = 0; ss = []
    for s in sizes: ss.append(spread([v[c_] for c_ in p[k:k+s]])); k += s
    sims.append(np.median(ss))
print(f"linen, metros with 5+ hospitals ({len(groups)}): median relative spread {real:.2f} vs random {np.median(sims):.2f} (share random as tight {np.mean(np.array(sims) <= real):.2f})")
