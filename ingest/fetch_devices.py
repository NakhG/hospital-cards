"""Download the device maker sources and convert them to Parquet.

Usage (from the repo root, with the project virtualenv's python):
    python ingest/fetch_devices.py download   # fetch whatever is missing, then convert
    python ingest/fetch_devices.py refresh    # fetch everything again, then convert
    python ingest/fetch_devices.py convert    # rebuild Parquet from the zips on disk

Data lands in HC_DATA_DIR/raw/devices (default ~/hc-data), outside the repo.
Every file fetched is recorded in sources/manifest.json under "devices/...".

FDA files (openFDA bulk downloads). URLs are resolved from FDA's own index,
https://api.fda.gov/download.json, so they survive reissues:
  recall          one record per recalled product; grouped into events by res_event_number
  enforcement     one record per product recall number; carries the recall class
  510k            premarket notifications (clearances)
  pma             premarket approvals, originals and supplements
  classification  the product code table: device class, review panel, implant flag

Open Payments (CMS): payments grouped by reporting entity per program year, and
the reporting entity profile with alternate names. The summary-report folder
name changes with each publication; set OPEN_PAYMENTS_FOLDER to move it.

Each FDA zip holds one JSON document with a "results" array. It is streamed,
flattened to the fields listed in FIELDS (nested openfda fields become
openfda_<name>; lists are kept as JSON text) and written to <name>.parquet.
"""
import datetime
import hashlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile

import duckdb

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))
RAW = DATA / "raw" / "devices"
LEGACY = DATA / "raw" / "supplier_probe"      # where the probes left the first copies
MANIFEST = REPO / "sources" / "manifest.json"
FDA_INDEX = "https://api.fda.gov/download.json"
UA = {"User-Agent": "healthcare-side-projects-fetch/0.1"}

OPEN_PAYMENTS_FOLDER = os.environ.get(
    "OPEN_PAYMENTS_FOLDER", "https://download.cms.gov/openpayments/SMRY_RPTS_P06302026_06032026")
OPEN_PAYMENTS = {
    "op_entity_summary.csv": "PBLCTN_RPTG_ORG_SMRY_P06302026_06032026.csv",
    "op_entity_profile.csv": "PBLCTN_RPTG_ORG_PRFL_SRCH_P06302026_06032026.csv",
}
LEGACY_NAMES = {
    "device-recall.json.zip": "device-recall.json.zip",
    "device-enforcement.json.zip": "device-enforcement.json.zip",
    "op_entity_summary.csv": "op_reporting_entity_summary.csv",
    "op_entity_profile.csv": "op_reporting_entity_profile.csv",
}

FIELDS = {
    "recall": ["res_event_number", "product_res_number", "cfres_id", "recalling_firm", "firm_fei_number",
               "product_code", "k_numbers", "pma_numbers", "event_date_initiated", "event_date_posted",
               "event_date_terminated", "event_date_created", "recall_status", "root_cause_description",
               "product_quantity", "openfda.device_class", "openfda.medical_specialty_description",
               "openfda.device_name", "openfda.regulation_number"],
    "enforcement": ["recall_number", "event_id", "recalling_firm", "classification", "status",
                    "recall_initiation_date", "center_classification_date", "termination_date", "report_date",
                    "voluntary_mandated", "product_quantity", "country"],
    "510k": ["k_number", "applicant", "decision_date", "decision_code", "date_received", "advisory_committee",
             "product_code", "clearance_type", "third_party_flag", "openfda.device_class"],
    "pma": ["pma_number", "supplement_number", "supplement_type", "supplement_reason", "applicant",
            "decision_date", "decision_code", "date_received", "advisory_committee", "product_code"],
    "classification": ["product_code", "device_class", "device_name", "medical_specialty",
                       "medical_specialty_description", "review_panel", "regulation_number", "implant_flag",
                       "life_sustain_support_flag", "submission_type_id"],
}


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


def save_manifest(m):
    MANIFEST.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest):
    """Stream url to dest. Returns manifest metadata for the file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256()
    size = 0
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r, open(tmp, "wb") as f:
        last_modified = r.headers.get("Last-Modified")
        while chunk := r.read(1 << 20):
            f.write(chunk)
            sha.update(chunk)
            size += len(chunk)
    tmp.replace(dest)
    return {"url": url, "bytes": size, "sha256": sha.hexdigest(), "last_modified": last_modified,
            "retrieved": datetime.date.today().isoformat()}


def fda_urls():
    """endpoint -> (zip url, record count FDA states) from FDA's download index."""
    idx_path = RAW / "fda_download.json"
    download(FDA_INDEX, idx_path)
    device = json.loads(idx_path.read_text(encoding="utf-8"))["results"]["device"]
    out = {}
    for name in FIELDS:
        parts = device[name]["partitions"]
        if len(parts) != 1:
            raise SystemExit(f"{name}: expected one partition, FDA lists {len(parts)}")
        out[name] = (parts[0]["file"], device[name]["total_records"])
    return out


# Files already on disk are kept unless a refresh is asked for, so a rebuild gives the same answer until
# someone chooses newer data.
def fetch(refresh):
    manifest = load_manifest()
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = {f"device-{name}.json.zip": (url, n) for name, (url, n) in fda_urls().items()}
    wanted.update({local: (f"{OPEN_PAYMENTS_FOLDER}/{remote}", None) for local, remote in OPEN_PAYMENTS.items()})
    for local, (url, stated) in wanted.items():
        dest = RAW / local
        key = f"devices/{local}"
        legacy = LEGACY / LEGACY_NAMES.get(local, "_none_")
        if dest.exists() and not refresh:
            print(f"{local}: on disk, kept")
            continue
        if not refresh and legacy.exists():
            # same file the probes fetched; reuse it and carry over its provenance
            shutil.copyfile(legacy, dest)
            meta = dict(manifest.get(f"supplier_probe/{legacy.name}", {"url": url}))
            meta.update({"bytes": dest.stat().st_size, "sha256": sha256(dest), "copied_from": "$HC_DATA_DIR/" + legacy.relative_to(DATA).as_posix()})
        else:
            meta = download(url, dest)
        if stated is not None:
            meta["records_stated_by_fda"] = stated
        manifest[key] = meta
        save_manifest(manifest)
        print(f"{local}: {meta['bytes']:,} bytes")


# Read one record at a time. These files are too large to load whole on a laptop.
def stream_results(zip_path):
    """Yield each object of the 'results' array in an openFDA bulk zip without loading it whole."""
    dec = json.JSONDecoder()
    with zipfile.ZipFile(zip_path) as z, z.open(z.namelist()[0]) as raw:
        f = io.TextIOWrapper(raw, encoding="utf-8")
        buf = ""
        while '"results"' not in buf:
            chunk = f.read(1 << 20)
            if not chunk:
                return
            buf += chunk
        buf = buf[buf.index("[", buf.index('"results"')) + 1:]
        while True:
            buf = buf.lstrip(" \r\n\t,")
            if buf.startswith("]"):
                return
            try:
                obj, end = dec.raw_decode(buf)
            except json.JSONDecodeError:
                chunk = f.read(1 << 20)
                if not chunk:
                    raise SystemExit(f"{zip_path.name}: truncated JSON")
                buf += chunk
                continue
            yield obj
            buf = buf[end:]
            if len(buf) < (1 << 16):
                buf += f.read(1 << 20)


def flat(obj, fields):
    row = {}
    for fld in fields:
        if fld.startswith("openfda."):
            v = (obj.get("openfda") or {}).get(fld.split(".", 1)[1])
            name = "openfda_" + fld.split(".", 1)[1]
        else:
            v, name = obj.get(fld), fld
        if isinstance(v, (list, dict)):
            v = json.dumps(v)
        elif v is not None and not isinstance(v, str):
            v = str(v)
        row[name] = v
    return row


# Check the number of records read against the number the FDA states, so a file cut short is noticed.
def convert():
    manifest = load_manifest()
    con = duckdb.connect()
    for name, fields in FIELDS.items():
        zip_path = RAW / f"device-{name}.json.zip"
        out = RAW / f"{name}.parquet"
        cols = [("openfda_" + f.split(".", 1)[1]) if f.startswith("openfda.") else f for f in fields]
        with tempfile.TemporaryDirectory() as td:
            nd = pathlib.Path(td) / f"{name}.ndjson"
            n = 0
            with open(nd, "w", encoding="utf-8") as w:
                for obj in stream_results(zip_path):
                    w.write(json.dumps(flat(obj, fields)) + "\n")
                    n += 1
            spec = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in cols) + "}"
            con.execute(f"copy (select * from read_json(?, format='newline_delimited', columns={spec})) "
                        f"to '{out.as_posix()}' (format parquet, compression zstd)", [nd.as_posix()])
        rows = con.execute(f"select count(*) from '{out.as_posix()}'").fetchall()[0][0]
        meta = manifest.setdefault(f"devices/device-{name}.json.zip", {})
        meta["rows"] = rows
        stated = meta.get("records_stated_by_fda")
        flag = "" if stated in (None, rows) else f"  (FDA index states {stated:,})"
        print(f"{name}: {rows:,} records -> {out.name}{flag}", flush=True)
    for local in OPEN_PAYMENTS:
        src = RAW / local
        out = RAW / local.replace(".csv", ".parquet")
        con.execute(f"copy (select * from read_csv(?, all_varchar=true, header=true)) "
                    f"to '{out.as_posix()}' (format parquet, compression zstd)", [src.as_posix()])
        rows = con.execute(f"select count(*) from '{out.as_posix()}'").fetchall()[0][0]
        manifest.setdefault(f"devices/{local}", {})["rows"] = rows
        print(f"{local}: {rows:,} rows -> {out.name}")
    con.close()
    save_manifest(manifest)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("download", "refresh"):
        fetch(refresh=cmd == "refresh")
        convert()
    elif cmd == "convert":
        convert()
    else:
        sys.exit(__doc__)
