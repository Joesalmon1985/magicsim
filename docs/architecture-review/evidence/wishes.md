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

Done in 4a0f5907: the first four points above, and several colours of one source. Open: `State.used`.

## For `model/` and `cards/`, from games in XMage and the model check (28 December, 12:30)

Counts are from 64 seats of round 24 for each deck, or from our own goldfish games where said.

1. **X of another card** (`effects.Scene.x`). A trigger of a card that a spell put onto the battlefield reads that spell's X: Chord of
   Calling X=14 for Wan Shi Tong, Librarian draws 7 cards in the model, 0 in the game. X should be 0 where `Scene.asks` is not "".
   Law: what a card fetched by an X spell does on entering does not hang on that X. *Blocks a repair of the payer:* the false draw
   wins against the right plan in `test_chord_names_what_pays_the_signet`.
2. **A dig onto the battlefield is worth nothing** (`effects._dig`). `gained` is 0 for `to=BATTLEFIELD`, so Kinnan's own ability is never
   used, with 14 mana open in our games. Expected: `take` times the chance that at least one of `look` cards of `unseen` fits.
3. **Necropotence** (215 resolutions left out). Two delayed or own triggers:
   - "At the beginning of your next end step, put that face down card into your hand": one card we cannot name (hand +1, exile -1).
   - "Whenever you discard a card, exile that card from your graveyard": now `Unsaid`; it is `ExileObject` of IT from the graveyard. Read
     from the prompt, the card is the item's only target.
4. **Orcish Bowmasters** (47): both triggers stop at "where the damage goes" though the prompt shows the target (`Item.targets`).
5. **Chrome Mox** (22, and a difference in each of our games with it): in the engine imprint is a trigger on the stack ("Imprint -- When
   Chrome Mox enters, you may exile ..."), in the model it happens on entering.
6. **An unknown card drawn** (`_draw`, 171): the model stops before it takes the card from the library. If it drew a card without a name
   and went on, all else after the draw could be compared, and the rest of the effect would be carried out.
7. Lands and creatures whose entering trigger is not read: Hedge Maze (surveil), Badgermole Cub (earthbend), Endurance.
8. Mystic Remora's "Cumulative upkeep {1}" (15): pay or sacrifice, one counter more.

**All eight done** (28 December, in the commit that adds this line), each with a test in `test_model_cards.py`:

1. X: a trigger read the X of the Action that caused it, whoever had announced it; "only while `asks` is empty" would have hidden that and
   broken a creature that is itself cast for X. Now `Action.x_of(id)`: X belongs to the object that announced it (the spell, its copy, the
   ability, the permanent that spell became). Tested over every creature of the table worth 1 to 3, fetched with X=4 and X=6. A second fault
   lay beside it: a trigger read from the prompt, joined to an Action without a source, looked for its answers as if it were the play itself.
2. Dig: the chance to find is counted (`effects._expected`), to hand or onto the battlefield, by what `unseen` holds.
3. Necropotence: both triggers. 4. Bowmasters: damage goes to the first target the prompt shows, a creature dies if it is enough, and
   what it kills is among the targets offered. 5. Imprint is a trigger, as in the engine.
6. A draw without a name: `State.drawn` counts such cards, the effect is carried out to its end, then the plan stops with `UNNAMED`.
   `compare.differences` may leave `foreseen.drawn` names of the hand out and compare all else when `stopped` is `UNNAMED`.
7. Hedge Maze, Badgermole Cub, Endurance: read once `read._effects_of` calls `cards.text.effects_said` (first section, point 3).
8. Cumulative upkeep: `May(times=Counters("age"), otherwise=sacrifice)`; without an answer in a pick the model stops.

**For `execute/memory.py`, from the model check** (28 December):

- When the original of a flashback spell with a copy has resolved, `_linked` gives its Action to the object that is left; the model then makes the
  copy again (Sevinne's Reclamation, 4 times in round 24). What is left should be marked `is_copy`.
- A trigger nobody planned that says "may" now stops the model ("whether we do it"); before, it was silently taken for a no, and a plan
  behind it counted on that. An answer in an Action (`Kind.ANSWER`, `Pick("may", word=..., of=card)`) resolves it.
- A trigger that speaks of another object (Selvala and the power of what entered) has no `cause` when it is read from the prompt: the model
  stops there. The memory knows what entered last and could fill it in.
