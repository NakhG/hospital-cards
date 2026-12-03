"""Thesis T6: does the implant ratio (#/implants, inpatient only) hold once Medicare outpatient implant cases are added?

    HC_DATA_DIR=<data folder> python probes/implant_outpatient_probe.py

Outpatient expected implant cost of a hospital = sum over APCs of its Medicare outpatient services (CMS OPPS provider
file, raw/opps/opps_{year}.parquet) times the APC's device cost. APC device cost = CMS's device offset amount per
HCPCS (CY2023 OPPS final rule, Addendum P; APC payment x device offset percent, from CY2021 claims), averaged within
the APC weighted by each HCPCS's total frequency (CY2023 CPT cost statistics). Codes outside Addendum P count as 0.
Outpatient actual: Worksheet D Part V line 72 column 5 (Medicare PPS outpatient cost of implants charged to patients),
column 2 its charges. Inpatient side as published (probes/implant_weights_probe.py), recomputed here.
Tests fixed in THESIS_LOG.md T6 before results.
"""
import os, sys, glob, csv, io, pathlib, collections, re
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = (2022, 2023)
MIN_CASES = 1000
FLOOR = float(os.environ.get('FLOOR', 0.4))   # combined ratio below this: partial bundle, implants booked elsewhere
RULE = DATA / "raw/opps_rule"
money = lambda s: float(re.sub(r"[$,\"%\s]", "", s) or 0)


def tsv(path, header_start):
    lines = pathlib.Path(path).read_text(encoding="latin-1").splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith(header_start))
    return list(csv.DictReader(io.StringIO("\n".join(lines[i:])), delimiter="\t"))


off = {r["HCPCS"].strip(): money(r["Device Offset Amount"]) for r in tsv(glob.glob(str(RULE / "add2023/*Addendum P- HCPCS Offsets*"))[0], "HCPCS\t")}
freq = collections.defaultdict(float); apc_of = {}
for r in tsv(glob.glob(str(RULE / "cs2023/*CPT costs tab*"))[0], "HCPCS\t"):
    h = r["HCPCS"].strip(); a = re.sub(r"[A-Z]+$", "", (r.get("APC ") or r.get("APC") or "").strip())   # "5115O": O marks the OPPS rate
    if re.fullmatch(r"\d{4}[A-SU-Z]", h): continue   # complexity-adjusted C-APC pseudo-codes (3320R, 2251X): not in Addendum P, would count as $0
    if a: apc_of[h] = a; freq[h] += money(r["Total Frequency"])
num = collections.defaultdict(float); den = collections.defaultdict(float)
for h, a in apc_of.items():
    num[a] += freq[h] * off.get(h, 0.0); den[a] += freq[h]
apc_dev = {a: num[a] / den[a] for a in den if den[a] > 0}
print("APC device cost, examples: " + ", ".join(f"{a} ${apc_dev.get(a, 0):,.0f}" for a in ("5115", "5114", "5223", "5232", "5465", "5194", "5192")))

# cost report: inpatient (D-3 line 72) and outpatient (D Part V line 72) implant cost and charges
cc = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])   # ip cost, ip charges, op cost, op charges
for c, y, w, col, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, n.wksht_cd, n.clmn_num, sum(n.value)
  from fct_hospital_year f join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and not f.is_partial_year and f.file_year in {YEARS} and substr(n.line_num, 1, 3) = '072'
    and ((n.wksht_cd = 'D30A180' and n.clmn_num in ('00200', '00300')) or (n.wksht_cd = 'D00A185' and n.clmn_num in ('00200', '00500')))
  group by 1, 2, 3, 4""").fetchall():
    x = cc[(c, y)]
    x[{("D30A180", "00300"): 0, ("D30A180", "00200"): 1, ("D00A185", "00500"): 2, ("D00A185", "00200"): 3}[(w, col)]] += v or 0

# inpatient expected, as published
dev = {}
for aor in [glob.glob(str(DATA / f"raw/ipps_aor/cn/*AOR {v}).txt"))[0] for v in ("V42", "V41")]:
    for d, n, ch in duckdb.sql(f"select DRG, cases, dev_chgs from read_csv('{pathlib.Path(aor).as_posix()}', delim='\t', header=true, all_varchar=true)").fetchall():
        try:
            if float(n) > 0: dev[d.strip().zfill(3)] = float(ch) / float(n)
        except (TypeError, ValueError): pass
for old, new in {"246": "321", "248": "321", "247": "322", "249": "322", "222": "275", "223": "275", "224": "276", "225": "276", "226": "277", "227": "277"}.items():
    if old not in dev and new in dev: dev[old] = dev[new]
ccr = {y: sum(v[0] for k, v in cc.items() if k[1] == y) / sum(v[1] for k, v in cc.items() if k[1] == y) for y in YEARS}
eip = collections.defaultdict(float); ncase = collections.Counter()
for y in YEARS:
    for c, d, n in con.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Cd", cast("Tot_Dschrgs" as double) from read_parquet('{(DATA / f"raw/drg/drg_{y}.parquet").as_posix()}')
        where try_cast("Tot_Dschrgs" as double) > 0""").fetchall():
        d = str(d).zfill(3); ncase[(c, y)] += n
        if d in dev: eip[(c, y)] += n * dev[d] * ccr[y]
s3 = dict(((c, y), v) for c, y, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, sum(n.value) from fct_hospital_year f join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year in {YEARS} and n.wksht_cd = 'S300001' and n.line_num = '01400' and n.clmn_num = '01300' group by 1, 2""").fetchall())
cov = {k: s3[k] / ncase[k] for k in ncase if k in s3 and ncase[k] > 0}
for k in list(eip): eip[k] *= cov.get(k, 1.0)

# outpatient expected
eop = collections.defaultdict(float); opsv = collections.Counter(); devsv = collections.Counter(); nomap = collections.Counter()
for y in YEARS:
    for c, a, n in con.sql(f"""select "Rndrng_Prvdr_CCN", "APC_Cd", cast("CAPC_Srvcs" as double) from read_parquet('{(DATA / f"raw/opps/opps_{y}.parquet").as_posix()}')
        where try_cast("CAPC_Srvcs" as double) > 0""").fetchall():
        a = str(a).strip(); opsv[(c, y)] += n
        if a in apc_dev: eop[(c, y)] += n * apc_dev[a]
        else: nomap[a] += n
        if apc_dev.get(a, 0) > 1000: devsv[(c, y)] += n
print("outpatient services with no APC in the cost statistics:", sum(nomap.values()), nomap.most_common(4))

# sample: as published (1,000+ Medicare discharges, coverage 0.8-1.8, line-72 CCR <= 0.8), plus outpatient fields present
rows = {}
for y in YEARS:
    for k, v in cc.items():
        if k[1] != y: continue
        if not (v[0] > 0 and ncase[k] >= MIN_CASES and eip[k] > 0 and 0.8 <= cov.get(k, 0) <= 1.8 and v[1] > 0 and v[0] / v[1] <= 0.8): continue
        rows[k] = dict(aip=v[0], eip=eip[k], aop=v[2], eop=eop[k], opch=v[3], devsv=devsv[k])
for y in YEARS:
    ks = [k for k in rows if k[1] == y]
    A, E = sum(rows[k]["aop"] for k in ks), sum(rows[k]["eop"] for k in ks)
    print(f"{y}: hospitals {len(ks)}; inpatient actual ${sum(rows[k]['aip'] for k in ks) / 1e9:.2f}B vs expected ${sum(rows[k]['eip'] for k in ks) / 1e9:.2f}B; "
          f"outpatient actual ${A / 1e9:.2f}B vs expected ${E / 1e9:.2f}B; outpatient zero actual {sum(1 for k in ks if rows[k]['aop'] <= 0)}, zero expected {sum(1 for k in ks if rows[k]['eop'] <= 0)}")
Y = 2023
ks = [k for k in rows if k[1] == Y]
sc_ip = sum(rows[k]["aip"] for k in ks) / sum(rows[k]["eip"] for k in ks)
sc_op = sum(rows[k]["aop"] for k in ks) / sum(rows[k]["eop"] for k in ks)
share = np.array([rows[k]["eop"] * sc_op / (rows[k]["eop"] * sc_op + rows[k]["eip"] * sc_ip) for k in ks])
print(f"\noutpatient share of expected implant cost (after scaling each side to its national total): p10 {np.percentile(share, 10):.2f} p25 {np.percentile(share, 25):.2f} "
      f"median {np.median(share):.2f} p75 {np.percentile(share, 75):.2f} p90 {np.percentile(share, 90):.2f}")
# zero outpatient implant cost at hospitals with many device-intensive outpatient services (falsifier 5c)
z = [k for k in ks if rows[k]["aop"] <= 0 and rows[k]["devsv"] >= 50]
print(f"falsifier: zero outpatient implant cost with 50+ device-intensive services: {len(z)} of {len(ks)}")


def ratios(y):
    out = {}
    for k in [k for k in rows if k[1] == y]:
        r = rows[k]
        if r["eop"] <= 0 or r["aop"] <= 0: continue
        ip = r["aip"] / r["eip"]; op = r["aop"] / r["eop"]
        comb = (r["aip"] + r["aop"]) / (r["eip"] * sc_ip + r["eop"] * sc_op)
        out[k[0]] = dict(ip=ip, op=op, comb=comb, ccr=r["aop"] / r["opch"] if r["opch"] > 0 else np.nan)
    return out


R = ratios(2023); R0 = ratios(2022)
cs = [c for c in R if 0.3 <= R[c]["ip"] <= 5 and 0.1 <= R[c]["op"] / sc_op <= 10]
print(f"combined under {FLOOR} (implants likely booked on other lines, practitioner review): {sum(1 for c in cs if R[c]['comb'] < FLOOR)} hospitals left out")
cs = [c for c in cs if R[c]["comb"] >= FLOOR]
print(f"\nhospitals with both sides 2023: {len(R)}; after published trims and outpatient 0.1-10x: {len(cs)}")
lip = np.log([R[c]["ip"] for c in cs]); lop = np.log([R[c]["op"] / sc_op for c in cs]); lcb = np.log([R[c]["comb"] for c in cs])
q = lambda v: np.exp(np.quantile(v, [.25, .5, .75]))
for lab, v in (("inpatient (published)", lip), ("outpatient", lop), ("combined", lcb)):
    a, b, d = q(v); print(f"  {lab:22} 25th {a:.2f} median {b:.2f} 75th {d:.2f}; 75th over 25th {d / a:.2f}x")
print(f"agreement: combined against inpatient r = {np.corrcoef(lcb, lip)[0, 1]:.2f}; outpatient against inpatient r = {np.corrcoef(lop, lip)[0, 1]:.2f}")
top = lip >= np.quantile(lip, .75); print(f"  inpatient top quarter still top quarter on combined: {np.mean(lcb[top] >= np.quantile(lcb, .75)):.0%}")
both = [c for c in cs if c in R0]
print(f"persistence 2022 to 2023, combined: r = {np.corrcoef(np.log([R0[c]['comb'] for c in both]), np.log([R[c]['comb'] for c in both]))[0, 1]:.2f} ({len(both)}); "
      f"outpatient: r = {np.corrcoef(np.log([R0[c]['op'] for c in both]), np.log([R[c]['op'] for c in both]))[0, 1]:.2f}")
cr = np.array([R[c]["ccr"] for c in cs]); m = np.isfinite(cr) & (cr > 0)
print(f"falsifier: outpatient ratio against log line-72 CCR r = {np.corrcoef(lop[m], np.log(cr[m]))[0, 1]:.2f}; combined r = {np.corrcoef(lcb[m], np.log(cr[m]))[0, 1]:.2f}")
print(f"sanity, implied outpatient device cost per APC 5115 service: ${apc_dev.get('5115', 0) * sc_op:,.0f} (CMS offset ${apc_dev.get('5115', 0):,.0f}, national actual/expected {sc_op:.2f}; inpatient {sc_ip:.2f})")

ahrq = dict(con.sql("select ccn, ahrq_system_id from stg_ahrq_hospital where ahrq_system_id is not null").fetchall())
def sysstats(v):
    grp = collections.defaultdict(list)
    for c, x in zip(cs, v):
        if c in ahrq: grp[ahrq[c]].append(x)
    gs = [np.array(g) for g in grp.values() if len(g) >= 3]; allv = np.concatenate(gs)
    btw = lambda gs: np.concatenate([np.full(len(g), g.mean()) for g in gs]).var() / np.concatenate(gs).var()
    rng = np.random.default_rng(3); sims = []
    for _ in range(300):
        pm = rng.permutation(allv); k = 0; gg = []
        for s in [len(g) for g in gs]: gg.append(pm[k:k + s]); k += s
        sims.append(btw(gg))
    wi = np.exp(np.median([np.subtract(*np.quantile(g, [.75, .25])) for g in gs if len(g) >= 5]))
    return btw(gs), np.median(sims), wi, len(gs)
for lab, v in (("inpatient", lip), ("combined", lcb)):
    b, s, wi, n = sysstats(v)
    print(f"systems ({lab}): {n} systems with 3+; variance explained by system {b:.2f} vs {s:.2f} random; median within-system 75th/25th {wi:.2f}x")
# dollars above each system's best quarter, combined (inpatient + outpatient Medicare implant cost)
by = collections.defaultdict(list)
for c in cs:
    if c in ahrq: by[ahrq[c]].append(c)
tot_ip = tot_cb = 0.0
for sid, mem in by.items():
    if len(mem) < 5: continue
    qi = np.exp(np.quantile([np.log(R[c]["ip"]) for c in mem], .25)); qc = np.exp(np.quantile([np.log(R[c]["comb"]) for c in mem], .25))
    for c in mem:
        r = rows[(c, 2023)]
        tot_ip += max(0.0, r["aip"] - r["eip"] * qi)
        tot_cb += max(0.0, r["aip"] + r["aop"] - (r["eip"] * sc_ip + r["eop"] * sc_op) * qc / 1.0)
print(f"above each system's best quarter (5+ hospital systems): inpatient ${tot_ip / 1e6:,.0f}M; inpatient + outpatient ${tot_cb / 1e6:,.0f}M")

# Anomaly first: distribution, extremes, bias by size and teaching (combined ratio, 2023)
meta = {r[0]: r[1:] for r in con.sql("""select q.ccn, s.beds, s.residents_per_bed, q.hospital_name, q.state
    from fct_hospital_squeeze q join fct_supply_spend s on s.ccn = q.ccn and s.file_year = q.file_year where q.is_current""").fetchall()}
print("\ncombined ratio p1 p5 p25 p50 p75 p95 p99:", np.round(np.exp(np.percentile(lcb, [1, 5, 25, 50, 75, 95, 99])), 2))
o = np.argsort(lcb)
for i in list(o[:8]) + list(o[-8:]):
    c = cs[i]; r = rows[(c, 2023)]; m = meta.get(c, (0, 0, "?", "?"))
    print(f"  {np.exp(lcb[i]):5.2f}  ip {R[c]['ip']:.2f} op {R[c]['op'] / sc_op:.2f}  {str(m[2])[:30]:30} {m[3]}  ip ${r['aip'] / 1e6:.1f}M op ${r['aop'] / 1e6:.1f}M  op CCR {R[c]['ccr']:.2f}")
for lab, idx in (("beds", 0), ("residents per bed", 1)):
    v = np.array([meta.get(c, (np.nan, np.nan))[idx] or np.nan for c in cs], float); mm = np.isfinite(v)
    e = np.quantile(v[mm], np.linspace(0, 1, 6)); d = np.clip(np.searchsorted(e, v, side="right") - 1, 0, 4)
    print(f"bias by {lab} quintile (combined): " + " ".join(f"{np.exp(np.median(lcb[(d == j) & mm])):.2f}" for j in range(5)))

if os.environ.get("EXPORT"):
    import json
    sysname = {s: (n, ow) for s, n, ow in con.sql("select distinct ahrq_system_id, ahrq_system_name, ahrq_system_ownership from stg_ahrq_hospital where ahrq_system_id is not null").fetchall()}
    out = []
    for sid, mem in by.items():
        if len(mem) < 5: continue
        qc = np.exp(np.quantile([np.log(R[c]["comb"]) for c in mem], .25))
        cost = lambda c: rows[(c, 2023)]["aip"] + rows[(c, 2023)]["aop"]
        expd = lambda c: rows[(c, 2023)]["eip"] * sc_ip + rows[(c, 2023)]["eop"] * sc_op
        out.append({"name": sysname[sid][0], "own": sysname[sid][1], "ratios": sorted(round(float(R[c]["comb"]), 3) for c in mem),
                    "above": int(sum(max(0.0, cost(c) - expd(c) * qc) for c in mem)), "cost": int(sum(cost(c) for c in mem))})
    out.sort(key=lambda s: -s["above"])
    b, s, wi, n = sysstats(lcb); a25, a50, a75 = q(lcb)
    summ = {"year": 2023, "hospitals": len(cs), "min_cases": MIN_CASES, "iqr": round(float(a75 / a25), 2), "within_iqr": round(float(wi), 2),
            "system_share": round(float(b), 2), "random_share": round(float(s), 2),
            "persist_1y": round(float(np.corrcoef(np.log([R0[c]['comb'] for c in both]), np.log([R[c]['comb'] for c in both]))[0, 1]), 2),
            "above_system_best": int(tot_cb), "medicare_implant_cost": int(sum(rows[(c, 2023)]["aip"] + rows[(c, 2023)]["aop"] for c in cs)),
            "outpatient_share": round(float(np.median(share)), 2), "inpatient_within_iqr": 1.47, "agree_r": round(float(np.corrcoef(lcb, lip)[0, 1]), 2),
            "systems": len(out), "measure": "inpatient+outpatient"}
    pathlib.Path(__file__).resolve().parent.parent.joinpath("site", "data", "implants.json").write_text(
        json.dumps({"summary": summ, "systems": out}, separators=(",", ":")) + "\n", encoding="utf-8")
    print("wrote site/data/implants.json", summ)
