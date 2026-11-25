"""What happens to a hospital's finances after it is sold.

    python export/export_buyers.py

Writes site/data/buyers/sales.json and summary.json.

Sales: CMS hospital change-of-ownership records (stg_hospital_chow), effective
2019-01-01 to 2024-06-30, so that a full-year cost report can follow; general acute
and critical access hospitals. For each sale:

  before   last full-year report ending before the sale
  after    latest full-year report beginning on or after the sale
  signals
    revenue  net patient revenue down 25% or more
    margin   patient services margin down 10 points or more
    bills    accounts payable over 90 days of operating expense and at least double
             the before figure, only where no home office cost statement is filed for
             the hospital after the sale (a parent that files one books what hospitals
             owe it as their payables)
    cash     cash on hand below zero, same condition
    left     terminated by Medicare or withdrew after the sale (mergers excluded)
  warning  two or more of revenue, margin, bills, cash; or left

Base rate: hospitals never sold since 2018, comparing each full-year report from
2020 to 2022 with the one two years later, with the same signal definitions, split
by whether the hospital was already below zero on patient care at the start.
Tested in probes/buyer_probe.py.
"""
import json
import os
import pathlib

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
WAREHOUSE = pathlib.Path(os.environ.get("HC_WAREHOUSE", DATA / "warehouse.duckdb"))
OUT = REPO / "site" / "data" / "buyers"

Y = """y as (select ccn, file_year, fy_begin_date, fy_end_date, facility_type, hospital_name, city, state,
                home_office_number as ho, home_office_name as ho_name, net_patient_revenue as npr, operating_income as oi, cash,
                accounts_payable / nullif(operating_expense, 0) * period_days as ap
         from fct_hospital_year where not is_partial_year and facility_type in ('STH', 'CAH'))"""
SIG = """(npr0 > 0 and npr1 <= 0.75 * npr0) as s_revenue,
         (npr0 > 0 and npr1 > 0 and oi1 / npr1 <= oi0 / npr0 - 0.10) as s_margin,
         (ho1 is null and ap1 > 90 and (ap0 is null or ap0 <= 0 or ap1 >= 2 * ap0)) as s_bills,
         (ho1 is null and cash1 < 0) as s_cash"""


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False, default=str) + "\n",
                    encoding="utf-8", newline="\n")
    return path.stat().st_size


def r(v, n=1):
    return None if v is None else round(float(v), n)


def main():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    rows = con.sql(f"""
        with {Y},
        s as (select seller_ccn as ccn, buyer_name, seller_name, effective_date as dt
              from stg_hospital_chow where effective_date between date '2019-01-01' and date '2024-06-30'
              qualify row_number() over (partition by seller_ccn order by effective_date desc) = 1),
        p as (
            select s.*, b.hospital_name, b.city, b.state, b.facility_type, b.ho_name as ho0, b.file_year as year0,
                   b.npr as npr0, b.oi as oi0, b.ap as ap0, b.cash as cash0,
                   a.file_year as year1, a.npr as npr1, a.oi as oi1, a.ap as ap1, a.cash as cash1, a.ho as ho1, a.ho_name as ho1_name,
                   e.exit_type, e.termination_date
            from s
            join lateral (select * from y where y.ccn = s.ccn and y.fy_end_date < s.dt order by fy_end_date desc limit 1) b on true
            left join lateral (select * from y where y.ccn = s.ccn and y.fy_begin_date >= s.dt order by fy_end_date desc limit 1) a on true
            left join dim_hospital_exit e on e.ccn = s.ccn)
        select *, {SIG},
               (exit_type in ('involuntary', 'voluntary_withdrawal') and termination_date >= dt) as s_left
        from p order by dt, ccn""").fetchall()
    names = ["ccn", "buyer", "seller", "date", "name", "city", "state", "type", "ho0", "year0", "npr0", "oi0", "ap0", "cash0",
             "year1", "npr1", "oi1", "ap1", "cash1", "ho1", "ho1_name", "exit_type", "termination_date",
             "s_revenue", "s_margin", "s_bills", "s_cash", "s_left"]
    sales = []
    for row in rows:
        d = dict(zip(names, row))
        sig = [k for k in ("revenue", "margin", "bills", "cash") if d[f"s_{k}"]]
        left = bool(d["s_left"])
        sales.append({
            "ccn": d["ccn"], "name": d["name"], "city": d["city"], "state": d["state"], "type": d["type"],
            "buyer": d["buyer"], "seller": d["seller"], "date": str(d["date"]),
            "before": {"year": d["year0"], "npr": r(d["npr0"], 0), "margin": r(d["oi0"] / d["npr0"], 3) if d["npr0"] else None,
                       "ap_days": r(d["ap0"], 0), "cash": r(d["cash0"], 0), "parent": d["ho0"]},
            "after": None if d["year1"] is None else {
                "year": d["year1"], "npr": r(d["npr1"], 0), "margin": r(d["oi1"] / d["npr1"], 3) if d["npr1"] else None,
                "ap_days": r(d["ap1"], 0), "cash": r(d["cash1"], 0), "parent": d["ho1_name"], "home_office_statement": d["ho1"] is not None},
            "signals": sig, "left": left, "left_date": str(d["termination_date"]) if left else None,
            "warning": len(sig) >= 2 or left,
        })

    base = con.sql(f"""
        with {Y},
        sold as (select distinct seller_ccn as ccn from stg_hospital_chow where effective_date >= date '2018-01-01'),
        p as (select a.ccn, a.npr as npr0, a.oi as oi0, a.ap as ap0, b.npr as npr1, b.oi as oi1, b.ap as ap1, b.cash as cash1, b.ho as ho1
              from y a join y b on b.ccn = a.ccn and b.file_year = a.file_year + 2
              where a.file_year in (2020, 2021, 2022) and a.ccn not in (select ccn from sold) and a.npr > 0 and b.npr > 0),
        f as (select oi0 < 0 as losing, {SIG} from p)
        select losing, count(*), avg(((s_revenue::int + s_margin::int + coalesce(s_bills, false)::int + coalesce(s_cash, false)::int) >= 2)::int)
        from f group by 1 order by 1""").fetchall()
    con.close()

    with_after = [s for s in sales if s["after"]]
    def rate(group):
        g = [s for s in group if s["after"]]
        w = [s for s in g if len(s["signals"]) >= 2]
        return {"sales": len(g), "warning": len(w), "share": round(len(w) / len(g), 3) if g else None}
    summary = {
        "window": ["2019-01-01", "2024-06-30"],
        "sales": len(sales), "with_after_report": len(with_after),
        "warning": sum(1 for s in sales if s["warning"]),
        "left_after_sale": sum(1 for s in sales if s["left"]),
        "sold_losing_before": rate([s for s in sales if s["before"]["margin"] is not None and s["before"]["margin"] < 0]),
        "sold_positive_before": rate([s for s in sales if s["before"]["margin"] is not None and s["before"]["margin"] >= 0]),
        "unsold": {("losing_before" if losing else "positive_before"): {"pairs": int(n), "share": round(float(sh), 3)} for losing, n, sh in base},
        "standalone_after": sum(1 for s in with_after if not s["after"]["home_office_statement"]),
    }
    sizes = {"sales.json": write(OUT / "sales.json", sales), "summary.json": write(OUT / "summary.json", summary)}
    print(json.dumps(summary, indent=1))
    print({k: f"{v / 1024:.0f} KB" for k, v in sizes.items()})


if __name__ == "__main__":
    main()
