"""M1 probe: China tariff steps on medical consumables in US monthly import data (UN Comtrade).

Reads $HC_DATA_DIR/raw/comtrade/{hs}/{yyyymm}.json from ingest/fetch_comtrade.py.
Unit value = customs value / quantity = the exporter's price BEFORE duty (customs value excludes
duty). Quantity = altQty (pairs or items). Prints the monthly series, unit checks, anomaly rows and
the registered before/after reads; writes $HC_DATA_DIR/derived/import_price_probe.json.

Usage: python -I probes/import_price_probe.py 901831 [step=2024-09 announce=2024-05]
"""
import json
import os
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

D = Path(os.environ["HC_DATA_DIR"])
RAW = D / "raw/comtrade"
CHINA = 156
ALTS = {458: "Malaysia", 764: "Thailand", 704: "Vietnam", 360: "Indonesia", 484: "Mexico", 699: "India",
        410: "Korea", 392: "Japan", 276: "Germany", 372: "Ireland", 528: "Netherlands", 124: "Canada",
        490: "Taiwan", 756: "Switzerland", 214: "Dominican Rep.", 188: "Costa Rica", 608: "Philippines",
        826: "UK", 251: "France", 380: "Italy", 156: "China", 344: "Hong Kong", 76: "Brazil", 40: "Austria",
        203: "Czechia", 348: "Hungary", 616: "Poland", 724: "Spain", 752: "Sweden", 840: "USA"}


def partner_names():
    try:
        ref = json.loads((RAW / "partners.json").read_text(encoding="utf-8-sig"))["results"]
        return {r["id"]: r["text"] for r in ref}
    except Exception:
        return ALTS


def load(hs):
    rows = defaultdict(list)
    for f in sorted((RAW / hs).glob("*.json")):
        b = json.loads(f.read_text(encoding="utf-8"))
        for r in b["data"]:
            if r.get("motCode") not in (0, None) or r.get("customsCode") not in ("C00", None):
                continue
            rows[f.stem].append(r)
    return rows


def ym_add(ym, k):
    y, m = int(ym[:4]), int(ym[4:])
    m += k
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return f"{y}{m:02d}"


def main():
    hs = sys.argv[1]
    kw = dict(a.split("=") for a in sys.argv[2:])
    names = partner_names()
    rows = load(hs)
    series = {}
    units = defaultdict(int)
    for ym, rs in sorted(rows.items()):
        tot = next((r for r in rs if r["partnerCode"] == 0), None)
        parts = [r for r in rs if r["partnerCode"] != 0]
        for r in parts:
            units[(r.get("altQtyUnitCode"), r.get("isAltQtyEstimated"))] += 1
        q = lambda r: r.get("altQty") or 0
        v = lambda r: r.get("primaryValue") or 0
        cn = [r for r in parts if r["partnerCode"] == CHINA]
        oth = [r for r in parts if r["partnerCode"] != CHINA]
        tq, tv = sum(map(q, parts)), sum(map(v, parts))
        cq, cv = sum(map(q, cn)), sum(map(v, cn))
        oq, ov = sum(map(q, oth)), sum(map(v, oth))
        top = sorted(parts, key=lambda r: -v(r))
        series[ym] = {
            "total_value": tv, "total_qty": tq, "total_row_value": v(tot) if tot else None,
            "china_qty_share": cq / tq if tq else None, "china_value_share": cv / tv if tv else None,
            "china_uv": cv / cq if cq else None, "other_uv": ov / oq if oq else None,
            "by_partner": {names.get(r["partnerCode"], str(r["partnerCode"])): {"value": v(r), "qty": q(r), "uv": v(r) / q(r) if q(r) else None} for r in top},
            "qty_coverage": sum(v(r) for r in parts if q(r)) / tv if tv else None,
            "qty_coverage": sum(v(r) for r in parts if q(r)) / tv if tv else None,
            "est_share": sum(v(r) for r in parts if r.get("isAltQtyEstimated")) / tv if tv else None,
        }
    print(hs, "months", len(series), "| unit codes (code, estimated) by partner-row:", dict(units))
    print("\nym      total$M  qty(M)  CN%qty  CN%val  CN$/u   other$/u  est%  top partners")
    for ym, s in series.items():
        tp = ", ".join(f"{k[:10]} {p['value']/1e6:.1f}" for k, p in list(s["by_partner"].items())[:4])
        f = lambda x, n=3: "   -  " if x is None else f"{x:.{n}f}"
        print(ym, f"{s['total_value']/1e6:7.1f} {s['total_qty']/1e6:7.1f}  {f(s['china_qty_share'],2)}   {f(s['china_value_share'],2)}  {f(s['china_uv'])}  {f(s['other_uv'])}  {f(s['est_share'],2)} cov{f(s['qty_coverage'],2)}  {tp}")

    # anomaly view: partner-month unit values beyond 3x the product median
    uvs = [(ym, k, p["uv"]) for ym, s in series.items() for k, p in s["by_partner"].items() if p["uv"]]
    if not uvs:
        print("no partner rows with quantity"); return
    med = st.median(u for _, _, u in uvs)
    pct = sorted(u for _, _, u in uvs)
    print(f"\npartner-month $/unit median {med:.4f}; p1/p5/p25/p75/p95/p99:",
          [round(pct[int(p * (len(pct) - 1))], 4) for p in (.01, .05, .25, .75, .95, .99)])
    odd = [x for x in uvs if x[2] > 3 * med or x[2] < med / 3]
    print("beyond 3x median:", len(odd), odd[:12])

    if "step" in kw:
        step, ann = kw["step"].replace("-", ""), kw["announce"].replace("-", "")
        base = [ym_add(ann, -k) for k in range(1, 7)]
        post = [ym_add(step, k) for k in range(0, 6)]
        post2 = [ym_add(step, k) for k in range(6, 12)]

        def avg(keys, fld):
            xs = [series[k][fld] for k in keys if k in series and series[k][fld] is not None]
            return (st.mean(xs), len(xs)) if xs else (None, 0)

        print(f"\nREAD step {step}, baseline = 6 months before announcement {ann}")
        for fld in ("china_qty_share", "china_uv", "other_uv", "total_qty"):
            b, p1, p2 = avg(base, fld), avg(post, fld), avg(post2, fld)
            print(f"  {fld:16s} base {b[0]} (n={b[1]})  post0-5 {p1[0]} (n={p1[1]})  post6-11 {p2[0]} (n={p2[1]})")
    out = D / "derived/import_price_probe.json"
    allp = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    allp[hs] = series
    out.write_text(json.dumps(allp), encoding="utf-8")


if __name__ == "__main__":
    main()
