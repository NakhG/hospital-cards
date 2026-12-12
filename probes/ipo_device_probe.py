"""A1 probe: device dollars in procedures that leave Medicare's inpatient-only (IPO) list in 2027.

Sources (all public, no account):
- CMS CY2027 OPPS final rule: "Procedures for Removal from the IPO List" and Addendum P
  (device-intensive list and all-HCPCS device offsets), Addendum B (status indicators).
- CMS CY2027 ASC final rule Addendum AA (ASC covered list) and FF (ASC device offsets).
- Medicare Physician & Other Practitioners by Geography and Service, 2024, national rows
  (data.cms.gov dataset 6fea9d79-0129-4e4c-b1b8-23cd86a4f435), place of service F (facility).

Case counts use Tot_Benes (beneficiaries), because Tot_Srvcs double counts assistant-at-surgery
claims billed under the same code. Codes on the IPO list have no outpatient claims, so most have
no code-level device offset; for those the APC-level device offset percentage x APC rate is used
and flagged as an estimate.

Writes $HC_DATA_DIR/derived/ipo_device_probe.json and prints the anomaly views.
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import openpyxl

D = Path(os.environ["HC_DATA_DIR"])
F27 = D / "raw/opps_rule/f2027"
ADD = F27 / "2027-fr-opps-addenda-updated-11-10-2026"
GEO = D / "raw/physician_geo2024"
GEO_DS = "6fea9d79-0129-4e4c-b1b8-23cd86a4f435"


def sheet(path, name=None, key="HCPCS"):
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb[name] if name else wb.worksheets[0]
    hdr, out = None, []
    for r in ws.iter_rows(values_only=True):
        if hdr is None:
            if r and any(str(c).strip().startswith(key) for c in r if c):
                hdr = [str(h).strip() if h else f"_{i}" for i, h in enumerate(r)]
            continue
        if r and r[hdr.index(next(h for h in hdr if h.startswith(key)))]:
            out.append(dict(zip(hdr, r)))
    return out


def national_rows():
    GEO.mkdir(parents=True, exist_ok=True)
    cache = GEO / "national.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    rows, off = [], 0
    while True:
        q = urllib.parse.urlencode({"filter[Rndrng_Prvdr_Geo_Lvl]": "National", "size": 5000, "offset": off})
        with urllib.request.urlopen(f"https://data.cms.gov/data-api/v1/dataset/{GEO_DS}/data?{q}", timeout=180) as r:
            page = json.loads(r.read())
        rows += page
        if len(page) < 5000:
            break
        off += 5000
    cache.write_text(json.dumps(rows), encoding="utf-8")
    return rows


def main():
    removal = sheet(F27 / "2027-fr-procedures-removal-ipo-list/2027 FR Procedures for Removal from the IPO List.xlsx", key="HCPCS Code")
    p_all = {r["HCPCS"]: r for r in sheet(ADD / "2027 FR Addendum P.xlsx", "2027 FR HCPCS Offsets")}
    p_di = {r["HCPCS"]: r for r in sheet(ADD / "2027 FR Addendum P.xlsx", "2027 FR Device-Intensive List")}
    # APC-level device offset % and rate, from any code in that APC
    apc = {}
    for r in p_all.values():
        if r.get("APC"):
            apc.setdefault(str(r["APC"]), (r["APC Device Offset Percentage"], r["Final CY 2027 Payment Rate"]))
    asc_path = D / "raw/joint/asc_2027/2027 FR ASC Addenda.xlsx"
    aa = {r["HCPCS Code"]: r for r in sheet(asc_path, "CY 2027 ASC AA", key="HCPCS Code")}
    vol = {}
    for r in national_rows():
        if r["Place_Of_Srvc"] == "F":
            vol[r["HCPCS_Cd"]] = (int(float(r["Tot_Benes"] or 0)), int(float(r["Tot_Srvcs"] or 0)))
    out = []
    for r in removal:
        c = str(r["HCPCS Code"]).strip()
        si = (r.get("SI") or "").strip()
        a = str(r.get("APC") or "").strip()
        code_off = p_all.get(c)
        if code_off:
            dev, basis = code_off["Device Offset Amount"], "code"
        elif a in apc:
            pct, rate = apc[a]
            dev, basis = (pct or 0) * (rate or 0), "apc_estimate"
        else:
            dev, basis = None, "none"
        benes, srv = vol.get(c, (0, 0))
        asc = aa.get(c)
        out.append({
            "code": c, "desc": r.get("Short Descriptor"), "si": si, "apc": a,
            "device_intensive": c in p_di, "device_offset": dev, "offset_basis": basis,
            "apc_rate": apc.get(a, (None, None))[1],
            "asc_listed": bool(asc and str(asc.get("Final CY 2027  Payment Indicator") or "").strip() not in ("", "N1", "B5", "D5")),
            "asc_pi": (str(asc.get("Final CY 2027  Payment Indicator") or "").strip() if asc else None),
            "benes_2024": benes, "srvcs_2024": srv,
            "device_dollars": (dev or 0) * benes,
        })
    (D / "derived").mkdir(exist_ok=True)
    (D / "derived/ipo_device_probe.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    sep = [o for o in out if o["si"] not in ("N", "B", "E1", "E2", "D", "")]
    print("removal codes", len(out), "| SI counts", {s: sum(1 for o in out if o["si"] == s) for s in sorted({o["si"] for o in out})})
    print("separately paid-ish", len(sep), "| with volume", sum(1 for o in sep if o["benes_2024"]), "| asc listed", sum(1 for o in sep if o["asc_listed"]))
    print("offset basis", {b: sum(1 for o in sep if o["offset_basis"] == b) for b in ("code", "apc_estimate", "none")})
    tot = sum(o["device_dollars"] for o in sep)
    print(f"device dollars (offset x 2024 benes): ${tot/1e6:,.0f}M; with offset>=30% of APC rate:",
          f"${sum(o['device_dollars'] for o in sep if o['device_offset'] and o['apc_rate'] and o['device_offset']>=0.3*o['apc_rate'])/1e6:,.0f}M")
    vals = sorted(o["device_dollars"] for o in sep if o["device_dollars"])
    if vals:
        q = lambda p: vals[min(len(vals) - 1, int(p * len(vals)))]
        print("dist $ per code p5/p25/p50/p75/p95:", [round(q(p)) for p in (.05, .25, .5, .75, .95)])
    print("\nTOP 20 by device dollars")
    for o in sorted(sep, key=lambda o: -o["device_dollars"])[:20]:
        print(o["code"], (o["desc"] or "")[:28], o["si"], o["apc"], o["offset_basis"], round(o["device_offset"] or 0), o["apc_rate"] and round(o["apc_rate"]), o["benes_2024"], o["srvcs_2024"], f"${o['device_dollars']/1e6:.1f}M", "ASC" if o["asc_listed"] else "")
    print("\nTOP 10 by volume with no offset")
    for o in sorted([o for o in sep if not o["device_offset"]], key=lambda o: -o["benes_2024"])[:10]:
        print(o["code"], (o["desc"] or "")[:30], o["si"], o["apc"], o["benes_2024"])


if __name__ == "__main__":
    main()
