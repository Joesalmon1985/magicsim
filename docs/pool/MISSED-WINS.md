# Wins that were there and were not taken

Seen in games, mostly by the person at the table. Each stays open until a permanent test holds it: the position, variations of it with other cards, and cases
where it must not be claimed. What is written here is for the repair; nothing of it may be known to a pilot.

| # | Deck | What was missed | Why | State |
|---|---|---|---|---|
| 1 | Teneb | Protean Hulk, a way to discard it, Reanimate and a sacrifice outlet: the whole turn from the hand | Hulk read as a search for one creature; loops that need a card that hurts left out; nothing planned to discard what it brings back | repaired, `tests/pilot/test_death_piles.py`; won in the engine (`scripts/missed_wins.py`, 1 January) |
| 2 | Teneb | Hulk, Karmic Guide and an outlet in play, and it waited | loops counted on Altars that lay in the graveyard for good | repaired, won in the engine (`scripts/missed_wins.py`, 1 January) |
| 3 | Teneb | Reanimate spent on the sacrifice outlet while Protean Hulk was in hand | nothing says what a card in hand is kept for | open |
| 4 | Teneb | with four lands a tutor took Protean Hulk; Entomb would have won next turn with Reanimate in hand | what a loop from the library lacks for next turn is not looked for | open |
| 5 | Brallin and Shabraz | Ophidian Eye went on Shabraz. On Brallin every discard hurts three opponents and may draw three cards; a cycling card starts it, and the discard down to seven cards at the end of the turn goes on with it | damage by an ability was no hit for the enchantment; the discard at the end of the turn was not part of the model | repaired in the model, `tests/pilot/test_overflow.py`; won in the engine (`scripts/missed_wins.py`, 1 January) |
| 6 | Araumi | the commander itself: encore given to a creature card in the graveyard | its ability was not read at all | repaired in the model, `tests/pilot/test_from_grave.py`; won in the engine (`scripts/missed_wins.py`, 1 January) |
| 7 | Baral | the storm turn: High Tide, again from the graveyard, then spells that untap the lands for more than they cost and spells that draw, until both others have no library | Turnabout and Mission Briefing were not read, and a drawing spell of ours could be aimed at an opponent: both repaired (`tests/pilot/test_storm_cards.py`). Still open: it does not wait for High Tide with what goes with it, and does not go on while cards nobody has seen yet still pay | open |
| 8 | Edgar Markov | Exquisite Blood with Marauding Blight-Priest or a like drain: each loss gives life and each life a loss, until all others are dead | with nine cards at the end of turn 5 Exquisite Blood was thrown away while Marauding Blight-Priest was in the hand; on turn 7 the Priest came down and its other half was gone | open |
| 9 | Edgar Markov | the person's line: Sorin, Imperious Bloodlord on turn 3 puts Vampires from the hand onto the battlefield | Sorin was in the opening hand and castable from turn 3; he came down on turn 9. An ability that puts a card from the hand into play seems to be worth nothing to the plan | open |
