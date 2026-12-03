"""Hospital matching here predates the audit in hpt_match.py; T4 outcome in DECISIONS.md.
Commercial price of a hip or knee replacement against Medicare, carve-outs accounted for.

    HC_DATA_DIR=<data folder> python probes/hpt_joint_probe.py

MS-DRG 470 (major hip and knee joint replacement without MCC), inpatient, commercial plans, from hospital price
files (ingest/fetch_hpt.py). For each hospital, payer and plan:
  base       the DRG 470 rate: a case-rate dollar amount, or a percent of billed charges applied to the DRG's
             gross charge on the same file
  carve-out  the notes mention implants or devices being paid separately (implant, device, prosthe, invoice,
             carve, cost plus, 0278, 0275), or the plan lists inpatient rates for joint implant items (C1776)
  all-in     for carve-outs, base plus the implant payment: the typical implant charge for a DRG 470 case at
             that hospital (CMS AOR device charges per DRG 470 case, scaled from the national to the hospital's
             charge level by implant cost-to-charge ratios) times what that plan pays per dollar of implant charge
Medicare: the hospital's average total Medicare payment for DRG 470 (2023). Anomaly checks print first.
"""
import os, re, glob, pathlib, collections, functools
import duckdb, numpy as np
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT", "MEMORIAL"}
tok = lambda s: {w for w in re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"['’]", "", (s or "").upper())).split() if w not in STOP and len(w) > 2}
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall()]
@functools.lru_cache(maxsize=None)
def ccn(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
NOVOL = re.compile(r"no services performed|lookback", re.I)     # placeholder rate: the payer bought none in the lookback year
ODD = re.compile(r"hospice|prison|correction|jail|worker|auto|liability|travel|student|international", re.I)  # niche plans filed as commercial
NATIONAL = re.compile(r"united|uhc|optum|umr|aetna|cigna|bcbs|blue|anthem|medica|multiplan|humana|first health|phcs|employer health", re.I)
CARVE = re.compile(r"implant|device|prosthe|invoice|carve|cost ?plus|cost \+|\b027[58]\b", re.I)

# national and hospital implant cost-to-charge ratios, and AOR device charge per DRG 470 case
ccr_h = dict(con.sql("""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, sum(n.value) filter (where n.clmn_num = '00300') / nullif(sum(n.value) filter (where n.clmn_num = '00200'), 0)
  from fct_hospital_year f join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year = 2023 and not f.is_partial_year and n.wksht_cd = 'D30A180' and substr(n.line_num, 1, 3) = '072'
  group by 1""").fetchall())
aor = glob.glob(str(DATA / "raw/ipps_aor/cn/*AOR V41).txt"))[0]
(dev470,) = duckdb.sql(f"select cast(dev_chgs as double) / cast(cases as double) from read_csv('{pathlib.Path(aor).as_posix()}', delim='\t', header=true, all_varchar=true) where trim(DRG) = '470'").fetchall()[0]
CCR_NATL = 0.254                                                   # Worksheet D-3 line 72, all hospitals, 2023 (implant_weights_probe)
# commercial plans, however the file names them ("Commercial|PPO", "All Commercial Plans", "Commerical")
COMM = "regexp_matches(plan, '(?i)commer') and not regexp_matches(plan, '(?i)medicare|medicaid|medi-cal|workers')"
DRGP = (DATA / "raw/drg/drg_2023.parquet").as_posix()
mcr = {c: p for c, p in duckdb.sql(f"""select "Rndrng_Prvdr_CCN", cast("Avg_Tot_Pymt_Amt" as double)
    from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()}
# Where the hospital's DRG 470 cell is suppressed (under 11 cases): its Medicare payment level across all its DRGs,
# against the national average for the same DRGs, times the national DRG 470 payment. Checked where both exist.
pidx = dict(duckdb.sql(f"""
  with d as (select "Rndrng_Prvdr_CCN" c, "DRG_Cd" g, cast("Tot_Dschrgs" as double) n, cast("Avg_Tot_Pymt_Amt" as double) p from read_parquet('{DRGP}')),
       nat as (select g, sum(n * p) / sum(n) np from d group by 1)
  select c, sum(n * p) / sum(n * np) from d join nat using (g) group by 1 having sum(n) >= 100""").fetchall())
NAT470 = duckdb.sql(f"""select sum(cast("Tot_Dschrgs" as double) * cast("Avg_Tot_Pymt_Amt" as double)) / sum(cast("Tot_Dschrgs" as double))
    from read_parquet('{DRGP}') where "DRG_Cd" = '470'""").fetchall()[0][0]
both = [c for c in mcr if c in pidx]
print(f"Medicare DRG 470 fallback check: estimate against actual, {len(both)} hospitals, median ratio "
      f"{np.median([pidx[c] * NAT470 / mcr[c] for c in both]):.2f}, middle half {np.percentile([pidx[c] * NAT470 / mcr[c] for c in both], 25):.2f} to "
      f"{np.percentile([pidx[c] * NAT470 / mcr[c] for c in both], 75):.2f}")

drg = duckdb.sql(f"""select system, location, file, payer, plan, methodology, neg_dollar, neg_pct, notes
    from read_parquet({f}) where drg = '470' and setting in ('inpatient', 'both') and payer is not null and {COMM}""").fetchall()
wc = duckdb.sql(f"""select count(*) from read_parquet({f}) where drg = '470' and payer is not null and plan ilike '%workers%'""").fetchall()[0][0]
files_total = len(f)
files_with_470 = duckdb.sql(f"select count(distinct file) from read_parquet({f}) where drg = '470'").fetchall()[0][0]
print(f"PRELIMINARY unless both systems are complete. Files parsed {files_total}, with DRG 470 rates {files_with_470}; workers' compensation rates removed by plan name {wc}")
# any inpatient implant price for the plan (revenue code 0275/0276/0278 or device HCPCS), the broader carve-out signal
any_imp = {(r[0], r[1], r[2]) for r in duckdb.sql(f"""select distinct file, payer, plan from read_parquet({f})
    where drg is null and payer is not null and {COMM} and setting in ('inpatient', 'both') and (neg_dollar > 0 or neg_pct > 0)""").fetchall()}
drg_gross = {r[0]: r[1] for r in duckdb.sql(f"""select file, median(gross) from read_parquet({f})
    where drg = '470' and payer is null and gross > 0 group by 1""").fetchall()}
# what each plan pays per dollar of implant charge on joint implant items, inpatient
imp = collections.defaultdict(list)
for file, payer, plan, pay, gross in duckdb.sql(f"""
    with g as (select file, coalesce(cdm, description) k, max(gross) gross from read_parquet({f})
               where payer is null and gross > 100 and (hcpcs = 'C1776' or regexp_matches(upper(description), 'KNEE|HIP|JOINT DVC|ACETAB|FEMORAL|TIBIA'))
               and setting in ('inpatient', 'both') group by 1, 2)
    select p.file, p.payer, p.plan, coalesce(p.neg_dollar, p.neg_pct / 100 * g.gross), g.gross
    from read_parquet({f}) p join g on g.file = p.file and g.k = coalesce(p.cdm, p.description)
    where p.payer is not null and regexp_matches(p.plan, '(?i)commer') and not regexp_matches(p.plan, '(?i)medicare|medicaid|medi-cal|workers') and p.setting in ('inpatient', 'both') and (p.neg_dollar > 0 or p.neg_pct > 0)""").fetchall():
    imp[(file, payer, plan)].append(pay / gross)

share = collections.Counter((file, dol) for _, _, file, _, _, _, dol, _, _ in drg if dol)   # one dollar figure across many payers is a default
res = []; loss = collections.Counter(); placeholder = []
for sysn, loc, file, payer, plan, meth, dol, pc, notes in drg:
    c = ccn(loc)
    if not c: loss["location not matched to a hospital"] += 1; continue
    if meth and "diem" in meth.lower(): loss["per diem (a daily rate, not a case price)"] += 1; continue
    if c not in mcr and c not in pidx: loss["no Medicare payments to rebuild from"] += 1; continue
    if dol and share[(file, dol)] >= 4: loss["one figure shared by 4+ payers"] += 1; continue
    if ODD.search(f"{payer} {plan}"): loss["niche plan (hospice, prison, auto, ...)"] += 1; continue
    if notes and NOVOL.search(notes): placeholder.append((c, dol, pc)); loss["placeholder: no cases in lookback year"] += 1; continue
    base = dol if dol else (pc / 100 * drg_gross[file] if pc and file in drg_gross else None)
    if not base: continue
    noted = bool(notes and CARVE.search(notes)); items_ = (file, payer, plan) in any_imp
    carve = noted or items_
    allin = base
    if carve and ccr_h.get(c) and 0.15 <= ccr_h[c] <= 0.8 and (file, payer, plan) in imp:
        allin = base + dev470 * (CCR_NATL / ccr_h[c]) * float(np.median(imp[(file, payer, plan)]))
    res.append(dict(evidence="notes" if noted else "item prices only" if items_ else "neither", sys=sysn, loc=loc, ccn=c, payer=payer, plan=plan, meth=meth, base=base, allin=allin, carve=carve,
                    noted=bool(notes and CARVE.search(notes)), mcr=mcr.get(c) or pidx[c] * NAT470, mcr_est=c not in mcr,
                    payer_class="national carrier" if NATIONAL.search(payer) else "regional, Medi-Cal plan or medical group", notes=(notes or "")[:120]))
print(f"rates set aside: {dict(loss)}; unmatched locations: {sorted({l for _, l, *_ in drg if not ccn(l)})[:12]}")
print(f"DRG 470 commercial rates matched to a hospital with Medicare DRG 470 payments: {len(res)} at {len({r['ccn'] for r in res})} hospitals")
print(f"  carve-out evidence: {collections.Counter(r['evidence'] for r in res)}; methodology by evidence: "
      f"{ {e: collections.Counter(r['meth'] for r in res if r['evidence'] == e).most_common(3) for e in ('notes', 'item prices only', 'neither')} }")
print(f"  methodology: {collections.Counter(r['meth'] for r in res).most_common(4)}")
print(f"  by payer class: {collections.Counter(r['payer_class'] for r in res)}; Medicare figure estimated for {sum(r['mcr_est'] for r in res)} rates")
b = np.array([r["base"] / r["mcr"] for r in res]); a = np.array([r["allin"] / r["mcr"] for r in res])
print("base over Medicare  p1 p5 p25 p50 p75 p95 p99:", np.round(np.percentile(b, [1, 5, 25, 50, 75, 95, 99]), 2))
print("all-in over Medicare p1 p5 p25 p50 p75 p95 p99:", np.round(np.percentile(a, [1, 5, 25, 50, 75, 95, 99]), 2))
for lab, sel in (("no carve-out evidence", [r["evidence"] == "neither" for r in res]), ("carve-out by notes, rebuilt", [r["evidence"] == "notes" for r in res]),
                 ("item prices only, rebuilt", [r["evidence"] == "item prices only" for r in res])):
    x = a[np.array(sel)]
    if len(x): print(f"  {lab}: {len(x)} rates, median {np.median(x):.2f}x Medicare, 25th {np.percentile(x, 25):.2f}, 75th {np.percentile(x, 75):.2f}")
for cl in ("national carrier", "regional, Medi-Cal plan or medical group"):
    for ev in ("neither", "notes", "item prices only"):
        x = np.array([v for r, v in zip(res, a) if r["payer_class"] == cl and r["evidence"] == ev])
        if len(x): print(f"  {cl} / {ev}: {len(x)} rates at {len({r['ccn'] for r in res if r['payer_class'] == cl and r['evidence'] == ev})} hospitals, "
                         f"median {np.median(x):.2f}x Medicare, middle half {np.percentile(x, 25):.2f} to {np.percentile(x, 75):.2f}, below 0.7x {np.mean(x < 0.7):.0%}")
order = np.argsort(a)
print("lowest 6 and highest 6 (all-in over Medicare):")
for i in list(order[:6]) + list(order[-6:]):
    r = res[i]
    print(f"  {a[i]:5.2f}x  {r['loc'][:28]:28} {r['payer'][:16]:16} {r['plan'][:28]:28} {r['meth'][:14]:14} base ${r['base']:,.0f} mcr ${r['mcr']:,.0f} | {r['notes'][:60]}")
byp = collections.defaultdict(list)
for r, x in zip(res, a): byp[r["payer"]].append(x)
print("by payer (all-in over Medicare):")
for p, v in sorted(byp.items(), key=lambda kv: -len(kv[1]))[:8]:
    print(f"  {p[:24]:24} {len(v):4} rates  median {np.median(v):.2f}x")
# Falsifier (THESIS_LOG T4): does the add-back, through the hospital's cost-to-charge ratio, drive the result?
hc = collections.defaultdict(list)
for r, x in zip(res, a): hc[r["ccn"]].append(x)
cs = [c for c in hc if ccr_h.get(c)]
if len(cs) >= 8:
    print(f"falsifier: hospital median all-in ratio against log implant CCR, correlation "
          f"{np.corrcoef([np.log(np.median(hc[c])) for c in cs], [np.log(ccr_h[c]) for c in cs])[0, 1]:.2f} ({len(cs)} hospitals)")

ma = []
for loc, dol in duckdb.sql(f"""select location, neg_dollar from read_parquet({f}) where drg = '470' and neg_dollar > 1000
        and regexp_matches(plan, '(?i)medicare') and coalesce(methodology, '') not ilike '%diem%' and not regexp_matches(coalesce(notes, ''), '(?i)lookback')""").fetchall():
    c = ccn(loc)
    if c and (c in mcr or c in pidx): ma.append(dol / (mcr.get(c) or pidx[c] * NAT470))
if ma: print(f"mirror test, Medicare Advantage DRG 470 rates over traditional Medicare: {len(ma)} rates, median {np.median(ma):.2f}, middle half "
             f"{np.percentile(ma, 25):.2f} to {np.percentile(ma, 75):.2f}")

# Same hospital, same procedure: how far apart are the national carriers? Payers folded to parent; one figure per parent
# (median across its plans); bundled contracts only, so carve-outs cannot drive the spread.
PARENT = [("United", r"united|uhc|optum|umr"), ("Aetna", r"aetna"), ("Cigna", r"cigna"), ("First Health network", r"first health|coventry"),
          ("Blue plan", r"bcbs|blue|anthem|regence|premera"), ("Humana", r"humana")]
par = lambda p: next((n for n, rx in PARENT if re.search(rx, p, re.I)), None)
hp = collections.defaultdict(lambda: collections.defaultdict(list))
for r in res:
    if r["payer_class"] == "national carrier" and r["evidence"] == "neither" and par(r["payer"]): hp[r["ccn"]][par(r["payer"])].append(r["base"])
sp = []
for c, d in hp.items():
    m = {k: float(np.median(v)) for k, v in d.items() if k != "First Health network"}   # a rented network, not a carrier's own contract
    if len(m) >= 3: sp.append((max(m.values()) / min(m.values()), max(m.values()) - min(m.values()), c, m))
if sp:
    x = np.array([s[0] for s in sp]); g = np.array([s[1] for s in sp])
    print(f"within hospital, highest over lowest national carrier (3+ carriers, bundled): {len(sp)} hospitals, median {np.median(x):.2f}x, "
          f"middle half {np.percentile(x, 25):.2f} to {np.percentile(x, 75):.2f}; dollar gap median ${np.median(g):,.0f}, middle half ${np.percentile(g, 25):,.0f} to ${np.percentile(g, 75):,.0f}")
    lowest = collections.Counter(min(s[3], key=s[3].get) for s in sp); highest = collections.Counter(max(s[3], key=s[3].get) for s in sp)
    print(f"  lowest-priced carrier at each hospital: {dict(lowest)}; highest: {dict(highest)}")
    for s in sorted(sp)[:3] + sorted(sp)[-4:]:
        print(f"  {s[0]:.2f}x ${s[1]:,.0f} {s[2]} " + ", ".join(f"{k} ${v:,.0f}" for k, v in sorted(s[3].items(), key=lambda kv: kv[1])))
# Mirror: the same spread among Medicare Advantage carriers, whose DRG rates track Medicare by design, should be small.
mh = collections.defaultdict(lambda: collections.defaultdict(list))
for loc, payer, dol in duckdb.sql(f"""select location, payer, neg_dollar from read_parquet({f}) where drg = '470' and neg_dollar > 1000
        and regexp_matches(plan, '(?i)medicare') and coalesce(methodology, '') not ilike '%diem%' and not regexp_matches(coalesce(notes, ''), '(?i)lookback')""").fetchall():
    c = ccn(loc); pp = par(payer)
    if c and pp and pp != "First Health network": mh[c][pp].append(dol)
msp = [max(m.values()) / min(m.values()) for m in ({k: float(np.median(v)) for k, v in d.items()} for d in mh.values()) if len(m) >= 3]
if msp: print(f"mirror, Medicare Advantage carriers at the same hospital, highest over lowest: {len(msp)} hospitals, median {np.median(msp):.2f}x, "
              f"middle half {np.percentile(msp, 25):.2f} to {np.percentile(msp, 75):.2f}")
