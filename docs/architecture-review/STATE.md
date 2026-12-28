# New pilot: where it stands (28 December 2026, 12:00)

Owner's decision, 28 December: finish the review, then build new pilots for the six decks beside the old ones and compare them in rounds. First aim: **a repaired error must not return** (DESIGN 9a, binding). Branch `arch-review`, folder `CommanderAILab-v11`. The old pilots stay: tag `v11-reference` (main, dbbcc737); round 24's repairs on `wip/arch-mig` are not in main.

| Step | State |
|---|---|
| Evidence 1 to 5, DESIGN, comparison of approaches (recommendation C) | done |
| Link to XMage | done: patches 0026 to 0031, 28 of 28 scripted tests (`evidence/7`). Classes: `CommanderAILab-engine-classes/eng26` beside this folder |
| Cards | 304 of 304 described; missing words in `evidence/words-a.md`, `words-b.md` |
| Core and prototype | built (`evidence/6`): both slices at the desk; model agreement RogSi 97.7% (gate 99%), Kinnan 99.6%; not yet played in XMage |
| In work | (1) the pilot in real XMage, triggers, goldfish RogSi and Kinnan; (2) missing words and model rules; (3) `tests/laws`: families, laws, witnesses, pairs, variations, held-back quarter, score of the old pilot |

Then: fit `weights.toml` to all pairs together; recipes of Sisay, RogThras, Blue Farm, Hashaton (decks/ is data, about 25 lines each); answers, blocking, use of endless mana; a tool that asks all recorded decisions again and lists every changed one; REVIEW.md with the recommendation in one page; goldfish until each deck is as fast as the old pilot; rounds of 96 games: equal goldfish deals for both, then two new against two old with seats exchanged. Seeds 1761 to 1764 stay held out.
Known to be unproven: speed gain (the new pilot does less yet), every weight (guesses), effects of cards outside the records.
