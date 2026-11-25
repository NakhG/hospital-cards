"""Do cancer, transplant and other specialty programs explain the supply and drug gaps?

    python probes/program_probe.py

Current general acute hospitals with a combined gap (site/data/squeeze/hospitals.json,
peers as in export/benchmark.py). Program measures, none of them the spending compared:

  POS flags     CMS Provider of Services file: chemotherapy, burn unit, open heart
                surgery, shock trauma, Medicare transplant center, neonatal ICU
                (service code 1, 2 or 3 = provided by staff, under arrangement, or both)
  onc_share     oncology DRGs / all Medicare inpatient discharges, same file and year
  implant_share implant-heavy DRGs (joint replacement, spinal fusion, cardiac devices,
                stents, valve replacement) / all Medicare inpatient discharges
  tx_per_1k     organs transplanted (Worksheet D-4) per 1,000 discharges
  rad_share     radiation therapy direct cost (Worksheet A line 55) / total costs
  op_drug_share outpatient share of drug charges (Worksheet C Part I line 73, columns 6
                and 7). Reported, not proposed for matching: charges track drug cost.

Prints: median gaps with and without each flag (hospitals of 150+ beds); variance of
log gaps explained by all program measures together; the share of dollars above peers
held by hospitals with any major program; and the within-system spread test on
hospitals with none.
"""
import collections
import json
import os
import pathlib

import duckdb
import numpy as np

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
t = json.loads((REPO / "site" / "data" / "squeeze" / "hospitals.json").read_text(encoding="utf-8"))
rows = [dict(zip(t["columns"], r)) for r in t["rows"]]
rows = [r for r in rows if r["gap_pct"] is not None and r["sp"] is not None]
year = rows[0]["year"]

FLAGS = {"chemo": "CHMTHRPY_SRVC_CD", "burn": "BURN_CARE_UNIT_SRVC_CD", "open_heart": "OPEN_HRT_SRGRY_SRVC_CD",
         "trauma": "SHCK_TRMA_SRVC_CD", "transplant_center": "MDCR_TRNSPLNT_CNTR_SRVC_CD", "nicu": "NEONTL_ICU_SRVC_CD"}
pos = {r[0]: r[1:] for r in con.sql(f"""
    select PRVDR_NUM, {', '.join(f"{c} in ('1','2','3')" for c in FLAGS.values())}
    from read_csv('{(DATA / 'raw' / 'provider' / 'pos_hospital.csv').as_posix()}', all_varchar = true, header = true)""").fetchall()}

ONC = [14, 16, 17, 54, 55, 180, 181, 182, 374, 375, 376, 435, 436, 437, 542, 543, 544, 597, 598, 599, 656, 657, 658,
       686, 687, 688, 722, 723, 724, 754, 755, 756] + list(range(820, 831)) + list(range(834, 850))
IMPLANT = [221, 222, 223, 224, 225, 226, 227, 242, 243, 244, 246, 247, 248, 249, 250, 251, 266, 267, 268, 269,
           453, 454, 455, 456, 457, 458, 459, 460, 469, 470, 471, 472, 473, 521, 522]
drg = {r[0]: r[1:] for r in con.sql(f"""
    select lpad(Rndrng_Prvdr_CCN, 6, '0'),
           sum(cast(Tot_Dschrgs as double)) filter (where cast(DRG_Cd as int) in ({','.join(map(str, ONC))})) / sum(cast(Tot_Dschrgs as double)),
           sum(cast(Tot_Dschrgs as double)) filter (where cast(DRG_Cd as int) in ({','.join(map(str, IMPLANT))})) / sum(cast(Tot_Dschrgs as double))
    from read_parquet('{(DATA / 'raw' / 'drg' / f'drg_{year}.parquet').as_posix()}')
    where try_cast(Tot_Dschrgs as double) > 0 group by 1""").fetchall()}
tx = dict(con.sql(f"select ccn, sum(transplanted) from fct_transplant_program_year where file_year = {year} group by 1").fetchall())
hy = {r[0]: r[1:] for r in con.sql(f"""
    with r as (select rpt_rec_num, ccn from stg_hcris_rpt where file_year = {year}),
    rad as (select rpt_rec_num, sum(value) v from stg_hcris_nmrc where file_year = {year} and wksht_cd = 'A000000'
            and line_num like '055%' and clmn_num = '00700' group by 1),
    drug as (select rpt_rec_num, sum(value) filter (where clmn_num = '00600') ip, sum(value) filter (where clmn_num = '00700') op
             from stg_hcris_nmrc where file_year = {year} and wksht_cd = 'C000001' and line_num like '073%' group by 1)
    select f.ccn, f.discharges, f.total_costs, rad.v, drug.ip, drug.op
    from fct_hospital_year f join r on r.ccn = f.ccn
    left join rad on rad.rpt_rec_num = r.rpt_rec_num left join drug on drug.rpt_rec_num = r.rpt_rec_num
    where f.file_year = {year} and not f.is_partial_year and f.facility_type = 'STH'""").fetchall()}

X, names = [], list(FLAGS) + ["onc_share", "implant_share", "tx_per_1k", "rad_share"]
keep = []
for r in rows:
    p = pos.get(r["ccn"]); d = drg.get(r["ccn"], (None, None)); h = hy.get(r["ccn"])
    if not p or not h or not h[0] or not h[1]:
        continue
    feats = [float(bool(v)) for v in p] + [d[0] or 0.0, d[1] or 0.0, 1000 * (tx.get(r["ccn"]) or 0) / h[0], (h[2] or 0) / h[1]]
    r["_f"] = feats
    r["_opshare"] = (h[4] / (h[3] + h[4])) if h[3] and h[4] and h[3] + h[4] > 0 else None
    keep.append(r)
F = np.array([r["_f"] for r in keep])
print(f"{year}: {len(keep):,} hospitals with gaps and program measures")

print("\n1. Median gap with and without each flag, hospitals of 150+ beds (combined / supplies / drugs)")
big = np.array([(r["beds"] or 0) >= 150 for r in keep])
for j, n in enumerate(FLAGS):
    on = big & (F[:, j] == 1); off = big & (F[:, j] == 0)
    m = lambda key, mask: np.median([keep[i][key] for i in np.where(mask)[0]])
    print(f"  {n:18s} with n={on.sum():4d}: {m('gap_pct', on):+.2f} {m('sp', on):+.2f} {m('dp', on):+.2f}   without n={off.sum():4d}: {m('gap_pct', off):+.2f} {m('sp', off):+.2f} {m('dp', off):+.2f}")

print("\n2. Share of variance in log gaps explained by all program measures together")
A = np.column_stack([np.ones(len(F)), F, np.log([max(r["beds"] or 1, 1) for r in keep])])
for key in ("gap_pct", "sp", "dp"):
    y = np.log1p([r[key] for r in keep])
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    print(f"  {key}: R2 {1 - ((y - A @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum():.3f}")
    if key == "dp":
        coef = dict(zip(["const"] + names + ["log_beds"], b))
        print("   drug coefficients (log points):", {k: round(v, 3) for k, v in coef.items() if k != "const"})
op = [(r["_opshare"], r["dp"]) for r in keep if r["_opshare"] is not None]
ra = lambda v: np.argsort(np.argsort(v))
a = np.array(op)
print(f"  outpatient share of drug charges vs drug gap: rank corr {np.corrcoef(ra(a[:, 0]), ra(a[:, 1]))[0, 1]:.2f} (n={len(a)}; charges track cost, so an upper bound)")

print("\n3. Dollars above peers by program")
major = (F[:, 0] == 1) | (F[:, 1] == 1) | (F[:, 4] == 1) | (np.array([r["_f"][8] for r in keep]) > 0)
gp = np.array([r["gp"] for r in keep], dtype=float)
print(f"  hospitals with chemotherapy, burn unit or transplants: {major.sum():,} of {len(keep):,}, holding {gp[major].sum() / gp.sum():.0%} of dollars above peers")
none = ~major & (F[:, 2] == 0) & (F[:, 3] == 0)
print(f"  hospitals with none of chemo, burn, transplant, open heart, trauma: {none.sum():,}, median combined gap {np.median([keep[i]['gap_pct'] for i in np.where(none)[0]]):+.3f}, holding {gp[none].sum() / gp.sum():.0%} of dollars above peers")

print("\n4. Within-system spread on hospitals with none of those programs")
def spread_test(groups, draws=300):
    groups = [np.array(g) for g in groups if len(g) >= 5]
    sizes = [len(g) for g in groups]
    sp = lambda v: np.subtract(*np.quantile(v, [.75, .25]))
    real = np.median([sp(g) for g in groups]); pool = np.concatenate(groups)
    rng = np.random.default_rng(0); sims = []
    for _ in range(draws):
        p = rng.permutation(pool); k = 0; ss = []
        for s in sizes:
            ss.append(sp(p[k:k + s])); k += s
        sims.append(np.median(ss))
    return len(groups), int(sum(sizes)), round(float(real), 3), round(float(np.median(sims)), 3), round(float(np.mean(np.array(sims) <= real)), 3)
g = collections.defaultdict(list)
for i in np.where(none)[0]:
    if keep[i]["sys"]:
        g[keep[i]["sys"]].append(keep[i]["gap_pct"])
print("  (systems, hospitals, real spread, random spread, share of random draws as tight):", spread_test(list(g.values())))
