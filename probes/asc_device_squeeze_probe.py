"""Where would a device price rise eat most of what a surgery center keeps? CY2027 ASC Addenda AA + FF, device-intensive (J8) codes.
HC_DATA_DIR=<data> python -I probes/asc_device_squeeze_probe.py"""
import csv, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "export"))
import export_ablation as ea
D = Path(os.environ["HC_DATA_DIR"]) / "raw/joint/asc_2027/508 Version 2027 FR ASC Addenda"
m = lambda s: float(re.sub(r"[$,\s]", "", s)) if s and re.search(r"\d", s) else None
AA = {r[0]: dict(desc=r[2], pi=r[5], pay=m(r[7])) for r in csv.reader(open(D/"2027 FR ASC Addenda AA.csv", encoding="utf-8-sig", errors="replace")) if len(r) > 7 and re.fullmatch(r"[0-9A-Z]{5}", r[0])}
FF = {r[0]: dict(apc=r[4], dev=m(r[8]), pct=r[7]) for r in csv.reader(open(D/"2027 FR ASC Addenda FF.csv", encoding="utf-8-sig", errors="replace")) if len(r) > 8 and re.fullmatch(r"[0-9A-Z]{5}", r[0])}
TT = ea.twotimes(); O25 = ea.offsets(2025); O27 = ea.offsets(2027)
rows = []
for c, a in AA.items():
    if a["pi"] != "J8" or c not in FF or not a["pay"] or not FF[c]["dev"]: continue
    dev, pay = FF[c]["dev"], a["pay"]; rest = pay - dev
    mom = (O27[c]["pct"] - O25[c]["pct"]) if c in O27 and c in O25 else None
    rows.append(dict(code=c, desc=a["desc"][:36], apc=FF[c]["apc"], pay=pay, dev=dev, rest=rest, sens=dev/rest if rest > 0 else 99,
                     n_opps=TT.get(c, (0, 0))[1], mom=mom, opps_rest=(O27[c]["rate"] - O27[c]["dev"]) if c in O27 else None))
print("J8 codes", len(rows))
s = sorted(r["sens"] for r in rows); q = lambda p: s[int(p*(len(s)-1))]
print("device/rest p5/25/50/75/95", [round(q(p), 2) for p in (.05, .25, .5, .75, .95)])
print("\nJ8 codes with >= 1,000 hospital outpatient claims, by how much of the remainder a 10% device price rise eats:")
for r in sorted([r for r in rows if r["n_opps"] >= 1000], key=lambda r: -r["sens"]):
    print(f'{r["code"]} {r["desc"]:<36} apc {r["apc"]} pay {r["pay"]:>8,.0f} dev {r["dev"]:>8,.0f} rest {r["rest"]:>7,.0f} 10%->{r["sens"]*10:>5.0f}% of rest  opps_n {r["n_opps"]:>6} share_mom {"" if r["mom"] is None else round(r["mom"],3)}')
