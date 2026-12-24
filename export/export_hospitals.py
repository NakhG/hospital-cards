"""Build the static data files the site reads.

    python export/export_hospitals.py

Reads the DuckDB warehouse and the Ossie metric definitions; writes JSON
under site/data/. Every query is ordered and every number rounded, so a
rebuild on unchanged data produces identical files.

Outputs
  index.json        one entry per hospital, for search
  metrics.json      context metric definitions, and the spend categories
  peers.json        quartiles of each context metric by facility type and year
  insights.json     sector findings for the home page
  state/XX.json     full cards for the hospitals in one state
  meta.json         build date, source vintages, benchmark checks

The spend benchmark (export/benchmark.py) is the core of each card: dollars
above or below structurally similar hospitals, by supply category, with the
trajectory and, where a hospital is well above peers, how often similar
hospitals closed such a gap and who did.
"""
import collections
import datetime
import json
import os
import pathlib
import sys

import duckdb
import numpy as np
import yaml

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "metrics"))
sys.path.insert(0, str(REPO / "export"))
from compile import card_meta        # noqa: E402
import benchmark as bm               # noqa: E402

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data"
MIN_PEERS = 30
INSIGHT_YEAR = 2023          # latest year with near-complete filing


def r4(v):
    if v is None or not np.isfinite(v):
        return None
    return float(f"{v:.4g}")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False,
                               default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def main():
    model = yaml.safe_load((REPO / "metrics" / "hospital_cards.ossie.yaml").read_text(encoding="utf-8"))
    ds = model["datasets"][0]
    metrics = [m["name"] for m in ds["metrics"]]
    meta = {m["name"]: card_meta(m) for m in ds["metrics"]}

    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    cols = ", ".join(f"m.{c}" for c in metrics) + ", " + ", ".join(f"m.{c}_implausible" for c in metrics)
    rows = con.sql(f"""
        select m.ccn, m.file_year, m.hospital_name, f.city, m.state, m.facility_type, m.beds,
               m.is_partial_year, f.fy_end_date, m.home_office_number, f.home_office_name,
               e.exit_type, e.termination_date, e.termination_reason, e.merged_into_ccn,
               {cols}
        from hospital_card_metrics m
        join fct_hospital_year f using (hospital_year_id)
        join dim_hospital_exit e on e.ccn = m.ccn
        order by m.ccn, m.file_year
    """).fetchall()
    print("benchmarking...", flush=True)
    B, R, checks = bm.compute(con)
    con.close()

    n, nm = len(rows), len(metrics)
    ccn = np.array([r[0] for r in rows])
    year = np.array([r[1] for r in rows])
    ftype = np.array([r[5] for r in rows])
    partial = np.array([bool(r[7]) for r in rows])
    V = np.array([[np.nan if v is None else float(v) for v in r[15:15 + nm]] for r in rows])
    F = np.array([[bool(v) for v in r[15 + nm:15 + 2 * nm]] for r in rows])
    name_of = {r[0]: r[2] for r in rows}
    state_of = {r[0]: r[4] for r in rows}

    # benchmark rows are in the same (ccn, year) order; map them
    bpos = {(c, int(y)): i for i, (c, y) in enumerate(zip(B["ccn"], B["year"]))}
    brow = np.array([bpos.get((c, int(y)), -1) for c, y in zip(ccn, year)])

    # ---- percentiles and peer quartiles for context metrics
    # Percentiles against the same hospital type and year. Partial years and implausible values don't
    # set the scale, and small groups get no percentile.
    P = np.full((n, nm), np.nan)
    peers_q = {}
    for t in np.unique(ftype):
        for y in np.unique(year):
            grp = (ftype == t) & (year == y)
            for j in range(nm):
                ref_mask = grp & ~partial & ~F[:, j] & ~np.isnan(V[:, j])
                if ref_mask.sum() < MIN_PEERS:
                    continue
                ref = np.sort(V[ref_mask, j])
                q25, q50, q75 = np.percentile(ref, [25, 50, 75])
                peers_q.setdefault(str(t), {}).setdefault(metrics[j], {})[str(int(y))] = [r4(q25), r4(q50), r4(q75), int(len(ref))]
                tgt = grp & ~F[:, j] & ~np.isnan(V[:, j])
                lo = np.searchsorted(ref, V[tgt, j], side="left")
                hi = np.searchsorted(ref, V[tgt, j], side="right")
                P[tgt, j] = 100.0 * (lo + hi) / 2 / len(ref)

    # ---- latest full-year benchmark row per hospital, and turnarounds for it
    # Peers and past turnarounds are worked out once here. Doing it in the browser would mean sending
    # every hospital to every reader.
    latest_b = {}
    for i in range(len(B["ccn"])):
        if not B["partial"][i]:
            latest_b[B["ccn"][i]] = i
    default_mode = lambda t: "cmi" if t == "STH" else "basic"
    turn = {}
    turn_overall = {}
    for t in ("STH", "CAH"):
        mode = default_mode(t)
        feats = bm.MODES[mode]
        q = [i for i in latest_b.values() if B["type"][i] == t]
        for k in bm.CATEGORIES:
            if bm.CATEGORIES[k].get("turnarounds") is False:
                continue
            res, overall = bm.turnarounds(B, R, mode, k, q, int(B["year"].max()), feats)
            turn.setdefault(t, {})[k] = res
            turn_overall.setdefault(t, {})[k] = overall

    def ep_entry(e, k):
        i, j, g0, g1 = e
        c = B["ccn"][i]
        u0, u1 = B["unit_" + k][i], B["unit_" + k][j]
        return {"ccn": c, "name": name_of.get(c), "state": state_of.get(c), "from_year": int(B["year"][i]),
                "to_year": int(B["year"][j]), "gap_from": r4(g0), "gap_to": r4(g1), "unit_from": r4(u0), "unit_to": r4(u1)}

    # ---- assemble cards
    first_row, last_row = {}, {}
    for i in range(n):
        first_row.setdefault(ccn[i], i)
        last_row[ccn[i]] = i

    # One file per state, so opening a hospital loads its state and not the whole country.
    states = collections.defaultdict(dict)
    index = []
    for c in sorted(first_row):
        a, b = first_row[c], last_row[c]
        r = rows[b]
        idx = list(range(a, b + 1))
        card = {
            "name": r[2], "city": r[3], "state": r[4], "type": r[5],
            "beds": r4(float(r[6]) if r[6] is not None else np.nan),
            "system": r[10], "system_number": r[9],
            "exit": {"type": r[11], "date": r[12].isoformat() if r[12] else None,
                     "reason": r[13], "merged_into": r[14]},
            "years": [int(year[i]) for i in idx],
            "fy_end": [rows[i][8].isoformat() for i in idx],
            "partial": [bool(partial[i]) for i in idx],
            "m": {m: {"v": [r4(V[i, j]) for i in idx],
                      "p": [None if np.isnan(P[i, j]) else round(float(P[i, j])) for i in idx],
                      "f": [bool(F[i, j]) for i in idx]}
                  for j, m in enumerate(metrics)},
        }
        # spend: per year, cost and volume, and peer median unit cost per mode
        bi = [brow[i] for i in idx]
        spend = {"cmi_index": [r4(B["cmi"][x]) if x >= 0 else None for x in bi]}
        for d in ("adjusted_discharges", "adjusted_patient_days", "equipment_opening_balance", "net_patient_revenue"):
            spend[d] = [r4(B[d][x]) if x >= 0 else None for x in bi]
        for k in bm.CATEGORIES:
            spend[k] = {
                "cost": [r4(B["cost_" + k][x]) if x >= 0 else None for x in bi],
                "ok": [bool(B["ok_" + k][x]) if x >= 0 else False for x in bi],
                "peer": {mode: [r4(R[mode][k]["peer_med"][x]) if x >= 0 else None for x in bi] for mode in bm.MODES},
            }
        card["spend"] = spend
        if c in latest_b:
            li = latest_b[c]
            t = B["type"][li]
            mode = default_mode(t)
            pk = R[mode]["supplies"]["peers"][li]
            if pk is not None:
                card["peers"] = {"year": int(B["year"][li]), "mode": mode,
                                 "list": [{"ccn": B["ccn"][p], "name": name_of.get(B["ccn"][p]), "state": state_of.get(B["ccn"][p]),
                                           "beds": r4(np.exp(B["log_beds"][p])), "cmi": r4(B["cmi"][p])} for p in pk]}
            tl = {}
            for k in bm.CATEGORIES:
                tr = turn.get(t, {}).get(k, {}).get(li)
                if tr:
                    tl[k] = {"n": int(tr["n"]), "closed": int(tr["closed"]), "examples": [ep_entry(e, k) for e in tr["examples"]],
                             "year": int(B["year"][li])}
            if tl:
                card["turnaround"] = tl
        states[r[4] or "XX"][c] = card
        index.append({"c": c, "n": r[2], "ci": r[3], "s": r[4], "t": r[5],
                      "b": r4(float(r[6])) if r[6] is not None else None,
                      "y": int(year[b]), "x": None if r[11] == "active" else r[11]})

    # ---- sector insights
    # National totals. Extreme gaps are dropped first, since they usually mean a cost was booked
    # somewhere else.
    ins = {"year": INSIGHT_YEAR, "categories": {}}
    for k, cat in bm.CATEGORIES.items():
        m = (B["type"] == "STH") & (B["year"] == INSIGHT_YEAR) & B["ok_" + k] & np.isfinite(R["cmi"][k]["peer_med"])
        den = B[cat["denom"]][m]
        g_all = B["unit_" + k] / R["cmi"][k]["peer_med"] - 1
        m &= (g_all >= bm.EXTREME_LOW) & (g_all <= bm.EXTREME_HIGH)
        den = B[cat["denom"]][m]
        dollars = (B["unit_" + k][m] - R["cmi"][k]["peer_med"][m]) * den
        g = B["unit_" + k][m] / R["cmi"][k]["peer_med"][m] - 1
        trend = {}
        for y in range(2011, int(B["year"].max()) + 1):
            mm = (B["type"] == "STH") & (B["year"] == y) & B["ok_" + k]
            if mm.sum() >= 500:
                trend[str(y)] = r4(np.median(B["unit_" + k][mm]))
        eps = [] if cat.get("turnarounds") is False else bm.episodes(B, R, "cmi", k, int(B["year"].max()))
        recent = sorted([e for e in eps if B["year"][e[1]] >= INSIGHT_YEAR and e[3] <= bm.CLOSED],
                        key=lambda e: -((B["unit_" + k][e[0]] - B["unit_" + k][e[1]]) * B[cat["denom"]][e[1]]))
        seen, top = set(), []
        for e in recent:
            if B["ccn"][e[0]] in seen:
                continue
            seen.add(B["ccn"][e[0]])
            ent = ep_entry(e, k)
            ent["dollars_saved"] = r4((B["unit_" + k][e[0]] - B["unit_" + k][e[1]]) * B[cat["denom"]][e[1]])
            top.append(ent)
            if len(top) == 6:
                break
        ins["categories"][k] = {
            "hospitals": int(m.sum()),
            "above_15": int((g >= bm.ABOVE).sum()),
            # spend: dollars above peer medians; reinvestment: dollars of purchases below peer medians
            "gap_dollars": r4(float(dollars[dollars > 0].sum())) if cat["direction"] == "lower" else r4(float(-dollars[dollars < 0].sum())),
            "trend_median_unit": trend,
            "episodes": len(eps),
            "closed_share": r4(np.mean([e[3] <= bm.CLOSED for e in eps])) if eps else None,
            "recent_turnarounds": top,
        }

    # ---- definitions
    # Send each metric's definition to the page with its values, taken from the metric catalog, so the
    # wording on the page can't drift from the calculation.
    field_by_name = {f["name"]: f for f in ds["fields"]}
    mdefs = []
    for m in ds["metrics"]:
        sql = m["expression"]["sql"]
        inputs = [{"name": k, "sql": f["expression"]["sql"], "description": f.get("description")}
                  for k, f in field_by_name.items() if "dimension" not in f and f"({k})" in sql.replace(" ", "")]
        mdefs.append({"name": m["name"], "description": m.get("description"), "sql": sql, "inputs": inputs, **meta[m["name"]]})
    cats = [{"key": k, **{kk: vv for kk, vv in v.items() if kk != "cost"}} for k, v in bm.CATEGORIES.items()]

    manifest = json.loads((REPO / "sources" / "manifest.json").read_text(encoding="utf-8"))
    sizes = {}
    sizes["index.json"] = write(OUT / "index.json", index)
    sizes["metrics.json"] = write(OUT / "metrics.json", {
        "model": model["name"], "ossie_version": model["version"], "source_table": ds["source"],
        "metrics": mdefs, "groups": ["Money", "Patients", "People", "Supplies", "Capital"],
        "spend_categories": cats,
        "method": {"k_peers": bm.K_PEERS, "above": bm.ABOVE, "closed": bm.CLOSED, "horizon": bm.HORIZON,
                   "extreme_low": bm.EXTREME_LOW, "extreme_high": bm.EXTREME_HIGH,
                   "structure": ["beds", "teaching intensity (residents per bed)", "outpatient share of revenue",
                                 "Medicaid share of inpatient days", "rural or urban"],
                   "case_mix": "estimated case mix index"}})
    sizes["peers.json"] = write(OUT / "peers.json", peers_q)
    sizes["insights.json"] = write(OUT / "insights.json", ins)
    for st, cards in sorted(states.items()):
        sizes[f"state/{st}.json"] = write(OUT / "state" / f"{st}.json", cards)
    sizes["meta.json"] = write(OUT / "meta.json", {
        "built": datetime.date.today().isoformat(),
        "hospitals": len(index), "hospital_years": n, "years": [int(year.min()), int(year.max())],
        "benchmark_checks": checks, "turnaround_overall": turn_overall,
        "sources": {k: {"last_modified": v.get("last_modified"), "retrieved": v.get("retrieved")}
                    for k, v in sorted(manifest.items())
                    if k.startswith(("cost_report_summary/2024", "hcris_hosp10/2024", "provider/", "drg/2024"))},
    })
    # Remove files for states that no longer have hospitals, so an old card can't stay online.
    stale = {p.name for p in (OUT / "state").glob("*.json")} - {f"{s}.json" for s in states}
    for s in stale:
        (OUT / "state" / s).unlink()
    total = sum(sizes.values())
    print(f"wrote {len(sizes)} files, {total / 1e6:.1f} MB; largest: "
          + ", ".join(f"{k} {v / 1e6:.1f} MB" for k, v in sorted(sizes.items(), key=lambda kv: -kv[1])[:3]))
    print(f"cards: {len(index):,}; with peers: {sum(1 for s in states.values() for c in s.values() if 'peers' in c):,}; "
          f"with a turnaround panel: {sum(1 for s in states.values() for c in s.values() if 'turnaround' in c):,}")


if __name__ == "__main__":
    main()
