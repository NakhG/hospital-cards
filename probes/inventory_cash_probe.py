"""How much cash do hospitals hold in stock beyond the median, and on which basis?

    python probes/inventory_cash_probe.py

Reads site/data/squeeze/{hospitals,summary}.json (export/export_squeeze.py).

Compares two ways of counting days on hand:
  peer basis   inventory / (what comparable hospitals would spend per day)  [invd]
  own basis    inventory / (the hospital's own supplies and drugs spend per day)
The peer basis inflates days for hospitals that spend above their peers, so a
dollar figure on it partly restates the spend gap. The site uses the own basis.

Also counts hospitals that file without a home office but sit in an AHRQ system,
and the share of the total held by the largest ten.
"""
import json
import pathlib

import numpy as np

OUT = pathlib.Path(__file__).resolve().parent.parent / "site" / "data" / "squeeze"
t = json.loads((OUT / "hospitals.json").read_text(encoding="utf-8"))
rows = [dict(zip(t["columns"], r)) for r in t["rows"]]
m = [r for r in rows if r["invd"] and r["inv"] and r["gap_pct"] is not None]
for r in m:
    r["own_days"] = r["invd"] / (1 + r["gap_pct"])


def beyond(key):
    xs = [r for r in m if 0 < r[key] <= 365]
    ref = float(np.median([r[key] for r in xs]))
    d = sorted((r["inv"] * max(0.0, 1 - ref / r[key]) for r in xs), reverse=True)
    return ref, sum(d), sum(d[:10]) / sum(d)


for key in ("invd", "own_days"):
    ref, total, top10 = beyond(key)
    print(f"{key:9s} median {ref:5.1f} days, beyond it ${total / 1e9:.2f}B, largest ten {top10:.0%}")
alone = [r for r in m if not r["sys"]]
print(f"no home office: {len(alone)}; of those in an AHRQ system: {sum(1 for r in alone if r['own'])}")
c = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))["inventory"]["cash"]
print("independent:", c["independent"])
