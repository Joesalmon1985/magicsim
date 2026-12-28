# Wishes to the owners of other files

**HEAD is green at 1376065c** (clean export, tests/pilot, 747 passed). The model's rules for the new words are complete there.

## Most urgent: plays the pilot holds for impossible

1. **`model/read.py`, `colours=`: use `find(n).identity`, not `find(n).colours`.** The colours of a commander's cost are not its colour
   identity. Hashaton's cost shows white and black, so Command Tower and Arcane Signet made no blue for that deck, and Sisay's made only
   white. `Card.identity` (cost and every symbol of the text) is there and tested.
2. **`model/pay.py`, `NODES`: the count runs on every push, not on every payment tried, and at the limit a payable cost has no payment at
   all.** {3}{U}{R} from five sources: none found at 300, found at 3000 (round 24, `gf-seen-17` row 51, Blue Farm); {3} from five
   sources: the same (`ia-fresh-07` row 199, Hashaton). Whatever the limit is, a payable cost must give at least one payment.
3. **`model/read.py`, `_effects_of`: call `cards.text.effects_said(card, text)`** and keep `Unsaid(text[:120])` for None. It knows each
   ability by the engine's own words, also one lent by another card (Marvin), loyalty abilities, channel, chapters, evoke, and which of
   two triggers of a card is meant.

## For `execute/`

- `reply._one_of`: try the refs of **every** pick (`a.picks`), not only "search", "imprint" and "enter paying". New kinds: "target" (of a trigger), "copy", "discard", "sacrifice", "put", "order". `Pick.of` is the name of the card whose trigger asks, "" for the play itself.
- `Topic.MAY` and "Pay {2}{U}?": the answer stands in the pick "may" (`word` "yes" or "no"; `refs`: what the trigger is about). `Topic.MODE`: pick "mode" holds the numbers of the modes, "0,2", for an ability or trigger.
- `memory._own_objects`: take the ability from `rules.all_abilities(state, thing)`, not from `thing.card.ability`: a borrowed one is not on the card. (`resolve_top` repairs an empty one meanwhile.)
- `memory._resolved` stores a `Grant` as printed. One with `what="target"` must name the card: `CastFromGraveyard(Filter(name=target))`, else every card in the graveyard could be cast.
- `State.used` holds the permanents whose once-a-turn ability was used (loyalty). Nobody remembers it between prompts yet.
- `reply._colour`: a source with `split` mana makes different colours: `Tap.makes` holds them all, one for each question.
