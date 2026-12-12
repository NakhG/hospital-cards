"""SUPERSEDED FIGURES (methods review, 2026-12-10): inpatient volume here comes from the provider-level file, which
suppresses cells under 11 and splits DRGs across grouper versions (55-59% coverage for spine and pacemakers), so the
printed totals understate those lines. Use AOR / national DRG counts for volume; this file is kept for the method.
Reviewed ranking: hip/knee about $2.9B first; spine, outpatient ablation, TAVR, pacemakers/ICDs about $1.6-2.2B and
not separable; stents last. See DECISIONS.md.

Rank the high-cost supplies behind the most profitable service lines by Medicare device cost, growth, site of care,
and how concentrated they are at the largest health systems.

    HC_DATA_DIR=<data folder> python -I probes/supply_rank_probe.py

Device cost per case:
  Inpatient: CMS FY2025 IPPS AOR file, device charges per case by MS-DRG (V42, V41 filling gaps), times the national
    Medicare implant cost-to-charge ratio (cost reports, Worksheet D-3 line 72, 2023), as in probes/implant_weights_probe.py.
  Outpatient: CY2027 two-times file geometric mean cost per code (2025 claims) times the CY2027 Addendum P device offset
    percentage. Volume: two-times total frequency, January to September 2025, times 4/3.
Volume and payment, inpatient: Medicare inpatient hospitals by provider and service, 2019 and 2024 (suppressed cells
  under 11 are missing). Outpatient by hospital: Medicare outpatient by provider and APC, 2019 and 2024.
Largest systems: AHRQ compendium systems ranked by summed net patient revenue on 2023 cost reports.
Traditional Medicare only; inpatient groups 273/274 mix ablation with left atrial appendage closure.
"""
import collections, csv, glob, json, os, pathlib, re, sys

import duckdb
import numpy as np
import openpyxl

sys.stdout.reconfigure(encoding="utf-8")
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
RAW = DATA / "raw"
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)

SUPPLIES = {
    "Hip and knee implants": dict(drg="461 462 466 467 468 469 470 521 522", hcpcs="27447 27130 27446 27486 27487 27134 27137 27138", apc="5115 5116"),
    "Spinal fusion hardware and bone graft": dict(drg="402 426 427 428 429 430 447 448 450 451 453 454 455 456 457 458 459 460 471 472 473",
                                                  hcpcs="22551 22633 22630 22612 22600 22554 22856 22558", apc=""),
    "Ablation catheters": dict(drg="273 274", hcpcs="93656 93653 93654", apc="5213"),
    "Coronary stents": dict(drg="246 247 248 249 321 322", hcpcs="92928 92933 92943 C9600 C9602 C9604 C9607 92937 92920", apc="5192 5193 5194"),
    "Replacement heart valves by catheter (TAVR)": dict(drg="266 267", hcpcs="", apc=""),
    "Pacemakers and defibrillators": dict(drg="242 243 244 222 223 224 225 226 227 275 276 277",
                                          hcpcs="33208 33207 33206 33274 33249 33227 33228 33229 33230 33231 33262 33263 33264 33240", apc="5222 5223 5224 5231 5232"),
}
for s in SUPPLIES.values():
    for k in s: s[k] = set(s[k].split())


def num(x):
    try: return float(re.sub(r"[$,%\"\s]", "", str(x)))
    except ValueError: return None


# Inpatient device charges per case by DRG
dev = {}
for v in ("V41", "V42"):                     # V42 read last so it wins where both exist (2024 claims use V41/V42)
    p = pathlib.Path(glob.glob(str(RAW / f"ipps_aor/cn/*AOR {v}).txt"))[0]).as_posix()
    for d, n, c in duckdb.sql(f"select DRG, cases, dev_chgs from read_csv('{p}', delim='\t', header=true, all_varchar=true)").fetchall():
        if num(n) and num(n) > 0: dev[d.strip().zfill(3)] = num(c) / num(n)
ccr = con.sql("""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1,2,3)
  select sum(case when n.clmn_num='00300' then n.value end) / sum(case when n.clmn_num='00200' then n.value end)
  from fct_hospital_year f join raw r using (ccn, fy_begin_date, fy_end_date) join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type='STH' and not f.is_partial_year and f.file_year=2023 and n.wksht_cd='D30A180' and substr(n.line_num,1,3)='072'
    and n.clmn_num in ('00200','00300')""").fetchall()[0][0]

# Outpatient: 2025 claims cost and volume, 2027 device share, 2025 payment rate
tt = {}
for line in open(RAW / "opps_rule/twotimes/twotimes.txt", encoding="utf-8"):
    m = re.match(r"\s*\*?([0-9A-Z]{5})\s+\S+\s+\S+\s+.*?\$([\d,.]+)\s+(\d+)\s+\d+\s+(\d+)\s*$", line)
    if m: tt[m.group(1)] = (num(m.group(2)), int(m.group(4)) * 4 / 3)
off27 = {}
wb = openpyxl.load_workbook(next((RAW / "opps_rule/f2027").rglob("2027 FR Addendum P.xlsx")), read_only=True)
for r in wb["2027 FR HCPCS Offsets"].iter_rows(values_only=True):
    if r and r[0] and re.fullmatch(r"[0-9A-Z]{5}", str(r[0])) and num(r[6]) is not None:
        p = num(r[6]); off27[str(r[0])] = p / 100 if p > 1 else p
rate25 = {}
for c in csv.reader(open(RAW / "opps_rule/f2025/2025 NFRM Addendum B.11122024.txt", encoding="latin-1"), delimiter="\t"):
    if len(c) > 7 and re.fullmatch(r"[0-9A-Z]{5}", c[0]) and num(c[6]): rate25[c[0]] = num(c[6])

# Volume by hospital
drg = {y: con.sql(f"""select Rndrng_Prvdr_CCN, lpad(DRG_Cd::varchar,3,'0'), coalesce(try_cast(Tot_Dschrgs as double), 0), coalesce(try_cast(Avg_Tot_Pymt_Amt as double), 0)
    from read_parquet('{(RAW / f"drg/drg_{y}.parquet").as_posix()}')""").fetchall() for y in (2019, 2024)}
opps = {y: con.sql(f"""select Rndrng_Prvdr_CCN, APC_Cd, coalesce(try_cast(CAPC_Srvcs as double), 0) from read_parquet('{(RAW / f"opps/opps_{y}.parquet").as_posix()}')""").fetchall()
        for y in (2019, 2024)}

# Largest systems by net patient revenue, 2023 cost reports
sysrev = con.sql("""select a.ahrq_system_id, any_value(a.ahrq_system_name), sum(f.net_patient_revenue), count(*)
    from fct_hospital_year f join stg_ahrq_hospital a using (ccn) where f.file_year=2023 and f.facility_type='STH' and a.ahrq_system_id is not null
    group by 1 order by 3 desc""").fetchall()
TOPN = 25
top_ids = {r[0] for r in sysrev[:TOPN]}
sysof = dict(con.sql("select ccn, ahrq_system_id from stg_ahrq_hospital where ahrq_system_id is not null").fetchall())
in_top = lambda ccn: sysof.get(ccn) in top_ids
all_ip = sum(n for c, d, n, p in drg[2024]); top_ip = sum(n for c, d, n, p in drg[2024] if in_top(c))
print(f"implant cost-to-charge ratio 2023: {ccr:.3f}; top {TOPN} systems' share of all Medicare inpatient discharges 2024: {top_ip / all_ip:.1%}")
print(f"top {TOPN} systems' net patient revenue 2023: ${sum(r[2] for r in sysrev[:TOPN]) / 1e9:,.0f}B; first: {sysrev[0][1]}, last: {sysrev[TOPN - 1][1]}\n")

out = []
for name, s in SUPPLIES.items():
    ip = {y: [(c, d, n, p) for c, d, n, p in drg[y] if d in s["drg"]] for y in drg}
    ip_n = {y: sum(r[2] for r in ip[y]) for y in ip}
    ip_dev = sum(n * dev.get(d, 0) * ccr for c, d, n, p in ip[2024])
    ip_pay = sum(n * p for c, d, n, p in ip[2024])
    op_codes = [k for k in s["hcpcs"] if k in tt and k in off27]
    op_n = sum(tt[k][1] for k in op_codes)
    op_dev = sum(tt[k][1] * tt[k][0] * off27[k] for k in op_codes)
    op_pay = sum(tt[k][1] * rate25.get(k, 0) for k in op_codes)
    n_all = ip_n[2024] + op_n
    top_share = sum(r[2] for r in ip[2024] if in_top(r[0])) / ip_n[2024] if ip_n[2024] else None
    opa = {y: [(c, n) for c, a, n in opps[y] if a in s["apc"]] for y in opps}
    top_share_op = (sum(n for c, n in opa[2024] if in_top(c)) / sum(n for c, n in opa[2024])) if opa[2024] else None
    row = dict(supply=name, cases=round(n_all), inpatient_share=round(ip_n[2024] / n_all, 3),
               device_total=round(ip_dev + op_dev), device_per_case=round((ip_dev + op_dev) / n_all),
               device_share_of_payment=round((ip_dev + op_dev) / (ip_pay + op_pay), 3),
               ip_device_share=round(ip_dev / ip_pay, 3) if ip_pay else None, op_device_share=round(op_dev / op_pay, 3) if op_pay else None,
               ip_per_case=[round(ip_dev / ip_n[2024]), round(ip_pay / ip_n[2024])] if ip_n[2024] else None,
               op_per_case=[round(op_dev / op_n), round(op_pay / op_n)] if op_n else None, op_cases=round(op_n),
               ip_cases_2019=round(ip_n[2019]), ip_cases_2024=round(ip_n[2024]),
               op_apc_2019=round(sum(n for c, n in opa[2019])), op_apc_2024=round(sum(n for c, n in opa[2024])),
               top_share_ip=round(top_share, 3) if top_share is not None else None, top_share_op=round(top_share_op, 3) if top_share_op else None)
    out.append(row)
out.sort(key=lambda r: -r["device_total"])
for r in out: print(json.dumps(r))
print(f"\nbaseline: top {TOPN} systems hold {top_ip / all_ip:.1%} of all Medicare inpatient discharges")

# All-payer implant and supply cost at the largest systems (cost reports), 2019 to 2023
print("\nAll-payer cost-report lines, top systems vs everyone (2019 -> 2023, full-year reports):")
for col in ("implant_cost", "med_supplies_cost", "central_supply_cost", "drug_cost", "operating_income", "net_patient_revenue"):
    q = con.sql(f"""select f.file_year, sum(case when a.ahrq_system_id in ({','.join("'" + i + "'" for i in top_ids)}) then {col} end),
        sum({col}) from fct_hospital_year f left join stg_ahrq_hospital a using (ccn)
        where f.facility_type='STH' and not f.is_partial_year and f.file_year in (2019, 2023) group by 1 order by 1""").fetchall()
    (y0, t0, a0), (y1, t1, a1) = q
    print(f"  {col:22} top: ${t0 / 1e9:6.1f}B -> ${t1 / 1e9:6.1f}B ({t1 / t0 - 1:+.0%})   all: ${a0 / 1e9:6.1f}B -> ${a1 / 1e9:6.1f}B ({a1 / a0 - 1:+.0%})")
