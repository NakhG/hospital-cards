"""Check the supply chain game's situation banks (site/game/bank_*.json) against site/game/AUTHORING.md rules.
python -I scripts/check_game_bank.py"""
import collections, glob, json, re, sys
from pathlib import Path
G = Path(__file__).resolve().parents[1] / "site" / "game"
P = json.load(open(G / "players.json", encoding="utf-8"))
plays = {p["id"]: {x["id"] for x in p["plays"]} for p in P["players"]}
bad = re.compile(r"[\u2013\u2014]|\bscam|\bfraud|\bbleeding|\bnot (just|only) .{1,40}\bbut\b|, it['\u2019]s ", re.I)
names = re.compile(r"\b(Medline|Cardinal|Owens|Accendra|McKesson|Vizient|Premier|HealthTrust|Medtronic|Stryker|Zimmer|Abbott|Boston Scientific|Johnson|J&J|Smith ?& ?Nephew|Becton|BD|Baxter|HCA|CommonSpirit|Ascension|Kaiser|Providence)\b")
errs, by_role, seen, best_pos = [], collections.Counter(), set(), collections.Counter()
for f in sorted(G.glob("bank_*.json")) + sorted(G.glob("y2032/bank_*.json")):
    for s in json.load(open(f, encoding="utf-8")):
        sid = s.get("id", "?"); e = lambda m: errs.append(f"{f.name} {sid}: {m}")
        if sid in seen: e("duplicate id")
        seen.add(sid); by_role[s.get("role")] += 1
        if s.get("play") not in plays.get(s.get("role"), set()): e("unknown role/play")
        if "y2032" in str(f) and (s.get("year") != 2032 or not isinstance(s.get("trend"), int) or not 1 <= s["trend"] <= 18): e("2032 situation needs year 2032 and trend 1 to 18")
        for k in ("title", "situation", "options"):
            if not s.get(k): e(f"missing {k}")
        o = s.get("options", [])
        if not 3 <= len(o) <= 4: e("needs 3 or 4 options")
        for x in o:
            if not all(isinstance(x.get(k), int) and -2 <= x[k] <= 2 for k in ("margin", "trust")): e("score out of range")
            if not x.get("text") or not x.get("why"): e("option missing text or why")
        tot = [x["margin"] + x["trust"] for x in o]
        if tot and tot.count(max(tot)) != 1: e("no single best option")
        elif tot:
            b = tot.index(max(tot)); best_pos[(len(o), b)] += 1
            if o[b]["trust"] < 0: e("best option loses trust")
        if not any(x["margin"] > 0 and x["trust"] < 0 for x in o): e("no tempting option")
        text = " ".join([s.get("title", ""), s.get("situation", "")] + [x.get("text", "") + " " + x.get("why", "") for x in o])
        if bad.search(text): e(f"style: {bad.search(text).group(0)!r}")
        if names.search(text): e(f"names a company: {names.search(text).group(0)}")
print("situations by role:", dict(by_role)); print("best option position (options, index):", dict(sorted(best_pos.items())))
for f in sorted(G.glob("bank_*.json")) + sorted(G.glob("y2032/bank_*.json")):
    d = json.load(open(f, encoding="utf-8")); n = len(d) or 1; hard = close = longest = shortest = 0
    for s in d:
        o = s["options"]; t = [x["margin"] + x["trust"] for x in o]; b = t.index(max(t)); L = [len(x["text"]) for x in o]
        hard += o[b]["trust"] <= 1 and o[b]["margin"] == 2
        close += sorted(t)[-2] >= t[b] - 1
        longest += L[b] == max(L); shortest += L[b] == min(L)
    print(f"  balance {f.name}: hard-nosed best {hard/n:.0%} (target 30%+), close runner-up {close/n:.0%} (40%+), best longest {longest/n:.0%}, shortest {shortest/n:.0%} (25% or less)")
print(f"{len(errs)} problems"); [print(" ", x) for x in errs[:60]]
sys.exit(1 if errs else 0)
