# B: development and speed

**Answer: no, not in the four-player games.** Mana, land drops, engines, commander timing and unused plays are about equal there.
The new pilot reaches a position it can win from about half as often. Why is still open: the test in section 8 speaks against tutor choice as the main cause. In goldfish it is slower, and about half of that delay goes with its mulligan rule.
Labels: **O** observed, **C** shown by code or replay, **G** guessed. IA = the 48 four-player games (96 new and 96 old seats). GF = the 48 goldfish games.

## 1. The raw land gap mostly comes from which games last (O)
Paired by deal and deck, only where both seats reached that own turn, IA, new/old:

| own turn | pairs | lands | mana sources with rocks | casts |
|---|---|---|---|---|
| 1 | 96 | 1.05/1.07 | 2.00/1.72 | 1.61/1.44 |
| 2 | 95 | 1.93/1.93 | 3.16/2.95 | 1.31/1.44 |
| 3 | 77 | 2.62/2.90 (se .16) | 4.06/4.13 | 1.75/2.39 (se .58) |
| 4 | 46 | 2.93/3.28 (se .19) | 5.02/5.17 | 1.76/2.28 (se .51) |

- Lands are the same to turn 2, about 0.3 behind on turns 3-4 (under 2 se). Mana including rocks is the same throughout.
- The cast gap on turn 3 is largely winning turns: old Chrome Mox 26 v 9, Lotus Petal 16 v 7, Oracle 8 v 3.
- Land in hand not played, turns 2-4: new 1, 2, 1; old 2, 2, 2. No fault. No land to play: turn 3 32 v 25, turn 4 29 v 23.
- Turns ended with a useful castable card: turn 1 26/96 v 35/96, turn 2 28/95 v 31/95, turn 3 30/79 v 34/82, turn 4 30/64 v 23/58. No clear difference in IA.
- In GF there is one: turns 2-4 new 10/24, 12/24, 12/19; old 4/23, 7/19, 6/16.
- Engines in play by turn 3: .43 v .34. Commander timing alike (Sisay new earlier, Hashaton a little later).

## 2. Mulligans
Same first hand in all 120 seat pairs. Rule: `tactics/small.py:19-26` (lands in range and lands + cheap mana >= 3). It ignores tutors, cheap plays and win pieces, and keeps any hand of 5 or fewer, even with no land. **Kind: model rule.**
- IA: equal mulligans in 64 pairs, wins 12 v 29. So the gap is there without them. Unequal in 32 pairs, wins 2 v 5. **At most about 3 of the 20-win gap (O).**
- GF: in 6 deals the new pilot threw back a hand the old one kept: gf-fresh-01 BlueFarm (not won / 5), gf-fresh-10 RogSi (9/2), gf-fresh-11 Hashaton (9/3), gf-seen-08 BlueFarm (4/4), gf-seen-10 Sisay (4/6), gf-seen-11 BlueFarm (5/3).
  Together +13 of the about +28 turns lost, and one of the two games not won. That later turns were lost *because* of the mulligan is **G**: the kept hand was not replayed.
- gf-seen-04 RogThras kept five cards with no land (10/6).

## 3. The real gap: positions a win can start from
One yardstick for both kinds: the new planner was asked at the first main phase of each own turn what it sees. "Ready" = a certain win, or a plan worth 12 or more that is not a card draw (mostly endless mana). The 12 is my choice.

| own turn | new ready | old ready |
|---|---|---|
| 2 | 1/95 | 1/96 |
| 3 | 4/82 | 13/87 |
| 4 | 6/67 | 12/63 |
| 5 | 10/36 | 9/38 |
| 6 | 3/22 | 6/22 |
| 7 | 1/9 | 5/14 |

- Seats ever ready: **new 22 of 96, old 41 of 96.** Won among them: new 10, old 25.
- **Check of the yardstick:** asking offline for all 96 new seats gave the same class as recorded live on 419 of 419 turns.
- It favours the new pilot if anything: wins the old pilot has and the new planner cannot see do not count for the old one.

By deck (IA, 16 seats each):

| deck | wins new/old | ever ready new/old |
|---|---|---|
| Sisay | 3/8 | 5/7 |
| BlueFarm | 3/7 | 2/7 |
| RogSi | 3/6 | 3/8 |
| Hashaton | 1/4 | 3/8 |
| RogThras | 1/4 | 3/3 |
| Kinnan | 3/5 | 6/8 |

BlueFarm, RogSi and Hashaton fail to **get** there. For Sisay, RogThras and Kinnan the difference in getting there is small. 16 seats per deck is few.

## 4. What I first took for the reason (corrected after section 8)
**4a. In a "good turn" tutors take from a fixed list (C for the rule; as the cause of the losses not supported, see section 8).**
- `tactics/wanted.py:15,31,33`: only the top 2 cards per search are tried, ranked by value in hand, ties by alphabet. Hand and mana do not enter the ranking.
- **Correction:** this holds for `develop()` (`planner.py:589`) and for unplanned questions (`asked.py:31`). A win this turn or next looks for exactly the pieces that are missing (`of_recipe`, `_prepare` in `planner.py`), so there the hand does count. My first version left that out.
- `decks/recipe.py:53-55`: a piece is worth the weight of its best recipe, whether or not the other pieces are held. `docs/architecture-review/DESIGN.md:15` asks for "distance to a win" in the value; it is not there.
- Result: BlueFarm and RogSi rank Ad Nauseam 3.0, Necropotence 2.7, every other piece 2.5. Hashaton ranks Careful Study first. Rocks and lands are 1.0, so a general tutor does not fetch them.
- **Kind: value and search, resting on a gap in the design.**
- O, general tutors in IA: found card never cast though a further own turn came: new 15 of 43 (35%), old 13 of 69 (19%). Used the same or next turn: 40% v 46%. Few cases, so the difference is weak.
- RogSi took Ad Nauseam in 8 of 18 searches. Expensive finds on little mana: ia-fresh-02-b, -04-b, ia-seen-01-a, -04-b, -11-b (BlueFarm); ia-fresh-04-a, -08-a, ia-seen-02-b, -06-a, -10-a (RogSi); ia-fresh-05-a (Hashaton).
- Hashaton took Careful Study in gf-seen-01, gf-fresh-11, gf-seen-09, ia-seen-02-b.

**4b. It plans a win for this turn or the next only (C).** `tactics/planner.py:215` and `tactics/ahead.py:57`. Anything further off is judged by the value in 4a (`planner.py:586`, width 5, depth 6). **Kind: design.**

**4c. Wins refused: rare (O).** 38 certain wins were offered and chosen, 1 was not. 8 uncertain ones were not chosen (among them ia-fresh-07-a and ia-fresh-11-a, both BlueFarm, over several rows).

**4d. Wins not seen (C by replay, on the old pilot's 34 winning turns in IA).** Asked at the start of old winning turns or earlier:

| new planner sees | seats |
|---|---|
| a certain win | 15 |
| no certain win, but a plan worth 12 or more | 9 (all Kinnan or Sisay) |
| neither | 10 |

- The 10: ia-fresh-06-a, ia-seen-08-a, -12-b (Sisay); ia-fresh-06-b (Kinnan); ia-fresh-09-a (RogThras); ia-fresh-11-b, ia-seen-01-b, -11-a (BlueFarm); ia-seen-02-a, -07-a (RogSi).
- In 4 of these 10 (ia-fresh-06-a, -11-b, ia-seen-02-a, -07-a) a win search had stopped at its limit ("cut").
- This is only the start of the turn: an old win may have become visible later in it, after draws. So 10 is an upper limit for missed wins, not a count of them.
- GF, 24 old wins: certain win seen in 8, not in 16 (mostly Sisay, Kinnan, RogThras, where it often sees an endless-mana plan instead).

## 5. The two goldfish games not won
Both are locked under Necropotence: no draw step, and `limits.toml:5-6` forbids paying below 10 life (owner's decision, not a slip).
- **gf-seen-01-new Hashaton:** mulligans to the same size as the old pilot. Turn 2 Demonic Tutor takes Careful Study; the old one takes Entomb and wins on turn 3. Turn 4 Necropotence. From turn 6 to the end (61) the library stays at 64 and it waits, holding Tainted Pact and Vampiric Tutor. Several win searches end at their limit. A way out seems to exist (Tainted Pact for a piece, then a discard): **G**, not replayed.
- **gf-fresh-01-new BlueFarm:** three mulligans to a one-land hand, no land on turns 2-4, Necropotence turn 7, Ad Nauseam turn 10 at 9 life. Library stuck at 47 on turns 11-14, freed by Wheel of Fortune on turn 14. I read it to turn 16, not to the end.
- IA: 7 new seats and 1 old seat had Necropotence, none stalled. **So the lock costs goldfish games, not the IA gap.**

## 6. Goldfish pairs: first parting (winning turn new/old; O, cost in turns not replayed)
| deal | first parting |
|---|---|
| fresh-02 BlueFarm 7/6 | City of Traitors turn 2, then no land on turns 3-4 with lands in hand (would sacrifice it) |
| fresh-03 Kinnan 5/4 | Grim Monolith before Kinnan on turn 2 |
| fresh-05 RogThras 10/7 | Thrasios turn 4 v turn 2 |
| fresh-06 RogThras 7/4 | kept a hand the old one threw back; no route to its win piece |
| fresh-10 RogSi 9/2 | mulligan; then holds Necropotence it cannot cast, turns 3-8 |
| fresh-11 Hashaton 9/3 | mulligan; turn 5 passes with Grim Tutor castable |
| fresh-12 Hashaton 4/3 | Tezzeret line, not Intuition |
| seen-02 RogSi 13/7 | discards its land to Mox Diamond turn 1; idle turns 5, 6 and from 8 |
| seen-04 RogThras 10/6 | five cards, no land |
| seen-06 RogThras 5/4 | Mystic Remora before Thrasios |
| seen-07 Kinnan 4/3; fresh-07, -08, seen-03 Sisay 6/5 | one turn; no single cause found |
| seen-11 BlueFarm 5/3 | mulligan |
| even or new faster | fresh-04 (4/7), fresh-09 (4/4), seen-05 (3/5), seen-08 (4/4), seen-09 (7/9), seen-10 (4/6), seen-12 (5/7) |

## 7. What speaks against this
- The link from tutor choice (4a) to lost wins was a guess. Tested in section 8, it is not supported within two turns.
- "Ready" uses the new planner's own eyes and a threshold I chose. It says how often, not why.
- Turns 3 and 4 carry the ready gap; by turn 5 the shares are equal (10/36 v 9/38), when many games are over.
- I did not measure how much opponents' answers or the new pilot's own answers to others matter. Being ready and still losing (12 of 22 new, 16 of 41 old) points there.
- Mulligan comparisons are small samples: 32 unequal pairs in IA, 6 deals in GF.

## 8. Offline test of tutor choice: it speaks against it as the main cause
All 112 general tutor decisions in IA (old 69, new 43), rebuilt in memory (`tq_run.py`, `tqb.py`, `lim.py`). "Ready" here: certain win or endless-mana plan (12+) now, or a sure line to one next turn if nobody interferes. A big draw is not ready.

**8.1 Old seats: what would the new pilot fetch?** Its plan's card if its plan uses that tutor (37), else its answer to the bare question (32; a cruder route it would seldom take itself).

| | same card | other card |
|---|---|---|
| old seat won (34) | 16 | 18 |
| old seat lost (35) | 7 | 28 |

- By deck, same/other: RogSi 15/15, Hashaton 6/11, BlueFarm 2/11, Sisay 0/5, RogThras 0/4.
- Winning seats, card used on the winning turn: same card 14 of 16. Other card: the old one's was used in 11 of 18, the new one's in 2 of 18 (one case has both). So in **10 of 34** the old card was a piece of the win and the new one was not; 8 of the 10 are answers to the bare question. Four of the 10 fall on own turns 1-2.
- Where the cards differ, readiness after the fetch is equal in 41 of 46, old better in 3, new better in 2.
**8.2 New seats: every legal find tried in place of the best two** (2,065 positions in the 29 cases not ready; also `EACH` = 99)

| of 43 | won | lost |
|---|---|---|
| already ready with the recorded play | 9 | 5 |
| not ready, and **no** legal find makes it ready | 8 | 21 |
| another find makes it ready | **0** | **0** |

- Reverse count: the recorded choice was already the best by this measure in all 43 (42 by trying the finds, 1 from the start of its plan only).
- The method can tell cards apart: among old decisions it separates them in 5 of 46.
- Ready after the fetch: old 21 of 69, new 13 of 43, 30% each. The old pilot's tutors do no better.
- **Not tested:** wins three or more turns off. 21 of the 29 had at least two more own turns, 17 were on own turn 1 or 2. An early fetch may still matter; this test cannot show it.
**8.3 RogSi, BlueFarm, Hashaton: 38 lost seats never ready.** Main lack at the last own turn; my reading, except the piece test (one missing piece added to the hand).

| lack | seats |
|---|---|
| one piece short, shown by the test (15) | fresh-03-b H, -05-b B, -06-b H, -08-a B, -09-a H, -09-a R, -10-b H; seen-01-a R, -02-b R, -04-a H, -08-a H, -10-b B, -11-a H, -11-b B, -12-a B |
| mana (8) | fresh-04-a R, -05-a H, -06-a B, -10-a B, -11-b R, -12-b H; seen-03-b R, -05-a B |
| cards, more than one piece short (7) | fresh-01-b H, -04-b B, -10-b R; seen-01-a B, -02-b H, -06-b H, -07-b H |
| stopped: key play countered, or beaten in answer (6) | fresh-05-b R, -07-a R, -07-a B, -08-a R, -11-a B; seen-07-b R |
| other (2) | seen-04-b R (line came up only during its last turn), seen-07-a B (one own turn) |

- Low life besides (9 or less): fresh-04-a R, -05-b B, -09-a H, -09-a R; seen-02-b R.
- **Share a better search could reach:** with ten times the search limits only fresh-07-a B became ready (fresh-05-b R already was, by the next-turn measure). So about 1 of 38. Three more mana alone made none ready.
**Verdict.** Within two turns neither the tutor's target nor the search limits explain the gap. The seats lack pieces, cards or mana earlier on. What the old pilot does in turns 1-3 to have them is still open. Next test: replay whole games from the early decisions.
Side finding: one certain win refused in 35 such positions of old seats (fresh-07-b RogSi, turn 5): a seen answer makes the win worth -3.18, waiting 0.42 (`strategy/choose.py`). The old pilot won there.
