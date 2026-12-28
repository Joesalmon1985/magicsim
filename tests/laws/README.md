# Laws: what a repaired error has to keep true

The errors of the old pilots, turned into checks that no pilot's code takes part in. A repair is finished when its family is
green on the open cases and the reviewer reports the held-back ones green too (docs/architecture-review/DESIGN.md, section 9a).

| File | What it holds |
|---|---|
| `families.json` | the 506 tactical and interface failures in 40 families by cause: what must hold, law or judgement, member ids; strategic and uncertain ones apart |
| `laws.py`, `position.py` | general predicates over (position, offers, answer), read from the rules text; no card names |
| `witnesses.jsonl` | recorded positions with the answers that are right, or wrong, by the rules of Magic, and why; `sure` is high or medium |
| `pairs.jsonl` | "plan A is better than plan B here", for errors of judgement |
| `texts.json`, `cards.json`, `seats.json` | rules texts, card facts and seats the cases point to |
| `store.py`, `judge.py` | reads the cases; says pass, fail or moot |
| `vary.py` | made variations: neutral ones keep the verdict, telling ones bring their own |
| `adapter.py`, `adapter_pilot.py` | the interface a pilot must offer; the only file that knows the new pilot |
| `run.py` | asks a pilot all cases, in parallel, and counts by family |
| `held_back/` | one quarter of the cases, chosen by a hash of the id: see its README before touching it |

    python tests/laws/run.py --show                                             # the new pilot
    python tests/laws/run.py --adapter scripts/laws_old_pilot.py:OldPilot       # the old one
    python tests/laws/run.py --cases witnesses --family payment-possible        # quick, one family

**Moot** means the pilot did something the case does not speak about (it cast another spell than the one whose payment is
asked). It counts neither way; many moot cases mean that the family is hardly tested for this pilot.

**Adding a case.** Take the row as recorded: only what that seat saw. State what is right from the rules and the position,
never from what a pilot did or an old test expected. If two sound players could differ, it is strategy: leave it out. Fields:
`id, family, deck, sure, expect, reason, source, failures, seat, row` and `before` where an earlier answer matters; the forms
of `expect` are in `judge.py`. An id whose hash falls in the held-back quarter goes to the reviewer
(`store.held_back(id)`), and tests/laws/test_wellformed.py says if a file is not in order.

**Families without a case here:** `engine-tells-all` (tested in tests/interface); `public-knowledge-is-kept`,
`holds-are-priced`, `threat-is-read`, `gifts-are-priced`: no recorded position was found in which only one answer is
sound. `board-as-it-is` is tested by variations alone.

**Not varied:** colours are not permuted, because a card's cost, colours and searches hang together in its text and the pilots
know cards by name; an answer is not added to a known hand, because what follows from it is judgement.

**Baseline, 28 December 2026, old pilot (csi-001 on this branch), pass of asked:**

| | witnesses | pairs | neutral variations | telling variations |
|---|---|---|---|---|
| open (1,367 cases, 7 minutes) | 191 of 196 | 63 of 66 | 836 of 870 | 128 of 128 |
| held back (926 cases) | 73 of 78 | 18 of 20 | 669 of 707 | 91 of 91 |

Read it with care: this pilot was repaired on many of these very positions, and most of the machine-found cases are ones it
already played right in round 24. The 59 round 24 cases that carry a failure id were all failed by the pilot as it played that
round. The table therefore says what a new pilot must not lose, not how good the old one is.
