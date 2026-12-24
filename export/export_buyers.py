"""What happens to a hospital's finances after it is sold.

    python export/export_buyers.py

Writes site/data/buyers/sales.json and summary.json. Rebuilt after the December 2026
methods review (FIX_LIST.md; reviews/2026-12-02_buyers.md).

Sales: CMS hospital change-of-ownership records (stg_hospital_chow), effective
2019-01-01 to 2024-06-30; general acute and critical access hospitals. For each sale:

  before   last full-year report ending before the sale
  after    first full-year report beginning 12 or more months after the sale, so the
           transition year and its one-off accounting are skipped
  latest   latest full-year report after that, if any
  signals, each counted only if present at "after" and, where a later report exists, at "latest"
    revenue  net patient revenue down 25% or more
    margin   patient services margin down 10 points or more
    bills    accounts payable over 90 days of operating expense and at least double the
             before figure, only where the hospital files without a home office (leaving
             a chain moves payables from corporate books onto the hospital's own)
    cash     cash on hand below zero, same condition
  warning  two or more signals
  public   the hospital reports governmental control after the sale and did not before (cost
           report control type 7 to 13): a public takeover, shown but left out of the rate
  unobserved  no full-year report under the same provider number 12+ months after the
           sale (merged into another provider number, closed, or not yet filed)

Comparison: never-sold hospitals (no ownership change since 2018), every pair of full-year
reports from 2018 on with the same number of years between them as a sale, the same
start year, the same facility type and the same margin band at the start, with the same
signal rules, including the same persistence rule against the hospital's latest report. The expected rate is the average over sales of the matched cells' rates.
Tested in probes/buyer_probe.py.
"""
import json
import math
import os
import pathlib

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data" / "buyers"

Y = """y as (select ccn, file_year, fy_begin_date, fy_end_date, facility_type, hospital_name, city, state,
                home_office_number as ho, home_office_name as ho_name, coalesce(has_home_office, false) as hasho,
                try_cast(control_type_code as integer) as ctrl,
                net_patient_revenue as npr, operating_income as oi, cash,
                accounts_payable / nullif(operating_expense, 0) * period_days as ap
         from fct_hospital_year where not is_partial_year and facility_type in ('STH', 'CAH'))"""


# Four warning signs, each with a high bar, because a sale brings ordinary accounting changes. Bills and
# cash count only when the hospital files without a parent, since a parent often holds both.
def signals(b, a):
    """Signals between a before report b and an after report a (dicts with npr, oi, ap, cash, hasho)."""
    out = set()
    if not b or not a or not b["npr"] or b["npr"] <= 0:
        return out
    if a["npr"] is not None and a["npr"] <= 0.75 * b["npr"]:
        out.add("revenue")
    if a["npr"] and a["npr"] > 0 and a["oi"] is not None and b["oi"] is not None and a["oi"] / a["npr"] <= b["oi"] / b["npr"] - 0.10:
        out.add("margin")
    if not a["hasho"] and a["ap"] is not None and a["ap"] > 90 and (b["ap"] is None or b["ap"] <= 0 or a["ap"] >= 2 * b["ap"]):
        out.add("bills")
    if not a["hasho"] and a["cash"] is not None and a["cash"] < 0:
        out.add("cash")
    return out


# Starting margin in four bands, so a struggling hospital is compared with other struggling hospitals.
def band(b):
    m = b["oi"] / b["npr"] if b["npr"] and b["oi"] is not None else None
    return None if m is None else 0 if m < -0.05 else 1 if m < 0 else 2 if m < 0.05 else 3


# A range for the rate that behaves with small counts, where the usual formula can go below zero.
def wilson(k, n, z=1.96):
    if not n:
        return None, None
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round((c - h) / d, 3), round((c + h) / d, 3)


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False, default=str) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    cols = ["ccn", "file_year", "fy_begin_date", "fy_end_date", "facility_type", "hospital_name", "city", "state",
            "ho", "ho_name", "hasho", "ctrl", "npr", "oi", "cash", "ap"]
    reps = {}
    for row in con.sql(f"with {Y} select * from y order by ccn, fy_end_date").fetchall():
        d = dict(zip(cols, row)); reps.setdefault(d["ccn"], []).append(d)
    chow = con.sql("""select seller_ccn, buyer_name, seller_name, effective_date from stg_hospital_chow
        where effective_date between date '2019-01-01' and date '2024-06-30'
        qualify row_number() over (partition by seller_ccn order by effective_date desc) = 1 order by effective_date, seller_ccn""").fetchall()
    sold_since = {c for (c,) in con.sql("select distinct seller_ccn from stg_hospital_chow where effective_date >= date '2018-01-01'").fetchall()}
    con.close()

    def pick(c, f):
        xs = [r for r in reps.get(c, []) if f(r)]
        return xs

    # Before and after for each sale. The year of the sale is skipped, because its one-off accounting
    # would look like trouble.
    sales = []
    for c, buyer, seller, dt in chow:
        before = (pick(c, lambda r: r["fy_end_date"] < dt) or [None])[-1]
        if before is None:
            continue
        later = pick(c, lambda r: r["fy_begin_date"] >= dt.replace(year=dt.year + 1) if not (dt.month == 2 and dt.day == 29) else r["fy_begin_date"] > dt.replace(day=28, year=dt.year + 1))
        after = later[0] if later else None
        latest = later[-1] if len(later) > 1 else None
        sig = signals(before, after)
        if latest is not None:
            sig &= signals(before, latest)
        # public takeover: the hospital reports governmental control (codes 7 to 13) after the sale
        nxt = later or pick(c, lambda r: r["fy_begin_date"] >= dt)
        gov = lambda r: r["ctrl"] is not None and 7 <= r["ctrl"] <= 13
        pub = bool(nxt and gov(nxt[0]) and not gov(before))
        fmt = lambda r: None if r is None else {"year": r["file_year"], "npr": None if r["npr"] is None else round(r["npr"]),
                                                "margin": round(r["oi"] / r["npr"], 3) if r["npr"] and r["oi"] is not None else None,
                                                "ap_days": None if r["ap"] is None else round(r["ap"]), "cash": None if r["cash"] is None else round(r["cash"]),
                                                "parent": r["ho_name"], "home_office": bool(r["hasho"])}
        sales.append({
            "ccn": c, "name": before["hospital_name"], "city": before["city"], "state": before["state"], "type": before["facility_type"],
            "buyer": buyer, "seller": seller, "date": str(dt), "public": pub,
            "before": fmt(before), "after": fmt(after), "latest": fmt(latest),
            "gap_years": None if after is None else after["file_year"] - before["file_year"],
            "signals": sorted(sig), "warning": len(sig) >= 2, "_b": before, "_a": after,
        })

    # never-sold pairs, by cell (start year, gap in years, facility type, margin band)
    cells = {}
    for c, rs in reps.items():
        if c in sold_since:
            continue
        by_year = {r["file_year"]: r for r in rs}
        last = max(by_year)
        for y0, b in by_year.items():
            if y0 < 2018 or band(b) is None:
                continue
            for gap in range(1, 7):
                a = by_year.get(y0 + gap)
                if a is None:
                    continue
                sig = signals(b, a)
                if last > y0 + gap:                  # same persistence rule as for sales
                    sig &= signals(b, by_year[last])
                key = (y0, gap, b["facility_type"], band(b))
                n, w = cells.get(key, (0, 0))
                cells[key] = (n + 1, w + (len(sig) >= 2))

    # The comparison that matters: how often would hospitals that were never sold show the same signs,
    # from the same start over the same years? Without it, the rate after a sale has nothing to stand
    # against.
    counted = [s for s in sales if s["after"] and not s["public"]]
    exp, matched = [], 0
    for s in counted:
        key = (s["_b"]["file_year"], s["gap_years"], s["type"], band(s["_b"]))
        n, w = cells.get(key, (0, 0))
        if n >= 20:
            exp.append(w / n); matched += 1
    warn = [s for s in counted if s["warning"]]
    lo, hi = wilson(len(warn), len(counted))
    expected = sum(exp) / len(exp) if exp else None
    for s in sales:
        s.pop("_b"); s.pop("_a")
    summary = {
        "window": ["2019-01-01", "2024-06-30"],
        "sales": len(sales),
        "public_takeovers": sum(1 for s in sales if s["public"]),
        "observed": len(counted),
        "unobserved": sum(1 for s in sales if not s["after"] and not s["public"]),
        "warning": len(warn), "rate": round(len(warn) / len(counted), 3) if counted else None, "rate_ci": [lo, hi],
        "expected_rate": None if expected is None else round(expected, 3), "matched_sales": matched,
        "median_gap_years": sorted(s["gap_years"] for s in counted)[len(counted) // 2] if counted else None,
        "signal_counts": {k: sum(1 for s in warn if k in s["signals"]) for k in ("revenue", "margin", "bills", "cash")},
        "before_margin_median_sold": sorted(s["before"]["margin"] for s in counted if s["before"]["margin"] is not None)[len(counted) // 2],
        # the same years, hospitals never sold: one report per hospital per year, 2018 to 2023
        "margin_median_unsold": round(sorted(r["oi"] / r["npr"] for c, rs in reps.items() if c not in sold_since for r in rs
                                             if 2018 <= r["file_year"] <= 2023 and r["npr"] and r["npr"] > 0 and r["oi"] is not None)[
            sum(1 for c, rs in reps.items() if c not in sold_since for r in rs if 2018 <= r["file_year"] <= 2023 and r["npr"] and r["npr"] > 0 and r["oi"] is not None) // 2], 3),
    }
    sizes = {"sales.json": write(OUT / "sales.json", sales), "summary.json": write(OUT / "summary.json", summary)}
    print(json.dumps(summary, indent=1))
    print({k: f"{v / 1024:.0f} KB" for k, v in sizes.items()})


if __name__ == "__main__":
    main()
