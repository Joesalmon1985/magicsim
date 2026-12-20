# Round 9 (tr-r09): first goldfish-only round, overseer synthesis by architectural layer

**Round:** build tp-b10m0 (tp-b10 plus M0 metrics), engine patch 0014 (one random stream per seat), seed 1726, v5
gf24 layout: 24 goldfish games with one of each deck, seat-balanced, 12 seen deals and 12 unseen.

| Deck | Wins / 24 | Share | Median own turn | Target |
|---|---|---|---|---|
| BlueFarm | 14 | 58% | 4.0 | ≤5, 20-35% |
| Sisay | 5 | 21% | 6 | ≤6, 15-30% |
| Kinnan | 4 | 17% | 6.5 | ≤5, 20-35% |
| RogThras | 1 | 4% | 7 | ≤6, 15-30% |

**Reviews:** 72 losing seats, verdicts in runs/tr-r09/verdicts/*-gf.jsonl. 26 mistake, 22 reasonable, 24 nothing.
6 seats missed a winning position they held.

## Failures by layer (72 seats)

| Layer | Seats | Main causes |
|---|---|---|
| none | 25 | no faster route in the cards |
| mulligan | 14 | see below |
| development_planning | 11 | Kinnan engine live with no outlet for digs (F-060, 4); RogThras development; Sisay a turn late |
| resource_accounting | 8 | Kinnan paid opposing Tithe and Esper Sentinel taxes from the loop's floating pool, leaving Basalt unable to untap; Final Fortune proof counted spent Treasures; Starting Town auto-pay; "loop board assembled" without B/R supply |
| execution | 5 | bridge hid Oboro, Eternal Witness or Basalt after a failed payment; Mount Doom tapped after one ping; loop tapped the attackers before Finale |
| arbitration | 3 | a generic L6 adviser spent Sisay's commander mana on Colossal Skyturtle's channel; a tutor's target recommendation answered its own discard prompt |
| card_knowledge | 2 | Mox Diamond cast with no land to discard; Elvish Spirit Guide cast as a body |
| reusable_module / combo / replanning | 4 | RogThras Witness loop run with no outlet (Thrasios absent), cut by the repeat-answer guard; the finisher only looked for in the library |

Mystic Remora cumulative upkeep paid every turn (F-090) recurs in three decks (BlueFarm, Kinnan, RogThras), although
it is marked fixed. Elvish Spirit Guide's free mana is unused in two decks.

### Mulligan is the largest single layer (14 seats)

- The keep rule values goldfish-vetoed interaction cards as hand value (F-104, 5 RogThras seats).
- It ignores colour sources: RogThras green (F-092/F-070, 3 seats) and BlueFarm Cavern/Mox Opal.
- Loose one-landers are kept (BlueFarm, Kinnan).
- Good hands are thrown back: Kinnan Mox Diamond + Signet; Sisay five lands that all feed the search. This is the
  owner's "too aggressive" concern.

No thrown-back hand was shown to win sooner. The keeps that were too loose cost more than the throw-backs did.

**Architectural reading:** keep.py scores hands with its own counting rules, separate from the development planners.
It is a second, divergent model of "how fast does this hand develop". The fix is structural: the keep decision should
ask each deck's development planner, plus the shared resource model, how many turns the hand needs to reach its first
engine or win line, using goldfish-relevant cards only. It should not add more counting rules.

## Overseer assessment (brief v5 s.10)

The failures confirm the audit:
- resource accounting and payments are duplicated (M1);
- there is no plan owner, so advisers interrupt (M3/M5);
- loops run without checking their outlet or finisher (M2);
- there is a second hand-development model in keep.py (new step MK).

**Order on the single migration branch:**
1. M1, the resource model (in progress). It now includes the round 9 payment defects.
2. **MK** (new): the keep decision drives each deck's development planner on the hand, on the shared resource model.
3. M2: untap-loop contract, with outlet and finisher prerequisites, and taxes paid only from mana outside the loop's
   requirement.
4. M3: goldfish component selection (Skyturtle channel, Remora upkeep, interaction advisers).
5. M4/M5: stack coordinator and plans, covering the hidden abilities and One Ring protection expiry.

After each accepted step, replay the same 24 deals (`train_round.py --replay-of tr-r09`) and compare.

## Replay scoreboard (same 24 deals)

| Build | BlueFarm | Kinnan | RogThras | Sisay | Rolled-back casts (BF/K/R/S) |
|---|---|---|---|---|---|
| tp-b10m0 (tr-r09) | 14, med 4 | 4, med 6.5 | 1, med 7 | 5, med 6 | 5/14/16/30 |
| tp-b10m1 (tr-r09m1) | 15, med 4 | 4, med 6.5 | 1, med 7 | 4, med 6 | 2/6/11/11 |
| tp-b10mk (tr-r09mkd) | 12, med 4.5 | 4, med 6.0 | 4, med 6.5 | 4, med 5.5 | mulligans 8/12/7/16 (m1: 11/14/15/14) |
| tp-b10m2 (tr-r09m2c) | 12, med 4.5 | 4, med 6.0 | 4, med 6.5 | 4, med 5.0 | Kinnan rolled back 12 to 20 (all post-kill casts, seen-07) |

M1 removed most payment failures but did not change the wins: the losing seats' main causes are mulligans,
development planning and loop prerequisites (MK, M2). One replay game first failed to load its decklist
(engine "unknown card", a transient card-database read during a concurrent build); it was rerun and finished.

MK accepted 20 Dec: shares move toward target (BlueFarm 62% to 50%, RogThras 4% to 17%); Sisay mulligans +14%, all within +20%.

### Mean winning turn (owner's request, 20 Dec): median / mean own turn of each deck's wins

| Build | BlueFarm | Kinnan | RogThras | Sisay |
|---|---|---|---|---|
| tp-b10m0 (tr-r09) | 4 / 4.29 | 6.5 / 6.25 | 7 / 7.0 | 6 / 6.4 |
| tp-b10m1 (tr-r09m1) | 4 / 4.33 | 6.5 / 6.25 | 7 / 7.0 | 6 / 6.5 |
| tp-b10mk (tr-r09mkd) | 4.5 / 4.75 | 6.0 / 5.75 | 6.5 / 6.5 | 5.5 / 5.5 |
| tp-b10m2 (tr-r09m2c) | 4.5 / 4.75 | 6.0 / 5.75 | 6.5 / 6.25 | 5.0 / 5.25 |
| tp-b10m3 (tr-r09m3) | 4.0 / 4.4 | 5.0 / 5.5 | 6.0 / 6.0 | 5.5 / 5.83 |

M3 accepted 20 Dec (tag tp-b10m3): wins BF 12 to 10, K 4, R 4, S 4 to 6 (shares move toward target: BF 50% to 42%,
Sisay 17% to 25%). Median turns fell for BF, Kinnan and RogThras; Sisay's rose because two later wins were added.
Goldfish audit: 0 interaction casts, holds, RISKY waits and interaction recommendations over 96 seats.
Winner changes come from Sisay no longer channelling Skyturtle (seen-01, fresh-02) and the Remora upkeep rule
(seen-08, fresh-07, fresh-10). Suite 1696 passed, 2 skipped; line_bench unchanged.

The tr-r09mkd rows were recounted after the train_report fix (ae92e8d): the first player's own turn was counted
twice when the log caught its TURN 1 line. Rounds tr-r09 and tr-r09m1 are unchanged by the fix.

M2 accepted 20 Dec (merged, tag tp-b10m2): same wins, two games a turn sooner (seen-12 Sisay, fresh-12 RogThras);
missed winning turns K 4 to 3, R 3 to 2, S 3 to 1; module failures K 1 to 0, R 8 to 5, S 6 to 3; Kinnan planning
calls 2.77M to 1.69M. Suite 1662 passed, 2 skipped (agent run); line_bench unchanged.

From now on every round report (scripts/train_report.py) shows both, and round summaries quote both.
