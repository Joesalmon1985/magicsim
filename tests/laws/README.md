# Laws: what a repaired error has to keep true

The errors of the old pilots, turned into checks that no pilot's code takes part in. A repair is finished when its family is
green on the open cases and the reviewer reports the held-back ones green too (docs/architecture-review/DESIGN.md, section 9a).

| File | What it holds |
|---|---|
| `families.json` | the 506 tactical and interface failures in 40 families by cause: what must hold, law or judgement, member ids; strategic and uncertain ones apart |
| `laws.py`, `laws_play.py`, `reading.py`, `position.py` | general predicates over (position, offers, answer), read from the rules text; no card names. A law returns nothing where it has nothing to say, "" where it is kept, a text where it is broken |
| `described.json` | repaired failures that one of these laws states: the measure of "errors return" |
| `witnesses.jsonl` | recorded positions with the answers that are right, or wrong, by the rules of Magic, and why; `sure` is high or medium |
| `pairs.jsonl` | "plan A is better than plan B here", for errors of judgement |
| `texts.json`, `cards.json`, `seats.json` | rules texts, card facts and seats the cases point to |
| `store.py`, `judge.py` | reads the cases; says pass, fail or moot |
| `vary.py`, `kinds.json` | made variations: moved as a whole, the other mode, another deck, another card of the same kind, and telling changes on top of one of these. `kinds.json` is written by scripts/laws_kinds.py from the pilot's card descriptions |
| `adapter.py`, `adapter_pilot.py` | the interface a pilot must offer; the only file that knows the new pilot |
| `run.py` | asks a pilot all cases, in parallel, and counts by family |
| `records.py`, `scan.py` | every own decision of rounds 23 and 24 held against every law; the records are outside the repository (`LAWS_RUNS`) |
| `gate.py` | two versions of the new pilot held against each other: for every repair |
| `false_proofs.py` | plans called certain on a sample of recorded decisions, carried out without the search: by the rules, and as the link sends them |
| `owing.py` | no plan chosen on a recorded decision leaves us losing later by our own act without a win found, or the mana to pay, before |
| `held_back/` | one quarter of the cases, chosen by a hash of the id: see its README before touching it |

    python tests/laws/gate.py HEAD work                                         # before a repair is committed; exit code 0, 1 or 2
    python tests/laws/scan.py --answers work                                    # all recorded decisions, by family per 10,000
    python tests/laws/scan.py --most 0                                          # the same for the answers as recorded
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

**What the gate says.** (a) cases, and laws on recorded decisions, that NEW breaks and OLD does not: these must be mended or
explained. (b) recorded decisions answered otherwise, by the families whose laws speak there and by aim before and after: read
whether a repair changed more than it meant to. The held-back cases are neither asked nor counted. Of each turn the first 12
decisions are read (`--most`), since a few endless turns hold two thirds of all rows. The recorded position is the old
pilot's; in the middle of one of its lines the new pilot is asked without its own plan.

**What the pilot remembers.** Each recorded decision, and each case that is one, is asked with what that seat was shown in its game
before: the scan walks its prompts through the pilot's memory (`follow` of the adapter) without letting it answer them. That gives it the tax
of a commander, the card behind a copy and a card of ours under another player. What was sent is not told: it knows of no permission given by a
spell and no ability already used this turn. Made variations have no past. `LAWS_PAST=0` asks as if the game began at the prompt. A question that follows
another play than the pilot's own is judged without its plan.

With two versions not asked before it took 701 seconds while others worked on the machine; answers of a version asked before are
kept in the temp folder, so the next run asks only the other one. Two copies of one version differ in nothing.

**A case that judged wrongly** gets the field `withdrawn` with the reason: it stays in the file and is not asked. Only its keeper does this.

**Mana asked for on resolution** (the card's own price, a trigger of ours, an opponent's tax) belongs to the cost as far as the
payment covers it: `reading.prices_on_resolution`, read from the rules text.

**Wins stay found.** `wins.jsonl` lists each recorded decision on which some version proved a win of the same turn; it only grows
(`python tests/laws/wins.py VERSION`). The gate asks all of them and fails (exit 1, "wins lost") if NEW has no certain win where OLD had
one, or where the list has one. Another certain win is as good. `false` with a reason: the judge found the proof wrong. `missing`: lost
already when it was listed, shown each time as a debt; take the mark away when it is found again.

**A new law** goes into `LAWS` of its family. Run the scan, read ten places it reports, and sharpen it until nine of ten are real.

**Not testable offline:** `engine-tells-all` (tested in tests/interface); `model-of-a-step` needs the position after the step
(scripts/pilot_model_check.py); `one-rule-everywhere` is about code, not about one decision. `public-knowledge-is-kept`,
`holds-are-priced`, `threat-is-read` and `gifts-are-priced`: no recorded position was found in which only one answer is sound.
`locks-and-taxes-are-read`, `top-card-is-kept` and `found-win-is-started` have a predicate, but no recorded decision of the two
rounds gave it something to judge.

**Not varied:** colours are not permuted, because a card's cost, colours and searches hang together in its text and the pilots
know cards by name; an answer is not added to a known hand, because what follows from it is judgement.

**Baseline:** docs/architecture-review/evidence/9-laws.md.
