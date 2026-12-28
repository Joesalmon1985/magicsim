# New pilot: where it stands, and what comes next (28 December 2026, night)

First aim of the owner: **a repaired error must not return** (DESIGN 9a, binding). Branch `arch-review`, folder `CommanderAILab-v11`. The old pilots, main and the playable copy are unchanged; replacing them needs the owner's word.

## Next, in this order (the owner's word, 28 December)

1. **Finish the repairs.** One landing at a time: suite and `tests/laws/gate.py OLD NEW` on the merged tree.
   - `wip/v11-search` (5c79465b): Oracle in the graveyard, upkeep price, starts of the Breach loop, the search. Finds 76 of 96 certain wins. Four tests red (`test_one_mana_short_is_no_win` three times, `test_wins_that_were_not_seen[Gamble for Consultation]`): the keeper of the laws judges them, not the author. Pays the debt gf-fresh-08:1:62 and :64.
   - `wip/v11-loops` (9676eb9a): turns of a loop counted, engines in `ahead`. One Sisay test red, slowest decision 4.3 s. Land the counting first, alone.
   - `test_sent.py`: the part for prompts caught one of three deliberate faults; make it catch all.
   - Certain wins over round 24 carried out (false proofs): not yet run.
   - Speed on boards with hundreds of tokens (7 to 14 s): wanted, but does not hold up the round.
2. **RogSi's and Kinnan's twelve goldfish deals** on one commit; (done on 97da3c7f, see below; again after the repairs) one goldfish game won by each deck on it.
3. **Round A**: `scripts/train_round.py --layout duel96`, seed 1746, run tr-r25, from `CommanderAILab-rounds` (move it to the round's commit; it holds junctions: never delete it recursively). Command in `evidence/wishes.md`, rules in ROUNDS.md, report `scripts/duel_report.py`. No round while the gate shows a debt.
4. **Clean up space and old redundant files** (30 GB free of 931): list first, with sizes, what is merged or saved and what is not, before anything goes.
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
