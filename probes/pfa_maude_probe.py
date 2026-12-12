"""Thesis P1: do FDA adverse-event (MAUDE) report counts for pulsed field ablation catheters track each maker's sales?

    HC_DATA_DIR=<data folder> python -I probes/pfa_maude_probe.py

openFDA device/event, counted by date_received (and, as a check, date_of_event), for each maker's catheter brand names.
Brand lists were built by looking up every brand_name variant for each family (FARAWAVE, FARAPOINT, PULSESELECT,
SPHERE-9/AFFERA, VARIPULSE). Generators, sheaths and mapping systems are left out: catheters are one per case.
Mirror family: radiofrequency/cryo catheters (THERMOCOOL, ARCTIC FRONT, TACTIFLEX, FLEXABILITY) for stability.
Pulsed field families are limited to product code QZI (catheters). Event-date counts for the latest two quarters are
incomplete (late reports), so use date received for recent quarters. Raw answers are cached in $HC_DATA_DIR/raw/maude_pfa/. Company names stay out of anything published until reviewed.
"""
import collections, hashlib, json, os, pathlib, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8")
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
CACHE = DATA / "raw" / "maude_pfa"; CACHE.mkdir(parents=True, exist_ok=True)
FAMILIES = {
    "BSX pulsed field (FARAWAVE, FARAPOINT)": ["FARAWAVE*", "FARAPOINT*"],
    "MDT pulsed field (PULSESELECT)": ["PULSESELECT*"],
    "MDT pulsed field (SPHERE-9)": ["AFFERA*", "\"SPHERE-9\"", "\"SPHERE 9\"", "\"SPHERE-360\""],
    "JNJ pulsed field (VARIPULSE)": ["VARIPULSE*", "\"8.5 FR VARIPULSE*\""],
    "mirror: JNJ RF (THERMOCOOL)": ["THERMOCOOL*"],
    "mirror: MDT cryo (ARCTIC FRONT)": ["\"ARCTIC FRONT*\""],
    "mirror: ABT RF (TACTIFLEX, FLEXABILITY)": ["TACTIFLEX*", "FLEXABILITY*"],
}


def counts(terms, field, qzi):
    q = "(" + "+OR+".join(f"device.brand_name:{t}" for t in terms) + ")"
    if qzi:                                      # catheter product code only: drops mapping systems and sheaths
        q += "+AND+device.device_report_product_code:QZI"
    key = CACHE / (hashlib.sha1((q + field).encode()).hexdigest()[:16] + ".json")
    if not key.exists():
        url = f"https://api.fda.gov/device/event.json?search={urllib.parse.quote(q, safe='():*+')}&count={field}"
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                key.write_text(r.read().decode("utf-8"), encoding="utf-8")
        except urllib.error.HTTPError as e:
            key.write_text(json.dumps({"results": [], "error": str(e)}), encoding="utf-8")
        time.sleep(0.4)
    return json.loads(key.read_text(encoding="utf-8")).get("results", [])


def quarterly(res):
    q = collections.Counter()
    for r in res:
        t = r["time"]
        if t[:4] >= "2023":
            q[f"{t[:4]}Q{(int(t[4:6]) - 1) // 3 + 1}"] += r["count"]
    return q


out = {}
for fam, terms in FAMILIES.items():
    qzi = not fam.startswith("mirror")
    out[fam] = {"received": quarterly(counts(terms, "date_received", qzi)), "event": quarterly(counts(terms, "date_of_event", qzi))}
quarters = sorted({k for v in out.values() for k in v["received"]})
print("reports received per quarter (latest quarter is partial)")
print(f"{'family':42}" + "".join(f"{q[2:]:>7}" for q in quarters))
for fam, v in out.items():
    print(f"{fam:42}" + "".join(f"{v['received'].get(q, 0):>7}" for q in quarters))
pfa = [f for f in FAMILIES if not f.startswith("mirror")]
print("\nshare of pulsed field catheter reports, by date received")
for q in quarters:
    tot = sum(out[f]["received"].get(q, 0) for f in pfa)
    if tot: print(q, "  ".join(f"{f.split(' (')[0].split()[0]} {f.split('(')[1][:-1]}: {out[f]['received'].get(q, 0) / tot:.0%}" for f in pfa), f"(n={tot})")
json.dump({f: {k: dict(v2) for k, v2 in v.items()} for f, v in out.items()}, open(CACHE / "quarterly.json", "w"), indent=1)
