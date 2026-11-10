"""Recall linkage probe: what identifies the product in an FDA recall record?

Questions:
  1. Do recall records already carry a product category and device class?
  2. How often does the free text carry a device identifier, a premarket
     number or a model number, and how has that changed over time?
  3. On a sample, how many of those link to FDA device identifier records,
     and does the linked record belong to the same company?

    python probes/recall_linkage_probe.py          # questions 1 and 2
    python probes/recall_linkage_probe.py --api    # also question 3 (about 4 minutes)

Needs HC_DATA_DIR/raw/supplier_probe/recall_text.ndjson, made with:
    python ingest/openfda_to_ndjson.py device-recall.json.zip recall_text.ndjson \
        recalling_firm,res_event_number,product_res_number,product_code,k_numbers,event_date_initiated,product_description,code_info,openfda
"""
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

from supplier_match_probe import clean, company

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
SRC = DATA / "raw" / "supplier_probe"

GTIN = re.compile(r"(?<!\d)(\d{14})(?!\d)")
UDI_WORD = re.compile(r"\bUDI\b|\bGTIN\b|\(01\)", re.I)
MODEL = re.compile(
    r"(?i)(?:model|ref|cat(?:alog)?|part|item)\s*(?:no\.?|number|#)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-\.\/]{3,})"
)


def text(r):
    return (r.get("product_description") or "") + " " + (r.get("code_info") or "")


def udi_search(search):
    """(total, company names of first three records) for a device-record search."""
    url = "https://api.fda.gov/device/udi.json?limit=3&search=" + urllib.parse.quote(search, safe=':+"')
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "healthcare-side-projects-probe/0.1"})
        with urllib.request.urlopen(req) as resp:
            d = json.load(resp)
            return d["meta"]["results"]["total"], [x.get("company_name", "") for x in d["results"]]
    except urllib.error.HTTPError as e:
        return (0, []) if e.code == 404 else (None, [])
    finally:
        time.sleep(1.5)


def same_company(firm, others):
    """Crude agreement check: same curated parent, or same first word."""
    a, first = company(firm), clean(firm).split()[:1]
    return any(company(c) == a or clean(c).split()[:1] == first for c in others)


def main(use_api):
    recs = [json.loads(line) for line in open(SRC / "recall_text.ndjson", encoding="utf-8")]
    n = len(recs)

    coded = sum(1 for r in recs if (r.get("product_code") or "").strip("-"))
    classed = sum(1 for r in recs if (r.get("openfda") or {}).get("device_class"))
    print(f"Recall records: {n:,}")
    print(f"  with an FDA product code: {100 * coded / n:.0f}%")
    print(f"  with device class and specialty already attached: {100 * classed / n:.0f}%")

    print("\nIdentifiers in recall records, by year the recall began:")
    periods = [("all years", "0000", "9999"), ("2003 to 2013", "2003", "2014"),
               ("2014 to 2018", "2014", "2019"), ("2019 to 2022", "2019", "2023"),
               ("2023 to 2026", "2023", "2027")]
    for label, lo, hi in periods:
        rows = [r for r in recs if lo <= (r.get("event_date_initiated") or "")[:4] < hi]
        if not rows:
            continue
        k = len(rows)
        print(f"  {label}: n={k:,}"
              f"  premarket number {100 * sum(1 for r in rows if r.get('k_numbers')) / k:.0f}%"
              f"  14-digit identifier {100 * sum(1 for r in rows if GTIN.search(text(r))) / k:.0f}%"
              f"  mentions UDI or GTIN {100 * sum(1 for r in rows if UDI_WORD.search(text(r))) / k:.0f}%"
              f"  model or catalog pattern {100 * sum(1 for r in rows if MODEL.search(text(r))) / k:.0f}%")

    if not use_api:
        print("\n(run with --api for the linkage sample)")
        return

    random.seed(11)
    sample = random.sample([r for r in recs if (r.get("event_date_initiated") or "") >= "2019"], 80)
    out = []
    for r in sample:
        o = dict(has_k=bool(r.get("k_numbers")), has_g=False, has_m=False,
                 k=False, g=False, m=False, k_same=False, g_same=False, m_same=False)
        if o["has_k"]:
            t, cos = udi_search("premarket_submissions.submission_number:" + r["k_numbers"][0])
            o["k"], o["k_same"] = bool(t), bool(t) and same_company(r["recalling_firm"], cos)
        ids = GTIN.findall(text(r))
        if ids:
            o["has_g"] = True
            t, cos = udi_search(f'identifiers.id:"{ids[0]}"')
            o["g"], o["g_same"] = bool(t), bool(t) and same_company(r["recalling_firm"], cos)
        if not o["k"] and not o["g"]:
            models = MODEL.findall(text(r))
            if models:
                o["has_m"] = True
                m = models[0].strip(".-/")
                t, cos = udi_search(f'version_or_model_number:"{m}"+OR+catalog_number:"{m}"')
                o["m"], o["m_same"] = bool(t), bool(t) and same_company(r["recalling_firm"], cos)
        out.append(o)

    c = lambda key: sum(1 for o in out if o[key])
    print(f"\nLinkage sample: {len(out)} recalled products, 2019 onward")
    print(f"  14-digit identifier in text: present {c('has_g')}, found in device records {c('g')}, same company {c('g_same')}")
    print(f"  premarket number: present {c('has_k')}, found {c('k')}, same company {c('k_same')}")
    print(f"  linked by either: {sum(1 for o in out if o['k'] or o['g'])}")
    print(f"  model or catalog pattern, tried only on the rest: present {c('has_m')}, found {c('m')}, same company {c('m_same')}")
    print(f"  linked by any route: {sum(1 for o in out if o['k'] or o['g'] or o['m'])};"
          f" with the company agreeing: {sum(1 for o in out if o['k_same'] or o['g_same'] or o['m_same'])}")


if __name__ == "__main__":
    main("--api" in sys.argv)
