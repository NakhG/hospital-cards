"""Why the twins backtest missed Hahnemann, and whether simpler or
balance-sheet measures would have done better.

Three parts:
  1. Hahnemann's 2016 report, axis by axis, against the profile of hospitals
     that left Medicare, and its score under each method.
  2. Twins and logistic against single-number baselines: margin alone, days
     cash on hand, equity ratio, and an Altman-style Z score.
  3. Hahnemann's balance sheet from 2011 to 2019, and whether adding balance
     sheet measures to the model helps on years the backtest has not used.

Everything is at the level of the single provider number. Cost reports hold
no parent-company balance sheet. Parts 1 and 3 look at one hospital after the
fact, so they explain the miss; they are not evidence about accuracy.

    python probes/hahnemann_diagnosis.py
"""
import os
import pathlib

import duckdb
import numpy as np
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from twins_backtest import AXES, EVENT_TYPES, DROP_TYPES, WINDOW_YEARS, scale_by_year, twins

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
HAHNEMANN = "390290"
BALANCE = ["equity_ratio", "current_ratio", "days_payable", "days_cash", "liabilities_to_assets"]
EXTRA = BALANCE + ["altman_z"]

SQL = f"""
select
    m.ccn, m.file_year, f.fy_end_date, m.hospital_name,
    {", ".join("m." + a for a in AXES[:-1])},
    ln(m.beds) as log_beds,
    f.fund_balance / nullif(f.total_assets, 0)                          as equity_ratio,
    f.current_assets / nullif(f.current_liabilities, 0)                 as current_ratio,
    f.accounts_payable / nullif((f.operating_expense - coalesce(f.depreciation, 0)) / f.period_days, 0) as days_payable,
    (coalesce(f.cash, 0) + coalesce(f.temporary_investments, 0))
        / nullif((f.operating_expense - coalesce(f.depreciation, 0)) / f.period_days, 0)                as days_cash,
    f.total_liabilities / nullif(f.total_assets, 0)                     as liabilities_to_assets,
    -- Altman Z'' for private non-manufacturers, with net income standing in
    -- for earnings before interest and tax, and fund balance for both
    -- retained earnings and book equity.
    6.56 * (f.current_assets - f.current_liabilities) / nullif(f.total_assets, 0)
      + 3.26 * f.fund_balance / nullif(f.total_assets, 0)
      + 6.72 * f.net_income / nullif(f.total_assets, 0)
      + 1.05 * f.fund_balance / nullif(f.total_liabilities, 0)          as altman_z,
    f.has_home_office, f.home_office_name,
    e.exit_type, e.termination_date, e.last_filed_year, m.is_partial_year
from hospital_card_metrics m
join fct_hospital_year f using (hospital_year_id)
join dim_hospital_exit e on e.ccn = m.ccn
where m.facility_type = 'STH' and m.beds > 0
order by m.ccn, m.file_year
"""


def load():
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    rows = con.sql(SQL).fetchall()
    con.close()
    n_core, n_extra = len(AXES), len(EXTRA)
    d = {
        "ccn": np.array([r[0] for r in rows]),
        "year": np.array([r[1] for r in rows]),
        "name": np.array([r[3] for r in rows]),
        "X": np.array([[np.nan if v is None else float(v) for v in r[4:4 + n_core]] for r in rows]),
        "B": np.array([[np.nan if v is None else float(v) for v in r[4 + n_core:4 + n_core + n_extra]] for r in rows]),
        "home": [(r[-6], r[-5]) for r in rows],
        "partial": np.array([bool(r[-1]) for r in rows]),
    }
    event = np.zeros(len(rows), dtype=bool)
    dropped = np.zeros(len(rows), dtype=bool)
    terminal = np.zeros(len(rows), dtype=bool)
    for i, r in enumerate(rows):
        fy_end, exit_type, term, last = r[2], r[-4], r[-3], r[-2]
        if exit_type != "active" and r[1] >= last:
            terminal[i] = True
        if term is None or exit_type == "active":
            continue
        if 0 <= (term - fy_end).days <= 365 * WINDOW_YEARS:
            if exit_type in EVENT_TYPES:
                event[i] = True
            elif exit_type in DROP_TYPES:
                dropped[i] = True
    d.update(event=event, dropped=dropped, terminal=terminal)
    return d


def pct_rank(values, v):
    values = values[~np.isnan(values)]
    return 100.0 * (values < v).mean()


def at_top_tenth(y, score):
    """Precision, recall and false-negative rate when the top tenth is flagged."""
    n = len(y)
    m = max(1, n // 10)
    rng = np.random.default_rng(7)
    hits = np.mean([y[np.lexsort((rng.random(n), -score))[:m]].sum() for _ in range(200)])
    return hits / m, hits / y.sum(), 1 - hits / y.sum()


def main():
    d = load()
    ccn, year, X, B, event = d["ccn"], d["year"], d["X"], d["B"], d["event"]
    usable = ~d["partial"] & ~d["terminal"] & ~d["dropped"]
    core_ok = usable & ~np.isnan(X).any(axis=1)
    Z = np.full_like(X, np.nan)
    Z[core_ok] = scale_by_year(X[core_ok], year[core_ok])

    # ------------------------------------------------------------ part 1
    print("PART 1. Hahnemann's 2016 report against hospitals that left Medicare")
    q = core_ok & (year == 2016)
    c = core_ok & (year <= 2012)
    h = np.where(q & (ccn == HAHNEMANN))[0][0]
    logit = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c], event[c])
    exiter_profile = np.median(Z[c & event], axis=0)
    print(f"  {'axis':26s} {'value':>8s} {'pctile':>7s} {'scaled':>7s} {'exiters':>8s} {'weight':>7s} {'push':>6s}")
    for j, a in enumerate(AXES):
        raw = X[h, j]
        shown = f"{np.exp(raw):8.0f}" if a == "log_beds" else f"{raw:8.3f}"
        print(f"  {a:26s} {shown} {pct_rank(X[q][:, j], raw):6.0f}% {Z[h, j]:7.2f} "
              f"{exiter_profile[j]:8.2f} {logit.coef_[0][j]:7.2f} {logit.coef_[0][j] * Z[h, j]:6.2f}")
    print("  'scaled' is distance from the year's median in interquartile ranges; 'exiters' is the median")
    print("  scaled value among earlier hospitals that left; 'push' is weight x scaled (positive raises risk).")

    prob = logit.predict_proba(Z[q])[:, 1]
    picks = twins(Z[q], ccn[q], Z[c], ccn[c], 50)
    twin_score = np.array([event[c][p].mean() for p in picks])
    hq = np.where(ccn[q] == HAHNEMANN)[0][0]
    n = q.sum()
    cut = n // 10
    for label, s in (("twins", twin_score), ("logistic", prob), ("margin alone", -Z[q][:, 0])):
        rank = (s > s[hq]).sum() + 1
        threshold = np.sort(s)[::-1][cut - 1]
        print(f"  {label:13s} Hahnemann score {s[hq]:.3f}, rank {rank} of {n}; "
              f"a hospital needed {threshold:.3f} or more to be in the flagged tenth")
    near = [f"{d['name'][c][j].title()} ({year[c][j]})" for j in picks[hq][:8]]
    print("  eight nearest twins: " + "; ".join(near))
    print(f"  of its 50 twins, {int(event[c][picks[hq]].sum())} left Medicare within three years")

    # ------------------------------------------------------------ part 2
    print("\nPART 2. Twins and logistic against single-number baselines")
    print("  Query years 2016, 2018 and 2020 pooled. Top tenth of each year flagged.")
    print("  DSCR is not computable: cost reports carry no principal repayments.")
    names = ["twins", "logistic", "margin alone"] + [f"{b} alone" for b in ("days_cash", "equity_ratio", "altman_z")]
    pooled = {k: {"y": [], "s": []} for k in names}
    for Y in (2016, 2018, 2020):
        q = core_ok & (year == Y)
        c = core_ok & (year <= Y - (WINDOW_YEARS + 1))
        lg = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c], event[c])
        pk = twins(Z[q], ccn[q], Z[c], ccn[c], 50)
        scores = {
            "twins": np.array([event[c][p].mean() for p in pk]),
            "logistic": lg.predict_proba(Z[q])[:, 1],
            "margin alone": -Z[q][:, 0],
        }
        for b in ("days_cash", "equity_ratio", "altman_z"):
            scores[f"{b} alone"] = -B[q][:, EXTRA.index(b)]     # lower is riskier
        for k, s in scores.items():
            ok = ~np.isnan(s)
            pooled[k]["y"].append(event[q][ok])
            pooled[k]["s"].append(rankdata(s[ok]) / ok.sum())
    print(f"  {'method':20s} {'hospitals':>9s} {'exits':>6s} {'AUC':>6s} {'precision':>10s} {'recall':>7s} {'missed':>7s}")
    for k in names:
        y, s = np.concatenate(pooled[k]["y"]), np.concatenate(pooled[k]["s"])
        p, r, fn = at_top_tenth(y, s)
        print(f"  {k:20s} {len(y):9,d} {y.sum():6d} {roc_auc_score(y, s):6.3f} {100 * p:9.1f}% {100 * r:6.1f}% {100 * fn:6.1f}%")
    print("  precision: share of flagged hospitals that left. recall: share of leavers that were flagged.")

    print("\n  Liquidity measures among hospitals reporting no home office, where cash is not held at a parent:")
    no_home = np.array([h[0] is False for h in d["home"]])
    for b in ("days_cash", "equity_ratio", "altman_z"):
        ys, ss = [], []
        for Y in (2016, 2018, 2020):
            q = core_ok & no_home & (year == Y)
            v = -B[q][:, EXTRA.index(b)]
            ok = ~np.isnan(v)
            ys.append(event[q][ok])
            ss.append(rankdata(v[ok]) / ok.sum())
        y, sc = np.concatenate(ys), np.concatenate(ss)
        ms = []
        for Y in (2016, 2018, 2020):
            q = core_ok & no_home & (year == Y)
            ms.append((event[q], rankdata(-Z[q][:, 0]) / q.sum()))
        ym, sm = np.concatenate([m[0] for m in ms]), np.concatenate([m[1] for m in ms])
        print(f"    {b:14s} AUC {roc_auc_score(y, sc):.3f} ({len(y):,} hospitals, {y.sum()} exits); "
              f"margin alone on the same group {roc_auc_score(ym, sm):.3f}")

    # ------------------------------------------------------------ part 3
    print("\nPART 3. Hahnemann's balance sheet, provider level, with its percentile among general acute hospitals")
    print(f"  {'year':5s} {'margin':>14s} {'equity ratio':>14s} {'current ratio':>14s} {'days payable':>14s} {'days cash':>14s}  home office")
    for i in np.where(ccn == HAHNEMANN)[0]:
        y = year[i]
        peers = (year == y) & ~d["partial"]
        cells = [f"{X[i, 0]:6.2f} ({pct_rank(X[peers][:, 0], X[i, 0]):3.0f}%)"]
        for b in ("equity_ratio", "current_ratio", "days_payable", "days_cash"):
            j = EXTRA.index(b)
            v = B[i, j]
            cells.append("        n/a   " if np.isnan(v) else f"{v:7.2f} ({pct_rank(B[peers][:, j], v):3.0f}%)")
        flag, hname = d["home"][i]
        print(f"  {y:<5d} " + " ".join(f"{x:>14s}" for x in cells) + f"  {hname or ('none reported' if flag else 'no home office')}")

    print("\n  Does adding balance sheet measures help? Scored on 2019 and 2021, which the backtest never used.")
    print("  (Those two years are now used as well.)")
    both_ok = core_ok & ~np.isnan(B[:, :len(BALANCE)]).any(axis=1)
    ZB = np.full((len(ccn), len(BALANCE)), np.nan)
    ZB[both_ok] = scale_by_year(B[both_ok][:, :len(BALANCE)], year[both_ok])
    ZA = np.hstack([Z, ZB])
    for Y in (2019, 2021):
        q = both_ok & (year == Y)
        c = both_ok & (year <= Y - (WINDOW_YEARS + 1))
        core = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Z[c], event[c])
        aug = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ZA[c], event[c])
        y = event[q]
        s1, s2 = core.predict_proba(Z[q])[:, 1], aug.predict_proba(ZA[q])[:, 1]
        print(f"  {Y}: {q.sum():,} hospitals with both sets of measures, {y.sum()} exits. "
              f"core axes AUC {roc_auc_score(y, s1):.3f}, recall in top tenth {100 * at_top_tenth(y, s1)[1]:.0f}%; "
              f"with balance sheet AUC {roc_auc_score(y, s2):.3f}, recall {100 * at_top_tenth(y, s2)[1]:.0f}%")
        if Y == 2021:
            w = sorted(zip(BALANCE, aug.coef_[0][len(AXES):]), key=lambda t: -abs(t[1]))
            print("    balance sheet weights: " + ", ".join(f"{a} {b:+.2f}" for a, b in w))
    print(f"  hospital-years with core axes: {core_ok.sum():,}; also with all balance sheet measures: {both_ok.sum():,}")

    # Hahnemann under the augmented model, 2016 report. After the fact; illustration only.
    q = both_ok & (year == 2016)
    c = both_ok & (year <= 2012)
    if (q & (ccn == HAHNEMANN)).any():
        aug = LogisticRegression(max_iter=2000, class_weight="balanced").fit(ZA[c], event[c])
        s = aug.predict_proba(ZA[q])[:, 1]
        hq = np.where(ccn[q] == HAHNEMANN)[0][0]
        print(f"  Hahnemann's 2016 report under the balance sheet model: rank {(s > s[hq]).sum() + 1} of {q.sum()} "
              f"(flagged tenth is the top {q.sum() // 10})")
    else:
        print("  Hahnemann's 2016 report lacks one of the balance sheet measures, so the augmented model cannot score it.")


if __name__ == "__main__":
    main()
