"""Site data for "How it's built": the pipeline described from its own build artifacts, so the page cannot go stale.

    HC_DATA_DIR=<data folder> python -I export/export_architecture.py

Reads dbt/target/manifest.json and run_results.json (from the last `dbt build`), the Ossie metric files,
sources/registry.yml and sources/manifest.json, the export scripts (and the probes they run), and DATA_QUIRKS.md.
Writes site/data/architecture.json: counts, the last build's test results, and a lineage graph
raw files -> dbt models -> export scripts -> site data.

Only files git does not ignore are named, so nothing private reaches the page. The build fails if a headline in
HEADLINES no longer traces to the model it claims.
"""
import collections
import io
import tokenize
import json
import pathlib
import re
import subprocess

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "dbt" / "target"
OUT = ROOT / "site" / "data" / "architecture.json"

# Headline numbers on the site, the data file that carries each, and a model it must trace back to.
HEADLINES = [
    ("Surgery leaving the inpatient admission: implants, supplies and drugs that move with it", "inputs/site_of_care", "raw/opps_rule"),
    ("Hospital cards: margins, payer mix, labor, supply and drug costs for every hospital", "state", "hospital_card_metrics"),
    ("Margin stress test: the 2027 340B drug payment cut, hospital by hospital", "squeeze/hospitals", "fct_hospital_squeeze"),
    ("Device maker recall rates against products on the market", "devices/makers", "maker_metrics"),
    ("Transplant programs: organ acquisition cost per transplant", "transplant/programs", "transplant_program_metrics"),
    ("Follow the dollar: one dose of Keytruda", "dollar/keytruda", "raw/hpt"),
]

# Which script writes which site data file. Declared, then checked: the build fails if a declared file is
# missing or a file on the site has no writer. Two files come from probes run by hand, outside build.sh.
WRITES = {
    "export/export_hospitals.py": ["index", "metrics", "peers", "insights", "state", "meta"],
    "export/export_benchmark.py": ["benchmark"],
    "export/export_squeeze.py": ["squeeze/hospitals", "squeeze/services", "squeeze/summary", "squeeze/systems"],
    "export/export_transplant.py": ["transplant/programs", "transplant/passed_on", "transplant/by_ccn", "transplant/insights"],
    "export/export_devices.py": ["devices/makers", "devices/insights"],
    "export/export_buyers.py": ["buyers/sales", "buyers/summary"],
    "export/export_implants.py": ["implants"],
    "export/export_spending_mix.py": ["inputs/spending_mix"],
    "export/export_site_of_care.py": ["inputs/site_of_care"],
    "export/export_bundle_implants.py": ["inputs/bundle_implants"],
    "export/export_equipment.py": ["inputs/equipment"],
    "export/export_pricing_power.py": ["drugs/pricing_power"],
    "export/export_dollar.py": ["dollar/keytruda"],
    "export/export_ablation.py": ["dollar/ablation"],
    "export/export_joint.py": ["dollar/joint"],
    "probes/drug_fragility_probe.py": ["drugs/fragility"],
    "probes/hpt_field_guide_probe.py": ["pricefiles"],
}
READS = {"export/export_squeeze.py": ["benchmark"]}   # site data one export reads from another

LAYER = {"staging": "Staging", "intermediate": "Intermediate", "marts": "Marts", "squeeze": "Marts", "transplant": "Marts",
         "devices": "Marts", "drugs": "Marts"}


# Only name files that are public in the repository. This page describes the project from its own files,
# so a private one could otherwise be named by accident.
def tracked():
    """Files git tracks or would track: anything ignored (including .git/info/exclude) is left out."""
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return set(out.split())


# The layer comes from the naming convention, so a new model lands in the right column without being
# registered.
def layer_of(node):
    if node["resource_type"] == "seed":
        return "Seeds"
    n = node["name"]
    if n.startswith("stg_"):
        return "Staging"
    if n.startswith("int_"):
        return "Intermediate"
    return "Marts"


# Dependencies are read from the code itself. A list kept by hand would be easier to parse and would be
# wrong after the first change.
RAW_RE = re.compile(r"""raw/([a-z0-9_]+)|["']raw["']\s*/\s*["']([a-z0-9_]+)["']""")
DATA_RE = re.compile(r"""site/data/([A-Za-z0-9_]+)|["']site["']\s*/\s*["']data["']\s*/\s*["']([A-Za-z0-9_.]+)["']|DATA_OUT\s*/\s*["']([a-z_]+)""")
RUN_RE = re.compile(r"""(?:run_path|subprocess\s*\.\s*\w+)\s*\([^\n]*?["']([a-z0-9_]+\.py)["']""")   # probes a script actually runs
IMPORT_RE = re.compile(r"^\s*(?:import|from)\s+([a-z_][a-z0-9_]*)", re.M)


def code_only(text):
    """Source with comments and docstrings removed, so a table named only in prose is not read as a dependency."""
    out, prev = [], tokenize.INDENT
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                continue
            if tok.type == tokenize.STRING and prev in (tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE, tokenize.NL):
                prev = tok.type
                continue                      # a bare string statement: a docstring
            if tok.type not in (tokenize.NL, tokenize.COMMENT):
                prev = tok.type
            out.append(tok.string if tok.type != tokenize.NEWLINE else "\n")
            out.append(" ")
    except tokenize.TokenError:
        return text
    return "".join(out)


def raws(text):
    return {a or b for a, b in RAW_RE.findall(text)}


def main():
    git = tracked()
    m = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
    rr = json.loads((TARGET / "run_results.json").read_text(encoding="utf-8"))
    nodes = {k: v for k, v in m["nodes"].items() if v["resource_type"] in ("model", "seed")}
    tests = [v for v in m["nodes"].values() if v["resource_type"] == "test"]
    names = {v["name"] for v in nodes.values()}

    # Lineage edges.
    # Intent: let any number on the site be traced back to a source file. Method: join dbt's own
    # dependency record with the tables and files each export script mentions.
    edges, kinds = set(), {}
    for k, v in nodes.items():
        kinds[v["name"]] = layer_of(v)
        for up in v["depends_on"].get("nodes", []):
            if up in nodes:
                edges.add((nodes[up]["name"], v["name"]))
        if v["resource_type"] == "model":
            for r in raws(v.get("raw_code", "")):
                kinds[f"raw/{r}"] = "Raw files"
                edges.add((f"raw/{r}", v["name"]))
    # Site data files, keyed "dir/stem" (the per-state card files collapse to "state").
    site_files = set()
    for p in (ROOT / "site" / "data").rglob("*.json"):
        rel = p.relative_to(ROOT / "site" / "data")
        site_files.add("state" if rel.parts[0] == "state" else rel.with_suffix("").as_posix())
    site_files.discard("architecture")
    claimed = [o for outs in WRITES.values() for o in outs]
    by_probe = {o for k, outs in WRITES.items() if k.startswith("probes/") for o in outs}
    missing = sorted(set(claimed) - site_files)
    orphan = sorted(site_files - set(claimed))
    if [x for x in missing if x not in by_probe] or orphan or len(claimed) != len(set(claimed)):
        raise SystemExit(f"WRITES is stale: declared but absent {missing}; on the site but unclaimed {orphan}")
    for x in missing:
        print(f"warning: {x} is written by a probe run by hand and is not on disk; the page will not show it")
    direct = []
    for script, outs in WRITES.items():  # noqa: B007
        p = ROOT / script
        if p.relative_to(ROOT).as_posix() not in git:
            raise SystemExit(f"{script} is ignored by git and cannot be named on the page")
        txt = code_only(p.read_text(encoding="utf-8"))
        probes, seen_mod, todo = [], set(), [(p.parent, txt)]
        while todo:  # follow probes a script runs and local modules it imports, recursively
            here, t = todo.pop()
            for pr in RUN_RE.findall(t):
                pp = ROOT / "probes" / pr
                if pr not in probes and pp.exists() and f"probes/{pr}" in git and pp != p:
                    probes.append(pr)
                    tt = code_only(pp.read_text(encoding="utf-8"))
                    txt += tt
                    todo.append((pp.parent, tt))
            for mod in IMPORT_RE.findall(t):
                mp = here / f"{mod}.py"
                if mod not in seen_mod and mp.exists() and mp != p and mp.relative_to(ROOT).as_posix() in git:
                    seen_mod.add(mod)
                    tt = code_only(mp.read_text(encoding="utf-8"))
                    txt += tt
                    todo.append((mp.parent, tt))
        ex = p.stem.replace("export_", "").replace("_probe", "") + (" (probe)" if script.startswith("probes/") else " (runs a probe)" if probes else "")
        kinds[ex] = "Export"
        for f in READS.get(script, []):
            edges.add((f"site: {f}", ex))
        used = {n for n in names if re.search(rf"\b{n}\b", txt)}
        for n in used:
            edges.add((n, ex))
        rw = raws(txt)
        for r in rw:
            kinds[f"raw/{r}"] = "Raw files"
            edges.add((f"raw/{r}", ex))
        for o in outs:
            kinds[f"site: {o}"] = "Site data"
            edges.add((ex, f"site: {o}"))
        direct.append(dict(script=script, in_build=script.startswith("export/"), models=len(used), raw_direct=sorted(rw), outputs=sorted(outs),
                           runs=probes, imports=sorted(seen_mod)))
    # Drop warehouse nodes that feed nothing on the site, so the graph shows what the pages use.
    keep, frontier = set(), {n for n, k in kinds.items() if k == "Site data"}
    up = collections.defaultdict(set)
    for a, b in edges:
        up[b].add(a)
    while frontier:
        n = frontier.pop()
        if n in keep:
            continue
        keep.add(n)
        frontier |= up[n]
    g_edges = sorted((a, b) for a, b in edges if a in keep and b in keep)
    g_nodes = sorted(({"id": n, "layer": kinds[n]} for n in keep), key=lambda x: x["id"])

    # Headline traces, checked.
    def upstream(n):
        seen, st = set(), [n]
        while st:
            x = st.pop()
            for a in up[x]:
                if a not in seen:
                    seen.add(a)
                    st.append(a)
        return seen
    traces = []
    for label, file, must in HEADLINES:
        key = f"site: {file}"
        if key not in keep:
            raise SystemExit(f"stale headline: {file} is not written by any export")
        anc = upstream(key)
        if must not in anc:
            raise SystemExit(f"stale headline: {file} no longer traces to {must}")
        traces.append(dict(label=label, node=key, path=sorted(anc | {key}),
                           models=sum(1 for a in anc if kinds.get(a) in ("Staging", "Intermediate", "Marts", "Seeds")),
                           raw=sorted(a for a in anc if a.startswith("raw/"))))

    # Ossie.
    ossie = []
    for f in sorted((ROOT / "metrics").glob("*.ossie.yaml")):
        y = yaml.safe_load(f.read_text(encoding="utf-8"))
        target = json.loads(y["custom_extensions"][0]["data"]).get("dbt_model")
        n_metrics = len(y.get("metrics") or []) + sum(len(d.get("metrics") or []) for d in y.get("datasets", []))
        ossie.append(dict(file=f"metrics/{f.name}", name=y["name"], metrics=n_metrics,
                          datasets=len(y.get("datasets", [])), dbt_model=target, in_build=target in names))

    # Sources.
    reg = yaml.safe_load((ROOT / "sources" / "registry.yml").read_text(encoding="utf-8"))
    entries = reg if isinstance(reg, list) else next(v for v in reg.values() if isinstance(v, list))
    fman = json.loads((ROOT / "sources" / "manifest.json").read_text(encoding="utf-8"))
    sources = dict(registry_entries=len(entries), by_status=dict(collections.Counter(e.get("status", "?") for e in entries)),
                   files_logged=len(fman), bytes=sum(v.get("bytes") or 0 for v in fman.values()),
                   with_hash=sum(1 for v in fman.values() if v.get("sha256")))
    # Raw folders the site uses that have no file in the hash log yet (opo_cost files are logged under opo/).
    alias = {"opo_cost": "opo", "hcris": "hcris_hosp10"}   # raw folder -> its name in the download log, where they differ
    logged = {k.split("/")[0] for k in fman}
    used_raw = sorted({n[4:] for n in keep if n.startswith("raw/")})
    sources["raw_folders_used"] = len(used_raw)
    sources["raw_unlogged"] = [r for r in used_raw if alias.get(r, r) not in logged]
    used_logged = {alias.get(r, r) for r in used_raw} & logged
    sources["files_in_used_folders"] = sum(1 for k in fman if k.split("/")[0] in used_logged)
    sources["bytes_in_used_folders"] = sum(v.get("bytes") or 0 for k, v in fman.items() if k.split("/")[0] in used_logged)

    # Last build.
    st = collections.Counter(r["status"] for r in rr["results"])
    tst = collections.Counter(r["status"] for r in rr["results"] if r["unique_id"].startswith("test."))
    warns = [dict(test=r["unique_id"].split(".")[2], message=r.get("message")) for r in rr["results"] if r["status"] == "warn"]
    fails = [r["unique_id"] for r in rr["results"] if r["status"] in ("error", "fail")]
    ran = {r["unique_id"] for r in rr["results"]}
    need = {k for k, v in m["nodes"].items() if v["resource_type"] in ("model", "seed", "test")}
    if need - ran:
        raise SystemExit(f"run_results is missing {len(need - ran)} models, seeds or tests: run a full `dbt build` first")
    tested = {t.get("attached_node") for t in tests} | {d for t in tests for d in t["depends_on"].get("nodes", [])}
    WARN_MEANING = {
        "assert_worksheet_a_lines_sum_to_subtotal": "Filings whose cost lines do not add to the subtotal the hospital itself reported. Kept as filed and counted, not corrected.",
        "assert_transplant_organs_balance": "Transplant worksheets whose organ counts do not balance. Those hospital-years are left out of per-organ costs.",
    }
    for w in warns:
        w["meaning"] = WARN_MEANING.get(w["test"])
    tests_by_kind = collections.Counter("custom check" if not t.get("test_metadata") else t["test_metadata"]["name"] for t in tests)

    # Quirks: the documented traps, by source.
    quirks, sec = [], None
    for line in (ROOT / "DATA_QUIRKS.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            sec = line[3:].strip()
            quirks.append(sec)

    layers = collections.Counter(layer_of(v) for v in nodes.values())
    on_graph = {k for k, v in nodes.items() if v["name"] in keep}
    coverage = dict(tables=len(nodes), tested=len(set(nodes) & tested), on_graph=len(on_graph), on_graph_tested=len(on_graph & tested),
                    untested_on_graph=sorted(nodes[k]["name"] for k in on_graph - tested))

    # One metric end to end: its Ossie definition, the SQL generated from it, the tests on that model, and how the site shows it.
    ox = (ROOT / "metrics" / "hospital_cards.ossie.yaml").read_text(encoding="utf-8").splitlines()
    i0 = next(i for i, l in enumerate(ox) if l.strip() == "- name: supply_share")
    i1 = next(i for i in range(i0 + 1, len(ox)) if ox[i].strip().startswith("- name:"))
    sql = (ROOT / "dbt" / "models" / "marts" / "hospital_card_metrics.sql").read_text(encoding="utf-8").splitlines()
    sql_lines = [l.strip() for l in sql if re.search(r"\bsupply_share\b|as supply_cost\b", l)]
    mnode = next(k for k, v in nodes.items() if v["name"] == "hospital_card_metrics")
    mtests = sorted({(t["test_metadata"]["name"] if t.get("test_metadata") else t["name"]) + (f" on {t['column_name']}" if t.get("column_name") else "")
                     for t in tests if mnode in t["depends_on"].get("nodes", [])})
    meta = json.loads((ROOT / "site" / "data" / "metrics.json").read_text(encoding="utf-8"))
    site_m = next((x for x in meta.get("metrics", []) if x.get("key", x.get("name")) == "supply_share" or x.get("label") == "Supplies and implants"), None)
    example = dict(metric="supply_share", yaml="\n".join(l[6:] if l.startswith("      ") else l for l in ox[i0:i1]), sql=sql_lines, tests=mtests,
                   upstream=sorted(a for a in upstream("hospital_card_metrics") if kinds.get(a) in ("Staging", "Intermediate", "Marts", "Seeds")),
                   site=dict(label=site_m.get("label"), basis=site_m.get("basis"), caveat=site_m.get("caveat")) if site_m else None)
    out = dict(
        generated=rr["metadata"]["generated_at"][:10], dbt_version=m["metadata"]["dbt_version"],
        counts=dict(models=sum(1 for v in nodes.values() if v["resource_type"] == "model"), seeds=layers["Seeds"],
                    tests=len(tests), exports=sum(1 for k in WRITES if k.startswith('export/')), by_layer=dict(layers), tests_by_kind=dict(tests_by_kind.most_common())),
        build=dict(at=rr["metadata"]["generated_at"], passed=st["pass"] + st["success"], warned=st["warn"], failed=st["error"] + st["fail"],
                   skipped=st["skipped"], warns=warns, failures=fails,
                   tests=dict(passed=tst["pass"], warned=tst["warn"], failed=tst["fail"] + tst["error"], skipped=tst["skipped"])),
        ossie=ossie, sources=sources, coverage=coverage, example=example, exports=direct, quirks=quirks, headlines=traces,
        graph=dict(nodes=g_nodes, edges=[list(e) for e in g_edges]),
    )
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("counts", "build", "sources")}, indent=1)[:2500])
    print("ossie", ossie)
    for d in direct:
        print(" ", d)
    for t in traces:
        print("  trace", t["label"][:40], t["node"], t["models"], t["raw"])
    print("graph", len(g_nodes), "nodes", len(g_edges), "edges ->", OUT)


if __name__ == "__main__":
    main()
