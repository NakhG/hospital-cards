"""Match a price file's location to a CMS provider number (CCN), only among the hospitals AHRQ lists in that system.

Matching on name across all hospitals sent Texas St. Luke's files to Pennsylvania and pooled Burbank, Eureka and
Orange under one CCN (methods review, December 2026). Candidates are now limited to the file's own system; the
location name and the legal entity name in the file are both tried, and the better score wins.

    from hpt_match import matcher; ccn = matcher(con); ccn("providence", location, hospital_name)
"""
import re, functools

SYSTEMS = {"commonspirit": "CommonSpirit Health", "providence": "Providence"}
STOP = {"HOSPITAL", "MEDICAL", "CENTER", "CTR", "MED", "THE", "OF", "AND", "HEALTH", "REGIONAL", "COMMUNITY", "INC", "LLC", "ST", "SAINT",
        "MEMORIAL", "CHI", "DIGNITY", "PROVIDENCE", "CORPORATION", "SERVICES", "SYSTEM", "CAMPUS"}
tok = lambda s: {w for w in re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"['’]", "", (s or "").upper())).split() if w not in STOP and len(w) > 2}


# Locations whose best match is wrong or shared with a sibling campus, checked by eye against name, city and state
# (December 2026 audit). Left unmatched rather than guessed. Every remaining CCN belongs to exactly one location.
REJECT = {
    "CHI Memorial Hospital Hixson", "Continuing Care Hospital", "CHI Saint Joseph Health - Saint Joseph Hospital",
    "St. Joseph Health Burleson Hospital", "St. Joseph Health Center - Grimes", "St. Joseph Health College Station Hospital",
    "St. Joseph Health Madison Hospital", "St. Joseph Health Regional Hospital", "CHI St. Vincent", "CHI St. Vincent Morrilton",
    "Community Hospital San Bernardino", "St. Luke's Health Memorial San Augustine", "Dominican Hospital", "Rose de Lima Hospital",
    "St. Elizabeth Community Hospital", "St. John's Camarillo Hospital", "St. Luke's Health - Springwoods Village Hospital",
    "St. Mary Medical Center", "Covenant Children's Hospital", "Covenant Health Emergency Center - Quaker Ave", "Covenant Specialty Hospital",
    "Grace Surgical Hospital", "Kadlec Freestanding Emergency Room", "St Elias Specialty Hospital", "Providence Hood River Memorial Hospital",
    "Providence Seaside Hospital", "Providence Seward Hospital", "Providence Valdez Medical Center", "Providence Portland Medical Center",
    "Providence St Joseph Hospital", "Providence St Joseph Medical Center", "Providence St Mary Medical Center",
    "Swedish Medical Center - Redmond Campus",
    # second pass, after candidate order was fixed (ties had been broken by query order): sibling campuses sharing a CCN
    "St Mary Medical Center", "Providence Saint Joseph Medical Center", "CHI Saint Joseph Health - Flaget Memorial Hospital",
    "CHI Saint Joseph Health - Saint Joseph Berea", "CHI Saint Joseph Health - Saint Joseph Jessamine",
    "St. Joseph's Behavioral Health Center", "Mercy Medical Center Mt. Shasta"}


def matcher(con, threshold=0.5):
    cand = {}
    for sysn, name in SYSTEMS.items():
        cand[sysn] = [(c, tok(n) | tok(city)) for c, n, city in con.sql(f"""
            select h.ccn, h.hospital_name, h.city from fct_hospital_squeeze h join stg_ahrq_hospital a using (ccn)
            where h.is_current and a.ahrq_system_name = '{name}' order by h.ccn""").fetchall()]

    @functools.lru_cache(maxsize=None)
    def ccn(system, location, hospital_name=None):
        if location in REJECT: return None
        best, score = None, 0.0
        for q in (tok(location), tok(hospital_name)):
            if not q: continue                          # candidates are in CCN order, so ties resolve the same way every run
            for c, t in cand.get(system, []):
                s = len(q & t) / max(1, len(q))          # share of the file's name words found in the hospital's name or city
                if s > score: best, score = c, s
        return best if score >= threshold else None
    return ccn
