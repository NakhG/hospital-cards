"""Thesis T1, second design: implant cost against an expected cost built from outside weights.

    HC_DATA_DIR=<data folder> python probes/implant_weights_probe.py

The first design (probes/implant_probe.py) fitted per-procedure weights and failed: family volumes are
collinear, so the fit learned hospital size. Here nothing is fitted.
  Device charge per case for every MS-DRG: CMS's FY2025 IPPS AOR file (claims behind the relative weights),
    dev_chgs / cases, raw/ipps_aor/cn/*AOR V42.txt.
  National implant cost-to-charge ratio: Medicare implant cost over Medicare implant charges, all hospitals
    (Worksheet D-3, line 72, columns 3 and 2).
  Expected Medicare inpatient implant cost of a hospital = sum over its MS-DRGs of Medicare discharges
    times device charge per case times the national ratio.
  Actual: its Medicare inpatient implant cost (Worksheet D-3 line 72 column 3); confirmed on lines 71 + 72.
Inpatient only: the AOR file has no outpatient counterpart. Hospitals need 200+ Medicare discharges in the
DRG file, since CMS suppresses cells under 11. Tests are those fixed in THESIS_LOG.md.
"""
import os, glob, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = (2020, 2022, 2023)
MIN_CASES = int(os.environ.get("MIN_CASES", 1000))   # suppressed DRG cells (<11) bias small hospitals upward
# Grouper V41 (FY2024) matches 2020-2023 claims far better than V42 (which renumbered stents, spinal fusion and
# defibrillators); V42 is read first and V41 overwrites, so V42 only fills DRGs V41 lacks. Missing DRGs are reported.
dev = {}
for aor in [glob.glob(str(DATA / f"raw/ipps_aor/cn/*AOR {v}).txt"))[0] for v in ("V42", "V41")]:
  for d, n, c in duckdb.sql(f"select DRG, cases, dev_chgs from read_csv('{pathlib.Path(aor).as_posix()}', delim='\t', header=true, all_varchar=true)").fetchall():
    try:
        if float(n) > 0: dev[d.strip().zfill(3)] = float(c) / float(n)
    except (TypeError, ValueError):
        pass

# Older DRGs renumbered in V41/V42 (stents into 321/322, defibrillators into 275-277), per the CMS grouper changes
for old, new in {"246": "321", "248": "321", "247": "322", "249": "322", "222": "275", "223": "275", "224": "276", "225": "276", "226": "277", "227": "277"}.items():
    if old not in dev and new in dev: dev[old] = dev[new]
cc = collections.defaultdict(lambda: [0.0, 0.0, 0.0])          # (ccn, year) -> [cost 72, charges 72, cost 71]
for c, y, line, col, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, substr(n.line_num, 1, 3), n.clmn_num, sum(n.value)
  from fct_hospital_year f
  join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and not f.is_partial_year and f.file_year in {YEARS}
    and n.wksht_cd = 'D30A180' and substr(n.line_num, 1, 3) in ('071', '072') and n.clmn_num in ('00200', '00300')
  group by 1, 2, 3, 4""").fetchall():
    x = cc[(c, y)]
    if line == "072" and col == "00300": x[0] += v or 0
    elif line == "072": x[1] += v or 0
    elif col == "00300": x[2] += v or 0
ccr = {y: sum(v[0] for k, v in cc.items() if k[1] == y) / sum(v[1] for k, v in cc.items() if k[1] == y) for y in YEARS}

exp_ = collections.defaultdict(float); ncase = collections.Counter(); missing = collections.Counter()
for y in YEARS:
    for c, d, n in con.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Cd", cast("Tot_Dschrgs" as double)
        from read_parquet('{(DATA / f"raw/drg/drg_{y}.parquet").as_posix()}') where try_cast("Tot_Dschrgs" as double) > 0""").fetchall():
        d = str(d).zfill(3); ncase[(c, y)] += n
        if d in dev: exp_[(c, y)] += n * dev[d] * ccr[y]
        else: missing[(y, d)] += n
print("discharges with no device weight:", sum(missing.values()), missing.most_common(5))
# Coverage: cost-report Medicare discharges (S-3 line 14 col 13) over discharges in the DRG file (suppressed cells)
s3 = dict(((c, y), v) for c, y, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, sum(n.value) from fct_hospital_year f
  join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year in {YEARS} and n.wksht_cd = 'S300001' and n.line_num = '01400' and n.clmn_num = '01300'
  group by 1, 2""").fetchall())
cov = {k: s3[k] / ncase[k] for k in ncase if k in s3 and ncase[k] > 0}
for k in list(exp_): exp_[k] *= cov.get(k, 1.0)
ahrq = dict(con.sql("select ccn, ahrq_system_id from stg_ahrq_hospital where ahrq_system_id is not null").fetchall())
meta = {r[0]: r[1:] for r in con.sql("""select q.ccn, s.beds, s.residents_per_bed, q.hospital_name, q.state
    from fct_hospital_squeeze q join fct_supply_spend s on s.ccn = q.ccn and s.file_year = q.file_year where q.is_current""").fetchall()}

ratio = {}
for y in YEARS:
    ks = [k for k in cc if k[1] == y and cc[k][0] > 0 and ncase[k] >= MIN_CASES and exp_[k] > 0
          and 0.8 <= cov.get(k, 0) <= 1.8 and cc[k][1] > 0 and cc[k][0] / cc[k][1] <= 0.8]   # implausible coverage or line-72 CCR
    ratio[y] = {k[0]: cc[k][0] / exp_[k] for k in ks}
    tot_a, tot_e = sum(cc[k][0] for k in ks), sum(exp_[k] for k in ks)
    print(f"{y}: national implant cost-to-charge {ccr[y]:.3f}; hospitals {len(ks)}; actual ${tot_a / 1e9:.2f}B against expected ${tot_e / 1e9:.2f}B")
print("sanity, expected implant cost per case: " + ", ".join(f"DRG {d} ${dev[d] * ccr[2023]:,.0f}" for d in ("470", "469", "460", "247", "267", "227", "243", "001") if d in dev))

def pair(a, b):
    cs = [c for c in ratio[b] if c in ratio[a]]
    return np.log([ratio[a][c] for c in cs]), np.log([ratio[b][c] for c in cs]), cs
x, z, _ = pair(2022, 2023); print(f"\npersistence one year {np.corrcoef(x, z)[0, 1]:.2f} ({len(x)})", end="; ")
x, z, _ = pair(2020, 2023); print(f"three years {np.corrcoef(x, z)[0, 1]:.2f} ({len(x)})")
qx, qz = np.quantile(x, [.25, .75]), np.quantile(z, [.25, .75])
print(f"mirror 2020 to 2023: top quarter still top {np.mean(z[x >= qx[1]] >= qz[1]):.0%}, bottom still bottom {np.mean(z[x <= qx[0]] <= qz[0]):.0%}")
R = ratio[2023]; cs = [c for c in R if 0.3 <= R[c] <= 5]   # under 0.3x implants are booked elsewhere; over 5x filing problems
lr = np.log([R[c] for c in cs])
q25, q50, q75 = np.exp(np.quantile(lr, [.25, .5, .75]))
print(f"ratio 2023: 25th {q25:.2f}, median {q50:.2f}, 75th {q75:.2f}; 75th over 25th {q75 / q25:.2f}x")
sh = np.array([cc[(c, 2023)][0] / (cc[(c, 2023)][0] + cc[(c, 2023)][2]) if cc[(c, 2023)][0] + cc[(c, 2023)][2] > 0 else np.nan for c in cs]); ok = np.isfinite(sh)
print(f"falsifier, line-72 share of 71+72 against ratio: {np.corrcoef(sh[ok], lr[ok])[0, 1]:.2f}")
lr2 = np.log([(cc[(c, 2023)][0] + cc[(c, 2023)][2]) / exp_[(c, 2023)] for c in cs])
print(f"confirmation on 71+72: correlation {np.corrcoef(lr, lr2)[0, 1]:.2f}; top quarter on both {np.mean(lr2[lr >= np.quantile(lr, .75)] >= np.quantile(lr2, .75)):.0%}")
for lab, idx in (("beds", 0), ("residents per bed", 1)):
    v = np.array([meta.get(c, (np.nan, np.nan))[idx] or np.nan for c in cs], float); m = np.isfinite(v)
    e = np.quantile(v[m], np.linspace(0, 1, 6)); d = np.clip(np.searchsorted(e, v, side="right") - 1, 0, 4)
    print(f"bias by {lab} quintile: " + " ".join(f"{np.exp(np.median(lr[(d == j) & m])):.2f}" for j in range(5)))
above = {c: cc[(c, 2023)][0] - exp_[(c, 2023)] * q50 for c in cs if R[c] >= q75}
print(f"\nMedicare inpatient implant cost above the median ratio, top quarter, 2023: ${sum(above.values()) / 1e6:,.0f}M of ${sum(cc[(c, 2023)][0] for c in cs) / 1e9:.2f}B")
for c in sorted(above, key=lambda c: -above[c])[:15]:
    m = meta.get(c, (0, 0, "?", "?"))
    print(f"  {c} {str(m[2])[:32]:32} {m[3]} ratio {R[c]:.2f} cases {ncase[(c, 2023)]:.0f} ${above[c] / 1e6:.1f}M")

# Within or between systems: share of variance in the log ratio explained by AHRQ system, against shuffles
grp = collections.defaultdict(list)
for c, v in zip(cs, lr):
    if c in ahrq: grp[ahrq[c]].append(v)
gs = [np.array(v) for v in grp.values() if len(v) >= 3]
allv = np.concatenate(gs)
def between(gs): return np.concatenate([np.full(len(g), g.mean()) for g in gs]).var() / np.concatenate(gs).var()
real = between(gs); rng = np.random.default_rng(3); sizes = [len(g) for g in gs]; sims = []
for _ in range(500):
    pm = rng.permutation(allv); k = 0; gg = []
    for s in sizes: gg.append(pm[k:k + s]); k += s
    sims.append(between(gg))
print(f"systems with 3+ hospitals: {len(gs)} ({len(allv)} hospitals); variance explained by system {real:.2f} against {np.median(sims):.2f} for random groups")
print(f"median within-system spread (75th over 25th), systems with 5+: {np.exp(np.median([np.subtract(*np.quantile(g, [.75, .25])) for g in gs if len(g) >= 5])):.2f}x")
teach = np.array([(meta.get(c, (0, 0))[1] or 0) >= 0.25 for c in cs])
print(f"major teaching: median ratio {np.exp(np.median(lr[teach])):.2f} ({teach.sum()}) against {np.exp(np.median(lr[~teach])):.2f}")

# Dollars above each system's own best quarter (Medicare inpatient implants, systems with 5+ hospitals), an upper bound
above_sys = 0.0
for sid, members in collections.defaultdict(list, {}).items(): pass
by_sys = collections.defaultdict(list)
for c in cs:
    if c in ahrq: by_sys[ahrq[c]].append(c)
for sid, mem in by_sys.items():
    if len(mem) < 5: continue
    q = np.exp(np.quantile([np.log(R[c]) for c in mem], .25))
    above_sys += sum(max(0.0, cc[(c, 2023)][0] - exp_[(c, 2023)] * q) for c in mem)
print(f"Medicare inpatient implant cost above each system's best-quarter ratio (5+ hospital systems): ${above_sys / 1e6:,.0f}M")

# Site data for the implant memo (systems only, no hospital names): EXPORT=1
if os.environ.get("EXPORT"):
    import json
    sysname = {s: (n, o) for s, n, o in con.sql("select distinct ahrq_system_id, ahrq_system_name, ahrq_system_ownership from stg_ahrq_hospital where ahrq_system_id is not null").fetchall()}
    out = []
    for sid, mem in by_sys.items():
        if len(mem) < 5: continue
        q = np.exp(np.quantile([np.log(R[c]) for c in mem], .25))
        out.append({"name": sysname[sid][0], "own": sysname[sid][1], "ratios": sorted(round(float(R[c]), 3) for c in mem),
                    "above": int(sum(max(0.0, cc[(c, 2023)][0] - exp_[(c, 2023)] * q) for c in mem)),
                    "cost": int(sum(cc[(c, 2023)][0] for c in mem))})
    out.sort(key=lambda s: -s["above"])
    summ = {"year": 2023, "hospitals": len(cs), "min_cases": MIN_CASES, "iqr": round(float(q75 / q25), 2),
            "within_iqr": round(float(np.exp(np.median([np.subtract(*np.quantile(g, [.75, .25])) for g in gs if len(g) >= 5]))), 2),
            "system_share": round(float(real), 2), "random_share": round(float(np.median(sims)), 2),
            "persist_1y": round(float(np.corrcoef(*pair(2022, 2023)[:2])[0, 1]), 2), "above_system_best": int(above_sys),
            "medicare_implant_cost": int(sum(cc[(c, 2023)][0] for c in cs)), "systems": len(out)}
    pathlib.Path(__file__).resolve().parent.parent.joinpath("site", "data", "implants.json").write_text(
        json.dumps({"summary": summ, "systems": out}, separators=(",", ":")) + "\n", encoding="utf-8")
    print("wrote site/data/implants.json", summ)
    # private per-hospital ratios for the price-transparency split (not published)
    der = DATA / "derived"; der.mkdir(exist_ok=True)
    with open(der / "implant_ratio_2023.csv", "w", encoding="utf-8") as f:
        f.write("ccn,ratio,actual,expected,ccr72,system\n")
        for c in cs:
            k = (c, 2023)
            f.write(f"{c},{R[c]:.4f},{cc[k][0]:.0f},{exp_[k]:.0f},{cc[k][0] / cc[k][1]:.4f},{ahrq.get(c, '')}\n")
    print("wrote", der / "implant_ratio_2023.csv")
