"""What do commercial payers pay for an implant, per dollar it cost the hospital?

    HC_DATA_DIR=<data folder> python probes/hpt_implant_margin_probe.py

Per implant item (revenue code 0278 or device HCPCS) and commercial payer in the price files: the negotiated
payment (dollars, or percent of the item's gross charge) over the item's estimated acquisition cost (gross
charge x the hospital's own implant cost-to-charge ratio, Worksheet D-3 line 72, 2023). Locations matched to
hospitals by name. Reported by hospital and by payer: the median multiple of cost, and the share of items paid
below cost. Case-rate rows are left out (they bundle the procedure).
"""
import os, glob, pathlib, re, collections
import functools
import duckdb, numpy as np
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
f = [x.replace("\\", "/") for x in glob.glob(str(DATA / "raw/hpt/rows/*/*.parquet"))]
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT", "MEMORIAL"}
tok = lambda s: {w for w in re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper()).split() if w not in STOP and len(w) > 2}
H = [(c, tok(n)) for c, n in con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall()]
@functools.lru_cache(maxsize=None)
def ccn(loc):
    t = tok(loc); b = max(H, key=lambda h: len(t & h[1]) / max(1, len(t | h[1])))
    return b[0] if len(t & b[1]) / max(1, len(t | b[1])) >= 0.5 else None
ccr = dict(con.sql("""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, sum(n.value) filter (where n.clmn_num = '00300') / nullif(sum(n.value) filter (where n.clmn_num = '00200'), 0)
  from fct_hospital_year f join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and f.file_year = 2023 and not f.is_partial_year and n.wksht_cd = 'D30A180' and substr(n.line_num, 1, 3) = '072'
  group by 1""").fetchall())
rows = duckdb.sql(f"""
  with g as (select file, location, coalesce(cdm, description) k, setting, max(gross) gross from read_parquet({f})
             where payer is null and gross > 50 and drg is null and (rc in ('0275','0276','0278') or hcpcs is not null) group by 1, 2, 3, 4),
       p as (select file, coalesce(cdm, description) k, setting, payer, neg_dollar, neg_pct from read_parquet({f})
             where payer is not null and plan ilike 'commercial%' and drg is null and coalesce(methodology, '') not ilike '%case%'
               and (neg_dollar > 0 or neg_pct > 0))
  select g.location, p.payer, g.gross, coalesce(p.neg_dollar, p.neg_pct / 100 * g.gross)
  from g join p using (file, k, setting)""").fetchall()
mult = collections.defaultdict(list); bypayer = collections.defaultdict(list)
for loc, payer, gross, pay in rows:
    c = ccn(loc)
    if not c or not ccr.get(c) or not (0.05 < ccr[c] <= 0.8): continue
    m = pay / (gross * ccr[c])
    if 0.01 < m < 50:
        mult[c].append(m); bypayer[re.sub(r"\s*-.*$", "", payer or "").strip()].append(m)
allm = np.array([m for v in mult.values() for m in v])
print(f"commercial implant prices matched to an item charge: {len(allm):,} at {len(mult)} hospitals")
print(f"payment over estimated acquisition cost: median {np.median(allm):.2f}x, 25th {np.percentile(allm, 25):.2f}, 75th {np.percentile(allm, 75):.2f}; "
      f"share paid below cost {np.mean(allm < 1):.0%}")
hm = sorted((np.median(v), c) for c, v in mult.items() if len(v) >= 200)
print(f"by hospital (200+ prices): median of medians {np.median([h for h, _ in hm]):.2f}x, lowest {hm[0][0]:.2f}x, highest {hm[-1][0]:.2f}x ({len(hm)} hospitals)")
for p, v in sorted(bypayer.items(), key=lambda kv: -len(kv[1]))[:10]:
    print(f"  {p[:28]:28} {len(v):7,} prices  median {np.median(v):.2f}x  below cost {np.mean(np.array(v) < 1):.0%}")

# Anomaly first: distribution, and the hospitals at both tails with their cost-to-charge ratio
print("distribution p1 p5 p25 p50 p75 p95 p99:", np.round(np.percentile(allm, [1, 5, 25, 50, 75, 95, 99]), 2))
names = dict(con.sql("select ccn, hospital_name from fct_hospital_squeeze where is_current").fetchall())
for m, c in hm[:4] + hm[-4:]:
    v = np.array(mult[c])
    print(f"  {c} {names.get(c, '')[:30]:30} ccr {ccr[c]:.3f}  median {m:.2f}x  prices {len(v):,}  pay/gross median {np.median(v) * ccr[c]:.2f}")
print("correlation across hospitals, log CCR against log median multiple:",
      round(float(np.corrcoef(np.log([ccr[c] for _, c in hm]), np.log([m for m, _ in hm]))[0, 1]), 2))
