"""D3: can hospital price files show which implant makers each hospital uses?

    HC_DATA_DIR=<data folder> python -I probes/implant_brand_probe.py

Implant lines from raw/hpt/rows (ingest/fetch_hpt.py, implants mode). A maker is assigned when a description names the
maker or one of its product lines (dictionary below, word-boundary match, abbreviations included). Rules: THESIS_LOG D3.
"""
import collections
import os
import pathlib
import re

import duckdb

DATA = pathlib.Path(os.environ.get("HC_DATA_DIR", pathlib.Path.home() / "hc-data"))

CAT = {
    "knee": r"\bKNEE\b|\bTKA\b|FEMORAL COMP|\bFEM COMP|TIBIAL (TRAY|BASE|INSERT)|\bTIB (TRAY|BASE|INS)|PATELLA",
    "hip": r"\bHIP\b|ACETAB|\bACET\b|FEMORAL (HEAD|STEM)|\bFEM (HD|HEAD|STEM)\b|\bLNR\b",
    "spine": r"PEDICLE|\bSPIN(E|AL)\b|\bSPN\b|INTERBODY|\bTLIF\b|\bALIF\b|\bACDF\b|\bLLIF\b|\bXLIF\b",
    "cardiac rhythm": r"PACEMAKER|PACEMKR|\bPACER\b|DEFIB|\bICD\b|\bCRT-?[DP]\b|\bIPG\b|LEADLESS",
}
# maker: product lines and spellings seen in item masters
MAKERS = {
    "Stryker": ["STRYKER", "TRIATHLON", "SCORPIO", "ACCOLADE", "INSIGNIA", "TRIDENT", "MDM", "TRITANIUM", "RESTORATION", "EXETER",
                "SECUR-FIT", "SECURFIT", "MAKO", "XIA", "SERRATO", "TRITANIUM", "AERO-C", "LITHIUM", "T2", "GAMMA3", "GAMMA 3", "AXSOS"],
    "Zimmer Biomet": ["ZIMMER", "BIOMET", "PERSONA", "NEXGEN", "NEX GEN", "VANGUARD", "VNGRD", "VNGD", "OXFORD", "TAPERLOC", "G7",
                      "M/L TAPER", "ML TAPER", "ECHO", "AVENIR", "CONTINUUM", "TRILOGY", "ARCOS", "LONGEVITY", "VIVACIT", "REGENEREX",
                      "COMPREHENSIVE", "ZB", "WAGNER", "VERSYS", "VRSA", "TRABECULAR METAL", "ROSA"],
    "DePuy Synthes": ["DEPUY", "SYNTHES", "ATTUNE", "SIGMA", "LCS", "PINNACLE", "PINN", "CORAIL", "SUMMIT", "ACTIS", "TRI-LOCK",
                      "TRILOCK", "EMPHASYS", "GRIPTION", "EXPEDIUM", "VIPER", "CONCORDE", "VELOCITY", "SYMPHONY", "ASR"],
    "Smith+Nephew": ["SMITH", "NEPHEW", "JOURNEY", "LEGION", "GENESIS", "ANTHOLOGY", "POLARSTEM", "R3", "REFLECTION", "SYNERGY",
                     "OXINIUM", "EMPERION", "REDAPT", "CORI", "TRIGEN", "INTERTAN"],
    "Exactech": ["EXACTECH", "OPTETRAK", "TRULIANT", "NOVATION", "EQUINOXE", "ALTEON"],
    "MicroPort/Wright/Lineage": ["MICROPORT", "EVOLUTION", "MEDACTA", "LINEAGE", "PROFEMUR", "DYNASTY", "ADVANCE"],
    "Conformis/restor3d/other knee": ["CONFORMIS", "ITOTAL", "ITUITIVE"],
    "Medtronic": ["MEDTRONIC", "MDT", "CAPSURE", "AZURE", "MICRA", "ADAPTA", "ATTAIN", "EVERA", "VISIA", "CLARIA", "AMPLIA",
                  "COBALT", "CROME", "MAXIMO", "PRIMO", "SPRINT QUATTRO", "SELECTSECURE", "INFUSE", "SOLERA", "CD HORIZON",
                  "VOYAGER", "ADVERSE", "CAPSTONE", "CLYDESDALE", "PRESTIGE", "ENDOSKELETON", "TITAN", "CATALYFT", "ELEVATE",
                  "ADAPTIX", "ANATOMIC PEEK", "DIVERGENCE", "VERTEX", "INFINITY", "CORNERSTONE"],
    "Abbott/St Jude": ["ABBOTT", "ST JUDE", "SJM", "ASSURITY", "ENDURITY", "AVEIR", "GALLANT", "ELLIPSE", "FORTIFY", "QUADRA",
                       "DURATA", "TENDRIL", "OPTISURE", "QUARTET", "UNIFY", "ZEPHYR", "ACCENT", "ALLURE", "EPIC"],
    "Boston Scientific": ["BOSTON SCI", "BSC", "ACCOLADE PACE", "PROPONENT", "ESSENTIO", "ALTRUA", "RESONATE", "PERCIVA",
                          "MOMENTUM", "VIGILANT", "DYNAGEN", "INOGEN", "AUTOGEN", "RELIANCE", "INGEVITY", "ACUITY", "EMBLEM", "SQ-RX"],
    "Biotronik": ["BIOTRONIK", "EDORA", "AMVIA", "ENITRA", "EVITY", "ETRINSA", "ILIVIA", "INTICA", "ACTICOR", "RIVACOR",
                  "PROTEGO", "SOLIA", "SELOX", "PLEXA"],
    "Globus": ["GLOBUS", "CREO", "REVERE", "ELSA", "SABLE", "RISE", "INDEPENDENCE", "COALITION", "HEDRON", "PATRIOT", "FORTIFY I",
               "SIGNATURE", "QUARTEX", "ALTERA", "TRANSITION", "ARIEL", "INTERCONTINENTAL"],
    "NuVasive": ["NUVASIVE", "RELINE", "COROENT", "CORO", "MODULUS", "XLIF", "PRECEPT", "ARMADA", "SPHERX", "CERVICAL ALTERNATIVE",
                 "SIMPLIFY", "PULSE", "ATTRAX"],
    "Alphatec": ["ALPHATEC", "ATEC", "INVICTUS", "IDENTITI", "ZODIAC", "ARSENAL", "TRANSCEND", "BATTALION", "IDYS", "SAFEOP",
                 "TRESTLE"],
    "Orthofix/SeaSpine": ["ORTHOFIX", "SEASPINE", "CONSTRUX", "FORZA", "MARINER", "FIREBIRD", "PHANTOM", "SHORELINE", "WAYPOINT",
                          "REGATTA", "PILLAR", "M6"],
    "Spineart/Life Spine/other spine": ["SPINEART", "LIFE SPINE", "PROLIFT", "CENTURION", "SI-BONE", "IFUSE", "SPINAL ELEMENTS",
                                        "KARMA", "LUCENT", "CHOICE SPINE", "XTANT", "AMENDIA", "ASTURA", "CTL AMEDICA"],
}
# ambiguous tokens assigned only within a category
CAT_ONLY = {"ACCOLADE": "hip", "ACCOLADE PACE": "cardiac rhythm", "EPIC": "cardiac rhythm", "ECHO": "hip", "EVOLUTION": "knee",
            "ADVANCE": "knee", "SUMMIT": "hip", "VELOCITY": "spine", "SYMPHONY": "spine", "TITAN": "spine", "VERTEX": "spine",
            "INFINITY": "spine", "PULSE": "spine", "RISE": "spine", "SIGNATURE": "spine", "TRANSITION": "spine", "MOMENTUM": "cardiac rhythm",
            "ACUITY": "cardiac rhythm", "QUADRA": "cardiac rhythm", "UNIFY": "cardiac rhythm", "ACCENT": "cardiac rhythm", "ALLURE": "cardiac rhythm",
            "SOLIA": "cardiac rhythm", "PRIMO": "cardiac rhythm", "COBALT": "cardiac rhythm", "CROME": "cardiac rhythm", "M6": "spine",
            "G7": "hip", "R3": "hip", "T2": "spine", "MDM": "hip", "ZB": "knee", "MDT": "cardiac rhythm", "BSC": "cardiac rhythm",
            "SIGMA": "knee", "LCS": "knee", "GENESIS": "knee", "JOURNEY": "knee", "LEGION": "knee", "PERSONA": "knee", "OXFORD": "knee",
            "CORO": "spine", "PINN": "hip", "ADAPTA": "cardiac rhythm", "ELEVATE": "spine", "SABLE": "spine", "SPRINT QUATTRO": "cardiac rhythm"}


def build_patterns():
    pats = []
    for mk, toks in MAKERS.items():
        for t in set(toks):
            pats.append((re.compile(r"(?<![A-Z0-9])" + re.escape(t) + r"(?![A-Z0-9])"), mk, t, CAT_ONLY.get(t)))
    pats.sort(key=lambda p: -len(p[2]))  # longest token first (ACCOLADE PACE before ACCOLADE)
    return pats


def assign(dsc, cat, pats):
    hits = set()
    for rx, mk, t, only in pats:
        if only and only != cat:
            continue
        if rx.search(dsc):
            hits.add(mk)
    return hits


def main():
    con = duckdb.connect()
    src = f"read_parquet('{(DATA / 'raw' / 'hpt' / 'rows').as_posix()}/*/*.parquet', union_by_name=true)"
    rows = con.execute(f"""select location, upper(description) dsc, max(gross) gross from {src}
                           where drg is null and description is not null group by 1, 2""").fetchall()
    pats = build_patterns()
    catrx = {c: re.compile(p) for c, p in CAT.items()}
    flags = re.compile(r"^(NO USAGE|DISC|OFF CONTRACT|INACTIVE|DUP USE|DO NOT USE)")
    memo = {}
    per = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, collections.Counter()]))
    examples = collections.defaultdict(list)
    for loc, dsc, gross in rows:
        if flags.match(dsc):
            continue  # retired or off-contract items: not evidence of current use
        for c, rx in catrx.items():
            if not rx.search(dsc):
                continue
            if (dsc, c) not in memo:
                memo[(dsc, c)] = assign(dsc, c, pats)
            h = memo[(dsc, c)]
            p = per[c][loc]
            p[0] += 1
            if len(h) == 1:
                p[1] += 1
                p[2][next(iter(h))] += 1
                if len(examples[c]) < 4000:
                    examples[c].append((dsc, next(iter(h))))
            break
    print("line counts exclude items flagged NO USAGE, DISC, OFF CONTRACT and similar")
    for c in CAT:
        locs = per[c]
        cov = [(loc, v[1] / v[0], v[0], v[2]) for loc, v in locs.items() if v[0] >= 20]
        ok = [x for x in cov if x[1] >= 0.5]
        tot = sum(v[0] for v in locs.values()); asg = sum(v[1] for v in locs.values())
        print(f"\n{c}: hospitals with 20+ lines {len(cov)}; lines {tot:,}, maker assigned {asg:,} ({asg / max(tot, 1):.0%});"
              f" hospitals with half or more assigned: {len(ok)}")
        mk = collections.Counter()
        for v in locs.values():
            mk.update(v[2])
        print("  lines by maker:", ", ".join(f"{m} {n:,}" for m, n in mk.most_common(10)))
        lead = collections.Counter(x[3].most_common(1)[0][0] for x in ok if x[3])
        print("  leading maker at hospitals that pass:", dict(lead.most_common(8)))
    import random
    random.seed(3)
    with open(DATA / "raw" / "hpt" / "implant_brand_check.txt", "w", encoding="utf-8") as fh:
        for c in CAT:
            for dsc, m in random.sample(examples[c], min(30, len(examples[c]))):
                fh.write(f"{c}\t{m}\t{dsc}\n")
    print(f"\nhand-check sample written to {DATA / 'raw' / 'hpt' / 'implant_brand_check.txt'}")


if __name__ == "__main__":
    main()
