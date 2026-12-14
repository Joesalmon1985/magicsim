#!/usr/bin/env python
"""Staple Card Specialist catalogue builder (SCS-001, Agent A).

Subcommands (run in this order; each writes under data/staple/raw/ or data/staple/):

  fetch-edhtop16   EDHTop16 tournaments (window below) and their top-cut decklists -> raw/edhtop16-decks.json
  fetch-wotc       parse the saved WotC announcement HTML -> raw/wotc-gamechangers-<date>.txt
  fetch-scryfall   Scryfall collection API for every selected card -> raw/scryfall-cards.json
  build            combine everything -> staple-knowledge-v1.toml / .csv

`fetch-*` need network; `build` is offline and repeatable from the raw snapshots plus the repo and the pinned XMage
checkout. Generic User-Agent only. See docs/staple/catalogue-methodology.md.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import unicodedata
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "staple" / "raw"
OUT_TOML = ROOT / "data" / "staple" / "staple-knowledge-v1.toml"
OUT_CSV = ROOT / "data" / "staple" / "staple-knowledge-v1.csv"
XMAGE = Path(r"C:\Users\joesa\Documents\Cursor\CommanderAILab\upstream\mage-bench")
PATCH7 = ROOT / "patches" / "mage-bench" / "0007-cedh-pod-v1-missing-cards.patch"
UA = "magicsim-research/1.0"

COLLECTED = "2026-12-14"
WINDOW_START, WINDOW_END = "2026-09-15", "2026-12-14"
MIN_TOURNAMENT_SIZE = 50      # entries
MAX_STANDING = 16             # top-cut decks only
TOP_N = 100
WOTC_URL = "https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026"
WOTC_DATE = "2026-12-14"

EDHT = "https://edhtop16.com/api/graphql"
Q_TOURNAMENTS = "091031f1b200cc8377ba7ab78a5e4b69"   # AllTournamentsQuery (persisted id used by the site itself)
Q_STANDINGS = "322251efd680b7e40862267b0e00aab6"      # standings_TournamentStandingsQuery
Q_DECKLIST = "736c6c2b742a00ec57da2b4f5ddabb76"       # page_TournamentDecklistQuery


# ---------------------------------------------------------------------------------------------------------------
def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip().lower()


def front(name: str) -> str:
    return name.split(" // ")[0]


def edht(id_: str, variables: dict, tries: int = 4) -> dict:
    body = json.dumps({"query": None, "variables": variables, "extensions": {"pastoria-id": id_}}).encode()
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(EDHT, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1 + 2 * i)
    raise RuntimeError(f"EDHTop16 request failed: {last}")


def fetch_edhtop16() -> None:
    tours, cur = [], None
    while True:
        x = edht(Q_TOURNAMENTS, {"count": 100, "cursor": cur, "minSize": MIN_TOURNAMENT_SIZE, "sortBy": "DATE",
                                 "timePeriod": "THREE_MONTHS"})["data"]["tournaments"]
        tours += [e["node"] for e in x["edges"]]
        if not x["pageInfo"]["hasNextPage"]:
            break
        cur = x["pageInfo"]["endCursor"]
    tours = [t for t in tours if WINDOW_START <= t["tournamentDate"][:10] <= WINDOW_END]
    print(f"{len(tours)} tournaments of {MIN_TOURNAMENT_SIZE}+ players in window")

    jobs = []
    for t in tours:
        ents = edht(Q_STANDINGS, {"tid": t["TID"]})["data"]["tournament"]["entries"]
        for e in ents:
            if e["standing"] and e["standing"] <= MAX_STANDING and e.get("decklistUrl"):
                jobs.append((t, e))
        time.sleep(0.1)
    print(f"{len(jobs)} top-{MAX_STANDING} entries with a decklist link")

    def one(job):
        t, e = job
        prof = e["decklistUrl"].rsplit("/", 1)[-1]
        time.sleep(0.1)
        try:
            d = edht(Q_DECKLIST, {"tid": t["TID"], "profile": prof})["data"]["tournamentEntry"]
        except Exception as ex:  # noqa: BLE001
            return {"tid": t["TID"], "entry": prof, "error": str(ex)}
        if not d or not d.get("hasDecklist") or not d.get("decklistItems"):
            return {"tid": t["TID"], "entry": prof, "error": "no decklist"}
        return {"tid": t["TID"], "entry": prof, "date": t["tournamentDate"][:10], "size": t["size"],
                "standing": d["standing"], "commander": d["commander"]["name"],
                "cards": [(i["card"]["name"], i["card"]["type"], i["count"]) for i in d["decklistItems"]]}

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    ok = [r for r in res if "cards" in r]
    # compact: card table + index lists
    names: dict[tuple, int] = {}
    decks = []
    for r in ok:
        decks.append({**{k: r[k] for k in ("tid", "entry", "date", "size", "standing", "commander")},
                      "c": [[names.setdefault((n, ty), len(names)), cnt] for n, ty, cnt in r["cards"]]})
    out = {"source": "edhtop16.com persisted GraphQL queries (same ones the site uses)", "collected": COLLECTED,
           "window": [WINDOW_START, WINDOW_END], "min_tournament_size": MIN_TOURNAMENT_SIZE,
           "max_standing": MAX_STANDING, "tournaments": len(tours), "entries_attempted": len(jobs),
           "entries_failed": len(res) - len(ok),
           "cards": [list(k) for k, _ in sorted(names.items(), key=lambda kv: kv[1])], "decks": decks}
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "edhtop16-decks.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(ok)} decks ({len(res) - len(ok)} failed)")


# ---------------------------------------------------------------------------------------------------------------
def parse_wotc() -> list[str]:
    html_file = RAW / "wotc-commander-brackets-beta-update-december-14-2026.html"
    import html as H
    t = html_file.read_text(encoding="utf-8")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    lines = [l.strip() for l in H.unescape(re.sub(r"<[^>]+>", "\n", t)).split("\n") if l.strip()]
    s = lines.index("Select a symbol to see a card list.")
    e = next(i for i, l in enumerate(lines) if l.startswith("So, what was that about categorization"))
    cols = {"White", "Blue", "Black", "Red", "Green", "Multicolor", "Colorless"}
    cards = [l for l in lines[s + 1:e] if l not in cols]
    (RAW / "wotc-gamechangers-2026-12-14.txt").write_text("\n".join(cards) + "\n", encoding="utf-8")
    return cards


def load_wotc() -> list[str]:
    return [l for l in (RAW / "wotc-gamechangers-2026-12-14.txt").read_text(encoding="utf-8").splitlines() if l]


# ---------------------------------------------------------------------------------------------------------------
def ranking() -> tuple[list[dict], int]:
    d = json.loads((RAW / "edhtop16-decks.json").read_text(encoding="utf-8"))
    table = d["cards"]
    cnt: Counter = Counter()
    typ: dict[str, str] = {}
    for deck in d["decks"]:
        seen = set()
        for idx, _ in deck["c"]:
            n, ty = table[idx]
            if ty.startswith("Basic") or "Basic Land" in ty:
                continue
            if n in seen:
                continue
            seen.add(n)
            cnt[n] += 1
            typ[n] = ty
    n_dec = len(d["decks"])
    rows = [{"name": n, "inclusions": c, "type": typ[n]} for n, c in cnt.items()]
    rows.sort(key=lambda r: (-r["inclusions"], r["name"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["rate"] = round(r["inclusions"] / n_dec, 4)
    return rows, n_dec


# ---------------------------------------------------------------------------------------------------------------
def selected_names() -> tuple[dict[str, dict], int, int, int]:
    gc = load_wotc()
    rows, n_dec = ranking()
    top = rows[:TOP_N]
    sel: dict[str, dict] = {}
    for n in gc:
        sel.setdefault(n, {})["gc"] = True
    for r in top:
        sel.setdefault(r["name"], {})["top"] = r
    both = sum(1 for v in sel.values() if "gc" in v and "top" in v)
    for n in EXISTING_ADVISERS:     # brief section 3, item 3: existing advisers the brief's examples rely on
        sel.setdefault(n, {})["existing"] = True
    return sel, len(gc), len(top), both


# Section 3 item 3: existing card-specific advisers (roles.py) incorporated because the brief's required behaviours
# name them (Collector Ouphe, Basalt Monolith with Kinnan, Grand Abolisher) although they are in neither list.
EXISTING_ADVISERS = ("Basalt Monolith", "Collector Ouphe", "Grand Abolisher")


def post_json(url: str, payload: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def fetch_scryfall() -> None:
    sel, *_ = selected_names()
    names = sorted(sel)
    found, missing = [], []
    for i in range(0, len(names), 75):
        chunk = names[i:i + 75]
        r = post_json("https://api.scryfall.com/cards/collection", {"identifiers": [{"name": n} for n in chunk]})
        found += r["data"]
        missing += r.get("not_found", [])
        time.sleep(0.15)
    # Retry not-found names on their front face only (split/DFC names with " / " or " // " forms).
    still = []
    for m in missing:
        n = m["name"]
        alt = re.split(r" //? ", n)[0]
        r = post_json("https://api.scryfall.com/cards/collection", {"identifiers": [{"name": alt}]})
        time.sleep(0.15)
        if r["data"]:
            found += r["data"]
        else:
            still.append(n)
    keep = ["name", "mana_cost", "type_line", "oracle_text", "legalities", "scryfall_uri", "card_faces", "game_changer",
            "cmc"]
    slim = [{k: c.get(k) for k in keep if k in c} for c in found]
    (RAW / "scryfall-cards.json").write_text(json.dumps({"collected": COLLECTED, "queried": names,
                                                           "not_found": still, "cards": slim}, indent=0), encoding="utf-8")
    print(len(slim), "cards,", len(still), "not found:", still)


# ---------------------------------------------------------------------------------------------------------------
def card_class(name: str) -> str:
    n = unicodedata.normalize("NFKD", front(name))
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = n.replace("'", "").replace("\u2019", "")
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", n))


def xmage_index() -> tuple[set[str], set[str], set[str]]:
    """(class names present, registered card names, names registered/added by patch 0007)."""
    cards_dir = XMAGE / "Mage.Sets" / "src" / "mage" / "cards"
    classes = {p.stem for p in cards_dir.glob("*/*.java")}
    reg: set[str] = set()
    for p in (XMAGE / "Mage.Sets" / "src" / "mage" / "sets").glob("*.java"):
        for m in re.finditer(r'SetCardInfo\("([^"]+)"', p.read_text(encoding="utf-8", errors="ignore")):
            reg.add(fold(m.group(1)))
    patch_cards: set[str] = set()
    for line in PATCH7.read_text(encoding="utf-8", errors="ignore").splitlines():
        for m in re.finditer(r'SetCardInfo\("([^"]+)"', line):
            if line.startswith("+"):
                patch_cards.add(fold(m.group(1)))
    return classes, reg, patch_cards


def xmage_status(name: str, idx) -> str:
    classes, reg, patch_cards = idx
    faces = re.split(r" //? ", name)
    for f in faces[:1] + [name]:
        if fold(f) in patch_cards:
            return "implemented-by-patch-0007"
    # Registered names in sets use the full "A // B" name for split/DFC cards in some sets and the front name in others.
    keys = {fold(name)} | {fold(f) for f in faces}
    if keys & reg:
        # also require a class (class names may use any face; accept either)
        if any(card_class(f) in classes for f in faces):
            return "implemented"
    return "missing"


# ---------------------------------------------------------------------------------------------------------------
def repo_coverage() -> tuple[dict[str, str], dict[str, list[str]]]:
    src = (ROOT / "commander_lab" / "agents" / "competitive" / "roles.py").read_text(encoding="utf-8")
    adv: dict[str, str] = {}
    # table entries:  "Card Name": _r("adviser", ...)   (the BESPOKE tables); later tables win like BESPOKE.update
    for m in re.finditer(r'^\s*"((?:[^"\\]|\\.)+)":\s*_r\("([a-z_]+)"', src, flags=re.M):
        adv[fold(m.group(1))] = m.group(2)
    # COPIES / UNTAP comprehension tables: "Name": "what" inside dict(...) comprehension bodies
    for tbl, adviser in (("COPIES", "copy"), ("UNTAP", "untap")):
        m = re.search(rf"^{tbl} = .*?\.items\(\)\}}", src, flags=re.S | re.M)
        if m:
            for n in re.findall(r'"((?:[^"\\]|\\.)+)":\s*"', m.group(0)):
                adv.setdefault(fold(n), adviser)
    # post-table overrides
    for n, a in (("Snap", "combo_piece"), ("Earthcraft", "combo_piece"), ("Oboro Breezecaller", "combo_piece")):
        adv[fold(n)] = a
    adv.pop(fold("Candelabra"), None)
    decks: dict[str, list[str]] = {}
    for p in sorted((ROOT / "decks" / "benchmark" / "cedh-pod-v1").glob("*.txt")):
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\d+\s+(.+?)\s*$", line)
            if m and not line.startswith("#"):
                decks.setdefault(fold(m.group(1)), []).append(p.stem)
    return adv, decks


# ---------------------------------------------------------------------------------------------------------------
def toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def build() -> None:
    sel, n_gc, n_top, n_both = selected_names()
    rows, n_dec = ranking()
    sc = json.loads((RAW / "scryfall-cards.json").read_text(encoding="utf-8"))
    by_name: dict[str, dict] = {}
    for c in sc["cards"]:
        by_name[fold(c["name"])] = c
        by_name[fold(front(c["name"]))] = c
    idx = xmage_index()
    adv, decks = repo_coverage()
    d = json.loads((RAW / "edhtop16-decks.json").read_text(encoding="utf-8"))
    gc_set = set(load_wotc())
    scry_gc = json.loads((RAW / "scryfall-gamechanger.json").read_text(encoding="utf-8"))
    scry_gc_names = {fold(front(c["name"])) for c in scry_gc["data"]}

    cards = []
    for name in sorted(sel, key=lambda n: fold(n)):
        v = sel[name]
        c = by_name.get(fold(name)) or by_name.get(fold(front(name)))
        sources = []
        if c:
            sources.append(c["scryfall_uri"].split("?")[0])
        if "gc" in v:
            sources.append(WOTC_URL)
        if "top" in v:
            sources.append("https://edhtop16.com/tournaments")
        faces = c.get("card_faces") if c else None
        oracle = (c.get("oracle_text") if c and c.get("oracle_text") else
                  "\n//\n".join(f.get("oracle_text", "") for f in faces) if faces else "")
        mana = (c.get("mana_cost") if c and c.get("mana_cost") else
                " // ".join(f.get("mana_cost", "") for f in faces) if faces else "")
        legal = (c["legalities"].get("commander") if c else None)
        sel_tags = ((["game_changer"] if "gc" in v else []) + (["cedh_top100"] if "top" in v else [])
                    + (["existing_adviser"] if v.get("existing") and not ("gc" in v or "top" in v) else []))
        key = fold(name)
        keyf = fold(front(name))
        cards.append({
            "name": name, "selection": sel_tags,
            "selection_source": "+".join(sel_tags),
            "cedh_rank": v["top"]["rank"] if "top" in v else None,
            "cedh_inclusions": v["top"]["inclusions"] if "top" in v else None,
            "cedh_inclusion_rate": v["top"]["rate"] if "top" in v else None,
            "game_changer": "gc" in v,
            "commander_legal": None if legal is None else legal in ("legal",),
            "commander_legality": legal or "unknown",
            "xmage": xmage_status(name, idx),
            "mana_cost": mana, "type_line": c["type_line"] if c else "", "oracle": oracle,
            "existing_adviser": adv.get(key) or adv.get(keyf) or "",
            "in_cedh_pod": decks.get(key) or decks.get(keyf) or [],
            "sources": sources,
        })

    # TOML
    first_missing = sorted(c["name"] for c in cards if c["xmage"] == "missing")
    scry_only = sorted(scry_gc_names - {fold(front(n)) for n in gc_set})
    wotc_only = sorted(n for n in gc_set if fold(front(n)) not in scry_gc_names)
    notes = (f"Game Changers {n_gc} (WotC, {WOTC_DATE}); cEDH top-{TOP_N} after excluding basics; overlap {n_both}; "
             f"total {len(cards)}. Scryfall is_gamechanger was stale on collection day (Feb 2026 list): "
             f"WotC-only {len(wotc_only)}, Scryfall-only {len(scry_only)}. "
             f"Inclusion rate = decks containing the card / {n_dec} sampled top-{MAX_STANDING} decks of tournaments with "
             f"{MIN_TOURNAMENT_SIZE}+ players. See docs/staple/catalogue-methodology.md.")
    L = ["[meta]", 'catalogue = "staple-knowledge-v1"', 'version = "1.0.0"', f'collected = "{COLLECTED}"',
         f"game_changers_source = {toml_str(WOTC_URL)}", f'game_changers_date = "{WOTC_DATE}"',
         f"cedh_source = {toml_str('EDHTop16 (edhtop16.com) tournament decklists, top-16 finishers of cEDH tournaments with 50+ players, via the site persisted GraphQL queries')}",
         f'cedh_window = "{WINDOW_START} to {WINDOW_END}"', f"cedh_decks_sampled = {n_dec}",
         f"notes = {toml_str(notes)}", ""]
    for c in cards:
        L.append("[[card]]")
        L.append(f"name = {toml_str(c['name'])}")
        L.append("selection = [" + ", ".join(toml_str(s) for s in c["selection"]) + "]")
        L.append(f"selection_source = {toml_str(c['selection_source'].replace('cedh_top100','cedh_top100'))}")
        if c["cedh_rank"] is not None:
            L.append(f"cedh_rank = {c['cedh_rank']}")
            L.append(f"cedh_inclusions = {c['cedh_inclusions']}")
            L.append(f"cedh_inclusion_rate = {c['cedh_inclusion_rate']}")
        L.append(f"game_changer = {str(c['game_changer']).lower()}")
        if c["commander_legal"] is not None:
            L.append(f"commander_legal = {str(c['commander_legal']).lower()}")
        L.append(f"commander_legality = {toml_str(c['commander_legality'])}")
        L.append(f"xmage = {toml_str(c['xmage'])}")
        L.append(f"mana_cost = {toml_str(c['mana_cost'])}")
        L.append(f"type_line = {toml_str(c['type_line'])}")
        L.append(f"oracle = {toml_str(c['oracle'])}")
        L.append(f"existing_adviser = {toml_str(c['existing_adviser'])}")
        L.append("in_cedh_pod = [" + ", ".join(toml_str(s) for s in c["in_cedh_pod"]) + "]")
        L.append("sources = [" + ", ".join(toml_str(s) for s in c["sources"]) + "]")
        L.append("")
    OUT_TOML.write_text("\n".join(L), encoding="utf-8", newline="\n")

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        cols = ["name", "selection_source", "cedh_rank", "cedh_inclusions", "cedh_inclusion_rate", "game_changer",
                "commander_legal", "commander_legality", "xmage", "mana_cost", "type_line", "existing_adviser",
                "in_cedh_pod", "sources"]
        w.writerow(cols)
        for c in cards:
            w.writerow([";".join(c[k]) if isinstance(c[k], list) else ("" if c[k] is None else c[k]) for k in cols])

    print(json.dumps({"game_changers": n_gc, "top": n_top, "overlap": n_both, "total": len(cards),
                      "decks": n_dec, "xmage_missing": first_missing,
                      "xmage_patch": sorted(c["name"] for c in cards if c["xmage"] == "implemented-by-patch-0007"),
                      "no_scryfall": [c["name"] for c in cards if not c["type_line"]],
                      "illegal": [c["name"] for c in cards if c["commander_legality"] not in ("legal",)],
                      "wotc_only": wotc_only, "scryfall_only": scry_only}, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    {"fetch-edhtop16": fetch_edhtop16, "fetch-wotc": lambda: print(len(parse_wotc())),
     "fetch-scryfall": fetch_scryfall, "build": build}[cmd]()
