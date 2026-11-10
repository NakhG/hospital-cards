"""Build the static data files the site reads.

    python export/site_data.py

Reads the DuckDB warehouse and the Ossie metric definitions; writes JSON
under site/data/. Every query is ordered and every number rounded, so a
rebuild on unchanged data produces identical files.

Outputs
  index.json        one entry per hospital, for search
  metrics.json      metric definitions for the methodology drawer
  peers.json        quartiles of each metric by facility type and year,
                    the distribution the percentiles are measured against
  state/XX.json     full cards for the hospitals in one state
  meta.json         build date, source vintages, twin-search checks

Two separate look-alike lists are produced, on purpose:
  - "runs like it": nearest hospitals on eight operations and supply axes.
    Descriptive only. Not tested against any outcome.
  - "how similar hospitals fared": the eleven-axis, 50-nearest set from
    probes/twins_backtest.py, the only set whose link to leaving Medicare
    was tested. General acute hospitals only.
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
from sklearn.neighbors import NearestNeighbors

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "probes"))
sys.path.insert(0, str(REPO / "metrics"))
import twins_backtest as bt          # noqa: E402
from compile import card_meta        # noqa: E402

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
OUT = REPO / "site" / "data"
OPS_AXES = ["supply_share", "drug_share", "linen_cost_per_adjusted_day", "salary_share",
            "equipment_reinvestment_rate", "outpatient_revenue_share", "occupancy"]
TWIN_TYPES = ("STH", "CAH")
N_TWINS = 6
LATEST_FROM = 2022          # a card's twins are searched from its latest full-year report, 2022 or later
MIN_PEERS = 30              # percentiles need at least this many peers of the same type and year


def r4(v):
    """Round for output; None for missing or non-finite."""
    if v is None or not np.isfinite(v):
        return None
    return float(f"{v:.4g}")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def robust_scale(X):
    med = np.median(X, axis=0)
    q75, q25 = np.percentile(X, [75, 25], axis=0)
    return np.clip((X - med) / np.where(q75 > q25, q75 - q25, 1.0), -3, 3)


def main():
    model = yaml.safe_load((REPO / "metrics" / "hospital_cards.ossie.yaml").read_text(encoding="utf-8"))
    ds = model["datasets"][0]
    metrics = [m["name"] for m in ds["metrics"]]
    meta = {m["name"]: card_meta(m) for m in ds["metrics"]}

    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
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
    con.close()

    n = len(rows)
    nm = len(metrics)
    ccn = np.array([r[0] for r in rows])
    year = np.array([r[1] for r in rows])
    ftype = np.array([r[5] for r in rows])
    beds = np.array([np.nan if r[6] is None else float(r[6]) for r in rows])
    partial = np.array([bool(r[7]) for r in rows])
    system = np.array([r[9] or "" for r in rows])
    V = np.array([[np.nan if v is None else float(v) for v in r[15:15 + nm]] for r in rows])
    F = np.array([[bool(v) for v in r[15 + nm:15 + 2 * nm]] for r in rows])

    # ---- percentiles within facility type and year, against full-year, unflagged values
    P = np.full((n, nm), np.nan)
    peers = {}                          # type -> metric -> year -> [p25, median, p75, peer count]
    for t in np.unique(ftype):
        for y in np.unique(year):
            grp = (ftype == t) & (year == y)
            if not grp.any():
                continue
            for j in range(nm):
                ref_mask = grp & ~partial & ~F[:, j] & ~np.isnan(V[:, j])
                if ref_mask.sum() < MIN_PEERS:
                    continue
                ref = np.sort(V[ref_mask, j])
                q25, q50, q75 = np.percentile(ref, [25, 50, 75])
                peers.setdefault(str(t), {}).setdefault(metrics[j], {})[str(int(y))] = [
                    r4(q25), r4(q50), r4(q75), int(len(ref))]
                tgt = grp & ~F[:, j] & ~np.isnan(V[:, j])
                v = V[tgt, j]
                lo = np.searchsorted(ref, v, side="left")
                hi = np.searchsorted(ref, v, side="right")
                P[tgt, j] = 100.0 * (lo + hi) / 2 / len(ref)

    # ---- "runs like it": operations twins
    ax = [metrics.index(a) for a in OPS_AXES]
    ok_axes = ~np.isnan(V[:, ax]).any(axis=1) & ~F[:, ax].any(axis=1) & ~partial & (beds > 0)
    Z = np.full((n, len(ax) + 1), np.nan)
    for t in TWIN_TYPES:
        for y in np.unique(year):
            g = ok_axes & (ftype == t) & (year == y)
            if g.sum() >= MIN_PEERS:
                Z[g] = robust_scale(np.column_stack([V[g][:, ax], np.log(beds[g])]))
    eligible = ~np.isnan(Z).any(axis=1)

    latest = {}                         # ccn -> row index of latest full-year report from LATEST_FROM on
    for i in range(n):
        if not partial[i] and year[i] >= LATEST_FROM:
            latest[ccn[i]] = i          # rows are ordered by year, so the last one wins

    def nearest(query_rows, pool_rows, k, one_per_hospital=True):
        """For each query row, the k nearest pool rows from other hospitals."""
        pool_rows = np.asarray(pool_rows)
        nn = NearestNeighbors(n_neighbors=min(len(pool_rows), k * 15)).fit(Z[pool_rows])
        dist, idx = nn.kneighbors(Z[query_rows])
        out = []
        for qi, drow, irow in zip(query_rows, dist, idx):
            seen, picked = {ccn[qi]}, []
            for d, j in zip(drow, irow):
                pj = pool_rows[j]
                if one_per_hospital and ccn[pj] in seen:
                    continue
                seen.add(ccn[pj])
                picked.append((int(pj), float(d)))
                if len(picked) == k:
                    break
            out.append(picked)
        return out

    twins_now, twins_then, no_twins = {}, {}, {}
    checks = {}
    for t in TWIN_TYPES:
        q_rows = [i for c, i in sorted(latest.items()) if ftype[i] == t and eligible[i]]
        if not q_rows:
            continue
        now_pool = q_rows
        res_now = nearest(q_rows, now_pool, N_TWINS)
        same_sys = []
        for qi, picks in zip(q_rows, res_now):
            twins_now[ccn[qi]] = picks
            if system[qi]:
                same_sys.append(np.mean([system[p] == system[qi] for p, _ in picks]))
        by_year = collections.defaultdict(list)
        for qi in q_rows:
            by_year[year[qi]].append(qi)
        for y, qs in sorted(by_year.items()):
            pool = np.where(eligible & (ftype == t) & (year <= y - 4))[0]
            for qi, picks in zip(qs, nearest(qs, pool, N_TWINS)):
                twins_then[ccn[qi]] = picks

        # validity check with no outcome: is a hospital's own prior year among its nearest 5
        # when its own reports are left in the pool?
        hits = tried = 0
        for y, qs in sorted(by_year.items()):
            pool = np.where(eligible & (ftype == t) & (year == y - 1))[0]
            pool_ccn = set(ccn[pool])
            qs2 = [qi for qi in qs if ccn[qi] in pool_ccn]
            if not qs2:
                continue
            nn = NearestNeighbors(n_neighbors=5).fit(Z[pool])
            _, idx = nn.kneighbors(Z[qs2])
            for qi, irow in zip(qs2, idx):
                tried += 1
                hits += int(ccn[qi] in set(ccn[pool[irow]]))
        checks[t] = {
            "hospitals_with_twins": len(q_rows),
            "hospitals_with_latest_report": sum(1 for c, i in latest.items() if ftype[i] == t),
            "mean_share_of_twins_in_same_system": r4(float(np.mean(same_sys))) if same_sys else None,
            "own_prior_year_in_nearest_5": r4(hits / tried) if tried else None,
            "prior_year_pool_size": int((eligible & (ftype == t) & (year == max(by_year) - 1)).sum()),
        }
    for c, i in latest.items():
        if ftype[i] in TWIN_TYPES and not eligible[i]:
            missing = [meta[OPS_AXES[k]]["label"] for k, j in enumerate(ax) if np.isnan(V[i, j])]
            flagged = [meta[OPS_AXES[k]]["label"] for k, j in enumerate(ax) if F[i, j]]
            no_twins[c] = {"missing": missing, "flagged": flagged}

    # ---- "how similar hospitals fared": the tested eleven-axis set, general acute only
    b_ccn, b_year, b_X, b_event, _ = bt.load(quiet=True)
    b_Z = bt.scale_by_year(b_X, b_year)
    fate = {}
    b_latest = {}
    for i in range(len(b_ccn)):
        if b_year[i] >= LATEST_FROM:
            b_latest[b_ccn[i]] = i
    by_year = collections.defaultdict(list)
    for c, i in sorted(b_latest.items()):
        by_year[b_year[i]].append(i)
    for y, qs in sorted(by_year.items()):
        cand = b_year <= y - (bt.WINDOW_YEARS + 1)
        picks = bt.twins(b_Z[qs], b_ccn[qs], b_Z[cand], b_ccn[cand], 50)
        base = float(b_event[cand].mean())
        for qi, p in zip(qs, picks):
            fate[b_ccn[qi]] = {"year": int(y), "k": len(p), "left": int(b_event[cand][p].sum()),
                               "base_rate": r4(base), "window_years": bt.WINDOW_YEARS}

    # ---- assemble cards
    first_row = {}
    for i in range(n):
        first_row.setdefault(ccn[i], i)
    last_row = {c: i for i, c in enumerate(ccn)}

    def twin_entry(pi, d):
        r = rows[pi]
        return {"ccn": r[0], "name": r[2], "state": r[4], "year": int(r[1]), "beds": r4(beds[pi]),
                "d": r4(d), "exit": r[11], "exit_date": r[12].isoformat() if r[12] else None}

    states = collections.defaultdict(dict)
    index = []
    for c in sorted(first_row):
        a, b = first_row[c], last_row[c]
        r = rows[b]
        idx = list(range(a, b + 1))
        card = {
            "name": r[2], "city": r[3], "state": r[4], "type": r[5],
            "beds": r4(beds[b]),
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
        if c in twins_now:
            qi = latest[c]
            card["twins"] = {
                "year": int(year[qi]),
                "now": [dict(twin_entry(p, d), same_system=bool(system[qi] and system[p] == system[qi]))
                        for p, d in twins_now[c]],
                "then": [dict(twin_entry(p, d), same_system=bool(system[qi] and system[p] == system[qi]))
                         for p, d in twins_then.get(c, [])],
            }
        elif c in no_twins:
            card["no_twins"] = no_twins[c]
        if c in fate:
            card["fate"] = fate[c]
        states[r[4] or "XX"][c] = card
        index.append({"c": c, "n": r[2], "ci": r[3], "s": r[4], "t": r[5], "b": r4(beds[b]),
                      "y": int(year[b]), "x": None if r[11] == "active" else r[11]})

    # ---- metric definitions for the methodology drawer
    field_by_name = {f["name"]: f for f in ds["fields"]}
    mdefs = []
    for m in ds["metrics"]:
        sql = m["expression"]["sql"]
        inputs = [{"name": k, "sql": f["expression"]["sql"], "description": f.get("description")}
                  for k, f in field_by_name.items()
                  if "dimension" not in f and f"({k})" in sql.replace(" ", "")]
        mdefs.append({"name": m["name"], "description": m.get("description"), "sql": sql,
                      "inputs": inputs, "twin_axis": m["name"] in OPS_AXES, **meta[m["name"]]})

    manifest = json.loads((REPO / "sources" / "manifest.json").read_text(encoding="utf-8"))
    sizes = {}
    sizes["index.json"] = write(OUT / "index.json", index)
    sizes["metrics.json"] = write(OUT / "metrics.json", {
        "model": model["name"], "ossie_version": model["version"],
        "source_table": ds["source"], "metrics": mdefs,
        "groups": ["Money", "Patients", "People", "Supplies", "Capital"]})
    sizes["peers.json"] = write(OUT / "peers.json", peers)
    for st, cards in sorted(states.items()):
        sizes[f"state/{st}.json"] = write(OUT / "state" / f"{st}.json", cards)
    sizes["meta.json"] = write(OUT / "meta.json", {
        "built": datetime.date.today().isoformat(),
        "hospitals": len(index), "hospital_years": n,
        "years": [int(year.min()), int(year.max())],
        "twin_axes": [meta[a]["label"] for a in OPS_AXES] + ["Beds"],
        "twin_checks": checks,
        "sources": {k: {"last_modified": v.get("last_modified"), "retrieved": v.get("retrieved")}
                    for k, v in sorted(manifest.items())
                    if k.startswith(("cost_report_summary/2024", "hcris_hosp10/2024", "provider/"))},
    })
    total = sum(sizes.values())
    biggest = sorted(sizes.items(), key=lambda kv: -kv[1])[:4]
    print(f"wrote {len(sizes)} files, {total / 1e6:.1f} MB; largest: "
          + ", ".join(f"{k} {v / 1e6:.1f} MB" for k, v in biggest))
    print(f"cards: {len(index):,}; with operations twins: {len(twins_now):,}; "
          f"no twins (missing or flagged axis): {len(no_twins):,}; with tested context line: {len(fate):,}")
    print("twin checks:", json.dumps(checks))


if __name__ == "__main__":
    main()
