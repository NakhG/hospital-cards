"""T22: does the CMS call of an insurer's year-end Medicare Advantage change beat the insurer's own filed guidance?

    python probes/ma_guidance_probe.py

Guidance: dbt/seeds/insurer_ma_guidance.csv (first filed number for the year, midpoint of a range).
Actual: December Y-1 and December Y as first reported (insurer_reported_ma.csv); Humana individual MA from its releases.
CMS call of the year change: reported(Dec Y-1) x CMS(month)/CMS(Dec Y-1), using January and March files.
Humana guidance covers individual MA, so its CMS side excludes employer group plans (plan IDs 800 to 899).
"""
import csv
import os
import pathlib

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
# Humana individual MA as reported, thousands (Membership Detail tables, releases in raw/sec_earnings/HUM)
HUM_IND = {"2019-12": 3587.2, "2020-12": 3962.7, "2021-12": 4409.1, "2022-12": 4565.6, "2023-12": 5408.9,
           "2024-12": 5661.8, "2025-12": 5249.3, "2026-09": 6456.9}
# When a January file was first public: Last-Modified, or the month page's first web-archive capture when earlier.
# 2023's January and February files carry re-upload dates (21 March), so 2023 is dated by the March file.
JAN_POSTED = {2020: "2020-01-09", 2021: "2021-01-14", 2022: "2022-01-27", 2023: None, 2024: "2024-01-16",
              2025: "2025-01-23", 2026: "2026-02-12"}
MAR_POSTED = {y: f"{y}-03-13" for y in range(2020, 2027)} | {2021: "2021-03-11", 2022: "2022-03-14"}


def main():
    g = list(csv.DictReader(open(REPO / "dbt" / "seeds" / "insurer_ma_guidance.csv", encoding="utf-8")))
    rep = {(r["ticker"], r["period_end"][:7]): int(r["ma_members"])
           for r in csv.DictReader(open(REPO / "dbt" / "seeds" / "insurer_reported_ma.csv", encoding="utf-8"))}
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    cms = {}
    for t, m, ma, grp in con.execute("select ticker, strftime(report_month, '%Y-%m'), ma_enrollment, "
                                     "ma_employer_group_enrollment from fct_ma_enrollment_company_month").fetchall():
        cms[(t, m, "total")], cms[(t, m, "individual")] = ma, (ma or 0) - (grp or 0)
    rows = []
    for r in g:
        t, y, b = r["ticker"], int(r["year"]), r["basis"]
        base = 1000 * HUM_IND[f"{y - 1}-12"] if t == "HUM" else rep[(t, f"{y - 1}-12")]
        end_key = f"{y}-12"
        actual = (1000 * HUM_IND[end_key] if t == "HUM" else rep[(t, end_key)]) if (
            (t == "HUM" and end_key in HUM_IND) or (t, end_key) in rep) else None
        if actual is None:  # year not over: latest reported quarter, flagged
            lat = "2026-09"
            actual = 1000 * HUM_IND[lat] if t == "HUM" else rep[(t, lat)]
            end_key = lat + " (latest)"
        guide = (int(r["low"]) + int(r["high"])) / 2
        call = {m: base * cms[(t, f"{y}-{m}", b)] / cms[(t, f"{y - 1}-12", b)] - base for m in ("01", "03")}
        pts = lambda v: 100 * v / base
        rows.append((t, y, r["filing_date"], JAN_POSTED[y], MAR_POSTED[y], end_key, pts(actual - base), pts(guide),
                     pts(call["01"]), pts(call["03"]), r["kind"]))
    print("company year  guidance  CMS Jan   CMS Mar   actual to | change, % of prior year-end: actual  guide  Jan  Mar"
          " | miss: guide  Jan  Mar")
    # a floor ("at least") misses only if actual lands below it
    gmiss = lambda r: max(0.0, r[7] - r[6]) if r[10] == "floor" else abs(r[7] - r[6])
    for r in rows:
        t, y, gd, jd, md, ek, a, gu, cj, cm, kind = r
        print(f"{t} {y}  {gd}  {jd or 'unknown':10}  {md}  {ek:16} | {a:+6.1f} {gu:+6.1f}{'+' if kind == 'floor' else ' '}{cj:+6.1f} {cm:+6.1f}"
              f" | {gmiss(r):5.1f} {abs(cj - a):5.1f} {abs(cm - a):5.1f}")
    done = [r for r in rows if "latest" not in r[5]]
    print(f"mean miss, completed company-years ({len(done)}): guidance {sum(gmiss(r) for r in done) / len(done):.1f} points")
    for name, i in (("CMS January", 8), ("CMS March", 9)):
        print(f"mean miss, completed company-years ({len(done)}): {name} {sum(abs(r[i] - r[6]) for r in done) / len(done):.1f} points")
    sur = [r for r in done if gmiss(r) > 2]
    closer = sum(abs(r[9] - r[6]) < gmiss(r) and (r[9] - r[7]) * (r[6] - r[7]) > 0 for r in sur)
    print(f"surprise years (actual off guidance by over 2 points): {len(sur)}; CMS March closer and same direction in {closer}")


if __name__ == "__main__":
    main()
