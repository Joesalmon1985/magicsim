"""Recorded prompts put to today's pilot, without an engine (kind = "row" of scenarios/regression, format in its README).

A moment is stored once in `scenarios/regression/rows/<name>.json`: the prompts of one seat that matter, as the pilot saw them. Nothing of
privileged/ goes in. Take one from a recorded game:

    python scripts/scenario_rows.py runs/tr-r16-ia-fresh-01/<game> 0 131,133,134,136,137 bf-top

The pilot is the one the training rounds give the deck (train_round.AGENT), started and asked as the seat controller does it.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

LIB = ROOT / "scenarios" / "regression"
KEEP = ("seat", "player", "decision_type", "message", "context", "turn", "step", "active_player", "game_seq", "observation", "legal", "decision")
ZONES = ("battlefield", "hand", "graveyard", "exile")
OWN = ("id", "tapped", "summoning_sick")        # what two copies of one card differ in; the rest is stored once


# ---- the file ------------------------------------------------------------------------------------------------------------------

def may_become_a_scenario(game: Path) -> dict:
    """The game's game.json. A person's reserved game is refused before anything of it is opened, a tournament's deal before its prompts are."""
    from commander_lab.held_out import refuse, refuse_run
    for part in Path(game).resolve().parts:
        refuse_run(part, "a scenario")
    meta = json.loads((Path(game) / "game.json").read_text(encoding="utf-8"))
    refuse_run(str(meta["run_id"]), "a scenario")
    refuse([meta["game_seed"]], "a scenario")
    return meta


def take(game: Path, seat: int, rows: list[int]) -> dict:
    meta = may_become_a_scenario(game)
    cards: list[dict] = []
    seen: dict[str, int] = {}

    def pack(card):
        if not isinstance(card, dict):
            return card
        body = {k: v for k, v in card.items() if k not in OWN}
        key = json.dumps(body, sort_keys=True)
        if key not in seen:
            seen[key] = len(cards)
            cards.append(body)
        return {"=": seen[key], **{k: card[k] for k in OWN if k in card}}

    prompts = {}
    with open(game / "decisions" / f"seat{seat}.jsonl", encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if n > max(rows):
                break
            if n in rows:
                r = {k: v for k, v in json.loads(line).items() if k in KEEP}
                for p in r["observation"].get("board") or []:
                    for z in ZONES:
                        if isinstance(p.get(z), list):
                            p[z] = [pack(c) for c in p[z]]
                prompts[str(n)] = r
    assert len(prompts) == len(set(rows)), f"rows {sorted(set(map(str, rows)) - set(prompts))} not in the record"
    return {"build": meta["app_version"], "mode": "gf" if "-gf-" in meta["run_id"] else "ia", "run": meta["run_id"], "game_seed": meta["game_seed"], "seat": seat,
            "seats": [{"name": s["name"], "commander": s.get("commander")} for s in meta["seats"]], "cards": cards, "prompts": prompts}


def write(doc: dict, path: Path) -> None:
    lines = [f'{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' for k, v in doc.items() if k not in ("cards", "prompts")]
    for key in ("cards", "prompts"):
        v = doc[key]
        body = [json.dumps(c, ensure_ascii=False) for c in v] if isinstance(v, list) else \
            [f"{json.dumps(k)}: {json.dumps(r, ensure_ascii=False)}" for k, r in v.items()]
        a, z = "[]" if isinstance(v, list) else "{}"
        lines.append(f'"{key}": {a}\n' + ",\n".join(body) + f"\n{z}")
    path.write_text("{" + ",\n".join(lines) + "}\n", encoding="utf-8", newline="\n")


def load(name: str) -> dict:
    doc = json.loads((LIB / "rows" / f"{name}.json").read_text(encoding="utf-8"))
    for r in doc["prompts"].values():
        for p in r["observation"].get("board") or []:
            for z in ZONES:
                if isinstance(p.get(z), list):
                    p[z] = [dict(copy.deepcopy(doc["cards"][c["="]]), **{k: v for k, v in c.items() if k != "="})
                            if isinstance(c, dict) and "=" in c else c for c in p[z]]
    return doc


# ---- changes of a position (the same words as for an engine position, scenario_suite.changed) --------------------------------------

@lru_cache(maxsize=1)
def _catalogue():
    from commander_lab.catalogue import Catalogue
    return Catalogue.load(ROOT / "data" / "catalogue" / "lab-decks-v1.json")


def new_card(name: str, pid: str, permanent: bool) -> dict:
    """A card as the bridge would show it, from the repository's catalogue."""
    e = _catalogue().get(name)
    assert e, f"{name} is not in the catalogue"
    out = {"name": e["engine_name"], "id": pid, "rules": list(e["rules"])}
    if e.get("mana_cost"):
        out["mana_cost"] = e["mana_cost"]
    if "Creature" in e["types"]:
        out |= {"power": e["power"], "toughness": e["toughness"]}
    return out | ({"tapped": False} if permanent else {})


def change(row: dict, what: dict, tag: str = "x") -> dict:
    """`what`: {seat name: {life, tap, untap, <zone>_add, <zone>_remove}} plus `offer`, `unoffer` (choices by card name), `stack_remove`, `stack_add`,
    and `mode_order = "turned"`. A name that is not there is an error: a variation that changes nothing proves nothing."""
    row = copy.deepcopy(row)
    board = row["observation"]["board"]
    choices = row["legal"].get("choices") or []
    gone: set[str] = set()
    for who, c in what.items():
        if who in ("offer", "unoffer", "stack_remove", "stack_add", "mode_order"):
            continue
        me = next(p for p in board if p.get("name") == who)
        for key, v in c.items():
            if key == "life":
                me["life"] = v
            elif key in ("tap", "untap"):
                for name in v:
                    p = next((p for p in me["battlefield"] if p["name"] == name and bool(p.get("tapped")) == (key == "untap")), None)
                    assert p, f"{who} has no {name} to {key}"
                    p["tapped"] = key == "tap"
                    if key == "tap":
                        gone.add(str(p["id"]) + "#mana")
            else:
                zone, _, verb = key.rpartition("_")
                assert zone in ZONES and verb in ("add", "remove"), key
                if zone == "hand" and not isinstance(me.get("hand"), list):
                    me["hand_size"] = (me.get("hand_size") or 0) + (len(v) if verb == "add" else -len(v))
                    continue
                cards = me.setdefault(zone, [])
                for i, name in enumerate(v):
                    if verb == "add":
                        cards.append(new_card(name, f"p9{tag}{zone[0]}{i}", zone == "battlefield"))
                        if name in (me.get("commanders") or []):        # the engine lists a commander only while it is in the command zone
                            me["commanders"] = [x for x in me["commanders"] if x != name]
                            if not me["commanders"]:
                                del me["commanders"]
                    else:
                        k = next((k for k, p in enumerate(cards) if p["name"] == name), None)
                        assert k is not None, f"{who} has no {name} in the {zone}"
                        gone.add(str(cards.pop(k)["id"]))
                if zone == "hand":
                    me["hand_size"] = len(cards)
    if what.get("stack_remove"):
        stack = row["observation"].get("stack") or []
        for name in what["stack_remove"]:
            k = next(k for k, s in enumerate(stack) if s.get("name") == name)
            stack.pop(k)
    for i, s in enumerate(what.get("stack_add") or []):         # on top of the stack: {name, owner}
        e = _catalogue().get(s["name"])
        row["observation"].setdefault("stack", []).insert(0, {"name": s["name"], "owner": s["owner"], "id": f"p9s{i}", "rules": list(e["rules"])}
                                                          | ({"mana_cost": e["mana_cost"]} if e.get("mana_cost") else {}))
    if what.get("mode_order") == "turned" and len(choices) > 1 and "description" in choices[1]:      # only prompts that list modes
        choices[0]["description"], choices[1]["description"] = choices[1]["description"], choices[0]["description"]
    choices = [c for c in choices if str(c.get("id")) not in gone and c.get("name") not in (what.get("unoffer") or [])]
    for name in what.get("offer") or []:
        me = next(p for p in board if p.get("is_you"))
        c = next(c for z in ("hand", "battlefield") for c in me.get(z) or [] if c["name"] == name)
        e = _catalogue().get(name)
        choices.append({"name": name, "id": c["id"], "index": len(choices), "action": "land" if "Land" in e["types"] else "cast"}
                       | ({"mana_cost": e["mana_cost"]} if e.get("mana_cost") else {}))
    if row["legal"].get("choices") is not None:
        row["legal"]["choices"] = choices
    if not choices and row["decision_type"] == "GAME_SELECT" and row["legal"].get("combat_phase") is None:
        row["legal"]["response_type"] = "boolean"
    return row


# ---- asking --------------------------------------------------------------------------------------------------------------------------

def _player(doc: dict, mode: str):
    from commander_lab.config import SeatConfig
    from commander_lab.factory import make_player
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state
    from train_round import AGENT, DECKS

    fresh_process_state()
    s = doc["seats"][doc["seat"]]
    deck = ROOT / DECKS[s["name"]]
    p = make_player(None, SeatConfig(name=s["name"], type="competitive", deck=deck, agent_config=ROOT / AGENT[mode, s["name"]]), doc["seat"], ROOT, None)
    cmd = s["commander"].split(" + ")
    cards = [x.strip() for x in deck.read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
    p.on_game_start(SeatInfo(game_id="scenario", seat=doc["seat"], name=s["name"], commander=s["commander"], deck_name=s["name"],
                             decklist=[f"1 {c} (commander)" for c in cmd] + [c for c in cards if c.partition(" ")[2] not in cmd],
                             opponents=[{"name": o["name"], "commander": o["commander"]} for i, o in enumerate(doc["seats"]) if i != doc["seat"]]))
    return p


def _said(row: dict, params: dict) -> dict:
    """The answer in the game's words: {pass, play, how, target, owner, mode, answer, amount}."""
    out: dict = {}
    obs, legal = row["observation"], row["legal"]
    pick = str(params.get("choice", params.get("text", "")))
    chosen = [x for x in re.split(r"[ ,]+", str(params.get("choices") or pick)) if x]
    offered = {str(c.get("id", c.get("index", i))): c for i, c in enumerate(legal.get("choices") or [])}
    offered |= {str(c["index"]): c for c in offered.values() if "index" in c and "id" not in c}
    where = {str(c.get("id")): (c.get("name"), p.get("name")) for p in obs.get("board") or [] for z in ZONES for c in p.get(z) or [] if isinstance(c, dict)}
    where |= {str(c.get("id")): (c.get("name"), c.get("owner")) for c in obs.get("stack") or [] if c.get("id")}
    if row["decision_type"] == "GAME_SELECT" and legal.get("combat_phase") is None:
        if pick in offered:
            c = offered[pick]
            out |= {"play": c.get("name"), "how": c.get("action"), "ability": params.get("ability")}
        elif pick.startswith("mana:"):
            out |= {"play": (where.get(pick.split(":")[1]) or (pick,))[0], "how": "mana"}
        else:
            out["pass"] = True
    elif row["decision_type"] == "GAME_ASK":
        out["answer"] = "yes" if pick in ("yes", "true", "True") else "no"
    elif "amount" in params:
        out["amount"] = params["amount"]
    elif params.get("attackers") is not None or params.get("blockers") is not None:
        out["combat"] = params.get("attackers") or params.get("blockers")
    elif pick in ("no", ""):
        out["pass"] = True
    else:
        c = [offered.get(x) or {} for x in chosen]
        names = [y.get("name") or (where.get(x) or (None,))[0] for x, y in zip(chosen, c)]
        if any(names):
            out |= {"target": names, "owner": [(where.get(x) or (None, None))[1] for x in chosen]}
        else:
            out["mode"] = " / ".join(str(y.get("description") or y.get("text") or x) for x, y in zip(chosen, c))
    return out


def ask(doc: dict, rows: list[int], what: dict | None = None, mode: str | None = None) -> list[dict]:
    """The answers of one new pilot to these prompts in this order: [{row, said, same, why}] ('same': as recorded)."""
    from agent_replay import request_from_row

    from commander_lab.deterministic import try_resolve
    p = _player(doc, mode or doc["mode"])
    out = []
    for n in rows:
        r = change(doc["prompts"][str(n)], what or {})
        req = request_from_row(dict(r, game_id="scenario", decision_id=f"scenario:{n}"))
        p.on_prompt(req)
        d = None if p.wants_empty(req) else try_resolve(req)
        d = d or p.decide(req)
        if d.is_pass:
            p.skip_for(req)
        old = doc["prompts"][str(n)]
        out.append({"row": n, "said": _said(r, d.params), "same": _said(r, d.params) == _said(old, old["decision"]), "why": d.rationale or "", "params": d.params,
                    "offered": sorted({str(c["name"]) for c in r["legal"].get("choices") or [] if c.get("name")})})
    return out


# ---- judging -------------------------------------------------------------------------------------------------------------------------

def _any(a, b) -> bool:
    return bool({str(x) for x in (a if isinstance(a, list) else [a]) if x} & set(b))


def wrong(said: dict, want: dict) -> str:
    """Why this answer is not what the scenario asks, '' when it is."""
    out = []
    for k, v in want.items():
        v = v if isinstance(v, list) or k in ("pass", "amount_min", "amount_max") else [v]
        ok = {"play": lambda: said.get("play") in v, "not_play": lambda: said.get("play") not in v,
              "pass": lambda: bool(said.get("pass")) == v,
              "target": lambda: _any(said.get("target"), v), "not_target": lambda: not _any(said.get("target"), v),
              "owner": lambda: _any(said.get("owner"), v), "not_owner": lambda: not _any(said.get("owner"), v),
              "mode": lambda: any(x.lower() in str(said.get("mode")).lower() for x in v),
              "not_mode": lambda: not any(x.lower() in str(said.get("mode")).lower() for x in v),
              "answer": lambda: said.get("answer") in v,
              "amount_min": lambda: (said.get("amount") or 0) >= v, "amount_max": lambda: (said.get("amount") or 0) <= v}
        if k not in ok:
            raise ValueError(f"unknown word in [answer]: {k}")
        if not ok[k]():
            out.append(f"{k} {v}")
    said = ", ".join(f"{k} {v}" for k, v in said.items() if v)
    return f"wanted {'; '.join(out)}, got {said}" if out else ""


def judge(sc: dict) -> tuple[str, str]:
    """(PASS | FAIL | NOT RUN, why) of one row scenario or variation, already merged (scenario_suite.expand)."""
    spec = sc["rows"]
    doc = load(spec["file"])
    some = sc["answer"].get("any")                      # wanted at one of the prompts, whichever
    want = {int(k): v for k, v in sc["answer"].items() if k != "any"}
    rows = [int(x) for x in spec["ask"]]
    assert set(want) <= set(rows), f"{sc['id']}: [answer] names a prompt that is not asked"
    got = ask(doc, rows, sc.get("change"), spec.get("mode"))
    if some is not None:
        hit = next((g for g in got if not wrong(g["said"], some)), None)
        if hit:
            return "PASS", f"row {hit['row']}: {next(iter(hit['said'].items()))}"
        return "FAIL", f"at none of the prompts {some}: " + "; ".join(f"row {g['row']} {wrong(g['said'], some)}" for g in got)
    bad = []
    for before, g in zip([None, *got], got):
        if g["row"] in want:
            w = want[g["row"]]
            if w.get("as_cast"):                         # the target is the one the pilot itself gave as its reason, one prompt before
                named = [n for n in g["offered"] if before and n in before["why"]]
                if not named:
                    return "NOT RUN", f"row {g['row']}: the reason given one prompt before names none of the targets ({(before or {}).get('why', '')[:160]})"
                w = {**{k: v for k, v in w.items() if k != "as_cast"}, "target": named}
            w = wrong(g["said"], w)
            if w:
                bad.append(f"row {g['row']}: {w} | {g['why'][:200]}")
        elif not g["same"] and spec.get("earlier", "same") == "same":
            if bad:
                break
            return "NOT RUN", f"row {g['row']} is answered otherwise today ({g['said']}), so the prompts after it do not follow"
    return ("FAIL", "; ".join(bad)) if bad else ("PASS", "; ".join(f"row {g['row']}: {next(iter(g['said'].items()), '')}" for g in got if g["row"] in want))


def main() -> None:
    game, seat, rows, name = sys.argv[1:5]
    path = LIB / "rows" / f"{name}.json"
    write(take(Path(game), int(seat), [int(x) for x in rows.split(",")]), path)
    print(path, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
