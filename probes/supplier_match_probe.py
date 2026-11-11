"""Supplier matching probe: can a device maker be followed across sources?

Manufacturer-level sources:
  - FDA device recalls and enforcement reports (openFDA bulk files)
  - FDA device identifier records (openFDA device/udi API)
  - Open Payments reporting entities (CMS summary and profile files)

Medicare's DME files are left out on purpose: their "supplier" is the
billing dealer, pharmacy or practice, not the maker.

    python probes/supplier_match_probe.py            # offline parts
    python probes/supplier_match_probe.py --api      # also the FDA API checks

Expects HC_DATA_DIR/raw/supplier_probe to hold recall.ndjson and
enforcement.ndjson (see ingest/openfda_to_ndjson.py) and the two Open
Payments CSVs named in sources/registry.yml.
"""
import collections
import csv
import json
import os
import pathlib
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
SRC = DATA / "raw" / "supplier_probe"
HERE = pathlib.Path(__file__).resolve().parent
UA = {"User-Agent": "healthcare-side-projects-probe/0.1"}

DROP = set("""INC INCORPORATED CORP CORPORATION LLC LP LLP LTD LIMITED CO COMPANY
GMBH AG SA SAS SARL BV NV KG PLC PTY SPA SRL AB AS OY KK SE
USA US THE OF SUBSIDIARIES SUBSIDIARY DBA""".split())


def clean(name):
    """Upper case; drop any ' - location' tail, punctuation and legal forms."""
    s = (name or "").upper().replace("&", " AND ")
    s = re.split(r"\s+-\s+", s)[0]
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return " ".join(t for t in s.split() if t not in DROP)


PARENTS = []
EXCLUDE = {}   # parent pattern -> names it must not take (an exclude column in the seed)
with open(HERE.parent / "dbt" / "seeds" / "manufacturer_parents.csv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        PARENTS.append((re.compile(row["pattern"]), row["parent"]))
        if row.get("exclude"):
            EXCLUDE[row["pattern"]] = re.compile(row["exclude"])


def company(name):
    """Curated parent if a pattern matches, else the cleaned name itself."""
    c = clean(name)
    for pat, parent in PARENTS:
        ex = EXCLUDE.get(pat.pattern)
        if pat.search(c + " ") and not (ex and ex.search(c + " ")):
            return parent
    return c


def ndjson(fname):
    with open(SRC / fname, encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def api_total(endpoint, search):
    """Number of records matching an openFDA search. None on an unexpected error."""
    query = urllib.parse.quote(search, safe=":+")
    url = f"https://api.fda.gov/device/{endpoint}.json?limit=1&search={query}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r:
            return json.load(r)["meta"]["results"]["total"]
    except urllib.error.HTTPError as e:
        return 0 if e.code == 404 else None
    finally:
        time.sleep(1.6)   # stay under the keyless rate limit


def main(use_api):
    recalls = list(ndjson("recall.ndjson"))
    enforcement = {r["recall_number"]: r for r in ndjson("enforcement.ndjson")}

    # ---- 1. What a "recall" is: products versus events, and class.
    events = {r["res_event_number"] for r in recalls}
    print(f"Recall records (one per recalled product): {len(recalls):,}")
    print(f"Distinct recall events: {len(events):,}")
    linked = [r for r in recalls if r["product_res_number"] in enforcement]
    print(f"Records that link to an enforcement report by product recall number: "
          f"{len(linked):,} ({100 * len(linked) / len(recalls):.0f}%)")
    cls = collections.Counter(enforcement[r["product_res_number"]]["classification"] for r in linked)
    print("  class of linked records:", dict(cls))

    # ---- 2. Name fragmentation inside one source, and the FDA firm number.
    names = collections.Counter(r["recalling_firm"] for r in recalls)
    by_clean = collections.defaultdict(set)
    by_company = collections.defaultdict(set)
    for n in names:
        by_clean[clean(n)].add(n)
        by_company[company(n)].add(n)
    print(f"\nDistinct firm spellings: {len(names):,}; after cleaning: {len(by_clean):,}; "
          f"after the curated parent list: {len(by_company):,}")
    fei_names = collections.defaultdict(set)
    name_feis = collections.defaultdict(set)
    for r in recalls:
        if r["firm_fei_number"]:
            fei_names[r["firm_fei_number"]].add(clean(r["recalling_firm"]))
            name_feis[clean(r["recalling_firm"])].add(r["firm_fei_number"])
    has_fei = sum(1 for r in recalls if r["firm_fei_number"])
    print(f"Records with an FDA firm number: {100 * has_fei / len(recalls):.0f}%. "
          f"Firm numbers carrying more than one cleaned name: "
          f"{sum(1 for v in fei_names.values() if len(v) > 1):,} of {len(fei_names):,}. "
          f"Cleaned names spread over more than one firm number: "
          f"{sum(1 for v in name_feis.values() if len(v) > 1):,} of {len(name_feis):,}.")

    # ---- 3. Companies ranked by recall events (not products).
    ev_company = collections.defaultdict(set)
    ev_class1 = collections.defaultdict(set)
    for r in recalls:
        co = company(r["recalling_firm"])
        ev_company[co].add(r["res_event_number"])
        e = enforcement.get(r["product_res_number"])
        if e and e["classification"] == "Class I":
            ev_class1[co].add(r["res_event_number"])
    ranked = sorted(ev_company, key=lambda k: -len(ev_company[k]))
    top50 = ranked[:50]
    total_events = len(events)
    print(f"\nTop 50 companies hold {100 * sum(len(ev_company[c]) for c in top50) / total_events:.0f}% "
          f"of all recall events. Top 10 by events (events, class I events, spellings):")
    for c in ranked[:10]:
        print(f"  {c}: {len(ev_company[c]):,}, {len(ev_class1[c]):,}, {len(by_company[c])}")

    # ---- 4. Open Payments match, company level, exact cleaned name only.
    op_names = collections.defaultdict(set)
    with open(SRC / "op_reporting_entity_profile.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            for k, v in row.items():
                if "Name" in k and v:
                    op_names[row["AMGPO_Making_Payment_ID"]].add(v)
    op_clean = collections.defaultdict(set)      # cleaned name -> entity ids
    op_company = collections.defaultdict(set)    # company -> entity ids
    for i, ns in op_names.items():
        for n in ns:
            op_clean[clean(n)].add(i)
            op_company[company(n)].add(i)

    def match(co):
        """Entity ids matched by exact cleaned spelling, then by curated parent."""
        exact = set()
        for n in by_company[co]:
            exact |= op_clean.get(clean(n), set())
        return exact, op_company.get(co, set())

    n_exact = n_parent = ev_exact = ev_parent = 0
    pairs, misses = [], []
    for co in top50:
        exact, parent = match(co)
        ev = len(ev_company[co])
        if exact:
            n_exact += 1
            ev_exact += ev
        if exact or parent:
            n_parent += 1
            ev_parent += ev
            ids = exact or parent
            pairs.append((co, sorted({sorted(op_names[i])[0] for i in ids})[:3], len(ids)))
        else:
            misses.append(co)
    ev_top = sum(len(ev_company[c]) for c in top50)
    print(f"\nTop 50 recall companies found in Open Payments ({len(op_names):,} reporting entities):")
    print(f"  by an exact cleaned spelling: {n_exact} of 50 ({100 * ev_exact / ev_top:.0f}% of their events)")
    print(f"  adding the curated parent list: {n_parent} of 50 ({100 * ev_parent / ev_top:.0f}% of their events)")
    print("  not found:", "; ".join(misses))
    print("  matched pairs (recall company -> Open Payments names, entity count):")
    for co, ns, k in pairs:
        print(f"    {co} -> {ns} [{k}]")

    # ---- 5. A hard key inside FDA: premarket (510(k)) numbers.
    with_k = [r for r in recalls if r["k_numbers"]]
    print(f"\nRecall records carrying a premarket (510(k)) number: {100 * len(with_k) / len(recalls):.0f}%")

    if not use_api:
        print("\n(run with --api for the device-record checks)")
        return

    random.seed(7)
    sample = random.sample([r for r in with_k if (r["event_date_initiated"] or "") >= "2018"], 60)
    found = 0
    for r in sample:
        t = api_total("udi", "premarket_submissions.submission_number:" + r["k_numbers"][0])
        found += 1 if t else 0
    print(f"Sample of 60 recalled products since 2018: premarket number found in device records for {found}")

    hits = 0
    none = []
    for co in top50:
        spelling = max(by_company[co], key=lambda n: names[n])
        phrase = "+AND+".join("company_name:" + t for t in clean(spelling).split())
        t = api_total("udi", phrase)
        if t:
            hits += 1
        else:
            none.append(co)
    print(f"Top 50 recall companies with device records under their most common spelling: {hits} of 50")
    print("  none found:", "; ".join(none))


if __name__ == "__main__":
    main("--api" in sys.argv)
