# RogThras: how fast it develops, and what would make it faster

Measured on the goldfish seats of rounds 12, 13 and 14 (48 seats, 37 different deals, 33 lost). Tool: `scripts/rog_playon.py`; test:
`tests/test_rog_playon.py`. Code: `csi/rogthras.py` (`land_search`, `side_cub`, `kinnan_gain`), `csi/rog_setup.py` (`kinnan`).

## How it is measured

From a position the rest of the game is played on many times by a simple pilot (the set-up search's best end position each turn), each time
with another random order of the cards the seat knows to be left in the library. The number is own turns until an engine runs, 8 when none did in
seven. Two ways to play a turn meet the same orders. The recorded order of the library is never used, and a best turn picked out of
several is tested again with new draws, because the best of several looks better than it is. The pilot is simple: the
differences mean something, the level does not. It knows one opponent, the clock, and no interaction.

## Where the time goes

| | RogThras | the winner of the game |
|---|---|---|
| mana at the end of own turn 1 / 2 / 3 | 1.6 / 3.1 / 4.9 | 2.5 / 5.0 / 6.9 |
| own turn of the win | about 4.4 more needed when the game ends | 3.9 on average |
| mana left unused | 0.5 to 0.8 a turn | the same |

* Never on the battlefield: Gaea's Cradle in 26 seats, Squirrel Girl in 31, Kinnan in 31, Thrasios in 10.
* **Most of it is the deck.** The best first turn the search finds still needs about 5.7 own turns, the turn as played 5.9: the hand and three-piece
  engines set the pace. Better development was worth about 0.6 of a turn a seat, and that is counted over the turns picked as worst.

## Changed

| What | Before | Now | Play-ons |
|---|---|---|---|
| A search for a land | Talon Gates or a basic | Gaea's Cradle, unless it is here or in hand, or Earthcraft is in play and waits for its Forest | better in about 9 of 10 recorded searches |
| A tutor for "a basic land" | asked before Earthcraft was there | only with Earthcraft in play | the Forest was the worst target otherwise |
| Spellseeker with three creatures that make no mana yet | Green Sun's Zenith | Crop Rotation, or Sylvan Scrying | 3.2 or 3.6 turns, Zenith 5.8 |
| Zenith for a creature that serves no line of this turn | Shang-Chi | Badgermole Cub at the same cost | four of five recorded casts, 0.4 to 1.1 turns |
| Mockingbird with a Kinnan in view, and two permanents of ours that are no lands make mana | held, or copied something else | cast before the dearer pieces, Thrasios and his draws | see below |

With creatures that make mana already (Enduring Vitality), Spellseeker keeps the Zenith: 1.95 turns against 4.05 for Crop Rotation.

**Kinnan is the thinnest of these.** The condition was found on the turns it is judged by. New draws on those turns (48 each): Mockingbird's
three turns gained 1.10 ± 0.24, 0.62 ± 0.11 and -0.02 ± 0.22. Kinnan from our own hand gained 0.19 ± 0.21, 0.19 ± 0.07 and 0.17 ± 0.26
on three turns of two deals: not clearly above zero, so that half is off (`rog_kinnan_own`, default 0; `rog_kinnan` 0 turns off both).
Other clones (Phantasmal Image, Flesh Duplicate) as a Kinnan gained nothing and wait for a piece. Gilded Drake is never asked: it takes
an opponent's permanent, which is interaction.

## Looked at and left alone

* **Which basic a fetch land finds.** Basics were as good as duals (24 draws a case).
* **Kinnan with nothing but lands making mana.** He adds nothing; holding him cost nothing.
* **Choosing the turn by a fitted value of its end position** (asked for, tried, left out). A linear value was fitted on rounds 12 and 13, with six
  features of our next turn's start: its mana, the pieces the nearest engine lacks, those no card in hand can search for, and whether
  Thrasios, Gaea's Cradle and Badgermole Cub are out. Gains in turns to win for each own turn, give or take one standard error:

  | Question | Turns | Gain |
  |---|---|---|
  | Take the fitted end where it beats the turn as played by 0.1; turns without a draw; deals left out | 68 | 0.125 ± 0.058 |
  | The same on round 14, asked once with features and margin fixed before | 26 | 0.212 ± 0.079 |
  | The rule the pilot could follow: leave the fixed order where its next play closes off a better end; rounds 12 and 13, deals left out | 139 | 0.017 ± 0.028 |

  The first two look good but cannot be played: they compare with the end the turn did reach, which is not known when a play is chosen. The
  third uses only what is known then, and for other margins and two other sets of features it gave between -0.01 and 0.06, never two standard
  errors above zero. It was not tried on round 14, which had been used. Who takes this up again needs the end the fixed order would reach,
  worked out beforehand, and unseen deals to check it.

## Full replays

Goldfish, on d58f5f9, one game each. No RogThras win came sooner: each game ended before the better board could be used, or as it had ended.

| Deal | RogThras's change | Winner, player turn: before, now |
|---|---|---|
| r13 fresh-03 | Crop Rotation: Cradle for Talon Gates; Magus out too on turn 2 | Blue Farm 9, Blue Farm 9 |
| r14 fresh-04 | Sylvan Scrying: Cradle for Forest | Blue Farm 22, Blue Farm 22 |
| r14 fresh-05 | Vibrance: Cradle for Forest | Kinnan 12, Kinnan 12 |
| r12 fresh-05 and r13 seen-05 (the same deal) | Mockingbird as Kinnan on turn 3; a win for own turn 5 planned on turn 4, the turn it won before | RogThras 17, Blue Farm 15 |
| r14 fresh-01, r13 fresh-01, r13 fresh-05 | not reached: the others won sooner | Blue Farm 14, Kinnan 9; Kinnan 19, Sisay 17; Kinnan 13, Kinnan 5 |

To count the rules in later rounds, look in RogThras's rationales for "[mana: Kinnan]", "mana for each of our creatures", "tap for it)" and
"Zenith for Badgermole Cub". Not yet seen in a full game: Spellseeker's land search and the Zenith for the Cub.
