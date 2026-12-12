"""US monthly imports by partner country from the UN Comtrade public preview API (no account).

One call per HS6 code per month, cached to $HC_DATA_DIR/raw/comtrade/{hs}/{yyyymm}.json, 3 s apart
(the preview endpoint rate-limits). The preview returns at most 500 records; a month at the cap is
flagged as truncated. Months not yet published return count 0 and are not cached, so a rerun picks
them up.

Usage: python -I ingest/fetch_comtrade.py 901831 901832 [--start 2019-01] [--end 2026-08]
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

D = Path(os.environ["HC_DATA_DIR"]) / "raw/comtrade"
URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS?reporterCode=842&period={p}&cmdCode={hs}&flowCode=M"


def months(start, end):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield f"{y}{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def get(hs, p):
    f = D / hs / f"{p}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    for attempt in range(5):
        time.sleep(3)
        try:
            with urllib.request.urlopen(URL.format(p=p, hs=hs), timeout=60) as r:
                body = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 403:
                sys.exit(f"Comtrade daily quota exceeded at {hs} {p}; rerun tomorrow (cache keeps what arrived)")
            if e.code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            raise
        if body.get("statusCode") == 429:
            time.sleep(5 * (attempt + 1))
            continue
        if body.get("count", 0) == 0:
            return None
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(body), encoding="utf-8")
        return body
    raise RuntimeError(f"rate limited: {hs} {p}")


def main():
    args = sys.argv[1:]
    start, end = "2019-01", "2026-08"
    if "--start" in args:
        i = args.index("--start")
        start = args[i + 1]
        del args[i:i + 2]
    if "--end" in args:
        i = args.index("--end")
        end = args[i + 1]
        del args[i:i + 2]
    for hs in args:
        got = 0
        for p in months(start, end):
            b = get(hs, p)
            if b is None:
                continue
            got += 1
            if b["count"] >= 500:
                print("TRUNCATED", hs, p)
        print(hs, "months", got)


if __name__ == "__main__":
    main()
