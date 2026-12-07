"""T27 step 1: which ownership changes are usable acquisitions. Uses no spending outcomes.

    HC_DATA_DIR=<data folder> python -I probes/acquisition_funnel.py
"""
import collections
import os
import pathlib

import duckdb

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))


def hy(con):
    """{ccn: {file_year: row}} for short-term hospitals, full-year reports."""
    out = collections.defaultdict(dict)
    for r in con.execute("""select ccn, file_year, fy_begin_date, fy_end_date, is_partial_year, home_office_number,
                                   home_office_name, control_type_code, facility_type
                            from fct_hospital_year where facility_type = 'STH'""").fetchall():
        out[r[0]][r[1]] = dict(zip(["ccn", "yr", "b", "e", "partial", "ho", "hon", "ctl", "ft"], r))
    return out


def events(con, H):
    """Ownership-change rows joined to the hospital panel, with before/after home office and control."""
    rows = con.execute("select seller_ccn, buyer_ccn, seller_name, buyer_name, chow_type, effective_date from stg_hospital_chow").fetchall()
    ev = []
    for s, b, sn, bn, t, d in rows:
        e = dict(seller=s, buyer=b, sn=sn, bn=bn, type=t, d=d, sth=s in H, same_ccn=s == b)
        if e["sth"]:
            yrs = H[s]
            pre = [yrs[y] for y in sorted(yrs) if yrs[y]["e"] and yrs[y]["e"] < d]
            post = [yrs[y] for y in sorted(yrs) if yrs[y]["b"] and yrs[y]["b"] > d]
            e["pre_ho"] = pre[-1]["ho"] if pre else None
            e["post_ho"] = post[0]["ho"] if post else None
            e["pre_ctl"] = pre[-1]["ctl"] if pre else None
            e["post_ctl"] = post[0]["ctl"] if post else None
            e["post_hon"] = post[0]["hon"] if post else None
            e["n_pre"] = len([p for p in pre if not p["partial"]])
            e["n_post"] = len([p for p in post if not p["partial"]])
        ev.append(e)
    return ev


def main():
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    H = hy(con)
    ev = events(con, H)
    print(f"ownership-change rows {len(ev)}; seller is a short-term hospital {sum(e['sth'] for e in ev)}")
    st = [e for e in ev if e["sth"]]
    print(f"  same CCN kept {sum(e['same_ccn'] for e in st)}; CCN changed (absorbed or re-numbered) {sum(not e['same_ccn'] for e in st)}")
    k = [e for e in st if e["same_ccn"]]
    ho = collections.Counter()
    for e in k:
        a, b = e["pre_ho"], e["post_ho"]
        if e["post_ho"] is None and e["pre_ho"] is None:
            ho["no home office before or after"] += 1
        elif a == b:
            ho["same home office"] += 1
        elif a is None:
            ho["independent -> system"] += 1
        elif b is None:
            ho["system -> independent"] += 1
        else:
            ho["system -> different system"] += 1
    print("  same-CCN deals by home office before/after:", dict(ho))
    print("  control type changed:", sum(e["pre_ctl"] != e["post_ctl"] for e in k if e["pre_ctl"] and e["post_ctl"]))
    print("  effective year:", dict(sorted(collections.Counter(e["d"].year for e in k).items())))
    real = [e for e in k if e["post_ho"] and e["post_ho"] != e["pre_ho"] and 2016 <= e["d"].year <= 2022]
    print(f"  new home office after the deal, effective 2016-2022: {len(real)}")
    ok = [e for e in real if e["n_pre"] >= 2 and e["n_post"] >= 3]
    print(f"  with 2 full pre years and 3 full post years: {len(ok)}")
    print("  buyers (post home office) with the most deals:",
          collections.Counter(e["post_hon"] for e in ok).most_common(8))

    # home office changes with no ownership-change row (deals the CHOW file misses)
    chow_ccn = {e["seller"] for e in ev} | {e["buyer"] for e in ev}
    miss = 0
    for ccn, yrs in H.items():
        ys = sorted(yrs)
        for a, b in zip(ys, ys[1:]):
            if yrs[a]["ho"] and yrs[b]["ho"] and yrs[a]["ho"] != yrs[b]["ho"] and ccn not in chow_ccn and 2015 <= b <= 2024:
                miss += 1
                break
    print(f"hospitals whose home office changed 2015-2024 with no ownership-change row: {miss}")


if __name__ == "__main__":
    main()
