# A: interaction and defence (tr-r25, 48 interactive games; new won 14, old 34; all games are finished now)

**Answer: mostly no.** The new pilot does not lose because it stops opponents' wins too rarely. It stops more of them than the old one.
It has three real faults in defence, one of them a plain wiring fault, but together they explain a few games, not a gap of 20 wins.

Data: every priority prompt of all 48 games (own hand, legal plays, offers and reason of the new pilot). "Castable" = the engine listed it at
that prompt. It does not mean it would have worked (Deflecting Swat is listed against an Oracle and does nothing). Counts are of
different objects per seat and turn, not prompts. No judgement here uses hidden hands.

## 1. The first figures, looked at again (observed)

| Per side, 96 seats each | new | old |
|---|---|---|
| Counterspells and redirects cast | 35 | 69 |
| Aimed at an opponent's spell | 33 | 67 |
| Opponent turns with at least one such card in hand | 68% | 60% |
| Such cards in hand on opponents' turns, mean | 0.96 | 0.85 |
| In the last opening hand seen, mean | 0.75 | 0.84 |
| Castable / held, per object | 1076 / 2793 (39%) | 744 / 2223 (33%) |
| Mulligans | 74 | 77 |
| Other instants cast off turn (tutors, removal) | 6 | 41 |
| Out before the final turn | 12 | 6 |
| First out, on an earlier turn than the last | 8 | 3 |

- It holds as many answers and has mana for them more often. "Holds fewer" and "leaves no mana up" are refuted.
- "First out in 30 against 17" is mostly the order in which the engine lists players who lose at the same moment. In 37 of 48 games nobody left early.
- About half of the off-turn gap is not counterspells but other instants (6 against 41).

## 2. Held and used, by what was on the stack (observed)

Used / castable:

| Object of an opponent | new | old |
|---|---|---|
| Win piece cast (Oracle, Consultation, Pact, Breach, Freeze, Finale ...) | **17 / 46** | 5 / 30 |
| Win piece's trigger | 1 / 12 | 0 / 6 |
| Engine, tutor, big draw, commander Kinnan or Sisay | 11 / 141 | 18 / 120 |
| Any other spell (rocks, creatures, counterspells) | 8 / 551 | 23 / 382 |
| Other abilities | 0 / 326 | 12 / 206 |
| **A counterspell aimed at our own spell** (part of the rows above) | **0 / 28** | **6 / 12** |

- Unfinished win attempts (turns with Ad Nauseam, Breach, Consultation, Oracle, Finale ...) that a counterspell stopped: new seats stopped about 10 of the
  old side's attempts, old seats about 5 of the new side's (counted by hand from the list in att.py; +-1).
- Lesser things: new spends less on them than old. Exception: ia-seen-01-b below.

## 3. Are the new pilot's plays stopped more? No (observed)

| Who answers whom | times | per seat and opposing seat |
|---|---|---|
| old stops new | 42 | 0.22 |
| old stops old | 25 | 0.26 |
| new stops old | 26 | 0.14 |
| new stops new | 7 | 0.07 |

Stopped per seat: new 0.51, old 0.53. The new side casts fewer spells (736 against 901), so per spell it is 6.7% against 5.7%: a small difference.

## 4. How the games were won, and what the losers still held (observed)

| Won by | new 14 | old 34 |
|---|---|---|
| Oracle with an empty library (Breach, Consultation, Pact, Leveler) | 7 | 16 |
| Kinnan's endless mana, Finale or attack | 3 | 5 |
| Sisay's loop with Mount Doom | 3 | 8 |
| Creatures or tokens in combat | 1 | 5 |

(The split is read from the last events of each game; one or two at the edges may be placed otherwise.)

Losing seats that could cast something which might have broken the winner's final turn, and did not (my judgement of effect; Pact that could not be paid for is left out):

| | games | which |
|---|---|---|
| new seat, old won | 7 of 34 (21%) | fresh-06-a Chain of Vapor on Sisay's loop; fresh-06-b Dismember, Trickbind and a payable Pact against Kinnan; fresh-11-b Endurance against Breach; seen-01-a Pyroblast on blue Derevi; seen-01-b Force of Will (5d); seen-06-b Swords on the loop; seen-10-b Swan Song and Silence against Finale |
| old seat, new won | 4 of 14 (29%) | fresh-02-a Misdirection; fresh-04-a Flusterstorm on Finale; seen-10-a Force of Will on Consultation and Oracle; seen-12-a Force of Will |

Old seats also let old winners through (fresh-03-a and fresh-04-b with Force of Will, seen-10-b with Commandeer).
**So the last chance is missed about as often by both kinds. This does not explain the gap.**

## 5. Causes

### 5a. It never protects its own spells: the target on the stack is not recognised. LINK fault. Shown by code and replay.
- `model/read.py:191` names a stack object `stack:<height>:<name>`, because the engine sends no id for it. The target of a counterspell arrives with the engine's id (`p257`).
  `tactics/defence.py` (`answers`, line of `Aim.PROTECT`; `at_stake`, line `aimed = ...`) compares the two ids. They can never be equal.
- So the whole branch for "our spell is being stopped" is dead in real games: 923 plans of aim "answer" were offered in the round, **0 of aim "protect"**.
  The pilot prices the opponent's counterspell as if it did nothing to us. Tests for the pilot contain no case of it (no test names PROTECT or `at_stake`).
- Replay of the 28 cases (32 prompts) offline, all passed as recorded. With the ids matched by name in my own script and nothing else changed, "protect" is offered and
  **4 of 28 cases change to an answer**: fresh-05-b (Will of the Jeskai), fresh-08-a (Ad Nauseam; Commandeer at Fierce Guardianship), fresh-09-b (its Force of Will), seen-10-a (Tainted Pact; four answers in hand, worth +10 against 0.8).
- Against it as a main cause: of those four games new won two anyway, and in fresh-08-a the stopper was the other new seat. At most 2 losses hang on the repair alone.

### 5b. Even with the ids right, it would seldom protect. WEIGHTS and design.
- `weights.toml` [stake] counts our spell by mana value and cards drawn. It does not know that the spell was a step of a winning plan: the plan in progress is not passed to `at_stake`.
  Replay with ids repaired still passes for Underworld Breach (fresh-11-a, -0.2 against 0.9), Finale (fresh-12-a, seen-09-b) and Kinnan (fresh-10-a, seen-02-a).
- An answer costs its card, about 1.5, and `answers_used` -1.7 more, and holding it earns +0.3. The numbers are unfitted first guesses, as the file says.
- Lost after such a stop with an answer castable: fresh-11-a, seen-09-b; fresh-12-a was lost by that seat but won by the other new seat. 2 to 3 games.

### 5c. On an opponent's turn it can do nothing but answer the top of the stack. DESIGN. Shown by code.
- `tactics/planner.py`, `plans`: with an opponent's object on the stack only `answers(...)` or wait; outside our own main phase only wait (attacks on us apart).
  `defence.answers` admits only cards that reach the stack (`reaches_stack`), plus Silence against fresh cards. Removal, bounce, graveyard hate and instant tutors are not even offered:
  in the cases checked in section 4 the only offer was "wait", for hundreds of prompts running.
- Removal and hate used / castable on others' turns (card, seat and turn): **new 3 / 69, old 20 / 55**. Vampiric, Mystical and Enlightened Tutor: new 0 / 3, old 8 / 17 (by seat and turn).
- Reaches: the four loop games fresh-06-a, fresh-06-b, seen-01-a, seen-06-b, and fresh-11-b. That the play would have won or even saved the game is guessed, not replayed.
- Against it: Sisay can often fetch again, and the winner may have held protection. Old seats use this freedom mostly for value, seldom to break a win.

### 5d. Threat is read from the name of the card, not from what it will do. MODEL RULE. Shown by the recorded offers.
- `tactics/threat.py`, `wins_now` and `of`. Seen-01-b: Force of Will passed on Sevinne's Reclamation aimed at **Underworld Breach** (-2.7) and on Grinding Station (-1.3), then was spent
  on a **Lotus Petal** that could be cast again from the graveyard (+3.1). Old BlueFarm won that turn.
- Finale of Devastation with endless mana is priced as an ordinary search: seen-10-b Swan Song passed (-3.1), fresh-06-b payable Pact passed (-1.5); both lost on the spot. The engine does not send X with
  the stack object, but Kinnan and Basalt Monolith lay open.
- Reaches 3 lost games. Against it: old seats passed on Finale in 7 of 9 castable cases too.

### 5e. Not a fault
- Pact of Negation passed against a certain win when it could not be paid (fresh-10-a, fresh-12-b, seen-09-b): `defence.py`, `debt(after) > debt(state)`. The seat would lose in its next upkeep, before its main phase. Correct for itself.
- Deflecting Swat passed on Oracle, Consultation, Breach, Necropotence: correct, nothing to redirect.

## 6. What put the 12 new seats out early (observed)
Combat 9 (04-a, 05-b, 08-a twice, seen-02-a, 02-b, 04-b, 06-a, 07-b), Mount Doom 2 (fresh-09-a, both at 1 life), its own life payments 1 (fresh-12-a Kinnan, at 1 life with an empty library).
RogSi is 6 of the 12, five of them at 11 life or less at its last prompt: it had paid its life and not won. BlueFarm in fresh-08-a had emptied its own library first. That points to failed or slow wins, not to defence.

## 7. How much this explains
| Cause | lost games it touches | certainty |
|---|---|---|
| 5a ids | 2 (fresh-05-b, fresh-08-a) | fault shown; effect on the result guessed |
| 5b stake ignores the plan | 2 to 3 | choice shown by replay; result guessed |
| 5c no removal off turn | up to 5 | hole shown; result guessed |
| 5d threat by name | 3 (fresh-06-b also in 5c) | choice shown; result guessed |

About 11 different games at the very most, and the old side misses comparable chances. Repairing all of it would narrow the gap, not close it.
What the numbers point to instead: the new side starts fewer things (736 casts against 901) while being stopped equally often per seat. The gap is more likely in its own development and wins than in defence. I did not test that; it belongs to the other letters.

Scripts, all in this folder: scan.py (held/used), s2.py (cases with reasons, s2.txt), att.py (attempts), off.py (final turns, off.txt), last.py (hands, early exits), replay.py (ids repaired, replay.txt).
