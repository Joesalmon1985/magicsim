# Interactive skills: what the pilots have, how it did, what is missing

Section 5 of the owner's brief (`docs/briefs/training-methodology-v8.md`), point by point. Updated after every round. How each rule works is in
`docs/cedh/architecture/INTERACTIVE-DESIGN.md`; the code is `commander_lab/agents/csi/interact/`. Figures: rounds 16 / 17 / 18, 12 interactive games
each, from `runs/<round>/stats/summary.json` or read from the decision records where it says "records". Small numbers throughout.

| skill | today | how it did | missing |
|---|---|---|---|
| Main and second winning lines | `clock.py` adds up every known line and names the nearest | a clock below one turn won on the next turn in 15 to 23 of 100 looks, 3 to 9 of 100 above (rounds 14 to 17, 1,348 looks) | names no second line once the first is stopped |
| The moment to act | `counters`, `tonight`, `hush`, `strike`; from round 19 `early` | answers that would have stopped an attempt, used / missed: 13/5, 6/1, 5/0 | `strike` has led no decision yet |
| Set-up or imminent win | "wins this turn" against "on the next turn" | round 16: 20 claims of a win this turn; 6 won, 8 were answered, 5 or 6 were wrong | hidden mana counts too freely |
| Answers kept for more | `still_to_come`, `later` | round 17's reviews: three seats spent one early | the price of the lesser threat |
| Who else can act | answers that already stand on the stack | another seat stopped 21 of 77, 10 of 51, 8 of 48 opposing attempts met | turn order, open mana, cards shown |
| Tutoring for an answer | `fetch`, `reply`, `rescue` | led 10 rows of one game in round 16, none since; see below | - |
| Protecting the own turn | `protect_win`, `shield_win` | attempts stopped: 11 of 29, 5 of 18, 4 of 16; no shield held in 14, 10, 10 | finding a shield before the attempt |
| Shield before the line | `shield_first`, `shield_win` | two rows in one game a round | - |
| Unprotected attempt | `protect.win_mode` | never compared with results | the risk in it is a guess; the 63 attempts can test it |
| Rebuilding | the planners alone | not measured | a figure first (`recovery` of the quality figures) |
| Stax and casting limits | `one_spell` (one spell a turn), artifact and creature locks in the clock | one kind of lock each | other limits, ours and theirs |
| Lethal combat | `aim.killers`, `moment.calm` | 38 times an attack killed a seat or left it below 6 life (records); a payable card that prevents it was there twice, both have a rule since round 18 | Angel's Grace; blockers held back |
| What a departure releases | `departs.py` from round 20; the clock knows locks on artifacts and on creatures | round 16 ia-seen-05: RogSi killed Hashaton, whose Cursed Totem held Kinnan; Kinnan won | not played yet |

## Finding an answer: the 24 seats of round 18

24 times a seat met the winning attempt with no answer in hand, or none that fits. From two rounds before that win on (records, `clock.py` for the distances):

* **14 had no search that could have brought one.** Nothing, single draws, or searches for creatures, artifacts or lands only.
* **10 had one.** Their own plan was as near as the threat, or nearer, in five: Sisay in ia-seen-02 (2.0 turns against 2.2), Blue Farm in ia-seen-02 and
  ia-fresh-04 (a sure win next turn), RogSi in ia-fresh-04 (1.5 against 1.7) and RogSi in ia-seen-05 (1.9 against 2.9).
* One could not pay for it (Kinnan, ia-seen-05), one already held the answer to the nearest opponent (Blue Farm, ia-seen-05), one had its own
  win nearer than any opponent's (RogThras, ia-seen-06).
* **Two are open**, both RogSi with an opponent at 1.0 turns and 1.8 to 2.4 of its own: ia-seen-06 row 95 (Demonic Tutor for Diabolic Intent, a tutor for a
  tutor) and ia-fresh-05 row 143 (Gamble stayed in the hand). At 1.0 to 1.25 turns 9 of 100 such clocks win on the next turn, so an answer was not clearly better.

So the conditions of `fetch` are not too tight, and they stay. Most seats without an answer never had the means; that lies in what is kept and drawn, not in
the choice at the table (work on mulligans is paused).

## Order of work

1. What a departure releases: done for round 20. A lock of our own was never given up by choice in rounds 14 to 18, so that has no rule.
2. Who else can act, as a lower worth of our answer; never a reason to do nothing about a win on the stack.
3. Set-up or imminent win, with the second line.
4. `win_mode` compared with the 63 attempts: reported with its spread, changed only if it is clear.
5. Angel's Grace, and blockers held back.

## Changed for round 20: the decisions to look at

What the new rules change on recorded prompts (interactive 2,472 of a sample and 830 with an opponent near a win; goldfish 347, none changed). Not played yet.

| rule | commit | round, cell, seat, row | recorded | now |
|---|---|---|---|---|
| Only payable answer kept while an opponent wins first (F-074) | 680dfe4 | r18 ia-seen-01 BlueFarm row 476 | Tymna the Weaver | waits |
| the same | 680dfe4 | r16 ia-fresh-03 RogThras row 137 | The Unbeatable Squirrel Girl | waits, Flare kept |
| the same | 680dfe4 | r14 ia-seen-06 Sisay row 104 | Teferi, Time Raveler | Avacyn's Pilgrim, Trap kept |
| the same | 680dfe4 | r14 ia-seen-06 Sisay row 141 | Eladamri's Call | Sisay's ability, Trap kept |
| the same, with the channel's own price | 680dfe4 | r17 ia-seen-06 RogThras row 38 | Thrasios, Triton Hero | Polluted Delta, mana kept for Boseiju |
| the same, seen only in a replay of the whole game | 680dfe4 | r18 ia-seen-01 RogThras row 61 | Thrasios's ability | Mockingbird for X = 2, Louisoix's Sacrifice payable |
| No counter at one storm copy of several (F-135) | 5d21b63 | r16 ia-seen-01 BlueFarm row 234 | Force of Negation at Flusterstorm | passes, Swan Song stands |
| What a departure releases | 2a54ccb | r16 ia-seen-05 RogSi rows 470 and 472 | attack Hashaton | attack Kinnan |
| the same: the lock that holds us goes first | 2a54ccb | r16 ia-seen-04 Kinnan rows 232, 249, 262, 323 | Rhystic Study, small creatures | Hashaton's Cursed Totem |
| the same: a lock that holds its owner stays | 2a54ccb | r16 ia-fresh-01 RogSi rows 167, 185, 210 (r17 ia-seen-01 likewise) | Kinnan's Collector Ouphe | Kinnan, Bonder Prodigy |
| the same: what is locked is no threat | 2a54ccb | r16 ia-seen-04 Hashaton row 205 | Trickbind at Formidable Speaker | passes |
| the same | 2a54ccb | r16 ia-seen-05 BlueFarm row 246 | Bowmasters at Kinnan, Bonder Prodigy | at Silas Renn |
| The answer is for who wins first (F-072) | cb2d304 | r18 ia-fresh-06 RogSi row 177 | Grand Abolisher | Sisay, Weatherlight Captain |
| the same | cb2d304 | r16 ia-fresh-03 Hashaton row 118 (r17 ia-seen-03 likewise) | Voice of Victory | Kinnan, Bonder Prodigy |
| The gift for what only it reaches | cb2d304 | r18 ia-fresh-01 Kinnan row 86 | no Fish, Shang-Chi | Fish, Necropotence |
| Removal in the end step before our turn | 83c2161 | r18 ia-seen-05 BlueFarm row 35, a made-up question | passes | Into the Flood Maw at Wishclaw Talisman |
| Cards seen going to a hand | a07a0bb | r16 ia-seen-02 RogThras rows 185 to 187 | passes, and Blue Farm wins with the loop | Flusterstorm at Sevinne's Reclamation |
| A redirect answers a step of a loop | f35ae12 | r19 ia-fresh-07 BlueFarm rows 147 to 155 | passes, and Sisay wins with the loop | Deflecting Swat |

Consecrated Sphinx as a card engine (F-131, bed0434) changed none of these prompts. Neither did Ertai Resurrected as an answer to
abilities (03e7ecf): it is only unit-tested. Round 19 is compared only where a redirect met an ability or a pile was shown (2,097 prompts).

In r17 ia-seen-06 the mana kept in row 38 lets Boseiju destroy Hashaton's Wishclaw Talisman in the upkeep (row 54); in the recorded game Hashaton won
that turn. The two Sisay rows were looked up one by one; round 14 is not in the comparison.

## Seen in play

| rule | since | in a played game |
|---|---|---|
| Louisoix's Sacrifice payable, and what an ability is worth | 18 | once, right: ia-seen-01 RogThras row 522, at Kinnan's Finale of Devastation; countered |
| Orim's Chant or Silence on the winning turn | 16 | round 18 ia-seen-01 Hashaton row 118 put Kinnan's win off by a turn |
| Extirpate only where the win fails without the card | 18 | on offer in about 14 opposing turns, never wasted |
| Overloaded Cyclonic Rift | 18 | not yet: never on offer |
| A tutor or draw for an answer in reply (`rescue`) | 18 | not yet: no seat had the means |
| The attacker that kills us goes first | 18 | not yet: no occasion |
| No plain counter at an uncounterable spell | 18 | not yet: no occasion |
