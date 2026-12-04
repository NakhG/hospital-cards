"""T21: does CMS monthly enrollment call each insurer's reported Medicare Advantage membership before earnings?

    python probes/ma_nowcast_probe.py

Reported: dbt/seeds/insurer_reported_ma.csv (ingest/parse_sec_ma_membership.py), as first reported.
CMS: fct_ma_enrollment_company_month, the file for the quarter's last month, used only if CMS posted it
(Last-Modified in sources/manifest.json) before the earnings release.
Call for quarter Q: reported(Q-1) x CMS(Q) / CMS(Q-1). Baseline: no change from Q-1.
Pass (per company): mean absolute error under half the no-change error, and direction right in at least 80% of
quarters whose reported change exceeds 1%.
"""
import csv
import email.utils
import json
import os
import pathlib

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
# quarters a deal moved members between companies (set before results)
# (deal list fixed by the pre-registered rule: a quarter the company reports buying or selling MA members)
EXCLUDE = {("CNC", "2020-03-31"),                            # WellCare
           ("CI", "2025-03-31"),                             # Cigna sells MA to HCSC
           ("ELV", "2021-06-30"), ("ELV", "2021-09-30"),     # Anthem buys MMM Holdings (Puerto Rico); CMS relabels in Sep 2021
           ("MOH", "2024-03-31"),                            # Molina buys Bright Health's California MA plans
           ("MOH", "2025-03-31")}                            # Molina buys ConnectiCare


def main():
    rep = list(csv.DictReader(open(REPO / "dbt" / "seeds" / "insurer_reported_ma.csv", encoding="utf-8")))
    man = json.loads((REPO / "sources" / "manifest.json").read_text(encoding="utf-8"))
    posted = {k.split("/")[1]: email.utils.parsedate_to_datetime(v["last_modified"]).date().isoformat()
              for k, v in man.items() if k.startswith("ma_enrollment/") and v.get("last_modified")}
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    cms = {(t, m): v for t, m, v in con.execute(
        "select ticker, strftime(report_month, '%Y-%m'), ma_enrollment from fct_ma_enrollment_company_month").fetchall()}

    by = {}
    for r in rep:
        by.setdefault(r["ticker"], []).append(r)
    prev_q = {"03-31": ("-1", "12-31"), "06-30": ("0", "03-31"), "09-30": ("0", "06-30"), "12-31": ("0", "09-30")}
    out, skipped = [], []
    for t, rs in by.items():
        rs.sort(key=lambda r: r["period_end"])
        for prev, cur in zip(rs, rs[1:]):
            dy, md = prev_q[cur["period_end"][5:]]
            if prev["period_end"] != f"{int(cur['period_end'][:4]) + int(dy)}-{md}":
                skipped.append(f"{t} {cur['period_end']}")  # prior quarter missing: no quarterly change to test
                continue
            m0, m1 = prev["period_end"][:7], cur["period_end"][:7]
            if (t, cur["period_end"]) in EXCLUDE or (t, m0) not in cms or (t, m1) not in cms:
                continue
            p = posted.get(m1)
            a0, a1 = int(prev["ma_members"]), int(cur["ma_members"])
            call = a0 * cms[(t, m1)] / cms[(t, m0)]
            out.append({"ticker": t, "q": cur["period_end"], "release": cur["filing_date"], "cms_posted": p,
                        "in_time": p is not None and p < cur["filing_date"], "actual_chg": (a1 - a0) / a0,
                        "call_chg": (call - a0) / a0, "err_call": abs(call - a1) / a0, "err_naive": abs(a1 - a0) / a0,
                        "level_gap": cms[(t, m1)] / a1 - 1})
    for t in by:
        q = [r for r in out if r["ticker"] == t]
        if not q:
            continue
        print(f"\n{t}: {len(q)} quarters, CMS posted before the release in {sum(r['in_time'] for r in q)}")
        print("  quarter     actual   CMS call  error  no-change error  CMS level vs reported")
        for r in q:
            print(f"  {r['q']}  {r['actual_chg']:+7.2%}  {r['call_chg']:+7.2%}  {r['err_call']:5.2%}  {r['err_naive']:6.2%}"
                  f"          {r['level_gap']:+.1%}{'' if r['in_time'] else '  (posted late)'}")
        mae_c = sum(r["err_call"] for r in q) / len(q)
        mae_n = sum(r["err_naive"] for r in q) / len(q)
        mat = [r for r in q if abs(r["actual_chg"]) > 0.01]
        hit = sum((r["call_chg"] > 0) == (r["actual_chg"] > 0) for r in mat)
        ok = mae_c < mae_n / 2 and (not mat or hit / len(mat) >= 0.8)
        print(f"  mean abs error: CMS {mae_c:.2%}, no change {mae_n:.2%}; direction {hit}/{len(mat)} in quarters"
              f" moving over 1%  -> {'PASS' if ok else 'FAIL'}")
    print(f"\nskipped, prior quarter not parsed: {', '.join(skipped) or 'none'}")


if __name__ == "__main__":
    main()
