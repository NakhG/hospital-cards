"""Thesis T1 (THESIS_LOG.md): implant cost per implant case, among hospitals doing the same procedures.

    HC_DATA_DIR=<data folder> python probes/implant_probe.py

Numerator, Medicare only: cost of implantable devices charged to patients (cost-report line 72), inpatient
from Worksheet D-3 column 3 and outpatient from Worksheet D Part V column 5. Line 71 (medical supplies
charged to patients) is added in a confirmation run, because hospitals differ in which line carries implants.
Denominator, Medicare fee-for-service: implant procedure cases by family, inpatient MS-DRG and outpatient APC.
Each family's implied implant cost per case is fitted across hospitals (non-negative least squares), and a
hospital's ratio is its actual cost over the cost its own case mix implies. Raw worksheets joined on provider
and reporting period. Acceptance tests are in THESIS_LOG.md and were fixed before this ran.
"""
import os, re, pathlib, collections
import duckdb, numpy as np
from scipy.optimize import nnls

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
YEARS = (2020, 2021, 2022, 2023)

IP = {"joint": r"MAJOR HIP AND KNEE JOINT REPLACEMENT|HIP REPLACEMENT WITH PRINCIPAL DIAGNOSIS OF HIP FRACTURE",
      "revision": r"REVISION OF HIP OR KNEE", "spine": r"SPINAL FUSION", "pci": r"DRUG-ELUTING STENT|CAROTID ARTERY STENT",
      "tavr": r"ENDOVASCULAR CARDIAC VALVE", "open_valve": r"CARDIAC VALVE AND OTHER MAJOR CARDIOTHORACIC",
      "pacemaker": r"PERMANENT CARDIAC PACEMAKER", "icd": r"DEFIBRILLATOR|CARDIOVERTER", "neuro_ip": r"MAJOR DEVICE IMPLANT",
      "vad": r"HEART ASSIST",
      # other implant-using inpatient surgery, so it does not load onto the families above
      "ortho_other": r"HIP AND FEMUR PROCEDURES|LOWER EXTREM|UPPER LIMB|SHOULDER|ELBOW|FOREARM|KNEE PROCEDURES|FOOT PROCEDURES|LOCAL EXCISION AND REMOVAL OF INTERNAL FIX|BACK AND NECK PROCEDURES|MUSCULOSKELETAL",
      "ep_ablation": r"INTRACARDIAC|ABLATION",
      "vascular_other": r"OTHER VASCULAR PROCEDURES|AORTIC AND HEART ASSIST|MAJOR CARDIOVASCULAR PROCEDURES|PERCUTANEOUS CARDIOVASCULAR PROCEDURES WITHOUT",
      "hernia_gi": r"HERNIA"}
OP = {"op_msk": r"Level [56] Musculoskeletal", "op_rhythm": r"Level [234] Pacemaker", "op_endo": r"Level [34] Endovascular",
      "op_neuro": r"Level [2345] Neurostimulator", "op_eye": r"Level [234] Intraocular", "op_cochlear": r"Cochlear Implant",
      "op_msk_other": r"Level [234] Musculoskeletal", "op_ep": r"Electrophysiolog", "op_vasc": r"Level [234] Vascular|Level [12] Endovascular"}
FAM = list(IP) + list(OP)

cost = collections.defaultdict(lambda: [0.0, 0.0])            # (ccn, year) -> [line 72, line 71], Medicare inpatient + outpatient
for c, y, line, v in con.sql(f"""
  with raw as (select ccn, fy_begin_date, fy_end_date, max(cast(rpt_rec_num as bigint))::varchar rr from stg_hcris_rpt group by 1, 2, 3)
  select f.ccn, f.file_year, substr(n.line_num, 1, 3), sum(n.value)
  from fct_hospital_year f
  join raw r on r.ccn = f.ccn and r.fy_begin_date = f.fy_begin_date and r.fy_end_date = f.fy_end_date
  join stg_hcris_nmrc n on n.rpt_rec_num = r.rr
  where f.facility_type = 'STH' and not f.is_partial_year and f.file_year in {YEARS}
    and substr(n.line_num, 1, 3) in ('071', '072')
    and ((n.wksht_cd = 'D30A180' and n.clmn_num = '00300') or (n.wksht_cd = 'D00A185' and n.clmn_num = '00500'))
  group by 1, 2, 3""").fetchall():
    cost[(c, y)][0 if line == "072" else 1] += v or 0

vol = collections.defaultdict(lambda: np.zeros(len(FAM)))
for y in YEARS:
    for c, d, n in con.sql(f"""select "Rndrng_Prvdr_CCN", "DRG_Desc", cast("Tot_Dschrgs" as double)
        from read_parquet('{(DATA / f"raw/drg/drg_{y}.parquet").as_posix()}') where try_cast("Tot_Dschrgs" as double) > 0""").fetchall():
        for j, (k, pat) in enumerate(IP.items()):
            if re.search(pat, d or ""): vol[(c, y)][j] += n; break
    for c, a, n in con.sql(f"""select "Rndrng_Prvdr_CCN", "APC_Desc", cast("CAPC_Srvcs" as double)
        from read_parquet('{(DATA / f"raw/opps/opps_{y}.parquet").as_posix()}') where try_cast("CAPC_Srvcs" as double) > 0""").fetchall():
        for j, (k, pat) in enumerate(OP.items()):
            if re.search(pat, a or ""): vol[(c, y)][len(IP) + j] += n; break
meta = {r[0]: r[1:] for r in con.sql("""select q.ccn, s.beds, s.residents_per_bed, q.hospital_name, q.state
    from fct_hospital_squeeze q join fct_supply_spend s on s.ccn = q.ccn and s.file_year = q.file_year where q.is_current""").fetchall()}

MIN_CASES = 30
fits = {}
for y in YEARS:
    keys = [k for k in cost if k[1] == y and k in vol and vol[k].sum() >= MIN_CASES and cost[k][0] > 0]
    A = np.array([vol[k] for k in keys]); b = np.array([cost[k][0] for k in keys])
    beta, _ = nnls(A, b)
    exp_ = A @ beta
    r = np.log(b / np.where(exp_ > 0, exp_, np.nan))
    lo, hi = np.nanpercentile(r, [2, 98]); keep = (r > lo) & (r < hi)
    beta, _ = nnls(A[keep], b[keep])                             # refit without the extreme 4%
    exp_ = A @ beta
    fits[y] = {"beta": beta, "ratio": {k: b[i] / exp_[i] for i, k in enumerate(keys) if exp_[i] > 0}}
    with_cost = sum(1 for k in cost if k[1] == y and cost[k][0] > 0)
    print(f"{y}: hospitals with Medicare implant cost {with_cost}, with {MIN_CASES}+ implant cases {len(keys)}")
print("\nimplied Medicare implant cost per case, 2023:")
print("  " + ", ".join(f"{f} ${v:,.0f}" for f, v in zip(FAM, fits[2023]["beta"])))

def corr(a, b):
    ks = [k[0] for k in fits[b]["ratio"] if (k[0], a) in fits[a]["ratio"]]
    x = np.log([fits[a]["ratio"][(c, a)] for c in ks]); z = np.log([fits[b]["ratio"][(c, b)] for c in ks])
    return np.corrcoef(x, z)[0, 1], len(ks), x, z
r1, n1, _, _ = corr(2022, 2023); r3, n3, x, z = corr(2020, 2023)
print(f"\npersistence: one year {r1:.2f} ({n1}), three years {r3:.2f} ({n3})")
qx, qz = np.quantile(x, [.25, .75]), np.quantile(z, [.25, .75])
print(f"mirror test 2020 to 2023: top quarter still top {np.mean(z[x >= qx[1]] >= qz[1]):.0%}, bottom still bottom {np.mean(z[x <= qx[0]] <= qz[0]):.0%}")

R = fits[2023]["ratio"]; ks = list(R); lr = np.log([R[k] for k in ks])
q25, q50, q75 = np.exp(np.quantile(lr, [.25, .5, .75]))
print(f"\nratio of actual to expected, 2023: 25th {q25:.2f}, median {q50:.2f}, 75th {q75:.2f}; 75th over 25th {q75 / q25:.2f}x")
share72 = np.array([cost[k][0] / (cost[k][0] + cost[k][1]) if cost[k][0] + cost[k][1] > 0 else np.nan for k in ks])
ok = np.isfinite(share72)
print(f"falsifier, line-72 share of lines 71+72 against the ratio: correlation {np.corrcoef(share72[ok], lr[ok])[0, 1]:.2f}")
# confirmation on lines 71 + 72 combined: same fit, how far the hospital ranking moves
b2 = np.array([sum(cost[k]) for k in ks]); A2 = np.array([vol[k] for k in ks]); beta2, _ = nnls(A2, b2)
lr2 = np.log(b2 / (A2 @ beta2))
print(f"confirmation on lines 71+72: correlation with line-72 ratio {np.corrcoef(lr, lr2)[0, 1]:.2f}; "
      f"top quarter on both {np.mean(lr2[lr >= np.quantile(lr, .75)] >= np.quantile(lr2, .75)):.0%}")
for lab, idx in (("beds", 0), ("residents per bed", 1)):
    v = np.array([meta.get(k[0], (np.nan, np.nan))[idx] or np.nan for k in ks], float); m = np.isfinite(v)
    e = np.quantile(v[m], np.linspace(0, 1, 6)); d = np.clip(np.searchsorted(e, v, side="right") - 1, 0, 4)
    print(f"bias by {lab} quintile: " + " ".join(f"{np.exp(np.mean(lr[(d == j) & m])):.2f}" for j in range(5)))
exp23 = {k: cost[k][0] / R[k] for k in ks}
above = sum(cost[k][0] - exp23[k] * q50 for k in ks if R[k] >= q75)
print(f"\nMedicare implant cost above the median ratio at top-quarter hospitals, 2023: ${above / 1e6:,.0f}M "
      f"(total Medicare implant cost at these {len(ks)} hospitals ${sum(cost[k][0] for k in ks) / 1e9:.2f}B)")
print("top 12 by dollars above the median ratio:")
for k in sorted((k for k in ks if R[k] >= q75), key=lambda k: -(cost[k][0] - exp23[k] * q50))[:12]:
    m = meta.get(k[0], (0, 0, "?", "?"))
    print(f"  {k[0]} {str(m[2])[:32]:32} {m[3]} ratio {R[k]:.2f} cases {vol[k].sum():.0f} ${(cost[k][0] - exp23[k] * q50) / 1e6:.1f}M above")
