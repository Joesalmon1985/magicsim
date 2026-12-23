# Round 14: mixed round (seed 1731, pilots 77c287a4) and its replay r14c (32b5407b)

24 deals: 12 new, 12 seen (the deals of round 13). All won. Sources: `runs/tr-r14/{stats,audit,verdicts}`, `runs/tr-r14c/stats`. All 24 games of r14 have a verdict file.
The audit's "certain" wins need the checks noted below.

## Figures

Winning round is median (mean). Seen deals are repeats and are counted apart from the fresh ones.

| run | mode | seeds | games | wins BF / Kinnan / RogThras / Sisay | winning round | certain missed | promises kept / broken / stopped |
|---|---|---|---|---|---|---|---|
| r14 | goldfish | fresh | 6 | 3 / 1 / 0 / 2 | 4 (4.17) | | |
| r14 | goldfish | seen | 6 | 1 / 4 / 0 / 1 | 3 (3.0) | | |
| r14 | goldfish | all | 12 | 4 / 5 / 0 / 3 | 3 (3.58) | 2 (Kinnan, both fresh) | 12 / 1 / 0 |
| r14 | interactive | fresh | 6 | 2 / 1 / 2 / 1 | 5 (5.17) | | |
| r14 | interactive | seen | 6 | 1 / 2 / 1 / 2 | 6.5 (6.0) | | |
| r14 | interactive | all | 12 | 3 / 3 / 3 / 3 | 5.5 (5.58) | 5 as reported (Kinnan); see below | 12 / 3 / 5 |
| r14c | goldfish | all | 12 | 3 / 6 / 0 / 3 | 3 (3.5) | 0 | 12 / 1 / 0 |
| r14c | interactive | all | 12 | 2 / 2 / 1 / 7 | 5 (5.42) | 3 (Kinnan) | 12 / 1 / 4 |

* Goldfish r14 against r14c, same deals: 1 sooner (gf-fresh-01, Kinnan on round 3), 11 the same, none later.
* Seen goldfish deals of r14 against r13: 2 sooner, 4 the same; against r13b: 1 sooner, 5 the same.
* Interactive r14: 4 attempts stopped; missed disruption candidates 6 (5 against the winning turn; Force of Negation 3, Force of Will 3,
  Pact 1, Deflecting Swat 1); undone casts 7. r14c: 3 stopped, 4 candidates, 4 undone.
* Some audit "certain" wins of r14 are false: ia-fresh-05 rows 197 and 238 (mana or a cost is short) and ia-seen-01 (Deafening Silence makes
  the audit's line illegal, or it takes another line). The reported 5 is therefore an upper bound.

## Goldfish: what the reviews found

| game | seat | finding | state |
|---|---|---|---|
| gf-fresh-01 | Kinnan | certain win missed: unbounded mana, draw the library, the finisher spent as a tutor comes back through Endurance | `f4864f6`, proved in r14c |
| gf-fresh-03 | Blue Farm | a Gifts Ungiven pile is not judged for a win this turn (about 3 in 6) | open |
| gf-fresh-04 | Blue Farm | the free pile tutor off Beseech the Mirror's bargain not modelled; Treasures not counted as artifacts; a card name skipped when the choice list is long | `a1c859a`, `5562e05` |
| gf-fresh-06 | Blue Farm | Mana Vault spent before Tymna | `99936a6`, `6c5d96d` |

Nothing found in gf-fresh-02 and gf-fresh-05.

## Interactive: faults, most important first

1. Answers are not kept payable: our own cast or attack takes the mana a held answer needs; Silence and open mana go on lesser threats (`c0f96b9`).
2. A search does not bring an answer when the opponent wins next (`2361064`).
3. The wrong counter or target: Pact of Negation vetoed against Underworld Breach or spent on a storm original (`180cacf`); Finale of
   Devastation on the stack read as nothing; Abrupt Decay used too early because the clock ignores seat order.
4. A borrowed commander or engine is not recognised (`8f06470`, `033b7a1`).
5. Free answers with a condition are counted as free (Mindbreak Trap); two-step answers (fetch an answer creature, then use it) are not proposed.
6. Damage triggers wasted on a creature they cannot kill (`180cacf`: the damage memory is per player turn).
7. Development proposals spend mana a plan needs (Kinnan's Endurance); Necropotence buys 9 to 12 cards and discards the answers.

Status of each is in `ISSUES.md` (I-052 on); root causes in `FINDINGS.md` section 20.
