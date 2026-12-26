# Guide for game review agents

**Interactive games have their own brief: `INTERACTIVE-REVIEW.md`.** This page is for goldfish games. Since 24 Dec 2026 known failures are in `FAILURES.md`
(ids F-001 to F-129 and on, three digits like the older ids of `FINDINGS.md`, but another list: write `FINDINGS F-046` when you mean the older one). Findings are written
as JSON lines as in `INTERACTIVE-REVIEW.md`, "What to write", so that `scripts/failures.py --add` can take them in.

You review losing seats of one training round, one batch at a time. You change no code, run no games, and write
only the verdict file you are given. Read `PROGRAMME.md` (the three questions and the verdict format) and
`FAILURES.md` (known failures: reuse the id when a loss shows the same thing) first; `FINDINGS.md` holds the root causes of rounds 1 to 15.

## First: is the deck played to its plan?

Before the single plays, one line for each seat: did it do what its deck is for, and by when? A play can be legal, paid and harmless and still be wrong for the deck. The plans are
in `docs/cedh/strategy-guides.md` and `PRIMERS.md`. Enter a departure under question 0.

* **RogSi** is a turbo deck: a win attempt, Ad Nauseam or Necropotence on turns 1 to 3. A seat without one by turn 3 needs its cause named: no mana, no card, or a play not
  found. **Silas Renn cast is always a mistake** (owner's ruling, 26 Dec 2026; F-324): 18 of 32 seats of tr-v9 did it, and six reviewers read past it.
* The same question for the others: Blue Farm's engine or fast win, Kinnan's big mana, Sisay's searches, RogThras's engine, Hashaton's discard and token.

## Inputs for each losing seat

- Its entry in `runs/<round>/losses.json`: cell, mode, game folder, seat number, digest path.
- The digest (`runs/<round>-<cell>/reviews/<game>-<seat>.md`): opening hand, each own turn's hand, untapped
  sources, what it did and why, every opposing spell it held priority over, and the winner's last plays.
- The deck's list in `decks/benchmark/cedh-pod-v1/<deck>.txt`. **Never assume a card that is not in the list.**
- The deck's lines: `data/cedh/lines.toml`, `docs/cedh/strategy-guides.md`, `docs/cedh/combination-catalogue.md`.
- When the digest is not enough, the seat's own records, compactly:
  `.venv\Scripts\python.exe scripts\rec_view.py <game folder> <seat name> --turn A-B [--full]`
  (`--turn` is the round number shown in the digest; `--rows A-B` picks record lines; `--full` adds the opponents'
  boards and graveyards as the seat saw them). Do not load whole `.jsonl` files.
- A readable whole-game timeline, only when needed: `scripts\game_timeline.py <game folder> --out <file>`.

## How to work a seat

1. **Question 1.** Go turn by turn from the opening hand. At each own turn ask: with this hand, battlefield,
   graveyard and mana, is there a win this turn through any line the list supports? If not, was the turn's
   development the fastest way to one (land choice, mana order, tutor target, what was left uncast, mana left
   unspent)? Note the earliest turn a win could realistically have been attempted and the exact sequence.
2. **Question 2.** Check that sequence: every cost payable from the sources shown, timing legal, cards where you
   say they are. In interactive games say what the opponents could visibly do about it. Label it demonstrated
   (the records show every step was available), plausible, or unsupported.
3. **Question 3** (interactive games only; `n/a` in goldfish; see `INTERACTIVE-REVIEW.md`). Go through every opposing spell the seat held
   priority over, not just the last. Was the winner's engine, tutor, shield or finisher answerable with what the
   seat held or could have held? Which of the four: threat not recognised, answer not identified, answer not
   executed, resources spent earlier.
4. One verdict line per seat, in the format in `PROGRAMME.md`. Cite record rows for anything you call a mistake.

## Standards

- Judge the pilot only by what its seat could see. You may read everything, but a proposed rule that needs an
  opponent's hand, a library's order, a future draw or a seed is not a finding.
- Prefer "uncertain" and `escalate: true` to a confident guess. Escalate anything about a multi-step combo line,
  a rules question, or a loss where two specialists seem to disagree.
- Write `root_cause` as a general capability gap ("does not count Treasure tokens as mana for the win search"),
  never as a description of one game.
- A loss with nothing to improve is a valid verdict (`category: none`). Do not invent mistakes.
- Drawn, stalled and failed games are not losses: skip them.

## What to return to the overseer

A message of at most 300 words: seats reviewed, counts by category, the root causes seen more than once (with the
number of seats each), and the escalated seats with one line each. The detail lives in the verdict file.
