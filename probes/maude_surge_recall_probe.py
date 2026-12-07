"""T26: is a surge in serious device adverse-event reports followed by a class I recall of that device type?

    HC_DATA_DIR=<data folder> python -I probes/maude_surge_recall_probe.py

Reports: stg_maude_monthly_counts (death or injury, by product code and month received).
Recalls: int_device_recall_code_month (class I events by product code and start month).
Rules fixed in THESIS_LOG.md T26.
"""
import collections
import os
import pathlib

import duckdb
import numpy as np

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
rng = np.random.default_rng(26)


def mi(d): return d.year * 12 + d.month - 1
def mname(i): return f"{i // 12}-{i % 12 + 1:02d}"


def build(kind="serious", mult=3.0, floor=10, max_bulk=None):
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    cnt = collections.defaultdict(dict)
    for code, m, n in con.execute("select product_code, report_month, reports from stg_maude_monthly_counts where kind = ?",
                                  [kind]).fetchall():
        cnt[code][mi(m)] = n
    rec = collections.defaultdict(list)
    parent = {}
    for code, m, d, par, ev in con.execute("""select product_code, initiated_month, initiated_date, parent, res_event_number
                                              from int_device_recall_code_month where recall_class = 1""").fetchall():
        rec[code].append((mi(m), d, par, ev))
    m0, m1 = 2014 * 12, 2025 * 12 + 11
    rows = []
    for code, c in cnt.items():
        c1 = {x[0] for x in rec.get(code, [])}
        for m in range(m0, m1 + 1):
            base = [c.get(j, 0) for j in range(m - 12, m)]
            if sum(base) == 0 and c.get(m, 0) == 0:
                continue  # code not reporting in this period
            if any(j in c1 for j in range(m - 12, m + 2)):
                continue  # class I recall just before or at the surge: not at risk
            mean = np.mean(base)
            n = c.get(m, 0)
            surge = n >= floor and n >= mult * max(mean, 1e-9) and (max_bulk is None or n <= max_bulk)
            pbase = [c.get(j, 0) for j in range(m - 24, m - 12)]
            pn = c.get(m - 12, 0)
            placebo = pn >= floor and pn >= mult * max(np.mean(pbase), 1e-9)
            y = int(any(m + 2 <= j <= m + 7 for j in c1))
            rows.append(dict(code=code, m=m, yr=m // 12, n=n, mean=mean, s=surge, p=placebo, y=y))
    vol = {code: np.mean(list(c.values())) for code, c in cnt.items()}
    cuts = np.percentile(list(vol.values()), [33.3, 66.7])
    for r in rows:
        r["vt"] = int(np.searchsorted(cuts, vol[r["code"]]))
    return rows, rec, cnt


def rr(rows, fld):
    e = [r["y"] for r in rows if r[fld]]
    u = [r["y"] for r in rows if not r[fld]]
    if not e or not u or np.mean(u) == 0:
        return float("nan"), (np.mean(e) if e else float("nan")), (np.mean(u) if u else float("nan")), len(e), sum(e)
    return np.mean(e) / np.mean(u), np.mean(e), np.mean(u), len(e), sum(e)


def boot(rows, fld, B=1000):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["code"]].append(r)
    ks = list(by)
    v = []
    for _ in range(B):
        s = [r for k in rng.choice(ks, len(ks)) for r in by[k]]
        x = rr(s, fld)[0]
        if np.isfinite(x):
            v.append(x)
    return np.percentile(v, [2.5, 97.5]) if v else (float("nan"), float("nan"))


def mh(rows, fld):
    num = den = 0.0
    st = collections.defaultdict(list)
    for r in rows:
        st[(r["yr"], r["vt"])].append(r)
    for s in st.values():
        a = sum(r["y"] for r in s if r[fld]); n1 = sum(1 for r in s if r[fld])
        c = sum(r["y"] for r in s if not r[fld]); n0 = sum(1 for r in s if not r[fld])
        N = n1 + n0
        if N:
            num += a * n0 / N; den += c * n1 / N
    return num / den if den else float("nan")


def show(label, rows, fld="s", B=1000):
    x = rr(rows, fld)
    ci = boot(rows, fld, B)
    print(f"  {label}: RR {x[0]:.2f} ({x[1]:.2%} after a surge, n {x[3]}, recalls {x[4]}; vs {x[2]:.2%}), 95% {ci[0]:.2f} to {ci[1]:.2f}")
    return x, ci


def main():
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    cov = con.execute(f"""select kind, min(reports_in_top_500_codes::double / nullif(total_reports::double, 0)),
                                 avg(reports_in_top_500_codes::double / nullif(total_reports::double, 0))
                          from read_csv('{(DATA / 'raw' / 'maude' / 'maude_coverage.csv').as_posix()}', header = true) group by 1""").fetchall()
    print("report coverage of the top 500 codes (min, mean):", cov)
    rows, rec, cnt = build()
    c1 = {(code, ev) for code, v in rec.items() for (m, d, par, ev) in v if 2014 * 12 <= m <= 2026 * 12 + 9}
    inm = {(code, ev) for (code, ev) in c1 if code in cnt}
    print(f"\nTEST 1 coverage: class I recall event-codes 2014 to 2026: {len(c1)}; code present in MAUDE counts {len(inm)} ({len(inm) / len(c1):.0%})")
    print("  surges per year:", dict(sorted(collections.Counter(r["yr"] for r in rows if r["s"]).items())))
    print(f"  panel code-months {len(rows):,}, codes {len({r['code'] for r in rows}):,}, outcome rate {np.mean([r['y'] for r in rows]):.2%}")
    print("  largest surges (code, month, reports, prior mean, recall followed):")
    for r in sorted([r for r in rows if r["s"]], key=lambda r: -r["n"])[:12]:
        print(f"    {r['code']} {mname(r['m'])} {r['n']:,} vs {r['mean']:.0f} -> {'yes' if r['y'] else 'no'}")

    print("\nTEST 2 main")
    show("surge (3x, 10+)", rows)
    print(f"  Mantel-Haenszel by year and volume tercile: {mh(rows, 's'):.2f}")
    print("TEST 3 persistence")
    show("2014-2019", [r for r in rows if r["yr"] <= 2019])
    show("2020-2025", [r for r in rows if r["yr"] >= 2020])
    print("TEST 4a leave out the most-surging code and the most-recalled parent")
    top_code = collections.Counter(r["code"] for r in rows if r["s"]).most_common(1)[0][0]
    show(f"without {top_code}", [r for r in rows if r["code"] != top_code])
    top_par = collections.Counter(par for v in rec.values() for (m, d, par, ev) in v if par).most_common(1)[0][0]
    par_codes = {code for code, v in rec.items() if any(par == top_par for (_, _, par, _) in v)}
    show(f"without codes {top_par} recalled ({len(par_codes)})", [r for r in rows if r["code"] not in par_codes])
    print("TEST 4b placebo: surge twelve months earlier")
    show("placebo m-12", rows, "p")
    print("TEST 4c drop mass filings (surge month over 500 reports)")
    show("surges of 500 or fewer", build(max_bulk=500)[0])

    print("\nTEST 5 usefulness")
    s = [r for r in rows if r["s"]]
    print(f"  precision: {np.mean([r['y'] for r in s]):.1%} of {len(s)} surges followed by a class I recall in m+2..m+7; base rate {np.mean([r['y'] for r in rows]):.2%}")
    warned, leads = 0, []
    surge_m = collections.defaultdict(set)
    for r in s:
        surge_m[r["code"]].add(r["m"])
    events = {}
    for code, v in rec.items():
        for (m, d, par, ev) in v:
            if 2014 * 12 + 7 <= m <= 2025 * 12 + 11 + 7:
                events.setdefault((code, ev), (m, d))
    for (code, ev), (m, d) in events.items():
        hits = [x for x in surge_m.get(code, ()) if m - 7 <= x <= m - 2]
        if hits:
            warned += 1
            leads.append(m - max(hits))
    print(f"  class I recall event-codes preceded by a surge in m-7..m-2: {warned} of {len(events)} ({warned / len(events):.0%});"
          f" median lead {np.median(leads) if leads else float('nan'):.0f} months from surge month")

    print("\nROBUSTNESS (no verdict)")
    show("2x the mean", build(mult=2.0)[0])
    show("all report types", build(kind="all")[0])


if __name__ == "__main__":
    main()
