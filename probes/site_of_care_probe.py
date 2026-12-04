"""Thesis T16: what the hospital earns on the surgeries Medicare lets leave the inpatient-only list in 2027 and 2028,
how much supply and implant spend rides with them, and how fast earlier removals left the inpatient setting.

    HC_DATA_DIR=<data folder> python probes/site_of_care_probe.py [--export site/data/inputs/site_of_care.json]

Cost per Medicare case of each MS-DRG, hospital by hospital (main build):
  hospital h's Medicare inpatient cost (Worksheet D-1 Part II line 49) spread over its MS-DRGs in proportion to
  charges (CMS Medicare Inpatient Hospitals by Provider and Service, discharges x average covered charges), each
  DRG's charges weighted by a department adjustment: the DRG's own cost-to-charge ratio from its department mix
  (CMS FY2025 AOR file, charges in 19 departments, FY2023 claims, grouper V41) over the national one. Department
  ratios are national Worksheet C totals (col 5 cost / col 8 charges) for IPPS hospitals, FY2022 reports.
  Payment = average total Medicare payment on the claim (DRG, outlier, IME, DSH, capital, beneficiary share;
  uncompensated-care payments are not on claims and are left out on both sides of the level check).
Supply and implant cost per case = AOR supply and device charges x their national ratios, scaled by the ratio of
  the main build's total cost to the AOR build's (AOR charges are lower than claims charges).
Procedure families are hand-mapped from the CY2027 OPPS final rule (CMS-1850-FC): codes removed from the
  inpatient-only list for 2027, and the cardiac, vascular and brain procedures still on it, scheduled for 2028.
Tests fixed in THESIS_LOG.md T16 before results.
"""
import os, sys, glob, json, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
P = lambda p: pathlib.Path(p).as_posix()

FAM = {  # family -> (wave, DRGs)
    "Colon and small bowel": (2027, ["329", "330", "331"]),
    "Stomach and esophagus": (2027, ["326", "327", "328"]),
    "Bariatric": (2027, ["619", "620", "621"]),
    "Liver and pancreas": (2027, ["405", "406", "407"]),
    "Lung and chest": (2027, ["163", "164", "165"]),
    "Kidney and ureter": (2027, ["656", "657", "658"]),
    "Bladder": (2027, ["653", "654", "655"]),
    "Catheter heart valve replacement and repair": (2028, ["266", "267"]),
    "Open heart valve": (2028, ["216", "217", "218", "219", "220", "221"]),
    "Coronary bypass": (2028, ["231", "232", "233", "234", "235", "236"]),
    "Aorta and heart assist": (2028, ["268", "269"]),
    "Brain surgery": (2028, ["023", "024", "025", "026", "027"]),
    "Hip and knee replacement": (2018, ["469", "470", "521", "522"]),
}
# Methods review: gallbladder, hernia, prostate, uterus, thyroid and non-cancer kidney DRGs were dropped from the 2027 wave
# because their common procedures (47562, 49650, 55866, 58571, 60240, 50543) were already payable as outpatient cases.
# Lumbar fusion was dropped from the precedent: grouper changes moved cases between fusion DRGs in FY2018 and FY2024.
STILL_IPO = ["329", "330", "331", "231", "232", "233", "234", "235", "236", "216", "217", "218", "219", "220", "221"]
MEDICAL = ["291", "292", "293", "193", "194", "195", "190", "191", "192", "689", "690", "682", "683", "684", "377", "378", "379", "064", "065", "066"]
fam_of = {d: f for f, (_, ds) in FAM.items() for d in ds}

# national department cost-to-charge ratios (Worksheet C, FY2022 IPPS reports, latest report per hospital)
G = {'rd': ['030'], 'id': ['031', '032', '033', '034', '035'], 'd': ['073', '064'], 'se': ['071'], 'dev': ['072'],
     'ts': ['066', '067', '068'], 'or': ['050', '051'], 'c': ['069'], 'l': ['060', '061'], 'r': ['054', '055', '056'],
     'er': ['091'], 'bld': ['062', '063'], 'ld': ['052'], 'it': ['065'], 'an': ['053'], 'mri': ['058'], 'ct': ['057'], 'cth': ['059']}
line2g = {l: g for g, ls in G.items() for l in ls}
cost, chg = collections.Counter(), collections.Counter()
for l, col, v in con.execute("""with r as (select ccn, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt
    where year(fy_end_date)=2022 and substr(ccn,3,2) between '00' and '08' group by 1)
  select substr(n.line_num,1,3), n.clmn_num, sum(n.value) from stg_hcris_nmrc n join r on n.rpt_rec_num=r.rr
  where n.wksht_cd='C000001' and n.clmn_num in ('00500','00800') group by 1,2""").fetchall():
    if l in line2g: (cost if col == '00500' else chg)[line2g[l]] += v
ccr = {g: cost[g] / chg[g] for g in G}
ccr['os'] = sum(cost.values()) / sum(chg.values())
grp = list(ccr)

aor = P(glob.glob(str(DATA / "raw/ipps_aor/cn/*AOR V41).txt"))[0])
A = {}
cols = [c[0] for c in duckdb.sql(f"select * from read_csv('{aor}', delim='\t', header=true, all_varchar=true) limit 1").description]
for row in duckdb.sql(f"select * from read_csv('{aor}', delim='\t', header=true, all_varchar=true)").fetchall():
    r = dict(zip(cols, row)); n = float(r["cases"] or 0)
    if n <= 0: continue
    ch = {g: float(r[f"{g}_chgs"] or 0) for g in grp}
    tot = sum(ch.values())
    A[r["DRG"].strip().zfill(3)] = dict(n=n, chg=tot / n, cost=sum(ch[g] * ccr[g] for g in grp) / n,
        sup=ch['se'] * ccr['se'] / n, dev=ch['dev'] * ccr['dev'] / n, rx=ch['d'] * ccr['d'] / n,
        # lower bound on the share of stays of one night or less: the highest length-of-stay percentile at 1 day or under
        short=max([q / 100 for q in (10, 25, 50, 75, 90) if float(r[f"LOS {q}th Percentile"] or 99) <= 1] or [0.0]))
nat = sum(a["cost"] * a["n"] for a in A.values()) / sum(a["chg"] * a["n"] for a in A.values())
for a in A.values(): a["adj"] = a["cost"] / a["chg"] / nat


def build(year):
    """Hospital-specific build for claims year `year` with cost reports ending in `year`. Returns per-DRG dict and hospital rows."""
    # hospital overall cost-to-charge ratio from the CMS cost report summary file; outside 0.05-1.0 is a filing problem
    cr = {c: k for c, k in con.execute(f"""select ccn, arg_max(cost_to_charge_ratio, period_days) from fct_hospital_year
        where file_year={year} and cost_to_charge_ratio between 0.05 and 1.0 group by 1""").fetchall()}
    rows = duckdb.sql(f"""select Rndrng_Prvdr_CCN, lpad(DRG_Cd,3,'0'), any_value(DRG_Desc), sum(Tot_Dschrgs::double),
        sum(Tot_Dschrgs::double*Avg_Submtd_Cvrd_Chrg::double), sum(Tot_Dschrgs::double*Avg_Tot_Pymt_Amt::double)
      from '{P(DATA / f"raw/drg/drg_{year}.parquet")}' group by 1,2""").fetchall()
    by_h = collections.defaultdict(list); desc = {}
    for c, d, ds, n, ch, pay in rows:
        by_h[c].append((d, n, ch, pay)); desc[d] = ds
    out = collections.defaultdict(lambda: dict(n=0.0, pay=0.0, cost=0.0)); hosp = []
    lost = collections.Counter()
    for c, L in by_h.items():
        if c not in cr: lost["no usable cost-to-charge ratio"] += sum(x[1] for x in L); continue
        k = cr[c]
        w = [(d, n, ch * A[d]["adj"], pay) for d, n, ch, pay in L if d in A]
        lost["DRG not in AOR"] += sum(x[1] for x in L if x[0] not in A)
        hp, hc = 0.0, 0.0
        for d, n, wc, pay in w:
            cst = wc * k
            o = out[d]; o["n"] += n; o["pay"] += pay; o["cost"] += cst; hp += pay; hc += cst
        hosp.append((c, hp, hc, w, k))
    return out, desc, hosp, lost


def margin(o): return (o["pay"] - o["cost"]) / o["pay"]


def agg(out, ds=None):
    t = dict(n=0.0, pay=0.0, cost=0.0)
    for d, o in out.items():
        if ds is None or d in ds:
            for k in t: t[k] += o[k]
    return t


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


if __name__ == "__main__":
    print("department ratios", {g: round(v, 3) for g, v in ccr.items()})
    out, desc, hosp, lost = build(2023)
    tot = agg(out); n_all = sum(float(x[0]) for x in duckdb.sql(f"select sum(Tot_Dschrgs::double) from '{P(DATA / 'raw/drg/drg_2023.parquet')}'").fetchall())
    print(f"\nhospitals {len(hosp)}; Medicare cases kept {tot['n']:,.0f} of {n_all:,.0f} ({tot['n'] / n_all:.1%}); lost {dict((k, int(v)) for k, v in lost.items())}")
    print(f"T1 coverage: {tot['n'] / n_all:.1%} (bar 95%)")
    avg = margin(tot)
    print(f"T2 level: build margin {avg:+.1%} against cost-report Medicare inpatient margin -7.7% without uncompensated-care payments (bar within 3 points)")
    # AOR-only build for comparison
    aor_tot = sum(A[d]["cost"] * o["n"] for d, o in out.items()); kscale = tot["cost"] / aor_tot
    print(f"   AOR national build cost is {1 / kscale:.0%} of reported cost (AOR margin {(tot['pay'] - aor_tot) / tot['pay']:+.1%}): AOR charges understate claims charges")
    big = [d for d, o in out.items() if o["n"] >= 1000]
    m_h = [margin(out[d]) for d in big]; m_a = [(out[d]["pay"] - A[d]["cost"] * kscale * out[d]["n"]) / out[d]["pay"] for d in big]
    print(f"T3 method: Spearman hospital build vs national AOR build, {len(big)} DRGs with 1,000+ cases: {spearman(m_h, m_a):.2f} (bar 0.8)")
    out22, _, _, _ = build(2022)
    both = [d for d in big if d in out22 and out22[d]["n"] >= 500]
    print(f"T4 persistence: Spearman 2022 vs 2023 ({len(both)} DRGs): {spearman([margin(out22[d]) for d in both], [margin(out[d]) for d in both]):.2f} (bar 0.8)")
    med = float(np.median([margin(out[d]) for d in big]))
    wmed = None
    print(f"\nall-DRG median margin (DRGs with 1,000+ cases) {med:+.1%}; case-weighted average {avg:+.1%}")
    print("\nFamily | wave | cases | pay/case | cost/case | margin | vs average | supply+implant/case | implant/case | supply+implant $M")
    fam_rows = []
    for f, (wave, ds) in FAM.items():
        t = agg(out, set(ds))
        if not t["n"]: continue
        si = sum((A[d]["sup"] + A[d]["dev"]) * kscale * out[d]["n"] for d in ds if d in out and d in A)
        dv = sum(A[d]["dev"] * kscale * out[d]["n"] for d in ds if d in out and d in A)
        rx = sum(A[d]["rx"] * kscale * out[d]["n"] for d in ds if d in out and d in A)
        sh = sum(A[d]["short"] * out[d]["n"] for d in ds if d in out and d in A) / t["n"]
        # totals on the AOR's unsuppressed claim counts (the provider file hides cells under 11)
        n_aor = sum(A[d]["n"] for d in ds if d in A)
        fam_rows.append(dict(family=f, wave=wave, cases=n_aor, pay=t["pay"] / t["n"], cost=t["cost"] / t["n"], margin=margin(t),
                             supply_implant=si / t["n"], implant=dv / t["n"], supply_implant_total=si / t["n"] * n_aor, short_stay=sh,
                             supply=(si - dv) / t["n"], drug=rx / t["n"], implant_total=dv / t["n"] * n_aor, supply_total=(si - dv) / t["n"] * n_aor,
                             drug_total=rx / t["n"] * n_aor))
        print(f"   one night or less: at least {sh:.0%} of stays")
        print(f"{f:30s} {wave} {t['n']:8,.0f} {t['pay'] / t['n']:8,.0f} {t['cost'] / t['n']:8,.0f} {margin(t):+6.1%} {margin(t) - avg:+6.1%} {si / t['n']:8,.0f} {dv / t['n']:8,.0f} {si / 1e6:8,.0f}")
    for wave in (2027, 2028):
        ds = {d for f, (w, L) in FAM.items() if w == wave for d in L}; t = agg(out, ds)
        si = sum((A[d]["sup"] + A[d]["dev"]) * kscale * A[d]["n"] for d in ds if d in A)
        print(f"  wave {wave} (AOR counts {sum(A[d]['n'] for d in ds if d in A):,.0f}): cases {t['n']:,.0f}, margin {margin(t):+.1%} (vs average {margin(t) - avg:+.1%}), supply+implant ${si / 1e6:,.0f}M, payments ${t['pay'] / 1e9:.2f}B")
    print(f"\nNamed falsifier: 2027 wave margin above all-DRG median {med:+.1%}? -> {margin(agg(out, {d for f, (w, L) in FAM.items() if w == 2027 for d in L})) > med}")
    # T5 bias by teaching and size
    info = {c: (t or 0, b or 0) for c, t, b in con.execute("select ccn, max(resident_ftes), max(beds) from fct_hospital_year where file_year=2023 group by 1").fetchall()}
    bmed = np.median([info.get(h[0], (0, 0))[1] for h in hosp])
    w27 = {d for f, (w, L) in FAM.items() if w == 2027 for d in L}
    print("T5 bias: 2027 wave margin vs all-DRG average in each group")
    for lab, keep in (("teaching", lambda c: info.get(c, (0, 0))[0] > 0), ("non-teaching", lambda c: info.get(c, (0, 0))[0] <= 0),
                      ("larger half", lambda c: info.get(c, (0, 0))[1] > bmed), ("smaller half", lambda c: info.get(c, (0, 0))[1] <= bmed)):
        sub = collections.defaultdict(lambda: dict(n=0.0, pay=0.0, cost=0.0))
        for c, hp, hc, w, scale in hosp:
            if not keep(c): continue
            for d, n, wc, pay in w:
                o = sub[d]; o["n"] += n; o["pay"] += pay; o["cost"] += wc * scale
        a_all, a27 = agg(sub), agg(sub, w27)
        print(f"  {lab:13s} 2027 wave {margin(a27):+.1%} vs average {margin(a_all):+.1%} (cases {a27['n']:,.0f})")
    # T6 precedent
    print("\nT6 precedent: traditional-Medicare inpatient discharges (index 2017 = 100)")
    series = {}
    sets = {"Hip and knee replacement": FAM["Hip and knee replacement"][1], "Surgery still inpatient-only": STILL_IPO,
            "Medical cases, no rule change": MEDICAL, "2027 wave": sorted(w27), "All cases": None}
    for y in range(2013, 2025):
        f = P(DATA / f"raw/drg/drg_{y}.parquet")
        for lab, ds in sets.items():
            wh = "" if ds is None else f"where lpad(DRG_Cd,3,'0') in ({','.join(repr(d) for d in ds)})"
            series.setdefault(lab, {})[y] = duckdb.sql(f"select sum(Tot_Dschrgs::double) from '{f}' {wh}").fetchall()[0][0]
    for lab, s in series.items():
        print(f"  {lab:32s} " + " ".join(f"{y % 100:02d}:{100 * s[y] / s[2017]:4.0f}" for y in range(2013, 2025)))
    hk = FAM["Hip and knee replacement"][1]
    hk_si = sum((A[d]["sup"] + A[d]["dev"]) * kscale * out[d]["n"] for d in hk if d in out) / sum(out[d]["n"] for d in hk if d in out)
    series["Hip and knee implants and supplies, inpatient, at 2023 cost per case"] = {y: v * hk_si for y, v in series["Hip and knee replacement"].items()}
    print(f"  hip/knee inpatient implants+supplies at 2023 cost per case ${hk_si:,.0f}: 2017 ${series['Hip and knee replacement'][2017] * hk_si / 1e9:.2f}B -> 2024 ${series['Hip and knee replacement'][2024] * hk_si / 1e9:.2f}B")
    drop = {lab: s[2024] / s[2017] - 1 for lab, s in series.items()}
    print(f"  2017->2024: " + ", ".join(f"{k} {v:+.0%}" for k, v in drop.items()))
    print(f"  hip/knee minus medical {100 * (drop['Hip and knee replacement'] - drop['Medical cases, no rule change']):+.0f} points; minus surgery still inpatient-only {100 * (drop['Hip and knee replacement'] - drop['Surgery still inpatient-only']):+.0f} points (bar -30)")
    print("Mirror: hospital outpatient comprehensive services, APC 5115 (level 5 musculoskeletal) and 5116 (level 6)")
    for y in range(2015, 2025):
        f = DATA / f"raw/opps/opps_{y}.parquet"
        if f.exists():
            mirror = dict(duckdb.sql(f"select APC_Cd, sum(CAPC_Srvcs::double) from '{P(f)}' where APC_Cd in ('5115','5116') group by 1").fetchall())
            series.setdefault("Outpatient APC 5115", {})[y] = mirror.get("5115"); series.setdefault("Outpatient APC 5116", {})[y] = mirror.get("5116")
            print(f"  {y}: 5115 {mirror.get('5115') or 0:,.0f}  5116 {mirror.get('5116') or 0:,.0f}")
    print("\nAnomalies: 10 lowest and 10 highest margins, DRGs with 1,000+ cases")
    srt = sorted(big, key=lambda d: margin(out[d]))
    for d in srt[:10] + srt[-10:]:
        o = out[d]; print(f"  {d} {desc[d][:50]:50s} n {o['n']:7,.0f} pay {o['pay'] / o['n']:8,.0f} cost {o['cost'] / o['n']:8,.0f} margin {margin(o):+.1%} fam {fam_of.get(d, '')}")
    # What Medicare pays if the case is done as a hospital outpatient: CY2027 OPPS national rate of a representative code
    import csv
    addb = glob.glob(str(DATA / "raw/opps_rule/f2027/*addenda*/508*/*Addendum B*.csv"))[0]
    lines = open(addb, encoding="latin-1").read().splitlines()
    h = next(i for i, l in enumerate(lines) if l.startswith("HCPCS"))
    B = {r["HCPCS Code"].strip(): {(k or "").strip(): (v or "") for k, v in r.items()} for r in csv.DictReader(lines[h:])}
    rate_col = next(c for c in B["27447"] if c and "Payment Rate" in c and "Minimum" not in c and "Coinsurance" not in c)
    REP = {"Colon and small bowel": ("44204", "331"), "Bariatric": ("43775", "621"), "Lung and chest": ("32663", "165"),
           "Kidney and ureter": ("50545", "658"), "Hip and knee replacement": ("27447", "470")}
    # Inpatient side made comparable (methods review): the lowest-severity DRG of the family, each hospital's payment divided by its
    # FY2025 IPPS payment factor (wage index on the labor share, teaching and DSH add-ons, capital GAF; Impact File), then aged from
    # FY2023 to FY2027 by the IPPS updates (3.1%, 2.9%, 3.3%; FY2027 taken as 2.5%).
    imp = open(glob.glob(str(DATA / "raw/impact/FY 2025 IPPS Impact File - Final Rule.txt"))[0], encoding="latin-1").read().splitlines()
    hdr = imp[1].split("\t"); fac = {}
    fl = lambda x: float(x) if x.strip().replace(".", "", 1).replace("-", "", 1).isdigit() else 0.0
    for l in imp[2:]:
        r = dict(zip(hdr, l.split("\t"))); pn = r.get("Provider Number", "").strip(); wi = fl(r.get("FY 2025 Wage Index", ""))
        if len(pn) != 6 or wi <= 0: continue
        ls = 0.676 if wi > 1 else 0.62
        fac[pn] = 0.927 * (ls * wi + 1 - ls) * (1 + fl(r["TCHOP"]) + fl(r["DSHOPP"])) + 0.073 * fl(r["GAF"] or "1") * (1 + fl(r["TCHCP"]) + fl(r["DSHCPP"]))
    UPD = 1.031 * 1.029 * 1.033 * 1.025
    std = collections.defaultdict(lambda: [0.0, 0.0])
    for c, d, n, pay in duckdb.sql(f"select Rndrng_Prvdr_CCN, lpad(DRG_Cd,3,'0'), Tot_Dschrgs::double, Avg_Tot_Pymt_Amt::double from '{P(DATA / 'raw/drg/drg_2023.parquet')}'").fetchall():
        if c in fac: std[d][0] += n; std[d][1] += n * pay / fac[c]
    print(f"hospitals with an Impact File factor {len(fac):,}")
    print(f"\nOutpatient rate (CY2027 OPPS, {rate_col!r}) of a representative code against the family's inpatient payment and supply+implant cost")
    rep_rows = []
    for f, (code, low) in REP.items():
        r = B[code]; rate = float(r[rate_col].replace("$", "").replace(",", "") or 0); fr = next(x for x in fam_rows if x["family"] == f)
        inp = std[low][1] / std[low][0] * UPD
        si_low = (A[low]["sup"] + A[low]["dev"]) * kscale
        rep_rows.append(dict(family=f, code=code, descriptor=r["Short Descriptor"], apc=r["APC"].strip(), drg=low, drg_desc=desc[low],
                             outpatient=round(rate), inpatient=round(inp), supply_implant=round(si_low), implant=round(A[low]["dev"] * kscale),
                             supply=round(A[low]["sup"] * kscale), drug=round(A[low]["rx"] * kscale)))
        print(f"  {f:26s} {code} {r['Short Descriptor'][:26]:26s} SI {r['SI'].strip():3s} outpatient {rate:8,.0f} | DRG {low} national, FY2027 approx {inp:8,.0f} "
              f"ratio {rate / inp:.0%} | raw family average {fr['pay']:8,.0f} ratio {rate / fr['pay']:.0%} | supply+implant (DRG {low}) {si_low:7,.0f} = {si_low / rate:.0%} of outpatient")
    if "--export" in sys.argv:
        # DRG margins are left out: two cost builds disagree on their ranking (T3), so they are not published
        path = pathlib.Path(sys.argv[sys.argv.index("--export") + 1]); path.parent.mkdir(parents=True, exist_ok=True)
        keep = ("family", "wave", "cases", "pay", "supply_implant", "implant", "supply_implant_total", "short_stay", "supply", "drug",
                "implant_total", "supply_total", "drug_total")
        json.dump(dict(cases=round(tot["n"]),
                       families=[{k: (round(r[k], 3) if k == "short_stay" else round(r[k]) if isinstance(r[k], float) else r[k]) for k in keep} for r in fam_rows],
                       representative=rep_rows,
                       precedent={k: {str(y): (round(v) if v is not None else None) for y, v in s.items()} for k, s in series.items()}),
                  open(path, "w"), indent=1)
        print("wrote", path)
