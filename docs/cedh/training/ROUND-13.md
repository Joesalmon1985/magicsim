# Round 13: the first mixed round (seed 1730, pilots 53b531e)

24 of 24 games won. Goldfish: mean winning round 3.83 (Kinnan 7, RogThras 2, Sisay 2, Blue Farm 1). Interactive: 5.33 (Sisay 8, Kinnan 3,
Blue Farm 1, RogThras 0). Twelve games each: a baseline, not a trend. Figures: `scripts/round_stats.py tr-r13`. Verdicts:
`runs/tr-r13/verdicts/`. Reviews by Sonnet; "checked" below means that the overseer read the rows or the code as well.

## Interactive: what the 36 losing seats show

The pilots' own searches found almost no untaken win. The losses come from disruption, in this order of frequency:

1. **The target of removal is the generic "most valuable permanent", not the threat** (checked). When a removal, theft or damage prompt
   reaches the general rung, `[targeting] harmful_opposing_permanent` picks by value. ia-fresh-06 Kinnan 123: Flood Maw on Tymna with
   Ioreth and Sisay legal. ia-seen-04 RogThras 70: Gilded Drake effect took Kinnan with Sisay legal. ia-seen-05 Blue Farm 190: Bowmasters'
   ping on Sisay's commander with Derevi and Emiel legal; damage ignores whether the target can die. ia-fresh-01 Blue Farm 305: Red
   Elemental Blast on Thrasios. Also Rograkh bounced or destroyed five times (reported).
2. **A tutoring commander or engine is not a threat until combo pieces show** (reported by all four reviewers): Sisay above all.
3. **A known threat does not change what is fetched**: tutors stay on development when no answer is held (Gilded Drake by Nature's
   Rhythm or Chord, Chain of Vapor by Consultation).
4. **Answers have no value when cards are discarded, bottomed, imprinted or played as lands** (Mindbreak Trap, Louisoix's Sacrifice,
   Deflecting Swat, Flusterstorm, Boseiju).
5. **Restriction pieces**: Deafening Silence is priced as a tax of {1} (checked: `staple/categories/opponent.py _tax`), Blue Farm's win
   planner ignores it; Lavinia is never removed before a win she stops, and never cast by her owner.
6. **Combat**: blocks are committed to "eats an attacker" before survival is looked at, and cannot be moved (checked: ia-fresh-01 Blue
   Farm 309 blocked Lotho at 5 life, not the 7/7, and died). Planeswalkers are never attacked.

## Payments (both modes)

Creature-only mana is planned for other spells (`competitive/mana.py _taps`: Cavern of Souls, Shang-Chi), and Mox Amber is read as any
colour: casts are rolled back (Cyclonic Rift 8 times, Cryptolith Rite) or a spell is stranded (Wheel).

## Goldfish

Kinnan broke four promised wins (gf-fresh-02, gf-fresh-05 twice, gf-seen-02). gf-fresh-05 Blue Farm 29: a line that wins about half the
time by hand, three turns early, which the search does not find. gf-fresh-06 Kinnan 630-1034: lethal was on the board and it drew for 400
rows more (557 of the game's 586 s). RogThras twice cast Mox Diamond and declined the discard. gf-fresh-01 to 03: review still running.

gf-fresh-01 Sisay 48: declined Deadpool's text-box swap with an opposing Kinnan; the reviewer's hand count wins two player turns sooner
(the swap moves the abilities in the engine; the win itself is still to be proved in a replay).

## Interactive figures, corrected (7d9a4c2, cefd337)

The first report counted some mana twice, ignored Deafening Silence and called stopped wins missed. Corrected: certain missed wins 2 (Kinnan,
ia-fresh-03), likely 0; promises 12 kept, 1 broken by us (Sisay, ia-seen-05), 2 stopped. Attempts stopped by an opponent: 3 (Kinnan's Basalt
Monolith by An Offer You Can't Refuse, RogThras's Squirrel Girl by Mindbreak Trap, Blue Farm's Underworld Breach by Force of Will).
Missed disruption candidates 5 in 3 seat-turns (before: 13 in 6). The goldfish figures did not change.
