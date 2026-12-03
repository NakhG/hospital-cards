"""Price or use? Split the implant-cost spread with hospital price transparency files.

    HC_DATA_DIR=<data folder> python probes/hpt_implant_probe.py

Inputs: raw/hpt/rows/<system>/*.parquet (ingest/fetch_hpt.py) and derived/implant_ratio_2023.csv
(probes/implant_weights_probe.py with EXPORT=1: each hospital's Medicare inpatient implant cost against what
its MS-DRG mix implies, and its line-72 implant cost-to-charge ratio).
Steps:
  1. Match each price-file location to a Medicare hospital by name (token overlap); print the unmatched.
  2. Sort implant items (revenue code 0275/0276/0278 or device HCPCS) into device categories by description.
  3. Estimated acquisition cost of an item = its gross charge x the hospital's own implant cost-to-charge ratio.
  4. Price index of a hospital = geometric mean, over categories, of its median estimated cost in that category
     against the median of all matched hospitals in the same category.
  5. How much of the implant-cost ratio does the price index explain? The rest is units and case complexity.
"""
import os, re, glob, pathlib, collections
import duckdb, numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
files = glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))
rows = duckdb.sql(f"""select system, location, description, rc, hcpcs, drg, setting, gross
    from read_parquet({[pathlib.Path(f).as_posix() for f in files]}) where payer is null and gross > 0 and drg is null""").fetchall()
print(f"price files {len(files)}; implant item rows with a gross charge {len(rows):,}")

CATS = {
    "knee": r"KNEE|TIBIA?L? (TRAY|INSERT|BASE)|FEMORAL COMP|PATELL",
    "hip": r"\bHIP\b|ACETAB|FEM(ORAL)? (HEAD|STEM)|\bSTEM\b.*HIP|\bLINER\b",
    "spine": r"PEDICLE|INTERBODY|\bCAGE\b|SPIN(E|AL).*(ROD|SCREW)|\bROD\b.*SPIN",
    "pacemaker": r"PACEMAKER|PACER|\bIPG\b",
    "icd": r"DEFIB|\bICD\b|CRT-?D",
    "lead": r"\bLEAD\b",
    "stent": r"STENT",
    "valve": r"VALVE|TAVR|SAPIEN|EVOLUT",
    "mesh": r"\bMESH\b",
    "plate_screw": r"\bPLATE\b|\bSCREW\b",
    "anchor": r"ANCHOR|SUTURE ANCH",
    "neurostim": r"NEUROSTIM|STIMULATOR|\bSCS\b",
}
CATS.update({"joint": r"JOINT DVC|JOINT DEVICE", "pacemaker": r"PACEMAKER|PACEMKR|PMKR|PACER|IPG", "neurostim": r"NEUROSTIM|NEURSTM|NEURST|STIMULATOR",
             "iol": r"IOL|INTRAOCULAR", "tissue": r"TISS|GRAFIX|EPIFIX|PURAPLY|GRAFT", "penile_uro": r"PENILE|SPHINCT|SLING", "breast": r"BREAST"})
# Medicare device category codes (HCPCS C-codes) first; each covers a family of devices, so a category median is coarse
HCPCS = {"C1776": "joint", "C1785": "pacemaker", "C1786": "pacemaker", "C2620": "pacemaker", "C2621": "pacemaker", "C1721": "icd", "C1722": "icd",
         "C1882": "icd", "C1777": "lead", "C1895": "lead", "C1896": "lead", "C1898": "lead", "C1899": "lead", "C1900": "lead",
         "C1874": "stent", "C1875": "stent", "C1876": "stent", "C1877": "stent", "C2617": "stent", "C1713": "plate_screw", "C1781": "mesh",
         "C1767": "neurostim", "C1787": "neurostim", "C1820": "neurostim", "C1778": "neurostim", "C1840": "iol", "C1763": "tissue",
         "C1813": "penile_uro", "C2622": "penile_uro", "C1789": "breast"}
norm = lambda s: re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper())
cat_of = lambda d, hc=None: HCPCS.get(hc) or next((k for k, p in CATS.items() if re.search(p, norm(d))), None)

# 1. location -> CCN by token overlap with Medicare hospital names
hosp = con.sql("select ccn, hospital_name, state from fct_hospital_squeeze where is_current").fetchall()
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT", "MEMORIAL"}
tok = lambda s: {w for w in norm(s).split() if w not in STOP and len(w) > 2}
H = [(c, tok(n), n) for c, n, s in hosp]
locs = sorted({(r[0], r[1]) for r in rows})
match = {}
for sysn, loc in locs:
    t = tok(loc)
    best = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    score = len(t & best[1]) / max(1, len(t | best[1]))
    if score >= 0.5: match[(sysn, loc)] = best[0]
print(f"locations {len(locs)}, matched to a Medicare hospital {len(match)}; unmatched: {[l for s, l in locs if (s, l) not in match][:8]}")

ratio = {}
for line in open(DATA / "derived/implant_ratio_2023.csv", encoding="utf-8").read().splitlines()[1:]:
    c, r, a, e, ccr, s = line.split(",")
    ratio[c] = (float(r), float(ccr), s)
# a hospital's own implant CCR for every matched hospital (not only those in the ratio file)
ccr_all = dict(con.sql("""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, sum(n.value) filter (where n.clmn_num = '00300') / nullif(sum(n.value) filter (where n.clmn_num = '00200'), 0)
  from fct_hospital_year f join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year = 2023 and not f.is_partial_year and n.wksht_cd = 'D30A180' and substr(n.line_num, 1, 3) = '072'
  group by 1""").fetchall())

# 2-3. median estimated acquisition cost per hospital and category (inpatient setting where given)
cost = collections.defaultdict(list); ncat = collections.Counter(); nall = 0
for sysn, loc, desc, rc, hc, drg, setting, gross in rows:
    c = match.get((sysn, loc))
    if not c or not ccr_all.get(c) or not (0.05 < ccr_all[c] <= 0.8): continue
    nall += 1; k = cat_of(desc, hc)
    if not k: continue
    ncat[k] += 1
    cost[(c, k)].append(gross * ccr_all[c])
print(f"implant items at matched hospitals {nall:,}; sorted into a category {sum(ncat.values()):,} ({sum(ncat.values()) / max(nall, 1):.0%}); by category {dict(ncat.most_common())}")
med = {k: float(np.median(v)) for k, v in cost.items() if len(v) >= 3}
cats = sorted({k[1] for k in med})
natl = {k: np.median([v for (c, kk), v in med.items() if kk == k]) for k in cats}
print("median estimated acquisition cost per item by category: " + ", ".join(f"{k} ${natl[k]:,.0f}" for k in cats))

# 4. price index per hospital
pidx = {}
for c in {c for c, k in med}:
    logs = [np.log(med[(c, k)] / natl[k]) for k in cats if (c, k) in med]
    if len(logs) >= 4: pidx[c] = float(np.exp(np.mean(logs)))
print(f"hospitals with a price index (4+ categories) {len(pidx)}; price index 25th/75th {np.percentile(list(pidx.values()), 25):.2f} / {np.percentile(list(pidx.values()), 75):.2f}")

# 5. price against the implant-cost ratio
both = [c for c in pidx if c in ratio]
if len(both) >= 10:
    x = np.log([pidx[c] for c in both]); y = np.log([ratio[c][0] for c in both])
    b = np.polyfit(x, y, 1); r = np.corrcoef(x, y)[0, 1]
    print(f"hospitals with both {len(both)}: correlation of log price index with log implant-cost ratio {r:.2f}; slope {b[0]:.2f}; "
          f"share of ratio variance explained by price {r * r:.0%}")
    sp = collections.defaultdict(list)
    for c in both: sp[ratio[c][2]].append(c)
    for s, cs in sp.items():
        if len(cs) >= 4:
            print(f"  system {s}: {len(cs)} hospitals; ratio spread {np.exp(np.subtract(*np.quantile(np.log([ratio[c][0] for c in cs]), [.75, .25]))):.2f}x, "
                  f"price spread {np.exp(np.subtract(*np.quantile(np.log([pidx[c] for c in cs]), [.75, .25]))):.2f}x")

# 6. Item-matched price index: the same item description at many hospitals (within a system's shared catalogue),
#    each hospital's estimated cost against the item's median across hospitals, averaged per hospital.
item = collections.defaultdict(dict)
for sysn, loc, desc, rc, hc, drg, setting, gross in rows:
    c = match.get((sysn, loc))
    if not c or not ccr_all.get(c) or not (0.05 < ccr_all[c] <= 0.8) or not desc: continue
    item[(sysn, desc.strip().upper())].setdefault(c, []).append(gross * ccr_all[c])
rel = collections.defaultdict(list)
n_items = 0
for key, by_h in item.items():
    if len(by_h) < 8: continue
    n_items += 1
    meds = {c: float(np.median(v)) for c, v in by_h.items()}
    m = float(np.median(list(meds.values())))
    for c, v in meds.items(): rel[c].append(np.log(v / m))
pidx2 = {c: float(np.exp(np.median(v))) for c, v in rel.items() if len(v) >= 30}
print(f"\nitem-matched index: {n_items} items at 8+ hospitals; hospitals with 30+ matched items {len(pidx2)}; "
      f"25th/75th {np.percentile(list(pidx2.values()), 25):.2f} / {np.percentile(list(pidx2.values()), 75):.2f}")
both2 = [c for c in pidx2 if c in ratio]
if len(both2) >= 10:
    x = np.log([pidx2[c] for c in both2]); y = np.log([ratio[c][0] for c in both2]); r = np.corrcoef(x, y)[0, 1]
    print(f"hospitals with both {len(both2)}: correlation with implant-cost ratio {r:.2f}; share explained by price {r * r:.0%}")
    if len(pidx) >= 10:
        cc_ = [c for c in pidx2 if c in pidx]
        print(f"agreement of the two price indexes: correlation {np.corrcoef(np.log([pidx[c] for c in cc_]), np.log([pidx2[c] for c in cc_]))[0, 1]:.2f} ({len(cc_)})")

# Site data for the implant memo's "price or use?" chart (no hospital names): EXPORT=1
if os.environ.get("EXPORT") and len(both2) >= 10:
    import json
    sysname = dict(con.sql("select distinct ahrq_system_id, ahrq_system_name from stg_ahrq_hospital where ahrq_system_id is not null").fetchall())
    pts = [{"system": sysname.get(ratio[c][2], ""), "price": round(pidx2[c], 3), "ratio": round(ratio[c][0], 3)} for c in both2]
    x = np.log([p["price"] for p in pts]); y = np.log([p["ratio"] for p in pts])
    out = {"hospitals": len(pts), "items": n_items, "systems": sorted({p["system"] for p in pts}),
           "r": round(float(np.corrcoef(x, y)[0, 1]), 2), "price_iqr": round(float(np.exp(np.subtract(*np.percentile(x, [75, 25])))), 2),
           "ratio_iqr": round(float(np.exp(np.subtract(*np.percentile(y, [75, 25])))), 2), "points": pts}
    (pathlib.Path(__file__).resolve().parent.parent / "site" / "data" / "implants_price.json").write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    print("wrote site/data/implants_price.json", {k: v for k, v in out.items() if k != "points"})

# Anomaly check: is the price index just the hospital's cost-to-charge ratio in disguise?
cs_ = [c for c in pidx2 if ccr_all.get(c)]
print(f"log price index against log implant CCR: correlation {np.corrcoef(np.log([pidx2[c] for c in cs_]), np.log([ccr_all[c] for c in cs_]))[0, 1]:.2f} ({len(cs_)})")
g = {}
for key, by_h in item.items():
    if len(by_h) < 8: continue
    meds = {c: float(np.median(v)) / ccr_all[c] for c, v in by_h.items()}   # back to gross charges
    m = float(np.median(list(meds.values())))
    for c, v in meds.items(): g.setdefault(c, []).append(np.log(v / m))
gidx = {c: float(np.exp(np.median(v))) for c, v in g.items() if len(v) >= 30}
both3 = [c for c in gidx if c in ratio]
print(f"gross-charge index (no CCR): spread 25th/75th {np.percentile(list(gidx.values()), 25):.2f}/{np.percentile(list(gidx.values()), 75):.2f}; "
      f"correlation with implant-cost ratio {np.corrcoef(np.log([gidx[c] for c in both3]), np.log([ratio[c][0] for c in both3]))[0, 1]:.2f}")
