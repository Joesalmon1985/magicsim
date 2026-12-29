# C: win attempts, round A, 48 interactive games (96 seat-games of each kind)

Marks: **[O]** observed in the records, **[S]** shown by replay or code to be the cause, **[G]** guessed.
Hidden cards were used only where said. Scripts and raw lists: this folder (`attempts.json`, `protect.py`, `what3.py`, `what4.py`, `big0/1.txt`, `audit/`).

## Answer
1. New wins do not fail more often than old ones (14 of 22 against 30 of 49). They are **tried less than half as often**. [O]
2. They do not start too late when they start: turns 2-4 are nearly level (16 against 24 tries). The hole is **own turn 5 and later**: 6 tries against 25. [O]
3. In those later turns the win is mostly **not there**, rather than refused: an independent checker finds a certain win on 7 of 79 new
   own turns from turn 5, and on 22 of 83 old ones. So most of the gap arises before the win attempt (development), which I did not explain.
4. Real faults in and around the attempts: it **loses track of objects on the stack** (one broken link: it never protects its own spell,
   it aims counters at the wrong spell, and one seat paid itself to death), it **pays {1} taxes out of the mana the win needs**, and its
   **win search is cut off**. Together they touch at most 8 cells that no new seat won; the gap is 20 wins.

## Attempts compared [O]
| | new | old |
|---|---|---|
| tries (seat-turns) / won | 22 / 14 (64%) | 49 / 30 (61%) |
| seats that ever tried, of 96 | 20 | 46 |
| own turn 2 / 3 / 4 (tries of turns played) | 1/95, 7/82, 8/67 | 2/96, 12/87, 10/63 |
| own turn 5 and later | 6 | 25 |
| opponents answered / won in spite of it | 6 / 1 | 17 / 6 |
| lasting shield in play first (Abolisher, Voice, Grid) | 2, both won | 3, all won |
| an answer in hand, no shield | 16, won 9 | 26, won 15 |
| nothing in hand | 4, won 3 | 20, won 12 |
| opponents' open mana 0-3 / 4-8 / 9+ (won of tried) | 7/7, 4/10, 3/5 | 5/12, 18/26, 7/11 |
| failed; same seat still won the game later | 8; 2 | 19; 4 |
| by deck, tried/won | Kin 4/3, RogSi 5/3, BF 6/3, Hash 3/1, RogT 1/1, Sis 3/3 | Kin 8/5, BF 10/7, RogSi 11/5, RogT 2/1, Sis 9/8, Hash 9/4 |
The old pilots also won 4 by plain attack. Open mana is a rough count (by rules text). Numbers per row are small.

**"43 certain, 8 failed against 23 and 2" is not like with like.** [S] The report's old count takes only "committed win" lines and leaves out
the old "verified win" lines (RogSi, Blue Farm, Hashaton). By one measure for both the failure rates are the same.

## The ten
"Certain" means only "every step is known to work if nobody acts" (`tactics/proof.py`). `strategy/choose.py:27` then takes it before
everything else, whatever its own risk figure says. So five of the eight labels were true but promised too much.

| cell, seat, own turn (own risk figure) | what happened | whose doing |
|---|---|---|
| fresh-02-b Hashaton T4 (0.92) | Entomb, Shallow Grave; Swan Song. No protection in hand. Blue Farm won next turn | answer; timing arguable |
| seen-04-b Blue Farm T4 (0.90) | Consultation emptied the library, then paid Rhystic {1} with the land Oracle needed. Won a turn later, by luck | **own: tax** |
| seen-04-b RogSi T4 | after Ad Nauseam paid Rhystic {1} four times from floating mana; Breach found, nothing left to cast it; dead next round | **own: tax** (link to the loss: likely, not replayed) |
| seen-05-a Hashaton T3 (0.90) | Entomb met Force of Negation; **held Misdirection, was offered it, passed** | answer; **unprotected** |
| fresh-07-a Blue Farm T4 (0.86) | 60 Breach steps right; with Oracle on the stack Sisay won at instant speed from its board | answer from the board; risk figure counts cards in hand only |
| seen-10-a RogSi T3 (0.74) | Tainted Pact met Swan Song; **held four answers, one free, passed**. Won next turn | answer; **unprotected** |
| fresh-11-a Blue Farm T3 (0.71) | Breach met Fierce Guardianship; **held Redirect Lightning and An Offer, passed**; then spent all on Ad Nauseam into Force of Will | answer; **unprotected** |
| fresh-12-a Kinnan T4 (0.79) | endless mana, Finale X=36 met Mindbreak Trap; **held Dispel with mana, passed**; then ~760 plays without finding another win | answer; **unprotected**, plus no other outlet known |
| old: fresh-09-a Sisay T6 | loop on another's turn, 1 damage at a time for 1500 rows; Cyclonic Rift overloaded in the middle | answer |
| old: seen-12-a Kinnan T6 | endless mana, digging; an own draw set off Bowmasters, which killed Stonework Packbeast (a needed piece) | answer from the board |
None of the ten was the engine. New: 6 opponent (4 of them with an unused answer in hand), 2 own miscount.

## Cause 1: the new pilot never protects its own spell. LINK, then DESIGN [S]
- Observed: an opponent aimed at our spell and an answer was among the listed plays: new **0 of 30** used, old 6 of 17.
  "Protect" as an aim appears **0 times in 923** answer offers of the whole round. 20 of 48 cells.
- Cause: the engine gives stack objects no id (0 of 182,097). `model/read.py:188-193` makes one up ("stack:1:Entomb"), while the opponent's
  target carries the engine's id ("p358"). `tactics/defence.py:45` and `:138` compare the two, never match, and so price our spell at
  about 1 (what a counterspell itself is worth) instead of up to 15.
- Replay of the 30 with only the link mended (`what3.py`): 4 change from passing to protecting (seen-10-a, fresh-08-a and fresh-05-b RogSi,
  fresh-09-b Sisay). **The link alone is not enough.**
- Second layer, design: a spell counts as "the win" only if the card itself wins or empties the library (`tactics/facts.py:255`,
  `defence.py:130`). Entomb, Breach and Finale inside a certain win do not count, and the running plan is not asked.
  With the link mended *and* the spell counted as the win, all 5 replayed cases protect (`what4.py`).
- Caution for the repair: in seen-10-a it then picks Pyroblast, which costs a land that Oracle (UU) needs; Mental Misstep was free. The answer
  must be paid beside the rest of the plan.
- Against it: a protected spell can be answered again; not shown that any of these games would have been won. Old pilots also mostly pass (11 of 17).

### The same broken link when the answer is aimed [S]
- `execute/reply.py:302-308` (`_first`) looks for the plan's target by id; "stack:1:Dismember" is never among the engine's "p892". The question then
  counts as unplanned and the wrong option is often taken. Over the round **all 65** such target questions were answered "unplanned", **58 at the wrong object**.
- **fresh-12-a Kinnan: 43 times** Spellskite aimed at its own Sphinx trigger instead of Dismember, 2 life or a blue mana each time, **from 30 life to
  dead** (rows 1200-1355), only to save one creature. After the failed win this is what lost that seat. No rule stops a repeated play that changes nothing.
- seen-03-b Kinnan: the same 13 times, 34 life to under 10; it won all the same.
- fresh-08-a RogSi: Commandeer meant for Demonic Consultation took Chain of Vapor. fresh-08-b RogThras: Flusterstorm meant for Consultation hit Diabolic Intent.
- Set the Spellskite loops aside and it is 2 wrong of 9: rare, because with one spell on the stack the only option is right.

## Cause 2: taxes are paid out of the win's mana. MODEL RULE / LINK to the plan [S]
- `execute/unplanned.py:171` with `tactics/small.py:104`: yes whenever the mana is there and what is at stake > 0.6 x cost. The running plan is not asked.
- On own turns "Pay {1}?": new paid 40 of 49, old 17 of 46. [O]
- Replay with the taxed land untapped: seen-04-b Blue Farm sees its Oracle win at once (1.00 instead of 0).
  fresh-10-a Kinnan T6: paying for Kinnan (row 217) cost the Basalt Monolith; unpaid, the replay goes on to endless mana; Hashaton won next turn.
- Three attempts touched (2 cells). Other drains (fresh-08-a RogSi, fresh-10-a Kinnan earlier) seen, not judged.
- Against it: old pilots paid in half of their attempts too (5 of 10); paying is often right, the fault is not checking.

## Cause 3: the win search stops early. SEARCH [S]
- `tactics/search.py:208,211` (400 positions, 600 plays). A win search was cut short on 83 of 419 own turns.
- I asked again with 8 times the limits at one position per own turn (226 positions without an attempt). **4 positions in 3 cells turn into a win**:
  fresh-07-a Blue Farm T2 (certain), seen-06-a RogSi T5 (certain), fresh-05-b RogSi T7 (certain) and T9 (0.92). All three seats lost.
- So recognition is a small part: 222 of 226 positions stay without a win even by its own bigger search.
- Against it: one position a turn only; the lines are the model's own word and were not played; opponents could answer them.

## Wins on hand and not taken [O]
Independent checker (`scripts/win_audit.py`), interactive only:
| | new | old |
|---|---|---|
| own turns with a certain win / taken | 22 / 11 | 47 / 31 |
| same, own turns 1-4 | 15 of 340 | 25 of 341 |
| same, own turn 5 on | 7 of 79 | 22 of 83 |
| endless engine standing, turn 5 on | 10 of 79 | 16 of 83 |
Of the 11 new misses 8 were stopped, 3 not seen or thrown away: fresh-07-b RogThras T5 (Squirrel Girl chain, not known), fresh-10-a Kinnan T6 (tax),
seen-04-b Blue Farm T4 (tax). Of the old 16, 5 count as not recognised, 2 as badly carried out, 9 were stopped. So the new pilot is *not* worse at taking a win it has.
Waiting: 25 new turns ended "with a win next turn" by its own estimate (0.1-0.9). 5 had no next turn, 9 tried next turn (6 won), **11 did not try**.
The estimate `wins_next` promises too much. [G: opponents' play and lost pieces; not separated]
What the old have more of at own turn 5: permanents 9.7 against 6.5 (turn 7+: 26 against 11, partly tokens and loops); cards in hand 4.8 against 5.6. [O]
That points to slower development. [G]

## After a failure [O]
Both kinds mostly lose: 2 of 8 new and 4 of 19 old seats won later. New: fresh-11-a spent everything in the same turn, seen-05-a tapped down
for Rhystic Study, fresh-12-a discarded a hand after endless mana and then killed itself (above). The old pilot knows one more way out of endless mana (Faerie Mastermind draws
the table out); the new one does not (card description or recipe).

## Speed
| over | new, interactive (41,048) | new, goldfish (14,912) | old, interactive (46,375) |
|---|---|---|---|
| 3 s | 67 | 26 | 340 |
| 10 s | 3 | 4 | 27 |
The design gate (none over 3 s) is broken 93 times, but the old pilots are slower. No sign that time cost a game.
- **100.6 s**: gf-seen-04-new, RogThras, row 378, own main, a huge Gaea's Cradle. [S] By profile 147 of 155 s are in `model/pay.py:259`
  (`_payments`, `_cheapest`, `_enough`): every way of paying is compared mana by mana over a very large pool. Search limits do not bound the cost of one step.
- 53.5, 46.8 and 17.3 s (fresh-07-a, fresh-02-b, Blue Farm, upkeep; also 16.4 and 13.6 s in goldfish). [S for fresh-02-b, G for the rest]
  Mystic Remora's upkeep: `tactics/priced.py:24` tries up to 6 ways to pay and plans a whole turn after each (`_turn`, 7 full plans, 73 of 73 s).
- 43 of the 67 are one scene: fresh-12-a Kinnan answering the same Dismember with Spellskite 43 times at 3-4.5 s (see cause 1).

## Against my own account
- 22 and 49 tries: 64% against 61% cannot tell a small difference. A failure rate up to about 20 points worse could hide here.
- Causes 1-3 touch fresh-05-b, -07-a, -08-a, -10-a, -11-a, seen-05-a, -06-a, -09-b, all won by old seats (8), and fresh-12-a, seen-03-b, seen-04-b,
  seen-10-a, won by some new seat anyway. Even if all eight were turned, which is not to be expected, the new would not be ahead (22 to 26).
- The checker was written for the old programme; it may know the old pilots' lines better, which would flatter "certain" for both alike.
- Not done: fresh-02-b timing was judged by hand, not replayed; big draws countered (Ad Nauseam, 4 new against 0 old) were counted, not studied.
