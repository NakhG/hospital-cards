"""T25: is an FDA action against a generic injectable maker followed by shortages of the drugs it makes?

    HC_DATA_DIR=<data folder> python -I probes/plant_action_shortage_probe.py

Exposure R (main): a class I or II recall, for a manufacturing-quality reason, of any injectable the maker recalled
(stg_fda_drug_recall). Exposure W (2021 on, incomplete, no verdict): a drug CGMP warning letter (stg_fda_warning_letter).
Makers, molecules, shortage snapshots and prices reuse probes/drug_fragility_probe.py (T10). Rules: THESIS_LOG.md T25.
"""
import collections
import datetime
import importlib.util
import os
import pathlib

import duckdb
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("t10", HERE / "drug_fragility_probe.py")
t10 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t10)
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
rng = np.random.default_rng(25)
Q0, Q1 = (2015, 1), (2026, 2)


def qidx(y, q): return y * 4 + (q - 1)
def qof(d): return qidx(d.year, (d.month - 1) // 3 + 1)
def qname(i): return f"{i // 4}Q{i % 4 + 1}"


def makers_by_year():
    """{year: {molecule: set(parent)}} for the T10 generic universe (molecules with a generic NDC in that year's crosswalk)."""
    apps, inj_anda = t10.load_ob()
    ndc = t10.load_ndc()
    xfiles = t10.asp_dirs("x")
    out = {}
    for y in range(2014, 2027):
        q, path = t10.nearest(xfiles, y)
        if not path:
            continue
        rows = t10.crosswalk(path)
        votes = collections.defaultdict(collections.Counter)
        for r in rows:
            nd = ndc.get(r["ndc9"])
            r["appinfo"] = (nd["app"], apps[nd["app"]]) if nd and nd["app"] and nd["app"] in apps else None
            r["bla"] = bool(nd and nd["bla"])
            if r["appinfo"]:
                for k in r["appinfo"][1]["keys"]:
                    votes[r["code"]][k] += 1
        cm = {c: v.most_common(1)[0][0] for c, v in votes.items()}
        M, G = collections.defaultdict(set), set()
        for r in rows:
            k = cm.get(r["code"])
            if not k or k not in inj_anda or r["bla"]:
                continue
            if r["appinfo"]:
                (at, _), a = r["appinfo"]
                if k not in a["keys"] or not a["inj"]:
                    continue
                M[k].add(t10.parent(a["full"] or a["applicant"]))
                if at == "A":
                    G.add(k)
            else:
                M[k].add(t10.parent(r["labeler"]))
        out[y] = {k: v for k, v in M.items() if k in G}
    return out


def shortage_quarters():
    """{molecule: set(quarter index listed Current as an injectable or unformed entry)}, and the quarters with captures."""
    snaps = t10.snapshots()
    listed = collections.defaultdict(set)
    for d, cur in snaps.items():
        for k, forms in cur.items():
            if {f for f, _ in forms} & {"inj", "unk"}:
                listed[k].add(qof(d))
    return listed, {qof(d) for d in snaps}


def main():
    con = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    rec = con.execute("""select recalling_firm, report_date, recall_class, openfda_generic_name, product_description
                         from stg_fda_drug_recall where is_injectable and is_quality_reason and recall_class <= 2""").fetchall()
    wl = con.execute("select company_name, posted_date from stg_fda_warning_letter where is_drug_cgmp").fetchall()

    MK = makers_by_year()
    listed, covered = shortage_quarters()
    all_parents = set().union(*[p for y in MK.values() for p in y.values()])
    print(f"maker universe: {len(all_parents)} parents, {len(set().union(*[set(v) for v in MK.values()]))} molecules")
    print(f"quarters with shortage captures {len(covered)} of {qidx(*Q1) + 3 - qidx(*Q0) + 1} from {qname(qidx(*Q0))}")

    # events: parent -> {quarter: [molecule of the recalled product]}
    def events(rows, has_product):
        ev, firms, unmatched = collections.defaultdict(lambda: collections.defaultdict(list)), collections.Counter(), collections.Counter()
        for r in rows:
            firm, d = r[0], r[1]
            if not d:
                continue
            p = t10.parent(firm)
            firms[p] += 1
            if p not in all_parents:
                unmatched[firm] += 1
                continue
            mol = t10.mol_key(r[3]) if has_product and r[3] else (t10.mol_key(r[4].split(",")[0]) if has_product else "")
            ev[p][qof(d)].append(mol)
        return ev, firms, unmatched

    R, rf, ru = events(rec, True)
    W, wf, wu = events(wl, False)
    nr = sum(rf.values())
    print(f"\nTEST 1 coverage, recalls: {nr:,} injectable quality class I/II recalls; mapped to a maker parent "
          f"{nr - sum(ru.values()):,} ({1 - sum(ru.values()) / nr:.0%})")
    print("  top unmatched firms:", "; ".join(f"{f} [{n}]" for f, n in ru.most_common(25)))
    print("  mapped parents by recalls:", "; ".join(f"{p} [{sum(len(v) for v in R[p].values())}]"
                                                    for p in sorted(R, key=lambda p: -sum(len(v) for v in R[p].values()))[:20]))
    nw = sum(wf.values())
    print(f"coverage, warning letters (2021 on, incomplete): {nw} drug CGMP letters; mapped {nw - sum(wu.values())}")

    # panel
    panel = []
    for qi in range(qidx(*Q0), qidx(*Q1) + 1):
        y = qi // 4
        mk = MK.get(y) or MK.get(y - 1)
        for k, parents in mk.items():
            L = listed.get(k, set())
            if any(x in L for x in range(qi - 4, qi + 1)):
                continue  # already short or short within the year: not at risk of a new onset
            y2 = int(bool(L & {qi + 1, qi + 2}))
            y4 = int(bool(L & {qi + 1, qi + 2, qi + 3, qi + 4}))
            evr = [p for p in parents if qi in R.get(p, {})]
            evr_other = [p for p in parents if any(m != k for m in R.get(p, {}).get(qi, []))]
            plc = [p for p in parents if (qi - 4) in R.get(p, {})]
            evw = [p for p in parents if qi in W.get(p, {})]
            n = len(parents)
            panel.append(dict(k=k, q=qi, yr=y, n=n, nb="1" if n == 1 else "2" if n == 2 else "3" if n == 3 else "4+",
                              y=y2, y4=y4, R=bool(evr), Ro=bool(evr_other), P=bool(plc), W=bool(evw), par=set(evr)))
    P = panel
    print(f"\npanel molecule-quarters {len(P):,}, molecules {len({p['k'] for p in P})}, onset in 2 quarters {np.mean([p['y'] for p in P]):.2%}")

    def rr(rows, fld, out="y"):
        e = [r[out] for r in rows if r[fld]]
        u = [r[out] for r in rows if not r[fld]]
        if not e or not u or np.mean(u) == 0:
            return float("nan"), np.mean(e) if e else float("nan"), np.mean(u) if u else float("nan"), len(e), sum(e)
        return np.mean(e) / np.mean(u), np.mean(e), np.mean(u), len(e), sum(e)

    def boot(rows, fld, out="y", B=2000):
        by = collections.defaultdict(list)
        for r in rows:
            by[r["k"]].append(r)
        ks = list(by)
        v = []
        for _ in range(B):
            s = [r for k in rng.choice(ks, len(ks)) for r in by[k]]
            x = rr(s, fld, out)[0]
            if np.isfinite(x):
                v.append(x)
        return np.percentile(v, [2.5, 97.5])

    def mh(rows, fld):
        num = den = 0.0
        strata = collections.defaultdict(list)
        for r in rows:
            strata[(r["yr"], r["nb"])].append(r)
        for s in strata.values():
            a = sum(r["y"] for r in s if r[fld]); n1 = sum(1 for r in s if r[fld])
            c = sum(r["y"] for r in s if not r[fld]); n0 = sum(1 for r in s if not r[fld])
            N = n1 + n0
            if N:
                num += a * n0 / N; den += c * n1 / N
        return num / den if den else float("nan")

    def show(label, rows, fld, out="y", B=2000):
        x = rr(rows, fld, out)
        ci = boot(rows, fld, out, B)
        print(f"  {label}: RR {x[0]:.2f} ({x[1]:.2%} exposed, n {x[3]}, onsets {x[4]}; vs {x[2]:.2%}), 95% {ci[0]:.2f} to {ci[1]:.2f}")
        return x, ci

    print("\nTEST 2 main, exposure R (quality recall at a maker in quarter q), onset in q+1..q+2")
    main_x, main_ci = show("R", P, "R")
    print(f"  Mantel-Haenszel by year and maker count: {mh(P, 'R'):.2f}")
    show("R, onset in q+1..q+4 (secondary)", P, "R", "y4", 1000)
    print("TEST 3 persistence")
    for lab, f in (("2015-2019", lambda r: r["yr"] <= 2019), ("2020-2026", lambda r: r["yr"] >= 2020)):
        show(lab, [r for r in P if f(r)], "R", "y", 1000)
    print("TEST 4a leave one parent out (each of the five most-exposed)")
    top = collections.Counter(p for r in P if r["R"] for p in r["par"]).most_common(5)
    for p, n in top:
        s = [r for r in P if p not in r["par"] or len(r["par"]) > 1]
        s = [dict(r, R=bool(r["par"] - {p})) for r in s]
        show(f"without {p} ({n} exposed quarters)", s, "R", "y", 500)
    print("TEST 4b placebo: recall four quarters earlier (q-4)")
    show("placebo q-4", P, "P", "y", 1000)
    print("TEST 4c recalls of other molecules only")
    show("R, other molecules", P, "Ro", "y", 1000)
    print("Exposure W, warning letters 2021 on (incomplete, no verdict)")
    show("W", [r for r in P if r["yr"] >= 2021], "W", "y", 500)

    print("\nTEST 5 timing")
    onsets = [(r["k"], r["q"] + 1) for r in P if r["y"] and not any(x["k"] == r["k"] and x["q"] == r["q"] - 1 and x["y"] for x in P)]
    exp_on = [r for r in P if r["R"] and r["y"]]
    print(f"  exposed molecule-quarters followed by an onset: {len(exp_on)}")
    first_on = {}
    for r in P:
        if r["y"]:
            L = listed[r["k"]]
            q = min(x for x in L if x > r["q"])
            first_on.setdefault((r["k"], q), r)
    warned = sum(1 for (k, q) in first_on if any(x["R"] for x in P if x["k"] == k and q - 2 <= x["q"] < q))
    print(f"  onsets in the panel {len(first_on)}; preceded by a maker quality recall within two quarters: {warned} ({warned / max(1, len(first_on)):.0%})")


if __name__ == "__main__":
    main()
