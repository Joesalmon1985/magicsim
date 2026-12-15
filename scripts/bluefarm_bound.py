"""An optimistic goldfish bound for Blue Farm's bridge-executable wins (Thassa's Oracle + Demonic Consultation or
Tainted Pact), from the pinned decklist.

Why: the graduation targets ask for >= 90% goldfish wins with a median win on own turn <= 5. This Monte Carlo plays
the draws of the real 99 with rules that favour the pilot at every turn, so its win-turn distribution is an upper
bound on what any pilot can reach with these lines. Its favours:
* colours are ignored (any mana pays any cost); every land enters untapped; fetches cost nothing;
* every tutor finds whichever piece is missing (Gifts and Intuition included), Gamble never discards it, and Diabolic
  Intent and Beseech the Mirror always have their extra cost;
* Necropotence draws 10 at the end of the turn, Ad Nauseam 15 at once; Tymna draws 2 a turn from the turn after she
  is cast;
* one free mulligan when the seven has no piece and no tutor, or fewer than two mana sources.
Left out: the Underworld Breach + Lion's Eye Diamond + Brain Freeze line, whose LED mana the bridge cannot reach
(docs/cedh/bluefarm/02-breach-led-bridge.md), and value cards (Rhystic Study, Mystic Remora, Smothering Tithe,
Esper Sentinel) that draw nothing against inert seats.

    python scripts/bluefarm_bound.py [--trials 20000] [--seed 1]
"""

from __future__ import annotations

import argparse
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "decks/benchmark/cedh-pod-v1/bluefarm.txt"

ORACLE, CONSULT, PACT = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
# tutor -> (mana, delivers now (True) or on top of the library for the next draw (False))
TUTORS = {"Demonic Tutor": (2, True), "Diabolic Intent": (2, True), "Gamble": (1, True), "Gifts Ungiven": (4, True),
          "Intuition": (3, True), "Beseech the Mirror": (4, True), "Vampiric Tutor": (1, False),
          "Imperial Seal": (1, False)}
# (Enlightened Tutor and Ranger-Captain of Eos cannot reach a piece; Demonic Consultation and Tainted Pact are left as
# finishers, not tutors)
DOUBLE_LANDS = {"Ancient Tomb", "City of Traitors"}
# permanent mana: (cost, mana per turn from the turn after it is cast; 0-cost moxen from the turn they are cast)
ROCKS = {"Sol Ring": (1, 2), "Arcane Signet": (2, 1), "Fellwar Stone": (2, 0), "Chrome Mox": (0, 1),
         "Mox Diamond": (0, 1), "Mox Opal": (0, 0)}
# one-shot mana: net gain on the turn it is used
ONE_SHOT = {"Lotus Petal": 1, "Simian Spirit Guide": 1, "Dark Ritual": 2, "Cabal Ritual": 1, "Rite of Flame": 1,
            "Mana Vault": 2}
LANDS = {"Ancient Tomb", "Arid Mesa", "Badlands", "Bloodstained Mire", "Cavern of Souls", "City of Brass",
         "City of Traitors", "Command Tower", "Exotic Orchard", "Flooded Strand", "Gemstone Caverns",
         "Mana Confluence", "Marsh Flats", "Mistrise Village", "Misty Rainforest", "Otawara, Soaring City",
         "Plateau", "Polluted Delta", "Scalding Tarn", "Scrubland", "Starting Town", "Tundra", "Underground Sea",
         "Verdant Catacombs", "Volcanic Island", "Watery Grave", "Windswept Heath"}


def deck() -> list[str]:
    out, main = [], False
    for line in DECK.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s == "Deck":
            main = True
            continue
        if main and s and not s.startswith("#"):
            n, name = s.split(" ", 1)
            out += [name] * int(n)
    return out


def sources(hand: list[str]) -> int:
    return sum(1 for c in hand if c in LANDS or c in ROCKS or c in ONE_SHOT)


def keepable(hand: list[str]) -> bool:
    useful = any(c in (ORACLE, CONSULT, PACT) or c in TUTORS for c in hand)
    return useful and sources(hand) >= 2


def play(cards: list[str], rng: random.Random, max_turn: int = 10) -> int | None:
    lib = cards[:]
    rng.shuffle(lib)
    hand = [lib.pop() for _ in range(7)]
    if not keepable(hand):                         # one free mulligan
        lib += hand
        rng.shuffle(lib)
        hand = [lib.pop() for _ in range(7)]
    lands, rocks_now, rocks_next, tymna, necro = 0, 0, 0, None, False
    top: list[str] = []                            # pieces a top-of-library tutor put there
    for t in range(1, max_turn + 1):
        hand.append(top.pop() if top else lib.pop())
        if tymna is not None and t > tymna:
            hand += [lib.pop() for _ in range(2)]
        rocks_now += rocks_next
        rocks_next = 0
        land = next((c for c in hand if c in DOUBLE_LANDS), None) or next((c for c in hand if c in LANDS), None)
        if land:
            hand.remove(land)
            lands += 2 if land in DOUBLE_LANDS else 1
        mana = lands + rocks_now + sum(ONE_SHOT[c] for c in hand if c in ONE_SHOT)
        # the win this turn: Oracle (3) and Consultation (1) or Pact (2), each in hand or one tutor away
        need = []
        if ORACLE not in hand:
            need.append("O")
        fin = 1 if CONSULT in hand else 2 if PACT in hand else None
        if fin is None:
            need.append("F")
            fin = 1
        now = sorted(c for c in hand if c in TUTORS and TUTORS[c][1])
        cost = 3 + fin + sum(sorted(TUTORS[c][0] for c in now)[:len(need)])
        if len(now) >= len(need) and cost <= mana:
            return t
        # otherwise: tutors for what is missing, then rocks, then Tymna, Necropotence, Ad Nauseam
        spend = lands + rocks_now
        for c in sorted((c for c in hand if c in TUTORS), key=lambda c: TUTORS[c][0]):
            if not need or TUTORS[c][0] > spend:
                continue
            spend -= TUTORS[c][0]
            hand.remove(c)
            piece = ORACLE if need[0] == "O" else CONSULT
            need.pop(0)
            if piece in lib:
                lib.remove(piece)
            (hand if TUTORS[c][1] else top).append(piece)
        for c in [c for c in hand if c in ROCKS]:
            cost_r, per = ROCKS[c]
            if cost_r <= spend:
                spend -= cost_r
                hand.remove(c)
                if cost_r == 0:
                    rocks_now += per
                else:
                    rocks_next += per
        if tymna is None and spend >= 3:
            tymna, spend = t, spend - 3
        if "Necropotence" in hand and spend >= 3 and not necro:
            hand.remove("Necropotence")
            necro, spend = True, spend - 3
            hand += [lib.pop() for _ in range(10)]
        if "Ad Nauseam" in hand and spend >= 5:
            hand.remove("Ad Nauseam")
            hand += [lib.pop() for _ in range(15)]
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    cards = deck()
    assert len(cards) == 98, len(cards)            # 100 less the two commanders
    wins = [play(cards, rng) for _ in range(a.trials)]
    print(f"{a.trials} games, optimistic bound (Oracle + Consultation/Pact only)")
    for t in range(1, 11):
        print(f"  won by own turn {t:2d}: {sum(1 for w in wins if w is not None and w <= t) / a.trials:6.1%}")
    turns = [w for w in wins if w is not None]
    print(f"  median win turn (wins by turn 10): {statistics.median(turns):.1f}; "
          f"median over all games: {statistics.median([w if w is not None else 99 for w in wins]):.1f}")


if __name__ == "__main__":
    main()
