# Round 15: mixed round (seed 1732, pilots db002b86)

12 fresh and 12 seen deals. gf-seen-01 to -05 and ia-seen-01 to -05 are round 14's fresh deals 01 to 05; gf-seen-06 and
ia-seen-06 are round 14's gf-seen-01 and ia-seen-01. r14c had replayed all of them with a later build, so the seen games are not independent
evidence: count the 12 fresh deals as the new ones.
Sources:
`runs/tr-r15/{stats,audit,verdicts}`. 23 games won, 1 unfinished (ia-fresh-01, explained below). Verdicts exist for gf-fresh-01 to -06, ia-fresh-02 to -06 and ia-seen-01 to -06.

## Figures

| mode | seeds | games (won) | wins BF / Kinnan / RogThras / Sisay | winning round median (mean) |
|---|---|---|---|---|
| goldfish | fresh | 6 (6) | 0 / 4 / 1 / 1 | 4 (3.67) |
| goldfish | seen | 6 (6) | 3 / 2 / 0 / 1 | 3 (3.5) |
| goldfish | all | 12 (12) | 3 / 6 / 1 / 2 | 3.5 (3.58) |
| interactive | fresh | 6 (5) | 1 / 1 / 2 / 1 | 5 (4.8) |
| interactive | seen | 6 (6) | 2 / 2 / 0 / 2 | 5 (4.83) |
| interactive | all | 12 (11) | 3 / 3 / 2 / 3 | 5 (4.82) |

* Goldfish: audit misses 0, promises 12 kept and 0 broken, undone casts 0, mean player turns 12.92. The reviews found three misses the audit did
  not (below), so the audit's 0 is not proof that none was missed.
* Seen goldfish deals against round 14: 3 sooner, 3 the same, none later; against r14c: 2 sooner, 4 the same.
* Interactive: 1 attempt stopped (Mindbreak Trap); promises 11 / 4 broken / 3 stopped; undone casts 6; mean player turns 17.91.
* Interactive missed wins: the audit reports 6 certain (Kinnan 4, RogThras 2). Five of these were not certain wins: ia-fresh-01 rows 444 and
  462, ia-fresh-03 row 178 (Treasure Vault used twice), ia-seen-04 rows 135/147 and ia-seen-06 row 240 (Deafening Silence). That leaves at
  most 1 (RogThras, ia-fresh-02). The real win lost in ia-fresh-01 (below) is not one of the audit's rows.
* Missed disruption candidates 4, all against the winning turn (Deflecting Swat 1, Misdirection 1, Pact of Negation 2).

## The unfinished game (ia-fresh-01)

Kinnan had the loop on Sisay's turn and should have won by drawing the table out. A mana-colour prompt under another player's ability was
answered green instead of blue for 163 turns of the loop; the server slowed to 7.8 s a decision and all connections were lost. Fixed by
`dc49c94`, `5bfc3b3` and `2c7e097`. In the replay Kinnan won on turn 38. Separately, Blue Farm milled itself out (row 253): a self-inflicted
loss, open.

## Goldfish: the three misses the audit did not report

| game | seat | what was there | state |
|---|---|---|---|
| gf-fresh-01 | Blue Farm | certain: round 12 instead of 15; Gifts Ungiven was paid with the wrong lands, leaving Underworld Breach uncastable | payment fixed in `e0c21b1`; replayed: Kinnan still wins on turn 15 (below) |
| gf-fresh-06 | Blue Farm | near certain: turn 13 instead of 19; Necropotence vetoed as if the skipped draw lost the tutored card (it takes it at the end step) | `ed33dfa`; replayed: Blue Farm wins on turn 13 |
| gf-fresh-06 | Kinnan | certain: turn 16 instead of 19; Hullbreaker Horror, a mana rock and Valley Floodcaller under Enduring Vitality loop | `ef2162d`; replayed: Kinnan wins on turn 16 (RogThras had won on 19) |

gf-fresh-02 to -05: nothing found. The reviewers' search also missed RogThras's own winning line in gf-fresh-06: a "none" from the search alone is weak.

## Interactive: faults

* A counter is not aimed at the spell a win runs through, or is vetoed as worth nothing on the winning turn (ia-seen-02, -04, -05; `f3f0684`).
* Redirects in a counter war are not used (ia-fresh-03: Misdirection or Deflecting Swat on Blue Farm's Fierce Guardianship); creature counters
  are left out of the clock's counters (ia-fresh-02); no counter is kept in reserve against cheap threats (ia-fresh-05, -06).
* Mana reachable through an untapper or a mana creature is not counted, so instants are not offered (ia-seen-03).
* Answers made unpayable by our own plan or a targeting tax (ia-seen-02, -04; `d45f6ce`, `c0f96b9`).
* Execution: untap loop order with Eternal Witness and Snap (`0ed1aff`), a sacrificed mana base (Rain of Filth with Necropotence), a target that
  differs from the announced one (Boseiju, Dismember; ia-seen-06), mana floated for a spell that Deafening Silence forbids.

Fixes committed after this build (`f3f0684`, `ef2162d`, `2c7e097`, `5bfc3b3`, `dc49c94`, `e7ef1c9`, `d551cec`, `d45f6ce`, `0ed1aff`, `4a9a7e5`, `c0f96b9`)
have not been played in a round; `ef2162d`, `dc49c94`, `5bfc3b3` and `2c7e097` have been checked by replaying the two games above.

## Replays of this round (23 Dec, evening)

**tr-r15b, all 24 deals on `1929ea5`:** 24 of 24 finished (23 in the round). Goldfish: mean winning round 3.50 (3.58); only gf-fresh-06 changed.
Interactive: mean 5.58 over 12 games (4.82 over 11); wins Blue Farm 3, Kinnan 3, RogThras 4, Sisay 2 (before 3, 3, 2, 3); 11 of 12 deals went
another way. Longer interactive games are partly better defence and partly new faults, so this is not a clear gain.

**tr-r15c, the 12 goldfish deals on `6fba990`:** 11 end as in tr-r15b; gf-fresh-06 is Blue Farm's on turn 13. In gf-fresh-01 Blue Farm takes a
better Intuition pile and is handed the one card that does not help; it could then have cast Cabal Ritual before Gifts Ungiven (open).

Faults the reviews of tr-r15b found (verdicts in `runs/tr-r15b/verdicts/`, not in the repository):

| fault | state |
|---|---|
| Sisay's search is not tried again after its payment was undone (ia-fresh-02; our own regression from `c0f96b9`) | `ba5e218`, recorded rows only |
| Sisay misses Cradle, Emiel and Derevi into Mount Doom (ia-fresh-02) | `137ac7d`, recorded rows only |
| Kinnan sees no win through Orcish Bowmasters (ia-seen-01) | won in the engine from that position; not committed |
| Sisay leaves a committed win after Pact of Negation (ia-seen-01); an ability named by the plan is not the one picked (Treasure Vault) | written, not committed |
| Spells that help their target used on an opponent (Quick Reflexes, Snap); own win attempts not protected (Flusterstorm, Flare of Duplication) | in progress |
| Silence held and not cast (ia-seen-06); Fierce Guardianship spent on a turn-2 Grim Monolith (ia-fresh-05) | open |
| Wheel of Fortune refills opponents (ia-seen-03) | written, not committed |
| Payments that waste or miscolour sources; Deflecting Swat paid for when it is free (ia-fresh-02, -04) | in progress |

Sisay's slowest choices took 8 to 24 s in tr-r15c against 7 to 14 s in tr-r15b on a busy machine; `86269e8` came after it. Being timed.
