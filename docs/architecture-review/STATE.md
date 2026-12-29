# New pilot: where it stands, and what comes next (29 December 2026)

First aim of the owner: **a repaired error must not return** (DESIGN 9a, binding). Branch `arch-review`, folder `CommanderAILab-v11`. The old pilots, main and the playable copy are unchanged; replacing them needs the owner's word.

## Stopped here (29 December, evening)

Round A is played: four-player games new 14, old 34. The new design is not as good as the old, so by the owner's rule the 162 decks are not started. Why: `round-a/README.md`.
The owner asked for the findings only: **no repair, no round and no new deck without the owner's word.** The old pilots stay in main and in the playable copy.
The list below is the plan from before the round; points 2 to 4 wait.

## Next, in this order (29 December, 16:50; replaces the list of the 28th)

All repairs of the 28th and 29th are on arch-review (search, counted loops, next turn, prompts, prices that may be paid, checker, debts to the game). Final gate a998cb72 to 07cc8fd4: 0 newly wrong, 36 newly right, 0 wins lost.

1. **Round A** is played from `CommanderAILab-rounds` at the commit of this page or the next: `scripts/train_round.py --round tr-r25 --seed 1746 --number 25 --layout duel96 --max-games 4`, then `scripts/duel_report.py tr-r25`. Resume with the same command. The folder holds junctions: never delete it recursively.
2. Review all 96 games; four interactive games drawn by `random.Random(1746).sample(sorted interactive cells, 4)` as turn-by-turn reports, before the results are looked at, sent to the owner.
3. Repairs after the round, known already: a lock (Grafdigger's Cage) removed before a win; Orim's Chant kicked against an attack to come; Mirage Mirror never cast (worth the same in hand as in play); Gamble for Demonic Tutor where Breach wins; a win that hangs on luck put off for the same luck next turn; Hashaton idle in gf-fresh-05 (pg-day29b); one decision of 11.6 s. Every landing that touches search, planning or value has each changed decision read by someone other than its author.
4. **The owner's decisions of 29 December:** success is that repaired mistakes stay repaired, even if the new pilots win somewhat less; weights and boldness wait for training; after round A all 162 decks of the owner's Battle Box folder come in, each with its own pilot, lists read afresh from the folder (they may go in the repository); tables within one step of B2, B3, B4, B5, cEDH; no goldfish games from then on; games of decks that are not cEDH are reviewed by scripts and a very cheap model. Of 3,990 cards 3,667 are not described yet: widen `cards/generic.py` first.
5. **Clean up space and old redundant files** (182 GB free of 931, not urgent): list first, with sizes, what is merged or saved and what is not, before anything goes.
   - Candidates: some 90 `CommanderAILab-*` folders of finished work, logs of superseded runs, scratch folders of 28 December, branches wip/v11-link and wip/v11-laws (both landed).
   - Never: folders with uncommitted or unpushed work; `runs/human-*`; mage-bench-hgold3 and CommanderAILab-hgold3; mage-bench-b16 and its -up; `CommanderAILab` itself (runs/ and .venv links), -mig (the Python in use), -perfbase (round 24 records and tournament), -race-current (the playable copy), -engine-classes, -rounds, -v11; logs of tr-r21 to tr-r24 and tr-v9; the owner's XMage and images.
   - Junctions: take the link away first, never delete through it.

## What stands

| Part | State |
|---|---|
| Link to XMage | 28 scripted tests; classes `CommanderAILab-engine-classes/eng26` |
| Six decks | each has won a whole goldfish game in XMage; endless engines won there with Sisay, Kinnan, RogThras (four; Earthcraft at the desk only) and Blue Farm (Breach) |
| Laws | 40 families, cases, pairs, a quarter held back; `wins.jsonl`, 76 proved wins that must stay found. The keeper of the laws judges disputed cases and never repairs |
| Final gate | 4226b68f to 97da3c7f: 0 newly wrong, 3 newly right, no law newly broken, two wins lost: the known debt gf-fresh-08:1:62 and :64 |
| Gate | asks with the memory of the game since 97da3c7f; about 12 minutes on a busy machine |
| Weights | first guesses; two fits did not beat them |
| Strength | goldfish on 97da3c7f, label night28 against the old pilots' ob: **Kinnan 12 of 12 (old 12), RogSi 10 of 12 (old 12; 01 and 09 not won)**; where both won +0.68 turns, standard error 0.70 (in the morning: 7 and 7 of 12, +3.1). 22 wins called certain, all won; 99.7% of steps as foreseen; unplanned 0.37%; 9.6 s of the pilot a game against 68.9. The gate guards known errors, not strength |
| Rounds | seeds 1746 (A) and 1747 (B); old pilots: tag `v11-round24-stop` |
