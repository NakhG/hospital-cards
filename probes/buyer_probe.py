"""What happens to a hospital's finances after it is sold, by buyer?

    python probes/buyer_probe.py

Sales: CMS hospital change-of-ownership records (stg_hospital_chow), effective
2019-01-01 to 2024-06-30, so that at least one full-year cost report can follow.
For each sold general acute or critical access hospital:

  before   last full-year report ending before the sale
  after    latest full-year report beginning on or after the sale
  signals  (only where the hospital reports no home office after the sale, since
            system hospitals book what they owe the parent as payables)
           - bills: accounts payable over 90 days of operating expense and at least
             double the before figure
           - cash: cash on hand below zero
  signals  (every sold hospital; not affected by a parent's bookkeeping)
           - revenue: net patient revenue down 25% or more
           - margin: patient services margin down 10 points or more
  exit     terminated by Medicare or withdrew after the sale (dim_hospital_exit);
           mergers into another provider number are not counted

Prints how often each signal appears, and buyers ranked by sold hospitals with two
or more signals or an exit.
"""
import collections
import os
import pathlib

import duckdb

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
rows = con.sql("""
    with s as (
        select seller_ccn as ccn, buyer_name, seller_name, effective_date
        from stg_hospital_chow
        where effective_date between date '2019-01-01' and date '2024-06-30'
        qualify row_number() over (partition by seller_ccn order by effective_date desc) = 1
    ),
    y as (
        select ccn, fy_begin_date, fy_end_date, facility_type, hospital_name, state, home_office_number,
               net_patient_revenue, operating_income, cash, accounts_payable,
               accounts_payable / nullif(operating_expense, 0) * period_days as ap_days
        from fct_hospital_year where not is_partial_year and facility_type in ('STH', 'CAH')
    ),
    b as (select s.ccn, arg_max(y, y.fy_end_date) as r from s join y on y.ccn = s.ccn and y.fy_end_date < s.effective_date group by 1),
    a as (select s.ccn, arg_max(y, y.fy_end_date) as r from s join y on y.ccn = s.ccn and y.fy_begin_date >= s.effective_date group by 1)
    select s.ccn, s.buyer_name, s.seller_name, s.effective_date,
           b.r.hospital_name, b.r.state, b.r.facility_type,
           b.r.net_patient_revenue, b.r.ap_days, b.r.cash, b.r.operating_income,
           a.r.fy_end_date, a.r.net_patient_revenue, a.r.ap_days, a.r.cash, a.r.operating_income, a.r.home_office_number,
           e.exit_type, e.termination_date
    from s join b using (ccn) left join a using (ccn)
    left join dim_hospital_exit e on e.ccn = s.ccn
""").fetchall()
print(f"{len(rows)} sold hospitals with a full-year report before the sale; {sum(1 for r in rows if r[11])} also after")
counts = collections.Counter()
by_buyer = collections.defaultdict(list)
for (ccn, buyer, seller, dt, name, st, typ, npr0, ap0, cash0, oi0, end1, npr1, ap1, cash1, oi1, ho1, exit_type, term) in rows:
    left = exit_type in ("involuntary", "voluntary_withdrawal") and term is not None and term >= dt
    sig = []
    if end1 and not ho1:
        if ap1 is not None and ap1 > 90 and (ap0 is None or ap0 <= 0 or ap1 >= 2 * ap0):
            sig.append("bills")
        if cash1 is not None and cash1 < 0:
            sig.append("cash")
    if end1 and npr0 and npr1 is not None and npr1 <= 0.75 * npr0:
        sig.append("revenue")
    if end1 and npr0 and npr1 and oi0 is not None and oi1 is not None and oi1 / npr1 <= oi0 / npr0 - 0.10:
        sig.append("margin")
    for s_ in sig:
        counts[s_] += 1
    if left:
        counts["left Medicare"] += 1
    flagged = len(sig) >= 2 or left
    counts["flagged"] += flagged
    counts["standalone after"] += bool(end1 and not ho1)
    by_buyer[buyer].append((name, st, dt, sig, left, ap0, ap1, npr0, npr1))
print(dict(counts))
print("\nBuyers with two or more flagged hospitals:")
ranked = sorted(by_buyer.items(), key=lambda kv: -sum(1 for h in kv[1] if len(h[3]) >= 2 or h[4]))
for buyer, hs in ranked[:30]:
    f = [h for h in hs if len(h[3]) >= 2 or h[4]]
    if len(f) < 1:
        break
    print(f"  {buyer[:48]:48s} sold {len(hs)}, flagged {len(f)}: " + "; ".join(f"{h[0][:26]} {h[1]} {'+'.join(h[3])}{' EXIT' if h[4] else ''}" for h in f[:4]))
