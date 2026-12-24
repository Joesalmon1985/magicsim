"""Which seats left a game by their own doing.

    python scripts/self_losses.py RUN_OR_GAME_FOLDER [...] [--json]

Reads the engine's own game log (privileged/server_game_events.jsonl) and, for the row number, the seat's decision log. Every
seat that lost is put in one class, with the cause named:

  own           it drew from a library its own cards had emptied; its own card took its last life (fetch and pain lands,
                Necropotence, Ad Nauseam, Ancient Tomb, a tutor's life cost ...); an own trigger said it loses (an unpaid Pact,
                Final Fortune)
  opponent      an opponent's card did it: damage or life loss, an opponent's draw or mill effect, an opponent's win
  cannot tell   the log does not say enough

The last life lost decides: a seat that paid itself low and was finished by an opponent is the opponent's.

"row" is the line of the seat's decision log (from 0) where it last chose the card named as the cause, else its last row.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

OWN, OPPONENT, UNKNOWN = "own", "opponent", "cannot tell"
CARD = r"(.+?) \[([0-9a-f]{3})\]"
OWNS = (re.compile(r"^(\S+) (?:casts|plays) " + CARD), re.compile(r"^(\S+) activates: .*? from " + CARD),
        re.compile(r"^(\S+) - Ability triggers: " + CARD), re.compile(r"^(\S+) puts " + CARD + r" from .*? onto the Battlefield"))
LIFE = re.compile(r"^(\S+) loses (\d+) life( at combat)? from " + CARD)
FROM_LIBRARY = re.compile(r"^(\S+) (?:puts|moves) .+? from library .*?\(source: " + CARD + r"\)")
LOST = re.compile(r"^(\S+) (lost the game due (.+)|has lost the game\.)$")
LOSE_TEXT = re.compile(r"^(\S+) - Ability triggers: " + CARD + r" - .*\byou lose the game\b", re.I)
WINS = re.compile(r"^(\S+) - Ability triggers: " + CARD + r" - .*\byou win the game\b", re.I)
COMBAT = re.compile(r"^\S+ (?:skip attack|attacks )|^Attacker: ")           # a turn that got this far is past the upkeep in which a Pact asks
DRAWS = re.compile(r"\bdraws?\b", re.I)


def messages(path: Path) -> list[str]:
    out = []
    with open(path, "rb") as f:
        for raw in f:
            if b'"game_action"' in raw:
                out.append(json.loads(raw).get("message") or "")
    return out


def classify(msgs: list[str]) -> list[dict]:
    """[{player, cls, cause, card, at}] for every seat the log says lost, in the order they lost."""
    owner: dict[str, str] = {}                              # card object -> who last used it
    caster: dict[str, str] = {}                             # card name -> who last cast it, for the copies of a storm spell: they are never cast
    last_life: dict[str, tuple] = {}                        # player -> (card, its user, at combat)
    removed: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)    # player -> (user, card) -> cards
    told: dict[str, tuple] = {}                             # player -> (card, message index) of a "you lose the game" trigger
    out, gone = [], set()
    winning: tuple | None = None                            # (player, card) of the last "you win the game" trigger
    for i, m in enumerate(msgs):
        for pat in OWNS:
            if x := pat.match(m):
                owner[x[3]] = x[1]
                if pat is OWNS[0]:
                    caster[x[2]] = x[1]
                break
        if x := LIFE.match(m):
            last_life[x[1]] = (x[4], owner.get(x[5]), bool(x[3]))
        if x := FROM_LIBRARY.match(m):
            removed[x[1]][(owner.get(x[3]) or caster.get(x[2]), x[2])] += 1
        if x := LOSE_TEXT.match(m):
            told[x[1]] = (x[2], i)
        if x := WINS.match(m):
            winning = (x[1], x[2])
        x = LOST.match(m)
        if not x or x[1] in gone:
            continue
        player, why = x[1], x[3] or ""
        if not why:                                          # "has lost" follows the line with the reason, when there is one
            why = next((y[3] for t in msgs[max(0, i - 2):i] if (y := LOST.match(t)) and y[1] == player and y[3]), "")
        gone.add(player)
        cls, cause, card = UNKNOWN, "no reason in the log", None
        before = msgs[max(0, i - 12):i]
        if why.startswith("draw from empty"):
            forced = next((t for t in reversed(before[-6:]) if (y := OWNS[1].match(t)) and y[1] != player
                           and DRAWS.search(t) and player in t.partition(" targeting ")[2]), None)
            by = removed[player]
            mine, theirs = (sum(n for (u, _), n in by.items() if u == player), sum(n for (u, _), n in by.items() if u and u != player))
            if forced:
                card = OWNS[1].match(forced)[2]
                cls, cause = OPPONENT, f"made to draw from an empty library by {card}"
            elif mine > theirs:
                card = max(((n, c) for (u, c), n in by.items() if u == player))[1]
                cls, cause = OWN, f"drew from an empty library it emptied with {card}"
            elif theirs:
                card = max(((n, c) for (u, c), n in by.items() if u and u != player))[1]
                cls, cause = OPPONENT, f"library emptied by {card}"
            else:
                cause = "drew from an empty library; nothing in the log says what emptied it"
        elif why.startswith("life is"):
            if player in last_life:
                card, user, combat = last_life[player]
                if combat:                                   # nobody attacks themselves
                    cls, cause = OPPONENT, f"{card} in combat"
                elif user is None:
                    cause = f"last life lost to {card}, whose user the log does not show"
                elif user == player:
                    cls, cause = OWN, f"its own {card} took the last life"
                else:
                    cls, cause = OPPONENT, card
            else:
                cause = "life reached 0 with no loss in the log"
        elif player in told and not any(COMBAT.match(t) for t in msgs[told[player][1]:i]):
            # however much was cast while the trigger waited (tr-r16-ia-seen-04: two spells with the Pact's five mana)
            card = told[player][0]
            cls, cause = OWN, f"its own {card}: lose the game"
        elif winning and winning[0] != player:
            cls, cause, card = OPPONENT, f"{winning[0]} won with {winning[1]}", winning[1]
        elif player in last_life and last_life[player][2]:
            card = last_life[player][0]
            cls, cause = OPPONENT, f"{card} in combat"
        out.append(dict(player=player, cls=cls, cause=cause, card=card, at=i))
    return out


def chosen_row(log: Path, card: str | None) -> int | None:
    """The last row at which the seat chose `card`, else its last row."""
    if not log.exists():
        return None
    hit, n = None, -1
    with open(log, "rb") as f:
        for n, raw in enumerate(f):
            if card and json.dumps(card)[1:-1].encode() in raw and b"GAME_SELECT" in raw:
                r = json.loads(raw)
                if r.get("decision_type") != "GAME_SELECT":      # casts and activations, not cards picked as a cost
                    continue
                choice = (r.get("decision") or {}).get("choice")
                if any(str(c.get("id")) == str(choice) and str(c.get("name")) == card
                       for c in (r.get("legal") or {}).get("choices") or []):
                    hit = n
    return hit if hit is not None else (n if n >= 0 else None)


def game_losses(d: Path) -> list[dict] | None:
    """The classified losses of one game folder, with seat and row; None when the game has no engine log."""
    events = d / "privileged" / "server_game_events.jsonl"
    if not events.exists():
        return None
    seats = {s["name"]: s["seat"] for s in json.loads((d / "game.json").read_text(encoding="utf-8")).get("seats") or []}
    out = classify(messages(events))
    for e in out:
        e["seat"] = seats.get(e["player"])
        e["row"] = None if e["seat"] is None else chosen_row(d / "decisions" / f"seat{e['seat']}.jsonl",
                                                             e["card"] if e["cls"] == OWN else None)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    counts: collections.Counter = collections.Counter()
    for folder in a.folders:
        root = Path(folder)
        if root.name.lower().startswith("human"):
            raise SystemExit("human games are not read")
        cells = [root]
        if (root / "manifest.json").exists():
            man = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            cells = [root.parent / f"{man.get('round', root.name)}-{c['id']}" for c in man.get("cells") or []]
        for cell in cells:
            for d in ([cell] if (cell / "game.json").exists() else sorted(p.parent for p in cell.glob("20*/game.json"))):
                for e in game_losses(d) or []:
                    if e["cls"] == OPPONENT:
                        continue
                    counts[(e["player"], e["cls"], e["cause"])] += 1
                    print(f"{d.parent.name}\t{e['player']}\t{e['cls']}\trow {e['row']}\t{e['cause']}")
    print()
    for (deck, cls, cause), n in sorted(counts.items()):
        print(f"{n}\t{deck}\t{cls}\t{cause}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
