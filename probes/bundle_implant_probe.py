"""Thesis T17: implant dollars inside the episodes Medicare bundles (TEAM from 2026, CJR-X from 2028), and whether the
randomized 2016 joint bundle (CJR) moved hospitals' implant cost.

    HC_DATA_DIR=<data folder> python probes/bundle_implant_probe.py [--export site/data/inputs/bundle_implants.json]

Stage 1, exposure (descriptive):
  Implant cost per inpatient case of each MS-DRG = CMS FY2025 AOR file (FY2023 Medicare claims, grouper V41) implant
  department charges x the national implant cost-to-charge ratio (Worksheet C line 72, FY2022 IPPS reports); shared
  with probes/site_of_care_probe.py. Cross-check: AOR national implant cost against the sum of hospitals' own Medicare
  inpatient implant cost (Worksheet D-3 Part A line 72 col 3, FY2023 reports).
  Episodes: the five TEAM episode types from CMS's PY1 target price file, written in grouper V41 DRGs (spinal fusion
  453-455, 459-460, 471-473 before the FY2025 split into 402, 426-430, 447-451).
  Inpatient cases are aged to 2024 claims volume per DRG, except spinal fusion, kept at FY2023 volume because the FY2025
  DRG split hides late-2024 cases in suppressed cells.
  Hospital split: claims counts by hospital (Medicare Inpatient by Provider and Service, 2023) scaled per DRG to AOR
  counts (cells under 11 are suppressed in the claims file; the TEAM share's lower bound puts every hidden case outside
  TEAM). TEAM = CMS participant list (August 2026). CJR-X = IPPS hospitals outside Maryland and TEAM; CMS has not
  published a list, so it is derived here (31+ joint cases in one visible year; the rule counts three baseline years,
  so the hospital count is a lower bound and is not published).
  Hospital outpatient episodes: TEAM starts episodes on outpatient knee, hip and ankle replacement and five spinal fusion
  codes; CJR-X on knee and hip only. Volume = all claims for each code, January to September 2025, in CMS's CY2027
  two-times file, annualized; implant cost per case = that file's geometric mean cost x the code's device offset share
  (CY2027 final rule Addendum P). Joints spread across hospitals by their APC 5115 cases (2024); spinal fusion by their
  inpatient fusion cases. Ambulatory surgery centers are not covered by either model and are left out.
Stage 2, the CJR precedent: hospitals in the 67 MSAs CMS drew in 2015 (intention to treat) against urban hospitals in
  other MSAs with 300+ visible DRG 469-470 cases in 2013 claims (stands in for CMS's 400-episode eligibility rule, which
  counts episodes the suppressed claims file cannot see; a logged deviation from the pre-registration). Outcome: log of observed over
  expected Medicare inpatient implant cost (D-3 line 72 over DRG mix x AOR implant cost per case), 2017-19 against
  2013-15. CBSA-cluster bootstrap. Pass rules fixed in THESIS_LOG.md T17 before results.
"""
import os, re, sys, json, pathlib, collections
import duckdb, numpy as np, openpyxl

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = (ROOT / "probes" / "site_of_care_probe.py").read_text(encoding="utf-8")
g = {"__file__": str(ROOT / "probes" / "site_of_care_probe.py")}
exec(src[:src.index("def build(year)")], g)  # national CCRs (ccr) and AOR per-DRG costs (A); module setup only
A, con, ccr, DATA = g["A"], g["con"], g["ccr"], g["DATA"]
R = DATA / "raw"
P = lambda p: pathlib.Path(p).as_posix()

EP = {  # TEAM episode types, grouper V41 DRGs
    "Spinal fusion": ["453", "454", "455", "459", "460", "471", "472", "473"],
    "Hip and knee replacement": ["469", "470", "521", "522"],
    "Hip and thigh fracture repair": ["480", "481", "482"],
    "Coronary bypass": ["231", "232", "233", "234", "235", "236"],
    "Major bowel surgery": ["329", "330", "331"],
}
# Hospital outpatient episodes. TEAM and CJR-X start an episode on these HCPCS codes in the hospital outpatient department.
# Volume: all claims (TOT.FREQ) January to September 2025 in CMS's CY2027 two-times file, annualized. Implant cost per case:
# that file's geometric mean cost x the code's device offset percentage (CY2027 final rule Addendum P, CY2025 claims).
OPC = {  # code: (episode, Jan-Sep 2025 claims, geometric mean cost, device offset share, in CJR-X)
    "27447": ("Hip and knee replacement", 134595, 13641.61, .4278, True),
    "27130": ("Hip and knee replacement", 80589, 13932.25, .4665, True),
    "27702": ("Hip and knee replacement", 1826, 28860.40, .6363, False),  # ankle: TEAM only
    "22551": ("Spinal fusion", 7353, 14140.96, .3971, False),
    "22554": ("Spinal fusion", 189, 14601.07, .3922, False),
    "22612": ("Spinal fusion", 2887, 17873.52, .4654, False),
    "22630": ("Spinal fusion", 1130, 29658.75, .5572, False),
    "22633": ("Spinal fusion", 4176, 29871.11, .5834, False),
}
NECK_OP = ["22551", "22554"]   # mapped by TEAM under the neck fusion DRGs (471-473)
JOINT_OP = ["27447", "27130"]
LEJR = EP["Hip and knee replacement"]
SPINE_V42 = ["402", "426", "427", "428", "429", "430", "447", "448", "450", "451"]  # FY2025 split, in late-2024 claims

# ---- Stage 1 -------------------------------------------------------------------------------------------------
print(f"National implant cost-to-charge ratio {ccr['dev']:.3f}")
aor_total = sum(a["n"] * a["dev"] for a in A.values())
d3 = con.execute("""with r as (select ccn, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt
   where year(fy_end_date)=2023 and substr(ccn,3,2) between '00' and '08' and substr(ccn,1,2)<>'21' group by 1)
  select sum(value) from r join stg_hcris_nmrc n on n.rpt_rec_num=r.rr
  where n.wksht_cd='D30A180' and substr(n.line_num,1,3)='072' and n.clmn_num='00300'""").fetchall()[0][0]
print(f"Check: AOR national Medicare inpatient implant cost ${aor_total / 1e9:.2f}B; hospitals' own (D-3 line 72) ${d3 / 1e9:.2f}B")

wb = openpyxl.load_workbook(R / "team" / "team-participants.xlsx", read_only=True)
TEAM = {str(r[1]).zfill(6) for r in wb.worksheets[0].iter_rows(min_row=3, values_only=True) if r[1]}
print(f"TEAM participant CCNs: {len(TEAM)}")

cl = collections.defaultdict(float); tot = collections.Counter(); tot24 = collections.Counter()
for ccn, drg, n in duckdb.sql(f"select Rndrng_Prvdr_CCN, lpad(DRG_Cd,3,'0'), Tot_Dschrgs::double from '{P(R / 'drg' / 'drg_2023.parquet')}'").fetchall():
    cl[ccn, drg] += n; tot[drg] += n
for drg, n in duckdb.sql(f"select lpad(DRG_Cd,3,'0'), sum(Tot_Dschrgs::double) from '{P(R / 'drg' / 'drg_2024.parquet')}' group by 1").fetchall(): tot24[drg] = n
hop = {k: v for k, v in duckdb.sql(f"select Rndrng_Prvdr_CCN, sum(CAPC_Srvcs::double) from '{P(R / 'opps' / 'opps_2024.parquet')}' "
                                   "where APC_Cd='5115' and CAPC_Srvcs is not null group by 1").fetchall() if v}
hop_total = sum(hop.values())

joint_cases = collections.Counter()
for (c, d), n in cl.items():
    if d in LEJR: joint_cases[c] += n
for c, n in hop.items(): joint_cases[c] += n * 0.86  # 27447 + 27130 are 86% of APC 5115 claims in the two-times file


def bucket(c):
    if c in TEAM: return "TEAM"
    if c.startswith("21"): return "Maryland"
    if not ("00" <= c[2:4] <= "08"): return "Not paid under IPPS"
    return "CJR-X" if joint_cases[c] >= 31 else "CJR-X, under 31 joint cases"


BUCKETS = ["TEAM", "CJR-X", "CJR-X, under 31 joint cases", "Maryland", "Not paid under IPPS"]


def status(by, total, cjrx_applies):
    """Collapse hospital buckets to the bundle that covers the dollars: TEAM, CJR-X (joints only, 31+ cases) or none."""
    team = by["TEAM"]; cj = by["CJR-X"] if cjrx_applies else 0
    return dict(team=round(team), cjrx=round(cj), none=round(total - team - cj))


rows, team_lo = [], 0.0
for k, ds in EP.items():
    # age FY2023 AOR cases to 2024 claims volume: per DRG where the grouper is unchanged; spinal fusion as a group (FY2025 split)
    if k == "Spinal fusion":
        # kept at FY2023 volume: in 2024 claims the FY2025 split spreads October-December cases over new DRG cells, most
        # under the 11-case cut (unchanged neck fusion DRGs 471-473 +3%, split DRGs -31%, new DRGs only 4.4K visible)
        age = {d: 1.0 for d in ds}
    else:
        f = sum(tot24[d] for d in ds) / sum(tot[d] for d in ds)  # episode-wide where a DRG's visible cells are thin
        age = {d: tot24[d] / tot[d] if tot[d] >= 500 else f for d in ds}
    by = collections.Counter(); n_cases = sum(A[d]["n"] * age[d] for d in ds)
    for (c, d), n in cl.items():
        if d in ds:
            by[bucket(c)] += n * A[d]["n"] / tot[d] * age[d] * A[d]["dev"]
            if c in TEAM: team_lo += n * age[d] * A[d]["dev"]  # lower bound: suppressed cases all outside TEAM
    total = sum(A[d]["n"] * age[d] * A[d]["dev"] for d in ds)
    rows.append(dict(episode=k, setting="Inpatient", year="2024 claims (spinal fusion FY2023)", cases=round(n_cases), implant_per_case=round(total / n_cases),
                     implant_total=round(total), coverage=round(sum(tot[d] for d in ds) / sum(A[d]["n"] for d in ds), 3),
                     split={b: round(by[b]) for b in BUCKETS}, status=status(by, total, k == "Hip and knee replacement")))
# outpatient: joints spread by each hospital's APC 5115 cases; spinal fusion by its inpatient fusion cases (no hospital-level code counts)
sp_h = collections.Counter()
for (c, d), n in cl.items():
    if d in EP["Spinal fusion"]: sp_h[c] += n
sp_total = sum(sp_h.values())
for k, key in [("Hip and knee replacement", "joint"), ("Spinal fusion", "spine")]:
    codes = [c for c, v in OPC.items() if v[0] == k]
    cases = sum(OPC[c][1] * 12 / 9 for c in codes)
    total = sum(OPC[c][1] * 12 / 9 * OPC[c][2] * OPC[c][3] for c in codes)
    cj_total = sum(OPC[c][1] * 12 / 9 * OPC[c][2] * OPC[c][3] for c in codes if OPC[c][4])
    by, by_cj = collections.Counter(), collections.Counter()
    w = {c: n / hop_total for c, n in hop.items()} if key == "joint" else {c: n / sp_total for c, n in sp_h.items()}
    for c, s_ in w.items(): by[bucket(c)] += s_ * total; by_cj[bucket(c)] += s_ * cj_total
    st = dict(team=round(by["TEAM"]), cjrx=round(by_cj["CJR-X"]), none=round(total - by["TEAM"] - by_cj["CJR-X"]))
    team_lo += by["TEAM"]
    rows.append(dict(episode=k, setting="Hospital outpatient", year="2025 claims, annualized", cases=round(cases), implant_per_case=round(total / cases),
                     implant_total=round(total), coverage=None, split={b: round(by[b]) for b in BUCKETS}, status=st))

print("\nImplant dollars by TEAM episode type (Medicare fee-for-service; inpatient 2024, hospital outpatient 2025)")
for r in rows:
    s, st = r["implant_total"], r["status"]
    print(f"  {r['episode'] + ', ' + r['setting'].lower():48s} cases {r['cases']:8,d}  implant/case {r['implant_per_case']:6,d}  total ${s / 1e6:6,.0f}M  "
          f"TEAM {st['team'] / s:.0%}  CJR-X {st['cjrx'] / s:.0%}  none {st['none'] / s:.0%}" + (f"  (claims cover {r['coverage']:.0%})" if r["coverage"] else ""))
grand = sum(r["implant_total"] for r in rows)
team_now = sum(r["status"]["team"] for r in rows)
cjrx = sum(r["status"]["cjrx"] for r in rows)
joint_total = sum(r["implant_total"] for r in rows if r["episode"] == "Hip and knee replacement")
op_share = sum(r["implant_total"] for r in rows if r["episode"] == "Hip and knee replacement" and r["setting"] != "Inpatient") / joint_total
print(f"  All: ${grand / 1e9:.2f}B; TEAM ${team_now / 1e9:.2f}B ({team_now / grand:.0%}; lower bound {team_lo / grand:.0%}); CJR-X joints from 2028 ${cjrx / 1e9:.2f}B; "
      f"outpatient share of joint implant dollars {op_share:.0%}")
n_cjrx = sum(1 for c in joint_cases if bucket(c) == "CJR-X")
n_team_j = sum(1 for c in joint_cases if bucket(c) == "TEAM")
print(f"  Hospitals with joint cases: TEAM {n_team_j}; derived CJR-X (31+ in one year, visible cells only) {n_cjrx}, a lower bound")

# implant cost per case against the TEAM PY1 target price (mean of the nine regions; standardized Medicare episode spending).
# A ratio across bases (hospital implant cost against Medicare payments), not a share. DRG 470 and 473 targets pool
# inpatient and outpatient episodes, so their implant cost is weighted by setting.
wb = openpyxl.load_workbook(R / "team" / "team-py1-prlim-target-prices.xlsx", read_only=True)
tp = collections.defaultdict(list)
for r in wb["Prelim_TP_DRG_Reg"].iter_rows(values_only=True):
    if r[1] and isinstance(r[8], (int, float)): tp[str(r[2])].append(r[8])


def blended(d, op_codes):
    n_ip = (tot24[d] / tot[d] if tot[d] >= 500 else 1) * A[d]["n"]; c_ip = n_ip * A[d]["dev"]
    n_op = sum(OPC[c][1] * 12 / 9 for c in op_codes); c_op = sum(OPC[c][1] * 12 / 9 * OPC[c][2] * OPC[c][3] for c in op_codes)
    return (c_ip + c_op) / (n_ip + n_op), n_op / (n_ip + n_op)


TARGET = [("470", "Hip or knee replacement, no major complication", JOINT_OP), ("469", "Hip or knee replacement, major complication", []),
          ("473", "Neck fusion, no complication", NECK_OP), ("482", "Hip or thigh fracture repair, no complication", [])]
target = []
print("\nImplant cost per case against the TEAM PY1 target price (whole 30-day episode, Medicare spending)")
for d, label, codes in TARGET:
    t = float(np.mean(tp[d])); imp, op_sh = blended(d, codes)
    target.append(dict(drg=d, label=label, target=round(t), implant=round(imp), outpatient_share=round(op_sh, 2)))
    print(f"  DRG {d} {label:48s} target {t:8,.0f}  implant {imp:6,.0f} = {imp / t:.0%}  (outpatient {op_sh:.0%} of cases)")

# ---- Stage 2: CJR precedent -----------------------------------------------------------------------------------
txt = (R / "cjr" / "fr2015.txt").read_text(encoding="utf-8", errors="ignore")
blk = txt[txt.index("Table 4--MSAs Included in the CJR Model"):][:6000]
CJR = set(re.findall(r"\n(\d{5})\.{3,}", blk))
assert len(CJR) == 67, len(CJR)
YRS = [2013, 2014, 2015, 2017, 2018, 2019]
O, E, L = {}, collections.Counter(), collections.Counter()
for y in YRS:
    for ccn, v in con.execute(f"""with r as (select ccn, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt
        where year(fy_end_date)={y} group by 1)
        select r.ccn, sum(value) from r join stg_hcris_nmrc n on n.rpt_rec_num=r.rr
        where n.wksht_cd='D30A180' and substr(n.line_num,1,3)='072' and n.clmn_num='00300' group by 1""").fetchall(): O[ccn, y] = v
    for ccn, drg, n in duckdb.sql(f"select Rndrng_Prvdr_CCN, lpad(DRG_Cd,3,'0'), Tot_Dschrgs::double from '{P(R / 'drg' / f'drg_{y}.parquet')}'").fetchall():
        if drg in A:
            E[ccn, y] += n * A[drg]["dev"]
            if drg in LEJR: L[ccn, y] += n * A[drg]["dev"]
cb = dict(con.execute("select ccn, any_value(cbsa) from fct_hospital_year where file_year=2015 group by 1").fetchall())
vol = collections.Counter()
for ccn, n in duckdb.sql(f"select Rndrng_Prvdr_CCN, sum(Tot_Dschrgs::double) from '{P(R / 'drg' / 'drg_2013.parquet')}' "
                         "where lpad(DRG_Cd,3,'0') in ('469','470') group by 1").fetchall():
    if cb.get(ccn): vol[str(cb[ccn])] += n
pre, post = [2013, 2014, 2015], [2017, 2018, 2019]
H = []
for ccn in sorted({c for c, _ in E}):
    c = str(cb.get(ccn) or "")
    if ccn[2:4] > "08" or ccn.startswith("21") or not re.fullmatch(r"\d{5}", c) or c.startswith("999"): continue
    if not all(O.get((ccn, y), 0) > 0 and E[ccn, y] > 0 for y in pre + post): continue
    lsh = float(np.mean([L[ccn, y] / E[ccn, y] for y in pre]))
    if lsh <= 0: continue
    lr = {y: np.log(O[ccn, y] / E[ccn, y]) for y in pre + post}
    H.append(dict(cbsa=c, t=c in CJR, elig=vol[c] >= 300, lsh=lsh, d=np.mean([lr[y] for y in post]) - np.mean([lr[y] for y in pre]), pt=lr[2015] - lr[2013]))
T = [h for h in H if h["t"]]; C = [h for h in H if not h["t"] and h["elig"]]
rng = np.random.default_rng(17)


def did(t, c, k="d"): return float(np.mean([h[k] for h in t]) - np.mean([h[k] for h in c]))


def boot(t, c, k="d", B=2000):
    gt, gc = collections.defaultdict(list), collections.defaultdict(list)
    for h in t: gt[h["cbsa"]].append(h)
    for h in c: gc[h["cbsa"]].append(h)
    kt, kc = sorted(gt), sorted(gc)
    out = np.array([did([h for x in rng.choice(kt, len(kt)) for h in gt[x]], [h for x in rng.choice(kc, len(kc)) for h in gc[x]], k) for _ in range(B)])
    return np.percentile(out, [2.5, 97.5]), float(out.std())


print(f"\nCJR precedent: treated hospitals {len(T)} in {len({h['cbsa'] for h in T})} MSAs; controls {len(C)} in {len({h['cbsa'] for h in C})} MSAs")
precedent = {}
for name, f in [("all", lambda h: True), ("joints half or more of expected implant cost", lambda h: h["lsh"] >= .5)]:
    t, c = [h for h in T if f(h)], [h for h in C if f(h)]
    est = did(t, c); ci, se = boot(t, c); pt = did(t, c, "pt"); ptci, _ = boot(t, c, "pt", 500)
    mde = 2.8 * se
    if est < np.log(0.97) and ci[1] < 0: verdict = "cut"
    elif ci[0] > -mde and ci[1] < mde and mde <= 0.05: verdict = "no detectable effect"
    else: verdict = "inconclusive"
    precedent[name] = dict(n_t=len(t), n_c=len(c), did=float(np.expm1(est)), lo=float(np.expm1(ci[0])), hi=float(np.expm1(ci[1])), mde=mde,
                           pretrend=pt, verdict=verdict, joint_share=float(np.mean([h["lsh"] for h in t])))
    print(f"  {name}: n {len(t)}/{len(c)}  change {np.expm1(est):+.1%} (95% {np.expm1(ci[0]):+.1%} to {np.expm1(ci[1]):+.1%})  MDE {mde:.1%}  "
          f"pre-trend gap 2013-15 {pt:+.3f} ({ptci[0]:+.3f} to {ptci[1]:+.3f})  verdict: {verdict}")

if "--export" in sys.argv:
    out = pathlib.Path(sys.argv[sys.argv.index("--export") + 1]); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(check=dict(aor=round(aor_total), cost_report=round(d3)), buckets=BUCKETS, episodes=rows,
                                   totals=dict(all=round(grand), team=round(team_now), team_lo=round(team_lo), cjrx_joints=round(cjrx),
                                               joint_total=round(joint_total), outpatient_share=round(op_share, 3), hospitals_team=n_team_j),
                                   target=target, precedent=precedent), indent=1), encoding="utf-8")
    print(f"wrote {out}")
