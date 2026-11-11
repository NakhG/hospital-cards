"""Device makers: FDA recalls set against products on the market, benchmarked against peers.

    python export/export_devices.py

Exposure  510(k) clearances plus original PMA approvals in the ten prior years
          (product lines). Recalls counted against it are events whose product
          code needs a clearance, so both sides cover the same products.
Peers     The 10 established makers (20+ product lines) closest on specialty
          mix (share of product lines by FDA review panel) and size (log product
          lines, weight 0.5). Never on recalls. Recalls grow faster than product
          lines (log-log slope about 1.7), so size belongs in the match.
Benchmark A maker's recall rate per 100 product lines over three years against
          its peers' pooled rate (their recalls over their product lines) over
          the same years. A median is not used: most established makers have no
          recalls in a given three years, so the median is often zero.
Direction The ratio to peers in the latest three years against the three before.
          A conditional binomial test on the two windows' counts, given the
          expected counts from the peers' rates; "no clear change" unless p < 0.05.
          Changes do not persist from one window to the next (checked here), so
          direction describes the past and is never a forecast.

Writes site/data/devices/{makers,insights}.json.
"""
import collections
import datetime
import json
import os
import pathlib
import re

import duckdb
import numpy as np
from scipy.stats import binomtest, pearsonr, spearmanr

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data" / "devices"
K, SIZE_WEIGHT, ESTABLISHED = 10, 0.5, 20
MIN_EVENTS_CARD = 10          # recall events since 2016 for a maker to get a card
MIN_EVENTS_DIRECTION = 10     # events across the two windows for a direction test
MIN_EXPECTED = 3              # expected events in a window before a ratio is shown
ALPHA = 0.05
CLASS_FROM = 2013             # recall class is published from here on
PANEL_NAMES = {
    "AN": "Anesthesiology", "CH": "Clinical chemistry", "CV": "Cardiovascular", "DE": "Dental",
    "EN": "Ear, nose and throat", "GU": "Gastroenterology and urology", "HE": "Hematology",
    "HO": "General hospital", "IM": "Immunology", "MI": "Microbiology", "NE": "Neurology",
    "OB": "Obstetrics and gynecology", "OP": "Ophthalmic", "OR": "Orthopedic", "PA": "Pathology",
    "PM": "Physical medicine", "RA": "Radiology", "SU": "General and plastic surgery",
    "TX": "Clinical toxicology", "MG": "Medical genetics", "unknown": "Unknown"}


def r4(v):
    if v is None:
        return None
    v = float(v)
    return float(f"{v:.4g}") if np.isfinite(v) else None


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False,
                               default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("&", "and").replace("+", "and")).strip("-")


def deviance(o, e):
    e = np.maximum(e, 1e-9)
    return float(2 * np.sum(np.where(o > 0, o * np.log(np.maximum(o, 1e-9) / e), 0) - (o - e)))


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    q = lambda s: con.sql(s).fetchall()
    last_year = q("select max(year) from fct_maker_year")[0][0]
    late = (last_year - 2, last_year)
    early = (last_year - 5, last_year - 3)
    years = list(range(CLASS_FROM, last_year + 1))

    # ---- panel-level counts for every company (recalling or not)
    py = q(f"""select parent, panel, year, exposure_10y, events_premarket, class1_premarket
               from int_maker_panel_year where year between {CLASS_FROM - 2} and {last_year}""")
    panels = sorted({r[1] for r in py if r[1] != "unknown"})
    pidx = {p: i for i, p in enumerate(panels)}
    expo = collections.defaultdict(float)          # (parent, year) -> exposure (known panels)
    evs = collections.defaultdict(float)           # (parent, year) -> premarket events (known panels)
    mix = collections.defaultdict(lambda: np.zeros(len(panels)))   # parent -> exposure by panel, latest year
    panel_year = collections.defaultdict(lambda: [0.0, 0.0])       # (panel, year) -> [events, exposure], established only
    for parent, panel, year, x, e, c1 in py:
        if panel == "unknown":
            continue
        expo[(parent, year)] += x
        evs[(parent, year)] += e
        if year == last_year:
            mix[parent][pidx[panel]] += x
    established = {p for p, v in mix.items() if v.sum() >= ESTABLISHED}
    for parent, panel, year, x, e, c1 in py:
        if panel != "unknown" and expo[(parent, year)] >= ESTABLISHED:
            panel_year[(panel, year)][0] += e
            panel_year[(panel, year)][1] += x

    def win(parent, lo, hi):
        return (sum(evs[(parent, y)] for y in range(lo, hi + 1)), sum(expo[(parent, y)] for y in range(lo, hi + 1)))

    def rate(parent, lo, hi):
        o, x = win(parent, lo, hi)
        return 100 * o / x if x > 0 else np.nan

    # ---- peers on specialty mix and size, among established makers
    pool = sorted(established)
    S = np.array([mix[p] / mix[p].sum() for p in pool])
    L = np.log([mix[p].sum() for p in pool])
    D = np.abs(S[:, None, :] - S[None, :, :]).sum(-1) + SIZE_WEIGHT * np.abs(L[:, None] - L[None, :])
    np.fill_diagonal(D, np.inf)
    peers = {p: [pool[j] for j in np.argsort(D[i], kind="stable")[:K]] for i, p in enumerate(pool)}

    def peer_rate(p, lo, hi):
        # pooled: many established peers never recall in a window, so a median is often zero
        o = sum(win(q_, lo, hi)[0] for q_ in peers[p])
        x = sum(win(q_, lo, hi)[1] for q_ in peers[p])
        return 100 * o / x if x > 0 else np.nan

    # ---- checks: does the peer benchmark beat a flat rate per product line?
    checks = {}
    for lo, hi in [(last_year - 8, last_year - 6), early, late]:
        names = [p for p in pool if win(p, lo, hi)[1] > 0]
        O = np.array([win(p, lo, hi)[0] for p in names]); X = np.array([win(p, lo, hi)[1] for p in names])
        flat = X * O.sum() / X.sum()
        Ep = np.array([X[i] * peer_rate(p, lo, hi) / 100 for i, p in enumerate(names)])
        Ep = Ep * O.sum() / Ep.sum()
        checks[f"{lo}-{hi}"] = {"makers": len(names), "events": int(O.sum()),
                                "deviance_flat_rate": r4(deviance(O, flat)), "deviance_peer": r4(deviance(O, Ep))}
    # persistence of the ratio to peers, and of its change
    def ratio(p, lo, hi):
        o, x = win(p, lo, hi)
        e = x * peer_rate(p, lo, hi) / 100
        return (o + 0.5) / e if e >= MIN_EXPECTED else np.nan
    w3 = [(last_year - 8, last_year - 6), early, late]
    R = np.array([[ratio(p, *w) for w in w3] for p in pool])
    ok = np.isfinite(R).all(axis=1)
    lr = np.log(R[ok])
    checks["persistence"] = {"makers": int(ok.sum()),
                             "level_r_prior": r4(pearsonr(lr[:, 0], lr[:, 1])[0]),
                             "level_r_latest": r4(pearsonr(lr[:, 1], lr[:, 2])[0]),
                             "change_r": r4(pearsonr(lr[:, 1] - lr[:, 0], lr[:, 2] - lr[:, 1])[0])}
    x_all = np.log([mix[p].sum() for p in pool])
    y_all = np.log([win(p, last_year - 9, last_year)[0] + 0.5 for p in pool])
    checks["size_slope"] = r4(np.polyfit(x_all, y_all, 1)[0])

    # ---- maker-year facts and events
    fy = q(f"""select f.parent, f.year, f.events, f.class1_events, f.class_known_events, f.events_premarket,
                      f.followable_2y, f.terminated_2y, f.general_payments, f.research_payments, f.payment_entities,
                      f.seed_status, f.parent_source
               from fct_maker_year f where f.year between {CLASS_FROM} and {last_year}""")
    FY = {(r[0], r[1]): r for r in fy}
    ev = q(f"""select parent, res_event_number, initiated_date, initiated_year, recall_class, root_cause, review_panel,
                      device_name, is_terminated, days_to_termination, recall_status, recalling_firm, is_implant
               from fct_maker_recall_event where date_valid and initiated_year between {CLASS_FROM} and {last_year}""")
    by_parent = collections.defaultdict(list)
    for r in ev:
        by_parent[r[0]].append(r)
    since = last_year - 9
    counts = collections.Counter(r[0] for r in ev if r[3] >= since)
    cards = sorted(p for p, n in counts.items() if n >= MIN_EVENTS_CARD and p != "Firm not named")
    slugs = {p: slug(p) for p in cards}
    seed = {r[0]: r for r in q("select parent, basis, status from manufacturer_parents")}
    spellings = collections.defaultdict(collections.Counter)
    for r in ev:
        spellings[r[0]][r[11]] += 1
    payer_names = collections.defaultdict(set)
    for parent, name in q("""select distinct f.parent, e.entity_name from stg_open_payments_entity e
                             join int_device_firm_parent f on f.source = 'open_payments' and f.firm_name = e.entity_name
                             join stg_open_payments_entity_year y on y.entity_id = e.entity_id
                             where e.name_slot = 'name_0'"""):
        payer_names[parent].add(name)

    # all-maker reference shares (established makers, latest ten years)
    ref_ev = [r for r in ev if r[3] >= since and r[0] in established]
    cause_all = collections.Counter(r[5] for r in ref_ev)
    c1_all = [sum(1 for r in ref_ev if r[3] == y and r[4] == 1) / max(1, sum(1 for r in ref_ev if r[3] == y and r[4])) for y in years]

    def closed_share(rows):
        rows = [r for r in rows if r[3] <= last_year - 2]
        return (sum(1 for r in rows if r[8] and r[9] is not None and r[9] <= 730) / len(rows)) if rows else None, len(rows)

    makers = {}
    direction_rows = []
    for p in cards:
        rows = by_parent[p]
        recent = [r for r in rows if r[3] >= since]
        card = {"name": p, "slug": slugs[p], "years": years,
                "events": [int(FY.get((p, y), [0] * 13)[2] or 0) for y in years],
                "class1": [int(FY.get((p, y), [0] * 13)[3] or 0) for y in years],
                "seed": {"basis": seed[p][1], "status": seed[p][2]} if p in seed else None,
                "spellings": [n for n, _ in spellings[p].most_common(6)], "n_spellings": len(spellings[p]),
                "payers": sorted(payer_names.get(p, []))[:8], "n_payers": len(payer_names.get(p, []))}
        # severity
        known = [r for r in recent if r[4]]
        c1 = sum(1 for r in known if r[4] == 1)
        card["class1_share"] = r4(c1 / len(known)) if known else None
        card["class1_n"] = c1
        card["recent_n"] = len(recent)
        exp_share = np.mean([c1_all[years.index(r[3])] for r in known]) if known else None
        card["class1_share_expected"] = r4(exp_share)     # all established makers, same years as this maker's recalls
        cs, cn = closed_share(recent)
        card["closed_2y"], card["closed_2y_n"] = r4(cs), cn
        card["open_old"] = sum(1 for r in recent if not r[8] and r[3] <= last_year - 2)
        causes = collections.Counter(r[5] for r in recent)
        card["causes"] = [{"cause": c, "share": r4(n / len(recent)), "all": r4(cause_all[c] / len(ref_ev))}
                          for c, n in causes.most_common(4)]
        pan = collections.Counter(r[6] for r in recent)
        card["recall_panels"] = [{"panel": PANEL_NAMES.get(k, k), "n": n} for k, n in pan.most_common(4)]
        card["class1_events"] = [{"date": str(r[2]), "device": r[7], "cause": r[5], "status": r[10],
                                  "id": r[1]} for r in sorted((r for r in rows if r[4] == 1), key=lambda r: (r[2], r[1]), reverse=True)[:6]]
        # payments
        card["payments"] = {str(y): {"general": r4(FY[(p, y)][8]), "research": r4(FY[(p, y)][9])}
                            for y in years if (p, y) in FY and FY[(p, y)][8] is not None}
        # benchmark
        if p in established:
            m = mix[p]
            order = np.argsort(-m, kind="stable")
            card["mix"] = [{"panel": PANEL_NAMES.get(panels[i], panels[i]), "share": r4(m[i] / m.sum())} for i in order[:4] if m[i] > 0]
            card["product_lines"] = int(m.sum())
            roll = []
            for y in range(CLASS_FROM + 2, last_year + 1):
                roll.append({"year": y, "rate": r4(rate(p, y - 2, y)), "peer": r4(peer_rate(p, y - 2, y))})
            card["rolling"] = roll
            o1, x1 = win(p, *early); o2, x2 = win(p, *late)
            e1 = x1 * peer_rate(p, *early) / 100; e2 = x2 * peer_rate(p, *late) / 100
            b = {"early": list(early), "late": list(late), "o1": int(o1), "o2": int(o2), "e1": r4(e1), "e2": r4(e2),
                 "x2": r4(x2), "rate": r4(rate(p, *late)), "peer_rate": r4(peer_rate(p, *late))}
            b["ratio"] = r4(o2 / e2) if e2 >= MIN_EXPECTED else None
            b["ratio_early"] = r4(o1 / e1) if e1 >= MIN_EXPECTED else None
            if e1 > 0 and e2 > 0 and o1 + o2 >= MIN_EVENTS_DIRECTION and b["ratio"] is not None and b["ratio_early"] is not None:
                pv = binomtest(int(o2), int(o1 + o2), e2 / (e1 + e2)).pvalue
                b["p"] = r4(pv)
                b["direction"] = ("worse" if o2 / e2 > o1 / e1 else "better") if pv < ALPHA else "no clear change"
                direction_rows.append((p, b))
            else:
                b["direction"] = None
            card["bench"] = b
            card["peers"] = [{"name": q_, "slug": slugs.get(q_), "lines": int(mix[q_].sum()),
                              "rate": r4(rate(q_, *late)),
                              "top_panel": PANEL_NAMES.get(panels[int(np.argmax(mix[q_]))], "")} for q_ in peers[p]]
        makers[slugs[p]] = card

    # ---- landing insights
    ind = q(f"""select initiated_year, count(*), count(*) filter (where recall_class = 1)
                from fct_maker_recall_event where date_valid and initiated_year between {CLASS_FROM} and {last_year}
                group by 1 order by 1""")
    panel_change = []
    for panel in panels:
        a = [sum(panel_year[(panel, y)][i] for y in range(early[0] - 3, early[1] - 2)) for i in (0, 1)]
        b = [sum(panel_year[(panel, y)][i] for y in range(late[0], late[1] + 1)) for i in (0, 1)]
        if a[1] > 0 and b[1] > 0 and a[0] + b[0] >= 40:
            panel_change.append({"panel": PANEL_NAMES.get(panel, panel), "events_from": int(a[0]), "events_to": int(b[0]),
                                 "rate_from": r4(100 * a[0] / a[1]), "rate_to": r4(100 * b[0] / b[1]),
                                 "change": r4((b[0] / b[1]) / (a[0] / a[1]) - 1) if a[0] > 0 else None})
    panel_change.sort(key=lambda d: -(d["change"] or 0))
    worse = sorted([(p, b) for p, b in direction_rows if b["direction"] == "worse"], key=lambda t: -(t[1]["ratio"] / t[1]["ratio_early"]))
    better = sorted([(p, b) for p, b in direction_rows if b["direction"] == "better"], key=lambda t: t[1]["ratio"] / t[1]["ratio_early"])
    brief = lambda p, b: {"name": p, "slug": slugs[p], "ratio_early": b["ratio_early"], "ratio": b["ratio"],
                          "o1": b["o1"], "o2": b["o2"], "p": b["p"]}
    c1_recent = collections.Counter(r[0] for r in ev if r[4] == 1 and late[0] <= r[3] <= late[1])
    above = sorted([(p, makers[slugs[p]]["bench"]) for p in cards if makers[slugs[p]].get("bench", {}).get("ratio")],
                   key=lambda t: -t[1]["ratio"])
    ins = {
        "last_year": last_year, "early": list(early), "late": list(late), "panel_from": [early[0] - 3, early[1] - 3],
        "industry": [{"year": y, "events": n, "class1": c} for y, n, c in ind],
        "panels": panel_change,
        "worse": [brief(p, b) for p, b in worse], "better": [brief(p, b) for p, b in better],
        "tested": len(direction_rows), "alpha": ALPHA,
        "class1_leaders": [{"name": p, "slug": slugs.get(p), "n": n,
                            "events": sum(1 for r in by_parent[p] if late[0] <= r[3] <= late[1])} for p, n in c1_recent.most_common(8)],
        "above_peers": [{"name": p, "slug": slugs[p], "ratio": b["ratio"], "o2": b["o2"], "e2": b["e2"]} for p, b in above[:8]],
        "index": sorted([{"name": c["name"], "slug": c["slug"], "events": c["recent_n"],
                          "ratio": c.get("bench", {}).get("ratio"), "direction": c.get("bench", {}).get("direction"),
                          "class1": c["class1_n"]} for c in makers.values()], key=lambda d: -d["events"]),
        "makers": len(makers), "established": len(established), "checks": checks,
        "events_total": q("select count(*) from fct_maker_recall_event")[0][0],
        "seed_from_memory": sum(1 for c in makers.values() if c["seed"] and c["seed"]["status"] == "from memory"),
    }
    con.close()
    sizes = {"makers.json": write(OUT / "makers.json", makers),
             "insights.json": write(OUT / "insights.json", {**ins, "built": datetime.date.today().isoformat(),
                                                             "method": {"k": K, "size_weight": SIZE_WEIGHT,
                                                                        "established": ESTABLISHED, "min_expected": MIN_EXPECTED,
                                                                        "min_events_card": MIN_EVENTS_CARD}})}
    print(f"devices: {len(makers)} maker cards, {len(established)} established makers, "
          f"{sum(sizes.values()) / 1e6:.1f} MB; tested {len(direction_rows)}, worse {len(worse)}, better {len(better)}; "
          f"checks {json.dumps(checks)}")


if __name__ == "__main__":
    main()
