"""Device makers: FDA recalls set against products on the market, benchmarked against peers.

    python export/export_devices.py

Exposure  510(k) clearances plus original PMA approvals in the ten prior years
          (product lines). Recalls counted against it are events whose product
          code needs a clearance ("covered" events), so both sides cover the
          same products. Every card says what share of its recalls is covered.
Peers     The 10 established makers (20+ product lines) closest on specialty
          mix (share of product lines by FDA review panel) and size (log product
          lines, weight 0.5). Never on recalls. Recalls grow faster than product
          lines (log-log slope about 1.8), so size belongs in the match.
Benchmark A maker's covered recalls per 100 product lines over three years
          against its peers' pooled rate (their recalls over their product
          lines). A median is not used: most established makers have no recalls
          in a given three years, so the median is often zero.
Direction The ratio to peers in the latest three years against the three before.
          Test on the log rate ratio with the peers' own counts in the variance
          (1/o1 + 1/o2 + 1/P1 + 1/P2), repeated with the largest peer left out.
          A maker is called worse or better only if both runs give p < 0.05 in
          the same direction. Changes do not persist from one window to the next
          (checked here), so direction describes the past and is never a forecast.
Clearance holder check  The share of a maker's recalled products citing a
          510(k) that was cleared under a name matched to the same maker. Below
          50% its product lines are likely undercounted, so no ratio is shown.

Window ratios are sums of the same fields the Ossie metrics in
metrics/devices.ossie.yaml are defined over; payments are read from maker_metrics.

Writes site/data/devices/{makers,insights}.json.
"""
import collections
import datetime
import json
import math
import os
import pathlib
import re

import duckdb
import numpy as np
from scipy.stats import norm, pearsonr

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data" / "devices"
K, SIZE_WEIGHT, ESTABLISHED = 10, 0.5, 20
MIN_EVENTS_CARD = 10          # recall events in the last ten years for a maker to get a card
MIN_EVENTS_DIRECTION = 10     # covered events across the two windows for a direction test
MIN_EXPECTED = 3              # expected events in a window before a ratio is shown
MIN_HOLDER_SHARE = 0.5        # clearance holder check, below which no ratio is shown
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


# Has a maker's recall rate moved against its peers' rate? Recall counts are small, so the peers' own
# uncertainty is included. Treating their rate as exact would find changes that aren't there.
def change_test(o1, x1, P1, X1, o2, x2, P2, X2):
    """Two-sided p for a change in the log ratio of a maker's rate to its peers' rate."""
    if min(x1, x2, X1, X2) <= 0:
        return None, None
    lr = lambda o, x, P, X: math.log(((o + 0.5) / x) / ((P + 0.5) / X))
    d = lr(o2, x2, P2, X2) - lr(o1, x1, P1, X1)
    se = math.sqrt(1 / (o1 + 0.5) + 1 / (o2 + 0.5) + 1 / (P1 + 0.5) + 1 / (P2 + 0.5))
    return d, float(2 * norm.sf(abs(d) / se))


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    q = lambda s: con.sql(s).fetchall()
    last_year = q("select max(year) from fct_maker_year")[0][0]
    late = (last_year - 2, last_year)
    early = (last_year - 5, last_year - 3)
    prior = (last_year - 8, last_year - 6)
    since = last_year - 9
    years = list(range(CLASS_FROM, last_year + 1))

    # ---- panel-level counts for every company (recalling or not)
    py = q(f"""select parent, panel, year, exposure_10y, events_premarket
               from int_maker_panel_year where year between {CLASS_FROM - 2} and {last_year}
               order by parent, panel, year""")
    panels = sorted({r[1] for r in py if r[1] != "unknown"})
    pidx = {p: i for i, p in enumerate(panels)}
    expo = collections.defaultdict(float)          # (parent, year) -> exposure (known panels)
    evs = collections.defaultdict(float)           # (parent, year) -> covered events (known panels)
    mix = collections.defaultdict(lambda: np.zeros(len(panels)))   # parent -> exposure by panel, latest year
    panel_year = collections.defaultdict(lambda: [0.0, 0.0])       # (panel, year) -> [events, exposure], established
    for parent, panel, year, x, e in py:
        if panel == "unknown":
            continue
        expo[(parent, year)] += x
        evs[(parent, year)] += e
        if year == last_year:
            mix[parent][pidx[panel]] += x
    established = {p for p, v in mix.items() if v.sum() >= ESTABLISHED}
    for parent, panel, year, x, e in py:
        if panel != "unknown" and expo[(parent, year)] >= ESTABLISHED:
            panel_year[(panel, year)][0] += e
            panel_year[(panel, year)][1] += x

    def win(parent, lo, hi):
        return (sum(evs[(parent, y)] for y in range(lo, hi + 1)), sum(expo[(parent, y)] for y in range(lo, hi + 1)))

    def rate(parent, lo, hi):
        o, x = win(parent, lo, hi)
        return 100 * o / x if x > 0 else np.nan

    # ---- peers on specialty mix and size, among established makers
    # Match makers on what they sell and how much of it, never on recalls. Matching on recalls would
    # make every maker look normal.
    pool = sorted(established)
    S = np.array([mix[p] / mix[p].sum() for p in pool])
    L = np.log([mix[p].sum() for p in pool])
    D = np.abs(S[:, None, :] - S[None, :, :]).sum(-1) + SIZE_WEIGHT * np.abs(L[:, None] - L[None, :])
    np.fill_diagonal(D, np.inf)
    peers = {p: [pool[j] for j in np.argsort(D[i], kind="stable")[:K]] for i, p in enumerate(pool)}

    def peer_win(group, lo, hi):
        return (sum(win(g, lo, hi)[0] for g in group), sum(win(g, lo, hi)[1] for g in group))

    def peer_rate(p, lo, hi):
        o, x = peer_win(peers[p], lo, hi)
        return 100 * o / x if x > 0 else np.nan

    # ---- checks
    # Does the peer rate predict recalls better than one flat rate for everyone, and does a change in
    # one period carry into the next? The answers decide what the page may say: direction is described,
    # never forecast.
    checks = {}
    for lo, hi in [prior, early, late]:
        names = [p for p in pool if win(p, lo, hi)[1] > 0]
        O = np.array([win(p, lo, hi)[0] for p in names]); X = np.array([win(p, lo, hi)[1] for p in names])
        flat = X * O.sum() / X.sum()
        Ep = np.array([X[i] * peer_rate(p, lo, hi) / 100 for i, p in enumerate(names)])
        Ep = Ep * O.sum() / Ep.sum()
        checks[f"{lo}-{hi}"] = {"makers": len(names), "events": int(O.sum()),
                                "deviance_flat_rate": r4(deviance(O, flat)), "deviance_peer": r4(deviance(O, Ep))}

    def ratio(p, lo, hi):
        o, x = win(p, lo, hi)
        e = x * peer_rate(p, lo, hi) / 100
        return (o + 0.5) / e if e >= MIN_EXPECTED else np.nan
    R = np.array([[ratio(p, *w) for w in (prior, early, late)] for p in pool])
    ok = np.isfinite(R).all(axis=1)
    lr = np.log(R[ok])
    checks["persistence"] = {"makers": int(ok.sum()),
                             "level_r_prior": r4(pearsonr(lr[:, 0], lr[:, 1])[0]),
                             "level_r_latest": r4(pearsonr(lr[:, 1], lr[:, 2])[0]),
                             "change_r": r4(pearsonr(lr[:, 1] - lr[:, 0], lr[:, 2] - lr[:, 1])[0])}
    checks["size_slope"] = r4(np.polyfit(np.log([mix[p].sum() for p in pool]),
                                         np.log([win(p, since, last_year)[0] + 0.5 for p in pool]), 1)[0])

    # ---- clearance holder check: recalled products citing a 510(k) cleared under the same parent
    # A maker whose approvals sit under names we failed to match would look small and recall-prone. This
    # measures that risk, so the ratio can be withheld.
    holder = {r[0]: (r[1], r[2]) for r in q(f"""
        select f.parent, count(*) as n, count(*) filter (where g.parent = f.parent) as same
        from stg_device_recall r
        join int_device_firm_parent f on f.source = 'recall' and f.firm_name = r.recalling_firm
        join stg_device_510k k on k.k_number = r.first_k_number
        join int_device_firm_parent g on g.source = '510k' and g.firm_name = k.applicant
        where year(r.initiated_date) between {since} and {last_year}
        group by 1 order by 1""")}

    # ---- maker-year facts (the fields the Ossie metrics are defined over) and payments from maker_metrics
    FY = {}
    for r in q(f"""select parent, year, events, class1_events, class_known_events, events_premarket,
                          followable_2y, terminated_2y
                   from fct_maker_year where year between {CLASS_FROM} and {last_year} order by parent, year"""):
        FY[(r[0], r[1])] = dict(zip(["events", "class1", "known", "covered", "followable", "terminated"], r[2:]))
    pay = collections.defaultdict(dict)
    for parent, year, g, rs in q(f"""select parent, year, general_payments_total, research_payments_total
                                     from maker_metrics where year between {CLASS_FROM} and {last_year}
                                       and general_payments_total is not null order by parent, year"""):
        pay[parent][str(year)] = {"general": r4(g), "research": r4(rs)}

    def fsum(p, field, lo, hi):
        return sum(FY.get((p, y), {}).get(field, 0) or 0 for y in range(lo, hi + 1))

    ev = q(f"""select parent, res_event_number, initiated_date, initiated_year, recall_class, root_cause, review_panel,
                      device_name, recall_status, recalling_firm
               from fct_maker_recall_event
               where date_valid and initiated_year between {CLASS_FROM} and {last_year}
               order by parent, initiated_date, res_event_number""")
    by_parent = collections.defaultdict(list)
    for r in ev:
        by_parent[r[0]].append(r)
    counts = collections.Counter(r[0] for r in ev if r[3] >= since)
    cards = sorted(p for p, n in counts.items() if n >= MIN_EVENTS_CARD and p != "Firm not named")
    slugs = {p: slug(p) for p in cards}
    seed = {r[0]: r for r in q("select parent, any_value(basis), any_value(status), any_value(source) from manufacturer_parents group by parent order by parent")}
    spellings = collections.defaultdict(collections.Counter)
    for r in ev:
        spellings[r[0]][r[9]] += 1
    payer_names = collections.defaultdict(set)
    for parent, name in q("""select distinct f.parent, e.entity_name from stg_open_payments_entity e
                             join int_device_firm_parent f on f.source = 'open_payments' and f.firm_name = e.entity_name
                             join stg_open_payments_entity_year y on y.entity_id = e.entity_id
                             where e.name_slot = 'name_0' order by 1, 2"""):
        payer_names[parent].add(name)

    # reference values for all established makers, same definitions
    est = sorted(established & {p for p, _ in FY})
    share_by_year = {y: sum(FY.get((p, y), {}).get("class1", 0) for p in est) /
                     max(1, sum(FY.get((p, y), {}).get("known", 0) for p in est)) for y in years}
    ref_closed = sum(fsum(p, "terminated", since, last_year) for p in est) / max(1, sum(fsum(p, "followable", since, last_year) for p in est))
    ref_ev = [r for r in ev if r[3] >= since and r[0] in established]
    cause_all = collections.Counter(r[5] for r in ref_ev)

    # Build one card per maker. A ratio needs enough expected recalls, and a direction must hold up
    # without the largest peer. Otherwise the card makes no claim about direction.
    makers, direction_rows = {}, []
    for p in cards:
        rows = by_parent[p]
        recent = [r for r in rows if r[3] >= since]
        card = {"name": p, "slug": slugs[p], "years": years,
                "events": [int(FY.get((p, y), {}).get("events", 0)) for y in years],
                "class1": [int(FY.get((p, y), {}).get("class1", 0)) for y in years],
                "seed": {"basis": seed[p][1], "status": seed[p][2], "source": seed[p][3]} if p in seed else None,
                "spellings": [n for n, _ in sorted(spellings[p].items(), key=lambda t: (-t[1], t[0]))[:6]],
                "n_spellings": len(spellings[p]),
                "payers": sorted(payer_names.get(p, []))[:8], "n_payers": len(payer_names.get(p, []))}
        card["recent_n"] = len(recent)
        known = fsum(p, "known", since, last_year)
        card["class1_n"] = int(fsum(p, "class1", since, last_year))
        card["class1_share"] = r4(card["class1_n"] / known) if known else None
        card["class1_share_expected"] = r4(sum(FY.get((p, y), {}).get("known", 0) * share_by_year[y] for y in range(since, last_year + 1)) / known) if known else None
        fol = fsum(p, "followable", since, last_year)
        card["closed_2y"] = r4(fsum(p, "terminated", since, last_year) / fol) if fol else None
        card["closed_2y_n"] = int(fol)
        card["closed_2y_all"] = r4(ref_closed)
        card["open_old"] = int(fol - fsum(p, "terminated", since, last_year))
        causes = collections.Counter(r[5] for r in recent)
        card["causes"] = [{"cause": c, "share": r4(n / len(recent)), "all": r4(cause_all[c] / len(ref_ev))}
                          for c, n in sorted(causes.items(), key=lambda t: (-t[1], t[0]))[:4]]
        card["class1_events"] = [{"date": str(r[2]), "device": r[7], "cause": r[5], "status": r[8], "id": r[1]}
                                 for r in sorted((r for r in rows if r[4] == 1), key=lambda r: (r[2], r[1]), reverse=True)[:6]]
        card["payments"] = pay.get(p, {})
        hn, hs = holder.get(p, (0, 0))
        card["holder"] = {"n": int(hn), "share": r4(hs / hn) if hn else None}
        holder_ok = not (hn >= 20 and hs / hn < MIN_HOLDER_SHARE)
        if p in established:
            m = mix[p]
            order = np.argsort(-m, kind="stable")
            card["mix"] = [{"panel": PANEL_NAMES.get(panels[i], panels[i]), "share": r4(m[i] / m.sum())} for i in order[:4] if m[i] > 0]
            card["product_lines"] = int(m.sum())
            card["rolling"] = [{"year": y, "rate": r4(rate(p, y - 2, y)), "peer": r4(peer_rate(p, y - 2, y))}
                               for y in range(CLASS_FROM + 2, last_year + 1)]
            o1, x1 = win(p, *early); o2, x2 = win(p, *late)
            P1, X1 = peer_win(peers[p], *early); P2, X2 = peer_win(peers[p], *late)
            e1 = x1 * P1 / X1 if X1 else 0; e2 = x2 * P2 / X2 if X2 else 0
            b = {"early": list(early), "late": list(late), "o1": int(o1), "o2": int(o2), "e1": r4(e1), "e2": r4(e2),
                 "rate": r4(rate(p, *late)), "peer_rate": r4(peer_rate(p, *late)),
                 "all_late": int(fsum(p, "events", *late)), "all_early": int(fsum(p, "events", *early)),
                 "holder_ok": holder_ok}
            b["ratio"] = r4(o2 / e2) if e2 >= MIN_EXPECTED and holder_ok else None
            b["ratio_early"] = r4(o1 / e1) if e1 >= MIN_EXPECTED and holder_ok else None
            b["direction"] = None
            if b["ratio"] is not None and b["ratio_early"] is not None and o1 + o2 >= MIN_EVENTS_DIRECTION:
                d, pv = change_test(o1, x1, P1, X1, o2, x2, P2, X2)
                biggest = max(peers[p], key=lambda g: (win(g, *late)[1], g))
                rest = [g for g in peers[p] if g != biggest]
                d2, pv2 = change_test(o1, x1, *peer_win(rest, *early), o2, x2, *peer_win(rest, *late))
                b.update({"p": r4(pv), "p_without_largest": r4(pv2), "largest_peer": biggest})
                robust = pv < ALPHA and pv2 < ALPHA and np.sign(d) == np.sign(d2)
                b["direction"] = ("worse" if d > 0 else "better") if robust else "no clear change"
                direction_rows.append((p, b, pv < ALPHA))
            card["bench"] = b
            card["peers"] = [{"name": g, "slug": slugs.get(g), "lines": int(mix[g].sum()), "rate": r4(rate(g, *late)),
                              "top_panel": PANEL_NAMES.get(panels[int(np.argmax(mix[g]))], "")} for g in peers[p]]
        makers[slugs[p]] = card

    # ---- landing insights
    ind = q(f"""select initiated_year, count(*), count(*) filter (where recall_class = 1)
                from fct_maker_recall_event where date_valid and initiated_year between {CLASS_FROM} and {last_year}
                group by 1 order by 1""")
    panel_from = prior
    panel_change = []
    for panel in panels:
        a = [sum(panel_year[(panel, y)][i] for y in range(panel_from[0], panel_from[1] + 1)) for i in (0, 1)]
        b = [sum(panel_year[(panel, y)][i] for y in range(late[0], late[1] + 1)) for i in (0, 1)]
        if a[1] > 0 and b[1] > 0 and a[0] >= 20 and b[0] > a[0]:   # more events, not only fewer product lines
            panel_change.append({"panel": PANEL_NAMES.get(panel, panel), "events_from": int(a[0]), "events_to": int(b[0]),
                                 "rate_from": r4(100 * a[0] / a[1]), "rate_to": r4(100 * b[0] / b[1]),
                                 "change": r4((b[0] / b[1]) / (a[0] / a[1]) - 1)})
    panel_change = sorted([d for d in panel_change if d["change"] > 0], key=lambda d: (-d["change"], d["panel"]))
    key = lambda t: (t[1]["ratio"] / t[1]["ratio_early"], t[0])
    worse = sorted([(p, b) for p, b, _ in direction_rows if b["direction"] == "worse"], key=key, reverse=True)
    better = sorted([(p, b) for p, b, _ in direction_rows if b["direction"] == "better"], key=key)
    brief = lambda p, b: {"name": p, "slug": slugs[p], "ratio_early": b["ratio_early"], "ratio": b["ratio"],
                          "o1": b["o1"], "o2": b["o2"], "all_early": b["all_early"], "all_late": b["all_late"]}
    c1_recent = collections.Counter(r[0] for r in ev if r[4] == 1 and late[0] <= r[3] <= late[1])
    c1_lead = sorted(c1_recent.items(), key=lambda t: (-t[1], t[0]))[:8]
    ins = {
        "last_year": last_year, "early": list(early), "late": list(late), "panel_from": list(panel_from),
        "industry": [{"year": y, "events": n, "class1": c} for y, n, c in ind],
        "panels": panel_change,
        "worse": [brief(p, b) for p, b in worse], "better": [brief(p, b) for p, b in better],
        "tested": len(direction_rows), "significant_single": sum(1 for *_, s in direction_rows if s), "alpha": ALPHA,
        "class1_leaders": [{"name": p, "slug": slugs.get(p), "n": n,
                            "events": sum(1 for r in by_parent[p] if late[0] <= r[3] <= late[1])} for p, n in c1_lead],
        "index": sorted([{"name": c["name"], "slug": c["slug"], "events": c["recent_n"],
                          "ratio": c.get("bench", {}).get("ratio"), "direction": c.get("bench", {}).get("direction"),
                          "class1": c["class1_n"]} for c in makers.values()], key=lambda d: (-d["events"], d["name"])),
        "makers": len(makers), "established": len(established), "checks": checks,
        "events_total": q("select count(*) from fct_maker_recall_event")[0][0],
        "holder_suppressed": sorted(c["name"] for c in makers.values() if c.get("bench") and not c["bench"]["holder_ok"]),
        "seed_from_memory": sum(1 for c in makers.values() if c["seed"] and c["seed"]["status"] == "from memory"),
    }
    con.close()
    sizes = {"makers.json": write(OUT / "makers.json", makers),
             "insights.json": write(OUT / "insights.json", {**ins, "built": datetime.date.today().isoformat(),
                                                             "method": {"k": K, "size_weight": SIZE_WEIGHT,
                                                                        "established": ESTABLISHED, "min_expected": MIN_EXPECTED,
                                                                        "min_events_card": MIN_EVENTS_CARD,
                                                                        "min_holder_share": MIN_HOLDER_SHARE}})}
    print(f"devices: {len(makers)} maker cards, {len(established)} established makers, "
          f"{sum(sizes.values()) / 1e6:.1f} MB; tested {len(direction_rows)}, single-test significant {ins['significant_single']}, "
          f"robust worse {len(worse)}, better {len(better)}; no ratio for {ins['holder_suppressed']}; checks {json.dumps(checks)}")


if __name__ == "__main__":
    main()
