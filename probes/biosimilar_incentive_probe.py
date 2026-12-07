"""D2: in hospital drug contracts, does the hospital earn more on the brand than on its biosimilar?

    HC_DATA_DIR=<data folder> python -I probes/biosimilar_incentive_probe.py

Input: raw/hpt/drug_markup_rows.csv from probes/drug_markup_probe.py (rates per HCPCS unit, ASP per unit).
Rules: THESIS_LOG.md D2.
"""
import collections
import csv
import os
import pathlib
import re

import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
# molecule: (brand code, [biosimilar codes], illustrative dose in mg (units for epoetin), dose label)
FAM = {
    "infliximab": ("J1745", ["Q5103", "Q5104", "Q5121"], 400, "400 mg infusion"),
    "trastuzumab": ("J9355", ["Q5112", "Q5113", "Q5114", "Q5116", "Q5117", "Q5146"], 450, "450 mg infusion"),
    "bevacizumab": ("J9035", ["Q5107", "Q5118", "Q5126", "Q5129", "Q5160"], 800, "800 mg infusion"),
    "rituximab": ("J9312", ["Q5115", "Q5119", "Q5123"], 700, "700 mg infusion"),
    "pegfilgrastim": ("J2506", ["Q5108", "Q5111", "Q5120", "Q5122", "Q5127", "Q5130"], 6, "6 mg shot"),
    "filgrastim": ("J1442", ["Q5101", "Q5110", "Q5125", "Q5148"], 0.48, "480 mcg shot"),
    "ranibizumab": ("J2778", ["Q5124", "Q5128"], 0.5, "0.5 mg eye injection"),
    "tocilizumab": ("J3262", ["Q5133", "Q5135", "Q5156"], 640, "640 mg infusion"),
    "natalizumab": ("J2323", ["Q5134"], 300, "300 mg infusion"),
    "eculizumab": ("J1300", ["Q5151", "Q5152"], 900, "900 mg infusion"),
    "denosumab": ("J0897", ["Q5136", "Q5157", "Q5158", "Q5161", "Q5162", "Q5167"], 60, "60 mg shot"),
    "aflibercept": ("J0178", ["Q5147"], 2, "2 mg eye injection"),
    "epoetin": ("J0885", ["Q5106"], 10000, "10,000 unit shot"),
}
CODE2 = {c: (mol, c == b) for mol, (b, bs, _, _) in FAM.items() for c in [b] + bs}
BRAND_NAME = {"Q5103": "Inflectra", "Q5104": "Renflexis", "Q5121": "Avsola", "Q5112": "Ontruzant", "Q5113": "Herzuma", "Q5114": "Ogivri",
              "Q5116": "Trazimera", "Q5117": "Kanjinti", "Q5146": "Hercessi", "Q5107": "Mvasi", "Q5118": "Zirabev", "Q5126": "Alymsys",
              "Q5129": "Vegzelma", "Q5160": "Jobevne", "Q5115": "Truxima", "Q5119": "Ruxience", "Q5123": "Riabni", "Q5108": "Fulphila",
              "Q5111": "Udenyca", "Q5120": "Ziextenzo", "Q5122": "Nyvepria", "Q5127": "Stimufend", "Q5130": "Fylnetra", "Q5101": "Zarxio",
              "Q5110": "Nivestym", "Q5125": "Releuko", "Q5148": "Nypozi", "Q5124": "Byooviz", "Q5128": "Cimerli", "Q5133": "Tofidence",
              "Q5135": "Tyenne", "Q5156": "tocilizumab-anoh", "Q5134": "Tyruko", "Q5151": "eculizumab-aagh", "Q5152": "eculizumab-aeeb",
              "Q5136": "denosumab-bbdz", "Q5157": "denosumab-bmwo", "Q5158": "denosumab-bnht", "Q5161": "denosumab-kyqq",
              "Q5162": "denosumab-nxxp", "Q5167": "denosumab-qbde", "Q5147": "Pavblu", "Q5106": "Retacrit",
              "J1745": "Remicade", "J9355": "Herceptin", "J9035": "Avastin", "J9312": "Rituxan", "J2506": "Neulasta", "J1442": "Neupogen",
              "J2778": "Lucentis", "J3262": "Actemra", "J2323": "Tysabri", "J1300": "Soliris", "J0897": "Prolia/Xgeva", "J0178": "Eylea",
              "J0885": "Epogen/Procrit"}


def per_dose_unit(dose):
    """mg (or epoetin units) in one HCPCS billing unit, from strings like '10 MG', '1 MCG', '1000 UNITS'."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(MG|MCG|UNITS?)", (dose or "").upper())
    if not m:
        return None
    v = float(m.group(1))
    return v / 1000 if m.group(2) == "MCG" else v


def load(maxm=10.0):
    con = collections.defaultdict(lambda: collections.defaultdict(list))
    meta = {}
    with open(DATA / "raw" / "hpt" / "drug_markup_rows.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["hc"] not in CODE2 or r["ptype"] != "commercial":
                continue
            m = float(r["m"])
            if m > maxm:
                continue
            u = per_dose_unit(r["dose"])
            if not u:
                continue
            asp = float(r["asp"])
            key = (r["hosp"], r["payer"], r["plan"])
            con[key][r["hc"]].append((asp * m / u, asp / u, m, r["meth"]))
            meta[key] = r["sys"]
    return con, meta


def main():
    con, meta = load()
    print(f"commercial contracts (hospital x payer x plan) with any family code: {len(con):,}")
    allrows = []
    for mol, (b, bs, dose, lab) in FAM.items():
        res = []
        for key, codes in con.items():
            if b not in codes:
                continue
            ab, cb = np.median([x[0] for x in codes[b]]), np.median([x[1] for x in codes[b]])
            mb = np.median([x[2] for x in codes[b]])
            opts = []
            for s in bs:
                if s in codes:
                    a_s, c_s = np.median([x[0] for x in codes[s]]), np.median([x[1] for x in codes[s]])
                    opts.append((a_s, c_s, s, np.median([x[2] for x in codes[s]])))
            if not opts:
                continue
            a_s, c_s, s, ms = min(opts)  # biosimilar cheapest to the insurer in this contract
            ins = (ab - a_s) * dose
            hosp = ((a_s - c_s) - (ab - cb)) * dose
            row = dict(mol=mol, key=key, sys=meta[key], s=s, ins=ins, pat=0.2 * ins, hosp=hosp, mb=mb, ms=ms,
                       brand_allowed=ab * dose, bio_allowed=a_s * dose, brand_margin=(ab - cb) * dose, bio_margin=(a_s - c_s) * dose,
                       each=[(o[2], ((o[0] - o[1]) - (ab - cb)) * dose) for o in opts])
            res.append(row)
            allrows.append(row)
        if not res:
            print(f"\n{mol}: no contracts with both")
            continue
        lose = np.mean([r["hosp"] < 0 for r in res])
        print(f"\n{mol} ({BRAND_NAME[b]} vs biosimilars), per {lab}: contracts {len(res)}, hospitals {len({r['key'][0] for r in res})}")
        print(f"  hospital earns less on the cheapest biosimilar in {lose:.0%} of contracts")
        print(f"  medians: insurer pays brand ${np.median([r['brand_allowed'] for r in res]):,.0f} vs biosimilar ${np.median([r['bio_allowed'] for r in res]):,.0f};"
              f" insurer saves ${np.median([r['ins'] for r in res]):,.0f}, patient (20%) ${np.median([r['pat'] for r in res]):,.0f};"
              f" hospital margin brand ${np.median([r['brand_margin'] for r in res]):,.0f} vs biosimilar ${np.median([r['bio_margin'] for r in res]):,.0f}"
              f" (change ${np.median([r['hosp'] for r in res]):,.0f})")
        print(f"  multiple of ASP, median: brand {np.median([r['mb'] for r in res]):.2f}x, biosimilar {np.median([r['ms'] for r in res]):.2f}x")
        for sname in sorted({e[0] for r in res for e in r["each"]}):
            v = [d for r in res for (c, d) in r["each"] if c == sname]
            print(f"    vs {BRAND_NAME[sname]:16} contracts {len(v):4}  hospital earns less in {np.mean([d < 0 for d in v]):.0%}, median change ${np.median(v):,.0f}")

    print("\nALL FAMILIES")
    print(f"  contract-molecule pairs {len(allrows):,}; hospital earns less on the cheapest biosimilar in {np.mean([r['hosp'] < 0 for r in allrows]):.0%}")
    for s in sorted({r['sys'] for r in allrows}):
        x = [r for r in allrows if r["sys"] == s]
        print(f"  {s}: pairs {len(x)}, hospital earns less in {np.mean([r['hosp'] < 0 for r in x]):.0%}")
    big = [r for r in allrows if r["mb"] <= 6 and r["ms"] <= 6]
    print(f"  only rows with both multiples <= 6: pairs {len(big)}, hospital earns less in {np.mean([r['hosp'] < 0 for r in big]):.0%}")
    print("  insurer pays MORE for the cheapest biosimilar than the brand:", sum(r["ins"] < 0 for r in allrows))

    # contracts that are aligned: biosimilar margin at least brand margin across every molecule present
    byc = collections.defaultdict(list)
    for r in allrows:
        byc[r["key"]].append(r)
    aligned = [(k, v) for k, v in byc.items() if len(v) >= 3 and all(r["hosp"] >= 0 for r in v)]
    print(f"\ncontracts with 3+ molecules where the biosimilar earns the hospital at least as much every time: {len(aligned)} of {sum(1 for v in byc.values() if len(v) >= 3)}")
    for k, v in sorted(aligned, key=lambda kv: -len(kv[1]))[:12]:
        print(f"  {k[0][:40]:40} {k[1]} | {k[2]}  molecules {len(v)}  brand x {np.median([r['mb'] for r in v]):.2f} biosim x {np.median([r['ms'] for r in v]):.2f}")

    print("\nanomaly check: largest hospital losses and gains per dose")
    srt = sorted(allrows, key=lambda r: r["hosp"])
    for r in srt[:8] + srt[-8:]:
        print(f"  {r['mol']:13} {r['key'][0][:32]:32} {r['key'][1]}|{(r['key'][2] or '')[:18]:18} vs {BRAND_NAME[r['s']]:12}"
              f" brand {r['mb']:.2f}x bio {r['ms']:.2f}x  hospital {r['hosp']:+,.0f}  insurer saves {r['ins']:,.0f}")


if __name__ == "__main__":
    main()
