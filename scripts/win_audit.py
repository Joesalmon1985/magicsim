"""Independent win audit: did any seat have a win available that it did not take?

    python scripts/win_audit.py RUN [RUN ...] [--out DIR] [--jobs N]
    python scripts/win_audit.py --rows tests/fixtures/hg3-kinnan.json [KEY ...]

RUN is a round folder (runs/tr-r09m4, resolved through its manifest.json to the cell folders next to it), a cell folder, a game
folder, or a glob of these. For every seat of every game the script reads that seat's own decision log (decisions/seatN.jsonl),
asks the combo catalogues (data/combos/*.json, through scripts/combo_reader.py) whether an unbounded engine was live, which
outlets were reachable and whether a win was available, and classifies each win that was available and not taken.

It does not import commander_lab or agents, and it never reads the pilot's own win check (`win_found`): the pilot's rationale is
read only afterwards, as evidence for the classification. It opens nothing under privileged/ and no key.json.

Sampling. A row is evaluated when it is a priority decision (GAME_SELECT) with an empty stack, and
  * on the seat's own turn: in a main phase (sorcery-speed lines and the combat-dependent finishers are judged there);
  * on another player's turn: at any step (instant-speed windows, such as end-step activations);
and only when the seat's visible cards (own battlefield, hand, graveyard, exile) differ from the last evaluated row of that
turn, plus the first such row of every turn. Tapping and untapping inside one set of cards is not re-evaluated: the first row of
a set has the most mana untapped, so it is the row where a win is most likely to be seen. At most 60 evaluations per own turn
and 8 per other turn. Identical positions are cached. A 24-game round (about 2 GB of logs) takes a few minutes.

Unit of counting: one (seat, round), where a round is the log's `turn` number (all four players share it). A win is "taken" when
that seat wins the game in that round.

Classification of a win that was available and not taken (evidence is always the seat's own rows of that round):
  stopped     attempted and stopped: after the first winning row of the round an opponent countered, exiled or removed a card of
              the line or of the pilot's plan, or cast Silence / Orim's Chant on the seat's turn. Not a missed win; the card that
              stopped it is named. Read from the targets on the stack and from whether the card is there afterwards, so a sweeper
              with no targets is not seen.
  engine      an action was accepted and nothing changed at the next priority decision; or the pilot or engine reports an action
              "not offered" or "rolled back"; or a row carries an engine_error; or the game errored.
  execution   not engine, and the pilot was running a plan: a row with a loop or execution rationale (L1-L3: Kinnan loop, Station
              loop, sisay convert, rog lines, verified win, lethal split, ...). Marked planned_win when the pilot said it had a
              verified win or a kill, engine_only when it was only running the engine or a dig.
  recognition not engine, and no such row: the pilot never planned a win.
Tier: certain when the catalogue line uses only deterministic rules, likely when it uses a gamble (a random tutor, a Pact that may
exile a piece). A verdict is weak when the line spends finite mana down to zero (the reader counts each source once, leaves Signet
filtering and life payments out), or, for a "no win", when two extra mana would have produced one (near_miss).
"""
import argparse, glob, hashlib, json, multiprocessing, os, pathlib, re, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo_reader as cr                                                       # noqa: E402

# the decks with a combo catalogue (data/combos/<deck>.json) are audited; the others are named but not measured
DECKS = tuple(d for d in ("kinnan", "sisay", "bluefarm", "rogthras", "rogsi", "hashaton") if (cr.DATA / f"{d}.json").exists())
# Silas Renn before Rograkh: RogSi and RogThras share him
DECK_OF = (("silas renn", "rogsi"), ("hashaton", "hashaton"), ("kinnan", "kinnan"), ("sisay", "sisay"), ("tymna", "bluefarm"), ("kraum", "bluefarm"), ("rograkh", "rogthras"), ("thrasios", "rogthras"))
MAIN_STEPS = ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN")
CAP_OWN, CAP_OTHER = 60, 8
# What the pilot's own rationale says when it is running a committed plan. "rog lines: ... (no piece of a line)" and "towards ..." are development,
# not execution; "digs (not a verified win)" is an engine running without a win in sight.
WIN_MARK = re.compile(r"(?<!not a )verified win|kills every opponent|the kill is this turn|lethal split|Finale X=", re.I)
LOOP_MARK = re.compile(r"Kinnan loop|Station loop|sisay convert|sisay engine|digs \(not a verified win\)|untap_loop|breach_loop|(?<!not a )verified win|lethal split|Finale X=", re.I)
NOT_OFFERED = re.compile(r"not offered|rolled this cast back|rolled back|engine rejected|is not legal", re.I)
TAG = re.compile(r"L(\d) (\w+):")
# rows whose words name the pieces the pilot is working with
PLAN_MARK = re.compile(LOOP_MARK.pattern + r"|committed|rog lines|set-up for", re.I)
LOCK_SPELLS = ("Silence", "Orim's Chant")       # no target: they stop the turn they are cast in
LOCK_TEXT = re.compile(r"opponents can't cast (noncreature )?spells this turn", re.I)       # an ability that does the same, for every spell or some
LOYALTY = re.compile(r"^(?:[+\-\u2212]?(?:\d+|X)): ")
LOYALTY_ONLY = ("Tezzeret the Seeker",)         # planeswalkers the catalogues use for a loyalty ability alone: once used, no use this turn


def deck_of(commander):
    c = (commander or "").lower()
    for k, d in DECK_OF:
        if k in c: return d
    return None


# ---------------------------------------------------------------- one row

def evaluate_row(row, cats):
    """Catalogue verdict for one decision row. Returns None for a seat whose deck has no catalogue."""
    deck = deck_of(row.get("commander"))
    if deck is None or deck not in cats: return None
    me, opp, turn = cr.from_row(row)
    if me is None: return None
    r = cr.solve(cats[deck], me, opp, turn)
    r["deck"] = deck
    return r


def state_key(row):
    me, opp, turn = cr.from_row(row)
    f = lambda s: dict(s, battlefield=sorted(json.dumps(p, sort_keys=True, default=str) for p in s["battlefield"]), hand=sorted(s["hand"]),
                       graveyard=sorted(s["graveyard"]), exile=sorted(s["exile"]))
    blob = json.dumps([row["commander"], f(me), [f(o) for o in opp], turn], sort_keys=True, default=str)
    return hashlib.md5(blob.encode()).hexdigest()


def own_view(row):
    return next((b for b in row["observation"]["board"] if b.get("is_you")), None)


def visible_signature(row):
    b = own_view(row)
    nm = lambda x: x if isinstance(x, str) else x["name"]
    return (tuple(sorted(p["name"] for p in b.get("battlefield", []))), tuple(sorted(nm(x) for x in b.get("hand", []))),
            tuple(sorted(nm(x) for x in b.get("graveyard", []))), len(b.get("exile", [])))


def state_signature(row):
    """What a no-op action leaves unchanged: ids and tapped flags, hand, pool, library, life, stack."""
    b = own_view(row)
    if b is None: return None
    return hash((tuple(sorted((p["id"], bool(p.get("tapped")), str(p.get("power"))) for p in b.get("battlefield", []))),
                 tuple(sorted(x["id"] for x in b.get("hand", []) if isinstance(x, dict))),
                 tuple(sorted(x.get("id", x["name"]) for x in b.get("graveyard", []))),
                 tuple(sorted((b.get("mana_pool") or {}).items())), b.get("library_size"), b.get("life"),
                 len(row["observation"].get("stack") or [])))


# ---------------------------------------------------------------- one seat

def summarise(row, nxt_sig_row=None):
    d = row.get("decision") or {}
    ch = None
    for c in (row.get("legal") or {}).get("choices", []) or []:
        if c.get("id") == d.get("choice"):
            ch = dict(action=c.get("action"), name=c.get("name")); break
    rat = row.get("rationale") or ""
    plan = row.get("plan") or ""
    if not isinstance(plan, str): plan = json.dumps(plan)
    notes = re.findall(r'"abandoned":"([^"]{0,200})"', plan) + [x for x in re.findall(r'"plan":"([^"]{0,260})"', plan) if re.match(r"verified|digs|abandon|nothing|no line", x)][:2]
    m = TAG.search(rat)
    return dict(i=int(row["decision_id"].rsplit(":", 1)[1]) - 1,      # the line index in the seat's file
                 turn=row["turn"], mine=row["active_player"] == row["player"], step=row.get("step"),
                dt=row["decision_type"], msg=(row.get("message") or "")[:60], chosen=ch, passed=bool(row.get("is_pass")),
                acc=row.get("accepted"), err=row.get("engine_error"), inv=len(row.get("invalid_attempts") or []), r=rat[:420],
                level=(int(m.group(1)), m.group(2)) if m else None, notes=notes, sig=state_signature(row),
                stack=len(row["observation"].get("stack") or []), choice_id=d.get("choice"))


# finishing lines that kill by damage; the others deck the table or win outright, which protection does not stop
DAMAGE = ("K-F1", "K-F2", "S-F1", "S-F2", "S-F3", "R-F1", "R-F2", "R-F3", "B-F8")


class Shields:
    """Opponents under The One Ring's "protection from everything until your next turn", from what the seat's rows show. A Ring first
    seen was cast on its controller's latest turn; the shield lasts until that player's next one. ``seats``: the names by seat number; the
    engine passes the turn to the seat before, from whoever the first row shows as active."""
    def __init__(s, seats): s.seats, s.order, s.until = list(seats), [], {}
    def pos(s, rnd, name): return rnd * len(s.order) + s.order.index(name)
    def see(s, row):
        """The names shielded at this row."""
        active = row.get("active_player")
        if active not in s.seats: return []
        if not s.order:
            k = s.seats.index(active)
            s.order = [s.seats[(k - i) % len(s.seats)] for i in range(len(s.seats))]
        now, out = s.pos(row["turn"], active), []
        for b in row["observation"].get("board", []):
            if b.get("is_you") or b.get("name") not in s.order: continue
            for p in b.get("battlefield", []):
                if p["name"] != "The One Ring": continue
                k = str(p.get("id"))
                if k not in s.until:
                    cast = s.pos(row["turn"], b["name"])
                    s.until[k] = cast + (len(s.order) if cast <= now else 0)
                if now < s.until[k] and b.get("life", 1) > 0: out.append(b["name"])
        return sorted(set(out))


class Stops:
    """What an opponent stopped, seen in one seat's rows: an opposing spell or ability that targets one of the seat's spells,
    abilities or permanents, and the target gone (or never arrived), or given another target of its own, once it has left the stack."""
    def __init__(s, me): s.me, s.open, s.found = me, {}, []

    def see(s, row, i):
        obs = row.get("observation") or {}
        stack = obs.get("stack") or []
        board = {p["name"] for b in obs.get("board") or [] if b.get("is_you") for p in b.get("battlefield") or []}
        ours = {x.get("name"): "ability" if x.get("ability_text") else "spell" for x in stack if x.get("owner") == s.me}
        only_ours = not any(x.get("ability_text") and x.get("owner") != s.me for x in stack)
        theirs = {(x.get("owner"), x.get("name")) for x in stack if x.get("owner") and x.get("owner") != s.me}
        aims = {x.get("name"): [str(t.get("id") or t.get("name")) for t in x.get("targets") or []] for x in stack if x.get("owner") == s.me}
        for key in [k for k in s.open if k[:2] not in theirs]:
            e = s.open.pop(key)
            gone = dict(lock=True, ability=e["card"] not in ours, permanent=e["card"] not in board, spell=e["card"] not in ours and e["card"] not in board)
            turned = e["aim"] and aims.get(e["card"], e["aim"]) != e["aim"]          # Deflecting Swat on Oboro Breezecaller's untap
            if gone[e["kind"]] or turned: s.found.append(e)
        for x in stack:
            who, card = x.get("owner"), x.get("name")
            if not who or who == s.me: continue
            hit = []
            for t in x.get("targets") or []:
                t = str(t.get("name") or "")
                is_ = lambda n: t == n or t.startswith((f"{n} (", f"{n} ["))
                if t.endswith(("(yours)", f"({s.me}'s)")):          # a permanent; a trigger of the same name on the stack is another thing
                    hit += [(n, "permanent") for n in board if is_(n)]
                    continue
                # the engine calls an ability on the stack "Ability" (Trickbind's target): with none but ours there, the one that goes was it
                hit += [(n, k) for n, k in ours.items() if is_(n) or t == "Ability" and k == "ability" and only_ours]
            text = x.get("ability_text") or ""
            ban = LOCK_TEXT.search(text) or card in LOCK_SPELLS and not text
            if ban and row.get("active_player") == s.me: hit.append((card, "lock"))
            for victim, kind in hit:
                s.open.setdefault((who, card, victim), dict(round=row.get("turn"), i=i, card=victim, kind=kind, by=who, stopper=card,
                                                           aim=aims.get(victim) if kind != "permanent" else None,
                                                           creatures=kind == "lock" and "noncreature" in text.lower()))

    def all(s):
        """Everything stopped, including what was still on the stack when the log ended (the seat lost there)."""
        return s.found + list(s.open.values())


def plan_text(rows, rnd):
    """What the pilot said on the rows of round `rnd` on which it was working a line."""
    text = (r["r"] + " " + " ".join(r["notes"]) for r in rows if r["turn"] == rnd)
    return " ".join(t for t in text if PLAN_MARK.search(t))


def stop_of(stops, rnd, first_row, named, running):
    """The stop that ended an attempt of round `rnd` begun at row `first_row`: what was stopped is in `named` (the line, the
    plan's words). A permanent taken away counts only while the pilot was working a plan."""
    return next((e for e in stops if e["round"] == rnd and e["i"] >= first_row and (e["kind"] == "lock" or e["card"] in named)
                 and (e["kind"] != "permanent" or running)), None)


class SeatAudit:
    """One seat's log, fed row by row: light summaries of every row, the evaluated rows and what opponents stopped."""
    def __init__(s, cats, stats=None, order=(), me=""):
        s.cats, s.stats, s.rows, s.evals, s.cache = cats, {} if stats is None else stats, [], [], {}
        s.last_sig, s.counts, s.shields, s.stops, s.walked = {}, {}, Shields(order), Stops(me), {}
        s.spells, s.on_stack = (None, 0), set()          # (own turn, own spells seen on the stack in it), those on it at the last row

    def see(s, row):
        summary = summarise(row)
        s.stops.see(row, summary["i"])
        s.rows.append(summary)
        s.stats["rows"] = len(s.rows)
        s.stats.setdefault("evaluated", 0)
        s._evaluate(s.as_it_is(row), summary)

    def as_it_is(s, row):
        """The row without what the catalogues would use though it is spent: a planeswalker that has used its ability this turn, and, under an
        opponent's resolved Silence, every card but the lands (and the creatures, where only the other spells are forbidden). A line from the
        board alone still counts then."""
        choices = (row.get("legal") or {}).get("choices") or []
        ours = {str(x.get("id") or x.get("name")) for x in (row.get("observation") or {}).get("stack") or [] if x.get("owner") == row.get("player")
                and not x.get("ability_text")}
        turn = (row.get("turn"), row.get("active_player"))
        s.spells = (turn, (s.spells[1] if s.spells[0] == turn else 0) + len(ours - s.on_stack))
        s.on_stack = ours
        if s.spells[1]: row = dict(row, own_spells=s.spells[1])
        gone = {k for k, turn in s.walked.items() if turn == row.get("turn")}
        if row.get("decision_type") == "GAME_SELECT" and not row.get("is_pass"):
            c = next((c for c in choices if str(c.get("id")) == str((row.get("decision") or {}).get("choice"))), None) or {}
            if c.get("action") == "activate" and c.get("name") in LOYALTY_ONLY and any(LOYALTY.match(str(x)) for x in c.get("playable_abilities") or ()):
                s.walked[str(c["id"])] = row.get("turn")
        cards = (s.cats.get(deck_of(row.get("commander"))) or {}).get("cards", {})
        bans = [e for e in s.stops.found if e["kind"] == "lock" and e["round"] == row.get("turn")] if row.get("active_player") == row.get("player") else []
        free = {"land", "creature"} if bans and all(e.get("creatures") for e in bans) else {"land"}
        kept = lambda x: free & set(cards.get(x if isinstance(x, str) else x["name"], {}).get("types", ()))
        hushed = bans and not any(c.get("action") == "cast" and not kept(c.get("name") or "") for c in choices)
        me = own_view(row)
        if me is None or not hushed and not any(str(p.get("id")) in gone for p in me.get("battlefield") or ()): return row
        me = dict(me, battlefield=[p for p in me.get("battlefield") or () if str(p.get("id")) not in gone])
        if hushed:
            me.update(hand=[x for x in me.get("hand") or () if kept(x)], graveyard=[x for x in me.get("graveyard") or () if "creature" in free and kept(x)])
        obs = row["observation"]
        return dict(row, observation=dict(obs, board=[me if b.get("is_you") else b for b in obs["board"]]))

    def _evaluate(a, row, s):
        cats, cache, last_sig, counts, stats = a.cats, a.cache, a.last_sig, a.counts, a.stats
        shielded = a.shields.see(row)
        if row["decision_type"] != "GAME_SELECT" or s["stack"] or not row.get("step") or own_view(row) is None: return
        mine = s["mine"]
        if mine and row["step"] not in MAIN_STEPS: return
        key = (row["turn"], mine)
        sig = visible_signature(row)
        if last_sig.get(key) == sig: return
        if counts.get(key, 0) >= (CAP_OWN if mine else CAP_OTHER): return
        last_sig[key] = sig; counts[key] = counts.get(key, 0) + 1
        k = state_key(row)
        if k in cache: res = cache[k]
        else:
            res = evaluate_row(row, cats)
            if res is None: return
            cache[k] = res
        b = own_view(row)
        ev = dict(i=s["i"], turn=row["turn"], mine=mine, step=row["step"], win=res["win_this_turn"], certain=res["certain"], near=res["near_miss"],
                  capped=res["capped"], spent=res["spent"], margin=res["margin"], engine=res["unbounded_engine"], outlets=res["outlet_names"],
                  line=res["line"] if res["win_this_turn"] else [], used=res["used"])
        if ev["win"] and shielded and any(str(x).split(" ")[0] in DAMAGE for x in ev["line"]):
            ev.update(win=False, certain=False, line=[], shielded=shielded)       # its damage does not reach them
            stats["shielded"] = stats.get("shielded", 0) + 1
        if res["win_this_turn"] or res["near_miss"]:
            nm = lambda x: x if isinstance(x, str) else x["name"]
            ev["pos"] = dict(hand=sorted(nm(x) for x in b.get("hand", [])), battlefield=sorted(p["name"] + (" (tapped)" if p.get("tapped") else "") for p in b.get("battlefield", [])),
                             graveyard=sorted(nm(x) for x in b.get("graveyard", [])), library=b.get("library_size"), pool=b.get("mana_pool") or {},
                             life=b.get("life"), opponents=[(o["name"], o["life"]) for o in row["observation"]["board"] if not o.get("is_you") and o["life"] > 0])
        a.evals.append(ev)
        a.stats["evaluated"] = len(a.evals)


def audit_seat(path, seat, deck_name, cats, stats, order=()):
    """Stream one seat's log. Returns (rows, evals): light summaries of every row and the evaluated rows."""
    a = SeatAudit(cats, stats, order, deck_name)
    with open(path, encoding="utf8") as f:
        for line in f:
            a.see(json.loads(line))
    return a.rows, a.evals


# ---------------------------------------------------------------- classification

def classify(rows, rnd, first_win_row, game_error, line=(), stops=(), last_win=0):
    """Why a win that was available in round `rnd` was not taken. Evidence is the seat's own rows of that round. A ban on spells stopped
    nothing when a win was still there at a later row (`last_win`)."""
    stops = [e for e in stops if e["kind"] != "lock" or e["i"] >= last_win]
    own = [r for r in rows if r["turn"] == rnd and r["mine"]]
    ev = {"rows": []}
    def quote(r, why):
        ev["rows"].append(dict(row=r["i"], why=why, rationale=r["r"][:300], chosen=r["chosen"], notes=r["notes"]))
    named = " ".join(line) + " " + plan_text(rows, rnd)
    hit = stop_of(stops, rnd, first_win_row["i"], named, bool(plan_text(rows, rnd)))
    if hit:
        for r in [q for q in rows if q["i"] == hit["i"]][:1]:
            quote(r, "an opponent stopped it")
        return "stopped", dict(ev, by=hit["by"], stopper=hit["stopper"], card=hit["card"])
    # engine evidence
    after = [r for r in own if r["i"] >= first_win_row["i"]]
    engine = []
    if game_error: engine.append(("game errored", None))
    for k, r in enumerate(rows):
        if r["turn"] != rnd or not r["mine"] or r["i"] < first_win_row["i"] - 0: continue
        if r["err"]: engine.append(("engine_error: %s" % str(r["err"])[:120], r))
        if NOT_OFFERED.search(r["r"]) or any(NOT_OFFERED.search(n) for n in r["notes"]): engine.append(("pilot reports the step was not offered or was rolled back", r))
        nxt = next((q for q in rows[k + 1:k + 2]), None)
        if (r["acc"] and not r["passed"] and r["chosen"] and r["chosen"]["action"] in ("cast", "activate", "land") and not r["inv"] and nxt
                and nxt["dt"] == r["dt"] and nxt["turn"] == rnd and nxt["mine"] and not nxt["stack"] and not r["stack"] and nxt["sig"] == r["sig"]):
            engine.append(("accepted %s of %s and nothing changed at the next priority decision (row %d)" % (r["chosen"]["action"], r["chosen"]["name"], nxt["i"]), r))
    text = lambda r: r["r"] + " " + " ".join(r["notes"])
    run = [r for r in own if r["level"] and r["level"][0] <= 3 and r["level"][1] in ("legality", "execution", "victory") and "tax:" not in r["r"] and LOOP_MARK.search(text(r))]
    planned = [r for r in own if r["level"] and r["level"][0] <= 3 and WIN_MARK.search(text(r)) and "tax:" not in r["r"]]
    # An engine fault counts only if it touched the plan: the pilot was running one, or the card is a step of the catalogue's winning line.
    in_line = lambda r: bool(r and r["chosen"] and r["chosen"]["name"] and any(r["chosen"]["name"] in step for step in line))
    engine = [(w, r) for w, r in engine if r is None or run or planned or in_line(r)]
    if engine:
        for why, r in engine[:3]:
            if r: quote(r, why)
        return "engine", dict(ev, detail=[w for w, _ in engine[:3]])
    aband = [r for r in own if any("abandon" in n for n in r["notes"])]
    if run or planned:
        for r in (planned[:1] or run[:1]) + aband[:1] + ([run[-1]] if run else [])[:1]:
            quote(r, "pilot was running a plan")
        last = own[-1] if own else None
        if last: quote(last, "last own row of the round")
        return "execution", dict(ev, sub="planned_win" if planned else "engine_only", run_rows=len(run))
    for r in ([next((q for q in after if q["i"] >= first_win_row["i"]), None)] + [own[-1] if own else None]):
        if r: quote(r, "pilot's stated reason at the position / last row of the round")
    return "recognition", dict(ev)


def game_summary(g):
    gj = json.load(open(g / "game.json", encoding="utf8"))
    return gj


def seat_order(gj):
    return [q["name"] for q in sorted(gj["seats"], key=lambda q: q["seat"])]


def audit_game(gdir, cats_loaded=None, fed=None):
    """One game. `fed`: {seat: SeatAudit} already given every row of its log, for a caller that reads the logs itself."""
    cats = cats_loaded or {d: cr.load(d) for d in DECKS}
    g = pathlib.Path(gdir)
    gj = game_summary(g)
    win_seat = gj.get("winner_seat")
    out = dict(game=g.parent.name, game_id=gj["game_id"], winner=gj.get("winner"), status=gj.get("status"), errors=len(gj.get("errors") or []), seats=[])
    game_error = bool(gj.get("errors")) or gj.get("status") != "completed"
    per_seat = {}
    for s in gj["seats"]:
        deck = deck_of(s["commander"])
        if deck is None or deck not in cats: continue
        t0 = time.time()
        a = (fed or {}).get(s["seat"])
        if a is None:
            p = g / "decisions" / f"seat{s['seat']}.jsonl"
            if not p.exists(): continue
            a = SeatAudit(cats, {}, seat_order(gj), s["name"])
            with open(p, encoding="utf8") as f:
                for line in f: a.see(json.loads(line))
        if not a.rows: continue
        per_seat[s["seat"]] = (deck, a.rows, a.evals, a.stats, time.time() - t0, a.stops.all())
    for seat, (deck, rows, evals, st, dt, stops) in per_seat.items():
        mine_rounds = sorted({r["turn"] for r in rows if r["mine"]})
        won_round = max((r["turn"] for r in rows), default=None) if seat == win_seat else None
        recs = []
        for rnd in sorted({e["turn"] for e in evals} | set(mine_rounds)):
            es = [e for e in evals if e["turn"] == rnd]
            own = [e for e in es if e["mine"]]
            wins = [e for e in es if e["win"]]
            rec = dict(round=rnd, own_turn=rnd in mine_rounds, evaluated=len(es), engine=sorted({x for e in es for x in e["engine"]}),
                       outlets=sorted({x for e in es for x in e["outlets"]}), win=bool(wins), certain=any(e["certain"] for e in wins),
                       weak=bool(wins) and all(e["spent"] > 0 and e["margin"] == 0 for e in wins), near=any(e["near"] for e in es), capped=any(e["capped"] for e in es),
                       instant_only=bool(wins) and not any(e["mine"] for e in wins), taken=seat == win_seat and rnd == won_round, won_round=won_round if seat == win_seat else None)
            if wins:
                fw = wins[0]
                rec["first_win"] = fw
                if not rec["taken"]:
                    rows_r = rows
                    first_row = next(r for r in rows if r["i"] == fw["i"])
                    kind, detail = classify(rows_r, rnd, first_row, game_error, fw.get("line") or (), stops, max(e["i"] for e in wins))
                    rec["failure"] = kind; rec["failure_detail"] = detail
                    rec["won_later"] = seat == win_seat
            recs.append(rec)
        out["seats"].append(dict(seat=seat, deck=deck, won=seat == win_seat, won_round=won_round, own_rounds=len(mine_rounds), rows=st["rows"],
                                 evaluated=st["evaluated"], seconds=round(dt, 1), records=recs))
    return out


# ---------------------------------------------------------------- folders

def resolve(args):
    games, seen = [], set()
    def add(d):
        d = pathlib.Path(d)
        if d.name.startswith("aborted-"): return            # the runner set this try aside and played the game again
        if (d / "decisions").is_dir() and (d / "game.json").exists() and d.resolve() not in seen:
            seen.add(d.resolve()); games.append(d)
    for a in args:
        for p in (glob.glob(a) or glob.glob(f"runs/{a}") or [a]):        # a round's bare name too
            p = pathlib.Path(p)
            if not p.is_dir(): continue
            add(p)
            man = p / "manifest.json"
            if man.exists():
                m = json.load(open(man, encoding="utf8"))
                for c in m.get("cells", []):
                    sib = p.parent / f"{m['round']}-{c['id']}"
                    for q in sorted(sib.glob("*/")): add(q)
            for q in sorted(p.glob("*/")): add(q)
    return games


# ---------------------------------------------------------------- report

def build_summary(results):
    S = {d: dict(seats=0, own_turns=0, engine_live=0, outlet_reachable=0, win_available=0, certain_available=0, certain_taken=0, certain_strong_available=0,
                 certain_strong_taken=0, likely_available=0, likely_taken=0, taken_unflagged=0, wins=0,
                 failures={t: dict(certain=0, likely=0, certain_won_later=0) for t in ("recognition", "execution", "engine", "stopped")},
                 execution_split=dict(planned_win=0, engine_only=0), instant_only_wins=0, near_miss_rounds=0, capped_rounds=0) for d in DECKS}
    for g in results:
        for s in g["seats"]:
            d = S[s["deck"]]; d["seats"] += 1; d["wins"] += s["won"]
            flagged_taken = False
            for r in s["records"]:
                if r["own_turn"]:
                    d["own_turns"] += 1
                    d["engine_live"] += bool(r["engine"]); d["outlet_reachable"] += bool(r["outlets"])
                d["near_miss_rounds"] += r["near"] and not r["win"]; d["capped_rounds"] += r["capped"]
                if not r["win"]: continue
                if r.get("failure") == "stopped":           # attempted: neither a miss nor a failure to convert
                    d["failures"]["stopped"]["certain" if r["certain"] else "likely"] += 1
                    continue
                d["win_available"] += 1; d["instant_only_wins"] += r["instant_only"]
                if r["certain"]:
                    d["certain_available"] += 1; d["certain_taken"] += r["taken"]
                    if not r["weak"]: d["certain_strong_available"] += 1; d["certain_strong_taken"] += r["taken"]
                else:
                    d["likely_available"] += 1; d["likely_taken"] += r["taken"]
                if r["taken"]: flagged_taken = True
                if r.get("failure"):
                    t = d["failures"][r["failure"]]; k = "certain" if r["certain"] else "likely"; t[k] += 1
                    t["certain_won_later"] += (k == "certain" and r.get("won_later", False))
                    if r["failure"] == "execution": d["execution_split"][r["failure_detail"]["sub"]] += 1
            if s["won"] and not flagged_taken: d["taken_unflagged"] += 1
    for d in S.values():
        d["conversion_certain"] = round(d["certain_taken"] / d["certain_available"], 3) if d["certain_available"] else None
        d["conversion_certain_strong"] = round(d["certain_strong_taken"] / d["certain_strong_available"], 3) if d["certain_strong_available"] else None
    return S


def md_summary(S, n_games, secs, args):
    L = ["# Independent win audit: summary", "", f"Games read: {n_games}. Run time {secs:.0f} s. Source: {', '.join(args.runs)}.",
         "This file holds counts only (no hands, libraries or per-deal lines). The positions are in the SPOILERS file next to it.", "",
         "Unit: one (seat, round). A win is *taken* when that seat wins the game in that round. *Certain*: the catalogue line uses only deterministic",
         "rules. *Likely*: it relies on a gamble. *Strong*: the line leaves at least one finite mana unspent, so the finite-mana approximation (each source",
         "once, no Signet filtering, no life payments) is not what decides it.", "", "## Conversion of certain wins", "",
         "| deck | seats | own turns | certain available | taken | conversion | strong available | taken | strong conversion | likely available | taken |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    pc = lambda x: "-" if x is None else f"{x*100:.0f}%"
    tot = dict(a=0, t=0, sa=0, st=0, la=0, lt=0)
    for k, d in S.items():
        L.append(f"| {k} | {d['seats']} | {d['own_turns']} | {d['certain_available']} | {d['certain_taken']} | {pc(d['conversion_certain'])} | {d['certain_strong_available']} | {d['certain_strong_taken']} | {pc(d['conversion_certain_strong'])} | {d['likely_available']} | {d['likely_taken']} |")
        tot["a"] += d["certain_available"]; tot["t"] += d["certain_taken"]; tot["sa"] += d["certain_strong_available"]; tot["st"] += d["certain_strong_taken"]; tot["la"] += d["likely_available"]; tot["lt"] += d["likely_taken"]
    L.append(f"| all | {sum(d['seats'] for d in S.values())} | {sum(d['own_turns'] for d in S.values())} | {tot['a']} | {tot['t']} | {pc(tot['t']/tot['a'] if tot['a'] else None)} | {tot['sa']} | {tot['st']} | {pc(tot['st']/tot['sa'] if tot['sa'] else None)} | {tot['la']} | {tot['lt']} |")
    L += ["", "## Wins available and not taken, by failure type", "", "Recognition: the pilot never planned a win. Execution: it planned one (or ran the engine) and did not finish. Engine: an action was accepted and did nothing, was not offered, or the game errored.", "",
          "| deck | recognition (certain / likely) | execution (certain / likely) | of which planned a verified win / engine only | engine (certain / likely) | certain misses where the seat won a later round | not missed: attempted and stopped (certain / likely) |", "|---|---|---|---|---|---|---|"]
    for k, d in S.items():
        f = d["failures"]
        L.append(f"| {k} | {f['recognition']['certain']} / {f['recognition']['likely']} | {f['execution']['certain']} / {f['execution']['likely']} | {d['execution_split']['planned_win']} / {d['execution_split']['engine_only']} | {f['engine']['certain']} / {f['engine']['likely']} | {sum(x['certain_won_later'] for t, x in f.items() if t != 'stopped')} | {f['stopped']['certain']} / {f['stopped']['likely']} |")
    L += ["", "## Liveness of engines and outlets (own turns)", "", "| deck | own turns | unbounded engine live | outlet reachable | win available (any tier) | win only at instant speed on another turn |", "|---|---|---|---|---|---|"]
    for k, d in S.items(): L.append(f"| {k} | {d['own_turns']} | {d['engine_live']} | {d['outlet_reachable']} | {d['win_available']} | {d['instant_only_wins']} |")
    L += ["", "## How far to trust it", "",
          "| deck | wins the seat actually took that the audit did not flag | rounds with no win found but one appears with two extra mana | rounds where the search hit its limit |", "|---|---|---|---|"]
    for k, d in S.items(): L.append(f"| {k} | {d['taken_unflagged']} of {d['wins']} | {d['near_miss_rounds']} | {d['capped_rounds']} |")
    L += ["", "A taken win the audit did not flag is a gap in the catalogue or the reader (the audit missed a legal win). A near miss is a weak negative.", "",
          "## What the script cannot judge", "",
          "- Opposing interaction: the catalogue assumes goldfish play. A win the audit calls available could have been stopped at a real table.",
          "- Finite mana is approximate: each source once, no Signet filtering, no life payments, no hand-size or damage from painlands. A `no win` is weaker evidence than a `win`.",
          "- Library order is never assumed: a line that needs a specific card from the library counts it as findable; gambles are marked likely.",
          "- Only priority decisions with an empty stack are sampled, and only when the visible cards changed. A win that appears only in response to a stack object, or only after mana is made inside one set of cards, can be missed.",
          "- Planning and execution are told apart from the pilot's own rationale text and the next decision's state. Where the text is silent the verdict falls back to recognition; the rows are quoted in the SPOILERS file for a human to overrule.",
          "- `engine` is inferred (accepted action, nothing changed; or the pilot says it was not offered). It cannot tell an engine bug from a payment the pilot chose badly.",
          "- A win taken in a round is credited to the seat that won; a seat that killed some opponents in the round and not all is a miss."]
    return "\n".join(L) + "\n"


def md_spoilers(results, args):
    L = ["# SPOILERS: wins available and not taken, with positions", "",
         "Hands, graveyards, libraries and per-game lines. Do not read before playing the deals yourself.", ""]
    n = 0
    for g in results:
        for s in g["seats"]:
            for r in s["records"]:
                if not r.get("failure"): continue
                n += 1
                fw = r["first_win"]
                L += [f"## {g['game']} | {s['deck']} (seat {s['seat']}) | round {r['round']} | row {fw['i']} | {'certain' if r['certain'] else 'likely'}{' (weak: finite mana decides)' if r['weak'] else ''} | **{r['failure']}**"
                      + (f" ({r['failure_detail']['sub']})" if r['failure'] == 'execution' else ''), "",
                      f"Game winner: {g['winner']}{' (this seat, round %s)' % s['won_round'] if s['won'] else ''}. Step: {fw['step']}{' (instant window on another turn)' if not fw['mine'] else ''}.",
                      f"Position: hand {', '.join(fw['pos']['hand'])}. Board {', '.join(fw['pos']['battlefield'])}. Graveyard {', '.join(fw['pos']['graveyard'])}. Library {fw['pos']['library']}. Pool {fw['pos']['pool']}. Life {fw['pos']['life']}. Opponents {fw['pos']['opponents']}.",
                      f"Reader's line: {' > '.join(fw['line'])}", ""]
                for e in r["failure_detail"]["rows"]:
                    L.append(f"- row {e['row']} ({e['why']}): chose {e['chosen']}; pilot: \"{e['rationale']}\"" + (f" notes {e['notes']}" if e["notes"] else ""))
                if r["failure"] == "engine": L.append(f"- engine evidence: {'; '.join(r['failure_detail']['detail'])}")
                L.append("")
    if not n: L.append("None.")
    return "\n".join(L) + "\n"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("runs", nargs="*")
    ap.add_argument("--out", default=None, help="output folder (default: ./win_audit_<first run name>)")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 2))
    ap.add_argument("--rows", help="a fixture file of decision rows (dict key -> row); remaining arguments are keys")
    a = ap.parse_args(argv)
    if a.rows:
        rows = json.load(open(a.rows, encoding="utf8"))
        cats = {d: cr.load(d) for d in DECKS}
        for k in (a.runs or rows):
            r = evaluate_row(rows[k], cats)
            print(k, json.dumps(dict(win=r["win_this_turn"], certain=r["certain"], engine=r["unbounded_engine"], outlets=r["outlet_names"], line=r["line"], near_miss=r["near_miss"]), ensure_ascii=False))
        return 0
    games = resolve(a.runs)
    if not games: print("no game folders found", file=sys.stderr); return 2
    t0 = time.time()
    if a.jobs > 1 and len(games) > 1:
        with multiprocessing.Pool(a.jobs) as pool: results = pool.map(audit_game, [str(g) for g in games], chunksize=1)
    else: results = [audit_game(str(g)) for g in games]
    secs = time.time() - t0
    S = build_summary(results)
    out = pathlib.Path(a.out or f"win_audit_{pathlib.Path(a.runs[0]).name.rstrip('*')}"); out.mkdir(parents=True, exist_ok=True)
    (out / "win_audit.md").write_text(md_summary(S, len(games), secs, a), encoding="utf8")
    (out / "win_audit.json").write_text(json.dumps(dict(schema="win-audit/v1", games=len(games), seconds=round(secs), decks=S), indent=1, ensure_ascii=False), encoding="utf8")
    (out / "win_audit_SPOILERS.md").write_text(md_spoilers(results, a), encoding="utf8")
    (out / "win_audit_SPOILERS.json").write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str), encoding="utf8")
    print(f"{len(games)} games in {secs:.0f} s -> {out}")
    for k, d in S.items(): print(f"{k:9s} certain available {d['certain_available']:3d} taken {d['certain_taken']:3d} conversion {d['conversion_certain']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
