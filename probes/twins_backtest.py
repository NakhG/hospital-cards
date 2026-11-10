"""Twins backtest: do a hospital's historical look-alikes say anything about its future?

Design, fixed before any result was seen:

  Population   General acute hospitals (STH), full-year reports only, and
               never a hospital's final filed report. So the test is about
               hospitals that filed at least once more before leaving.
  Axes         Eleven core metrics, all required: income margin on patient
               services, outpatient revenue share, net-to-gross revenue,
               Medicare day share, Medicaid day share, occupancy,
               uncompensated care share, salary share, supply share, drug
               share, log beds.
  Scaling      Within each year: (value - median) / interquartile range,
               clipped to +-3.
  Outcome      Leaving Medicare within 3 years of the report's fiscal year
               end. Primary: exit types closure_or_merger, involuntary and
               voluntary_withdrawal, with known mergers and status changes
               dropped. Sensitivity: every exit type counted, nothing dropped.
               The primary outcome still contains unresolved mergers.
  Query year Y Hospitals reporting in year Y.
  Candidates   Hospital-years from year Y-4 or earlier, so each candidate's
               3-year outcome was already known when year Y was filed. Never
               the query hospital itself; at most one twin per hospital.
  Score        Share of the k nearest twins that exited.
  Baselines    Margin alone; logistic regression on the same axes, trained
               on the same candidates.
  Tuning       k is chosen on query year 2016 only. Years 2018 and 2020 are
               held out and were scored once with that k. They are now spent:
               any change to axes, weights or k must be scored on a fresh year.

    python probes/twins_backtest.py
"""
import os
import pathlib

import duckdb
import numpy as np
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.neighbors import NearestNeighbors

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
AXES = ["patient_services_margin", "outpatient_revenue_share", "net_to_gross_revenue",
        "medicare_day_share", "medicaid_day_share", "occupancy",
        "uncompensated_care_share", "salary_share", "supply_share", "drug_share",
        "log_beds"]
EVENT_TYPES = ("closure_or_merger", "involuntary", "voluntary_withdrawal")
DROP_TYPES = ("merger", "status_change")
WINDOW_YEARS = 3
TUNE_YEAR, HOLDOUT_YEARS = 2016, (2018, 2020)
K_GRID = (10, 25, 50)
RNG = np.random.default_rng(20261110)


def load(all_exits=False, quiet=False):
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    rows = con.sql(f"""
        select
            m.ccn, m.file_year, f.fy_end_date,
            {", ".join("m." + a for a in AXES[:-1])},
            ln(m.beds) as log_beds,
            m.hospital_name, e.exit_type, e.termination_date
        from hospital_card_metrics m
        join fct_hospital_year f using (hospital_year_id)
        join dim_hospital_exit e on e.ccn = m.ccn
        where m.facility_type = 'STH'
          and not m.is_partial_year
          and m.beds > 0
          and not (e.exit_type <> 'active' and m.file_year >= e.last_filed_year)
        order by m.ccn, m.file_year
    """).fetchall()
    con.close()

    ccn = np.array([r[0] for r in rows])
    year = np.array([r[1] for r in rows])
    name = np.array([r[-3] for r in rows])
    X = np.array([[np.nan if v is None else float(v) for v in r[3:3 + len(AXES)]] for r in rows])
    complete = ~np.isnan(X).any(axis=1)

    event = np.zeros(len(rows), dtype=bool)
    dropped = np.zeros(len(rows), dtype=bool)
    for i, r in enumerate(rows):
        fy_end, exit_type, term = r[2], r[-2], r[-1]
        if term is None or exit_type == "active":
            continue
        if 0 <= (term - fy_end).days <= 365 * WINDOW_YEARS:
            if all_exits or exit_type in EVENT_TYPES:
                event[i] = True
            elif exit_type in DROP_TYPES:
                dropped[i] = True
    keep = complete & ~dropped
    if not quiet:
        print(f"hospital-years: {len(rows):,}; complete on all axes: {complete.sum():,}; "
              f"dropped for merger or status change in window: {(complete & dropped).sum():,}")
        print(f"exits among rows missing an axis: {event[~complete].sum()} of {(~complete).sum():,} "
              f"({100 * event[~complete].mean():.1f}%); among complete rows: "
              f"{100 * event[complete & ~dropped].mean():.1f}%")
    return ccn[keep], year[keep], X[keep], event[keep], name[keep]


def scale_by_year(X, year):
    Z = np.empty_like(X)
    for y in np.unique(year):
        idx = year == y
        med = np.median(X[idx], axis=0)
        q75, q25 = np.percentile(X[idx], [75, 25], axis=0)
        Z[idx] = np.clip((X[idx] - med) / np.where(q75 > q25, q75 - q25, 1.0), -3, 3)
    return Z


def twins(Zq, ccn_q, Zc, ccn_c, k):
    """Indices into the candidate set of each query's k nearest hospitals, one row per hospital."""
    nn = NearestNeighbors(n_neighbors=min(len(Zc), k * 12)).fit(Zc)
    _, idx = nn.kneighbors(Zq)
    picks = []
    for i, neighbours in enumerate(idx):
        seen, picked = {ccn_q[i]}, []
        for j in neighbours:
            if ccn_c[j] in seen:
                continue
            seen.add(ccn_c[j])
            picked.append(j)
            if len(picked) == k:
                break
        picks.append(picked)
    return picks


def top_tenth(y, score, draws=200):
    """Events caught in the top tenth, averaged over random tie-breaks. Returns (caught, flagged)."""
    n = len(y)
    m = max(1, n // 10)
    caught = []
    for _ in range(draws):
        order = np.lexsort((RNG.random(n), -score))
        caught.append(y[order[:m]].sum())
    return float(np.mean(caught)), m


def boot_auc(y, score):
    boots = []
    n = len(y)
    for _ in range(1000):
        s = RNG.integers(0, n, n)
        if y[s].any() and not y[s].all():
            boots.append(roc_auc_score(y[s], score[s]))
    return np.percentile(boots, [2.5, 97.5])


def run_year(Y, ccn, year, Z, event, k):
    q = year == Y
    c = year <= Y - (WINDOW_YEARS + 1)
    picks = twins(Z[q], ccn[q], Z[c], ccn[c], k)
    out = {
        "twins": np.array([event[c][p].mean() for p in picks]),
        "margin alone": -Z[q][:, AXES.index("patient_services_margin")],
    }
    logit = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c], event[c])
    out["logistic"] = logit.predict_proba(Z[q])[:, 1]
    return q, c, out, logit, picks


def report(label, all_exits):
    print(f"\n================ {label} ================")
    ccn, year, X, event, name = load(all_exits=all_exits)
    Z = scale_by_year(X, year)

    best_k = None
    if not all_exits:
        print(f"\nTuning k on query year {TUNE_YEAR}")
        best_auc = -1
        for k in K_GRID:
            q, c, out, _, _ = run_year(TUNE_YEAR, ccn, year, Z, event, k)
            auc = roc_auc_score(event[q], out["twins"])
            print(f"  k={k}: AUC {auc:.3f}")
            if auc > best_auc:
                best_k, best_auc = k, auc
        print(f"  chosen k = {best_k} (the top of the grid; not extended)")
    else:
        best_k = 50

    pooled = {"y": [], "twins": [], "margin alone": [], "logistic": []}
    for Y in (TUNE_YEAR,) + HOLDOUT_YEARS:
        q, c, out, logit, picks = run_year(Y, ccn, year, Z, event, best_k)
        y = event[q]
        tag = "tuning year" if Y == TUNE_YEAR else "held out"
        print(f"\nQuery year {Y} ({tag}): {q.sum():,} hospitals, {y.sum()} left Medicare within "
              f"{WINDOW_YEARS} years; {c.sum():,} candidate hospital-years, {event[c].sum()} exits")
        for nm, score in out.items():
            lo, hi = boot_auc(y, score)
            caught, flagged = top_tenth(y, score)
            print(f"  {nm:13s} AUC {roc_auc_score(y, score):.3f} ({lo:.3f} to {hi:.3f}); "
                  f"top tenth: {caught:.1f} of {y.sum()} exits among {flagged} flagged "
                  f"({100 * caught / flagged:.0f}% of flagged exited)")
        if Y in HOLDOUT_YEARS:
            pooled["y"].append(y)
            for nm in out:
                # rank within year so the years can be pooled; ties share a rank
                pooled[nm].append(rankdata(out[nm]) / len(y))
        if Y == TUNE_YEAR and not all_exits:
            i = np.where(ccn[q] == "390290")[0]
            if len(i):
                i = i[0]
                rank = (out["twins"] > out["twins"][i]).sum() + 1
                tw = picks[i]
                print(f"  Hahnemann in {Y}: twin score {out['twins'][i]:.2f}, rank {rank} of {q.sum()} "
                      f"(ties share a rank); exited within window: {bool(y[i])}")
                ex = [f"{name[c][j].title()} {year[c][j]}" for j in tw if event[c][j]][:6]
                print(f"    twins that later exited ({int(event[c][tw].sum())} of {len(tw)}): " + "; ".join(ex))
        if Y == HOLDOUT_YEARS[-1]:
            coefs = sorted(zip(AXES, logit.coef_[0]), key=lambda t: -abs(t[1]))
            print("  logistic coefficients, largest first: "
                  + ", ".join(f"{a} {b:+.2f}" for a, b in coefs))
            i = np.where(ccn[q] == "390180")[0]
            if len(i):
                i = i[0]
                rank = (out["twins"] > out["twins"][i]).sum() + 1
                print(f"  Crozer-Chester in {Y}: twin score {out['twins'][i]:.2f}, rank {rank} of {q.sum()} "
                      f"(counted as a non-exit here; it left Medicare in 2025)")

    y = np.concatenate(pooled["y"])
    s = {nm: np.concatenate(pooled[nm]) for nm in ("twins", "margin alone", "logistic")}
    print(f"\nHeld-out years pooled ({len(y):,} hospitals, {y.sum()} exits), paired bootstrap of AUC differences:")
    for other in ("margin alone", "logistic"):
        diffs = []
        for _ in range(2000):
            b = RNG.integers(0, len(y), len(y))
            if y[b].any():
                diffs.append(roc_auc_score(y[b], s["twins"][b]) - roc_auc_score(y[b], s[other][b]))
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        point = roc_auc_score(y, s["twins"]) - roc_auc_score(y, s[other])
        print(f"  twins minus {other}: {point:+.3f} ({lo:+.3f} to {hi:+.3f})")


if __name__ == "__main__":
    report("Primary outcome: closure-like exits", all_exits=False)
    report("Sensitivity: every exit type, nothing dropped", all_exits=True)
