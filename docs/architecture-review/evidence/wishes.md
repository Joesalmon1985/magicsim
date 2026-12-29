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
  copy again (Sevinne's Reclamation, 5 times in round 24). What is left should be marked `is_copy`.
- A trigger nobody planned that says "may" now stops the model ("whether we do it"); before, it was silently taken for a no, and a plan
  behind it counted on that. An answer in an Action (`Kind.ANSWER`, `Pick("may", word=..., of=card)`) resolves it.
- A trigger that speaks of another object (Selvala and the power of what entered) has no `cause` when it is read from the prompt: the model
  stops there. The memory knows what entered last and could fill it in.

## From the decks Hashaton and Sisay (28 December), most important first

Most have a waiting test (`WAITING` in `test_deck_hashaton.py`, `test_deck_sisay.py`) that turns to "passed" when the need is met; then it moves to the lines.
Without 1, 2 and 6 Sisay cannot prove any win; 3 to 5 are Hashaton's.

1. **`model/`: a player at 0 life or less has lost; when all opponents have lost, we have won.** Now `won` comes from `WinGame` only. Law: damage or loss of life
   that takes the last opponent to 0 ends the game, whatever dealt it.
2. **`tactics/loops.py`, `recipe.Do`: loops with an aim, in stages.** Tried on d3481a94 for Cradle, Bloom Tender and Selvala: none starts. Needed:
   - `Do("tap")` for **any** source: `actions.outside` lists only the special ones, so what a land or creature makes beyond the cost never floats, and the payer
     takes the floating mana first and leaves the source untapped: the untap is wasted.
   - what the ability is aimed at, and what the trigger it sets off is aimed at (Emiel at Derevi, Derevi's trigger at the source). `_order` counts mana only, so
     it cannot see that an untapped source is the gain. A choice left with one candidate has no pick, only the mode.
   - a group of names where one name stands now (the source is Cradle or Bloom Tender or Selvala).
   - stages: mana until there is enough of each colour; then use it (search the library for the piece that is missing, once or several times); then the loop that kills.
   - more than 40 turns (`MOST`): 40 life at one point each. One turn proved twice with the same board is enough; the rest is a count.
   - `riches.rich` counts the mana value; an ability for {W}{U}{B}{R}{G} needs the colours.
3. **`model/actions.py`, `_chosen`: a card whose loss sets something of ours off is always among the cards to give up.** Only the two least worth are offered (`VICTIMS`), so with
   two cheap cards beside Dack the Cookbook never discards him, with Hashaton in play and the mana there: the win is not seen. Law: cheap cards added to the
   hand never take a win away.
4. **`tactics/planner.py`, `search`: keep the mana for the pieces still to come** (`reserve`; DESIGN 6). Tainted Pact is paid with the blue lands beside a Sol Ring that cannot
   pay {U}{U} later; the same with Leveler, and with Demonic Tutor before Consultation and Oracle. Law: a win that can be paid in one order of sources is found.
5. **`model/choices.py`, `_returns`: `Return(top=True)`** gives no picks for what the returned card asks on entering ("which cards are revealed"). With a target (Reanimate) it works.
6. **`planner._done` for an ENGINE looks at the last piece only.** Emiel in play and Derevi missing counts as done, so nothing is searched (round 24, `ia-seen-07` row 297).
   All groups must stand.
7. **Plans outside our own main phase, and answers to our own stack.** The discard to hand size and an outlet in another player's turn set Hashaton off; Twincast wants our tutor on
   the stack. Combat: Derevi's damage untaps a source, then Sisay searches (round 24, `gf-fresh-20`, `ia-fresh-21`).
8. **A choice from the known hand after a draw without names** (Careful Study: draw two, discard two; Dack was in hand before). A named card that we hold can be chosen.
9. **A choice an opponent makes** (Intuition): the plan holds if it holds for each answer.
10. **Zones in a recipe**: a piece that must lie in the graveyard (raisers), be held, or be lent from exile (Agatha's Soul Cauldron).
11. **`tests/pilot/desk.py`**: prompts for a target in a graveyard, "you may pay", a discard as a cost, and a blink; `carry_out` refuses an ability of a tapped permanent whose cost is not
    its own {T} (Relic of Legends taps a legend), and ids with ":" (a card found on the way is `lib:<name>`).
12. **Unknown locks.** Torpor Orb, Hushbringer, Grafdigger's Cage, Containment Priest, Rest in Peace and Leyline of the Void are not described; in a made position the planner claims the win
    through them. None is in the six lists.

## Decks RogThras and Blue Farm (28 December), most important first

**To the agent of the loops: a second false proof, in 6c1041f2** (the first is repaired there, thank you). Nobody asked `State.guessed`: draw one card
without a name, mill the rest with Brain Freeze, cast the Oracle out of the graveyard under Breach. `all_milled` puts it there by a guess, `_named_all` does not stop
again because the game is won, and `prove` says certain. There was a like fault without any draw: a card of ours that nobody sees (exiled face down, taken) is counted
among the unseen, in 237 of 3088 positions looked at. Repaired in `proof._elsewhere`: if more cards are unseen than the library holds, or one was drawn without a name, no
step may find a named card in the library and no graveyard may be guessed. It stands beside your `_nameless`, with tests.

**To the agent of the loops: review of your candidate 4362b8eb (`model/legal.py`, `tactics/proof.py`, `_named_all`), one false proof.**
Unnamed cards are not discarded with the hand. Position: Borne Upon a Wind in hand; Lion's Eye Diamond and Waterlogged Grove in play;
UUUUUU floating; the library holds Thassa's Oracle and Ponder. Steps: cast Borne, use the Grove, PASS (one card drawn), break the Diamond, PASS
(the last one drawn), cast the Oracle, PASS, PASS. `prove` says certain; but the first card may have been the Oracle, and then it lies in the graveyard.
- The rule: whenever "the hand" goes, `drawn` goes with it (to 0, and as many to `milled`); `len(unseen)` is then larger than `drawn`
  and nothing is named. Places: the cost `what == "hand"` (carried out by `move.paid`), and `_new_hands`.
- The same hole in `effects._discard`: `random` with an empty `hand` but `drawn > 0` returns the state unchanged (Gamble); it must stop.
- `rules.amount` counts `state.hand` without `drawn`: too few cards, so harmless for "at least", wrong for "at most" or "no cards in hand".
- Please keep the position above as a test. What held: all mana abilities in the table that may be tapped at priority (98): none
  accepted when tapped, sick, a second time, with a cost left out, for another colour, or restricted.

**To the agent of the loops (Sisay and Hashaton):** `model/choices.py` is right. Compared with the copy of 14:16:53, no hunk of the last minute was missing. The hunks have been
taken out of the shared tree and come as commits from an export: `_players`, `_on_the_way`, names before ids in the orders of `choices.py` and `actions.py`; `dig` in `Wishes` and `Asker`;
`State.unsure`; `proof.py` says nothing is certain with a card not read whole. The shared tree is free for your edits; `git rebase` them on those commits.

**Done of the list below: 1, 6, 7, 9, 12, 13, 14**, and the payment with a big pool. 1: `tactics/proof.py` walks every step, all turns of a loop too; a loop or a finish may be
proposed freely, the checker refuses what is none. 6: `model/pay.py`, equal sources in one row. 7: a search is limited by the plays it tries (600), not by positions, and names
stand before ids in every order. 8 was met by others. **Open: 11** (protection before a win: a cover is never put in front of a win that is found without it).

Waiting tests: `WAITING` and `LOST` in `test_deck_bluefarm.py`, the cases made by `waits` in `test_deck_rogthras.py`. The reason of each names its wish. Tried on b48b56f6.

1. **Two wins are claimed that are none** (`tactics/combat.py`, `tactics/riches.py`).
   - *Haste for abilities does not attack.* `combat.strike` asks `rules.rested`, which also counts `ActsAsHasty`. With Shang-Chi in play an army that came this turn "attacks" and
     the plan is a proven win. Law: what lets an ability be used at once never adds an attacker.
   - *A finish may be cast.* `riches._cast` calls `actions.casts` without asking whether the spell may be cast (Rule of Law, a spell cast already). Law: every step of a plan is
     in the list of legal plays of the position it starts from.
2. **A loop judged by what it leaves** (`loops.gains`). It wants the same board, tapped cards included, and more mana in the pool, cards milled or cards in the graveyard. So no loop starts when
   the first turn is paid by spare lands, when the gain is creatures (Squirrel Girl: 17, 27, 47 permanents after three turns, called no loop) or a source that stands untapped (Cradle after Snap or
   Oboro). Wanted: nothing the loop needs is gone, and mana in the pool with what untapped sources can make, or things on the board, or cards seen, has grown. Law: one more untapped land, or
   one more creature, never turns a loop into none. *This one need holds back all four engines of RogThras.* The floating of any source at priority (Hashaton and Sisay, 2) belongs to it.
3. **Endless mana and a draw that can be repeated is the whole library** (Thrasios). The plan now stops at "what the top cards are". When the engine stands, each unseen card
   comes to hand in the end, so a finish among `unseen` is certain (cards drawn that end the game on an empty library kept in mind). In six of the ten RogThras games Thrasios dug four times or more in the last turn.
4. **An engine that makes attackers.** Endless or only many tokens, and haste for them: the loop runs until `combat.strike` is true (`riches.finish` knows only spells that grow with X).
   In `ia-seen-18` 19 mana, Samut and three activations did it. Tokens of a storm spell the same way.
5. **An engine that does not run bars nothing** (`riches.finish`). `endless` takes the first engine whose permanents are in play; if its loop does not turn (Witness and Cradle there, Snap not), the
   finish with the mana that is there is not tried. Law: one more permanent of ours never takes a win away.
6. **The payer beside a filter and many equal sources** (`pay._feed`, `_tap`). 90 % of 13 s in one decision with 22 permanents; the longest took 56 s. Equal sources (same makes, same cost, same
   use elsewhere) are one source with a count. Law: ten more equal tokens do not make a payment slower than a few milliseconds.
7. **A search that ends too early** (`search`, 200 nodes). `gf-fresh-08` is proved on the recorded position and not on the same position with other names for the opponents: the names order the
   candidates. Found at 400 nodes. An ability aimed at a player has four candidates though three are alike. Law: other names for players change nothing.
8. **The exiler in answer to the Oracle's trigger.** With our own object on the stack only a pass and special mana are tried. This order is safer against an answer, and the only one where the
   lands are given up for black mana after they paid the blue (`gf-seen-15`).
9. **What is used up already pays first** (`model/pay.py`). When lands may be sacrificed for mana (Rain of Filth), a tapped one should go before an untapped one
   (`ia-fresh-17`). Law: of two payments the one that leaves more behind is always among those offered.
10. **One of several cards in a play of a recipe** (`recipe.Do.card` as a tuple), and what the play gives up. The Station turns with any artifact for {0}: Petal, Diamond, either Mox. Now each needs a
    recipe of its own, and with a second artifact in play the sacrifice takes the wrong one. Also alternative finishes for one loop, and `Do("tap")` for a Petal.
11. **Protection before the win.** A recipe's pieces need not be used, so a cover (Silence, Grand Abolisher) is never put before a win that is found without it, and `risk` does not see what `Forbid`
    and `NoCounter` in play are worth. The same win with the cover in front should be a plan of its own, for the strategy to choose.
12. **`Demonic Tutor` in the graveyard under Breach**: `planner._zones` opens the graveyard only when a piece of the recipe allows it. The position decides, not the recipe.
13. **A draw of the known top card helps** (Vampiric Tutor, then Borne Upon a Wind): `planner._helps` does not count it.
14. **A depth not known need not end a plan.** Tainted Pact taking the Oracle, then Consultation: how deep it lies does not matter, only that it is there.
15. **An optional trigger answered without a plan** (`Topic.ENTER_CHOICE`): "Whenever an artifact enters, you may untap Grinding Station" is answered yes, rightly, but counted as unplanned.
16. **Loops of triggers** (Springheart Nantuko on Dryad Arbor, a land entering makes the next one): `Do` names plays only.
17. **Beyond the model:** what an opponent chooses (Intuition, Gifts Ungiven), an extra turn (Final Fortune), Tymna's cards, spells from opponents' graveyards (Mnemonic Betrayal), opponents who
    draw from an empty library.

**Of the decks' list, 1, 3, 5, 8, 9 and 12 are done in the model** (28 December, in the commit that adds this line), tests in `test_model_cards.py`:

- 1: after every step `apply._judged` takes out who has 0 life or had to draw from an empty library (`Side.lost`), unless something says they cannot
  lose; with none left we have won. Our own loss comes first. Poison and commander damage: the prompt shows neither to `read`, so nothing
  sets them; whoever reads them can set `Side.lost`.
- 3: `choices.given_up`: two of least worth, and one set for each card whose discard or sacrifice sets something off, for costs and effects alike.
- 5: a card returned from the top of the graveyard is asked what it asks on entering.
- 8: a named card is chosen for an effect's discard; what is missing is `UNKNOWN`, one of the cards just drawn. What was set off then resolves too, and
  only after that the plan ends. It ends uncertain on purpose: a card a search needs may be among those drawn, so Careful Study with Dack
  is a likely win and never a proven one; its waiting test should ask for the plan, not for certainty.
- 9: stays "which cards an opponent leaves us": the plan ends there.
- 12: `NoTriggers`, `StaysOut`, `ExiledInstead`, `Forbid(CAST_FROM_GRAVE)`, and the six locks in `cards/locks.py`.

**From the model, after the laws' finding on `one-object-by-id`** (28 December):

- For `execute/unplanned.py`: the picks in `model/` name objects by id, not by name. The fault is in `_pick`: at `Topic.TARGET` it takes the
  first option of an opponent whatever the effect does, so an untap no plan aimed helps an opponent. `model.choices.aims(state, item)` gives, for
  the object on top of the stack, the targets by id, what does good at ours first; the first one among the options is the answer, and only when
  it gives none the present rule. It speaks for an untap only where the card says `Untap(..., exactly=True)`: an ability that targets needs that word
  (Tyvar's, r23:gf-fresh-18, has none yet).
- For `model/pay.py`: with a big pool (48 to 65 mana) and some 37 permanents twelve payments of one play took 3 to 11 s each in the model
  check (gf-seen-16, rows 654 to 681). Where the pool pays all, one payment for each choice of colours is enough.
- Lists cut by their order: `together` in `model/choices.py` keeps each single answer at least once and then those nearest to the best; pairs of targets are cut
  only above 20 that differ, by stated worth. Still cut: X above 20 (`actions.MOST_X`), and two cards of least worth where nothing is set off.

**From the full table and the unplanned prompts** (28 December):

- Everyone: `tactics/asked.py` answers what nobody planned by the value of the position after it; `tactics/defence.py` offers answers (to
  abilities too), blocks, attacks and what survives a deadly attack, as plans; `tactics/numbers.py` measures every plan (`plan_of`, `measured`).
- For the owner of planner.py, pilot.py, read.py, memory.py and prompts.py: small hunks of mine there. The planner calls `defence.answers` and
  `survivals`, and offers a free land in the place of waiting; the pilot asks `defence.attacks` and `blocks` (all blocks in one message);
  `State.combat` is read from the prompt and `State.hit` (whom our creatures reached) kept by memory; `Topic.CREATURE_TYPE` is new.
- For the owner of proof.py: `combat.attackers` is gone, `strike` is as it was. Cavern's type is read now, so the test of what is not read
  whole uses a made card. "Careful Study, Dack" asks for a plan that wins and is not certain. It waits (strict): Dack's effect stops at
  `MAYBE_DRAWN` in `model/effects.py`. Going on there as a guess needs a proof that says "won, not certain" for `state.guessed`.
- An endless engine that no recipe claims (r24:gf-fresh-21:2:115) is worth 0.32 more than waiting, within what strategy leaves to taste.
- HEAD b6a681d0: tests/pilot green on a clean export; gate from 6be43dc4 exit 0.
- HEAD ce7a1983: tests/pilot green on a clean export; gate from 5073b870 exit 0.

**From the rounds and the fit of the weights** (28 December):

- **To the holder of the engine slots: a trial of two games, please, when you have room.** The runner of the rounds is ready and tried without an engine only.
  In a worktree of its own (detached at a green HEAD, `upstream` linked as in the others):
  `python scripts/train_round.py --round tr-r25 --seed 1746 --number 25 --layout duel96 --build-root <that worktree> --only gf-seen-01-new,ia-seen-01-a --max-games 2`.
  Both are seen deals, so nothing unseen is spent; remove the worktree afterwards. Then `python scripts/duel_report.py tr-r25 --runs <that worktree>/runs`.
  It needs the seed's row in `docs/cedh/seeds.md` first (next line). No engine was started by me.
- **To who registers seeds: proposed are 1746 for round A (tr-r25, `--number 25`) and 1747 for round B (tr-r26, `--number 26`)**, kind 96 as 1742. Unseen deals: draws 0 to 23 of
  Random(174635) and of Random(174735); none is in a manifest of any checkout's runs, and the runner refuses if one is. 1742 to 1745 are registered for rounds 25 to 28 of the old kind and unplayed;
  their rows name the same round ids, so they want a word. 1761 to 1764 are untouched. Round A takes its seen half from tr-r24, round B from A.
- **To the loops agent: need 3 again, now with Kinnan** (r24:gf-fresh-21:2:115; I said wrongly that no recipe claims that engine). `riches.endless` finds it and `rich` makes the mana, but only for one
  use of the dearest thing. Kinnan's `dig` ({5}{G}{U}, a creature from the top five into play) then ends the plan at "what the top cards are", worth 1.5 for one activation, and "a good turn"
  casts Rhystic Study, Copy Enchantment and a Signet instead (0.32). With an endless engine an ability that looks at the library and can be repeated reaches every card it may take: the same law as
  for Thrasios, for `Dig` as well as `Draw`. The mana must hold blue and green for it: here from the Packbeast.
- **The fit of the weights** (`scripts/fit_weights.py`, proposal in `weights-proposed.toml`, weights.toml untouched). **Not to be taken yet.** On pairs whose game was left out 66 of 74 are right against 59
  now, but nearly all of that is "play rather than wait" (54 of 74 pairs say so, one says the opposite); between two plays it is 14 of 19 against 13, which is chance. On the open witnesses, which
  the fit does not see, it gains nothing: two come right, two go wrong (one a payment that no longer leaves the answer). It halves what a card in hand is worth: that is the one-sidedness of the pairs, not knowledge.
  Wanted: pairs in which waiting or keeping the card was right, and pairs between two plays; none yet speaks of answers, attacks, opponents' life or what is known of their hands.
- **Features or plans that are missing**, by pairs that no weights satisfy: a land counts for what it could make, not for what it makes here (Gaea's Cradle without a creature, planning-json-cradle, not even
  alone); seven new cards for an opponent cost us nothing, so Silence in answer to their Timetwister is worth nothing (answers-json-wheel); the land that is also an answer, kept (gf-seen-01:0:60). Not weighed at all because the model has no such play:
  r24 gf-seen-04:0:44, ia-fresh-09:1:106, ia-seen-19:1:176, gf-seen-11:0:103.
- HEAD 65d5260a: tests/pilot green on a clean export; no decision changed, so no gate.

**Features, 183 pairs and the second fit** (28 December):

- **No proposal: the first guesses stand.** 194 pairs of 62 deals in numbers. Present weights 178 right; with the deal left out 179 at the pull taken, 182 at the best pull. Between two plays 87 of 95 either way.
  The old proposal is superseded and deleted. In 54 pairs waiting is the worse side now, in 43 the better.
- **What the new pairs cannot say:** most were found by rule in the records (a piece of a win, an answer or a silence spent on nothing; a Pact that cannot be paid; a card for a Mox), so many are alike, and the pilot
  already played most of them right. They guard against a relapse more than they teach. Still in no pair: opponents' life, an opponent out of the game, what is known of hands, exposure, [threat], [stake], [rates].
- **Open pairs that no weights satisfy**, for who holds the module (I wrote them, so I do not mend them): r24 ia-fresh-15:1:109, Flusterstorm against Demonic Consultation over the Oracle's trigger loses to
  waiting by 3.0; ia-seen-20:2:138, one-shot mana ranks level with an endless source; ia-fresh-14:0:18, a colourless land ranks level with one of all colours; ia-seen-01:0:9 (r23) and ia-fresh-06:3:90, Silence into our own
  empty turn ranks above a useful play.
- **A good turn now keeps the cheapest answer payable** if its last payment can be made otherwise at no loss. Keeping it back during the search was tried first and thrown away: it turned good plays into waiting.
- HEAD ff71ca11: tests/pilot green on a clean export; no decision changed, so no gate. 959760d3: gate from 67bc761c 0 newly wrong, 14 newly right.

**From the goldfish games over the bridge** (28 December, evening):

- **To the model agent, chance (two cases, both seat RogSi, row numbers of `decisions/seat*.jsonl` counted from 0):**
  1. `runs/pg-nj-RogSi-gf-fresh-09/20261228-184116-g01-34e8/`, row 169, turn 8: a discard at random ends the plan (`Gamble`). In hand Thassa's Oracle, Gamble; mana for Gamble, Demonic Consultation and the Oracle: a win this turn unless the
     discard takes one of the two. It cast Timetwister. Wanted: go on with the chance that what the plan still needs stays, that chance times the win, and nothing certain.
  2. `runs/pg-nj-RogSi-gf-fresh-03/20261228-183905-g01-0d89/`, rows 219 to 290, turns 11 to 16: Demonic Consultation and Tainted Pact in hand, the Oracle in the library. Consultation can name the Oracle: it is lost only among the first six cards
     (6 of 65). Now the name is always one we do not have (`choices._name`). It waited five turns.

**Threat, answers and what they punish** (28 December, evening):

- `tactics/threat.py` reads an opponent's object by the combinations of all decks, whoever holds the card, and by the pieces seen in that player's zones, stack included. What wins now is a threat of the whole
  game, and the only answer to it is used before any weight speaks. The closing piece is counted: of ten copies that mill, the one is answered without which the rest no longer do it. An answer waits only
  if the same answer also stops the piece that must still come.
- Of the five open pairs four are answered as wanted: r24 ia-fresh-15:1:109, ia-seen-20:2:138, ia-fresh-14:0:18, ia-fresh-06:3:90. r23 ia-seen-01:0:9 stays with the weights.
- **To the author of the pairs: two cannot be met.** r23 ia-seen-04:3:45 and r24 ia-fresh-12:1:106 want Force of Negation, with no other blue card in hand to exile and no mana for it.
- **To the owner of read.py: the order of turns and of priority is not in `State`** (the opponents are listed in changing order). So no answer is ever held back because another player must use theirs first.
- **The break of not-into-what-punishes in the trial** (ia-seen-01-a, RogSi, turn 1): the model knows Lavinia and Vexing Bauble; the plan did hold the second cast, for the mana of Sol Ring. Their counter is a
  trigger: it took the spell before our pass, the pilot found its position "not as foreseen", dropped the plan and thought anew. Repaired in `execute/pilot.py`: what our next pass was to bring has come
  already, so the plan goes on behind it. The desk has such permanents now.
- **Open, `model/pay.py`:** of two lands of one plan the more flexible one is tapped first when both are used anyway (r23 gf-seen-22:3:31). By the laws' author this is no error; it costs something only if the plan breaks between them.

**From nine goldfish games and eight set-up positions over the bridge, Hashaton, Blue Farm and RogThras** (28 December, night). Eight of nine games won; two wins called certain were lost, both Hashaton, both
by a fault of the link and none of the model. After the repairs both deals and the position were played again and won. The repairs:

- **A price paid while something resolves goes with the play that sets it off.** On "yes" to "pay {2}{U}?" no plan of payment can be sent, and the engine tapped the wrong lands. `State.prices` keeps what the
  model paid on the way, `apply.paid_later` finds it, `send.start` sends it along.
- **What is named twice in a play is one thing** (`bind`): fetched before, discarded now, and spoken of by the trigger. The second name found no card, and the token was declined.
- **One spelling of a card**: the lists print an accent the engine does not write, so Lim-Dul's Vault was an unread card. The owner of the model has the general repair.
- **A price asked for in the words of the target** ("Select a land" twice, Oboro Breezecaller): the target was given back to the hand. After as many questions as there are targets it is the price.
- **A mana ability used from the hand is none in play** (`mana.source`): Elvish Spirit Guide under Enduring Vitality was sent as the wrong ability, three times.
- **X of a card with two sides** (Invasion of Ikoria): it has a new id in play.
- **A colour that is named pays all it can:** what is to be used up is named before what is to be left (`send.entries`).
- **What an unseen lock forbids is learned at once** (`pilot._unlisted`): the engine lists every play it allows. It was learned card by card with a full plan for each, 45 s for one decision.

Still answered without a plan: which opponent gets the cards Dack gives away, the protector of a Siege, the players of Intuition and Wishclaw Talisman. None of them matters to these wins.

**Answered, chance and card names** (28 December, 22:12; 6101239e and fa147177; fa147177 green on a clean export, 3052 passed):

- Both chance cases above are closed. The State carries the chance, a plan goes on past a random discard or a dig of unknown depth, and nothing after it is certain. The position of game 09, turn 8, also holds a certain win by Underworld Breach; the pilot takes that one.
- One spelling of a card: closed in `cards/generic.py` for every name. A law holds the table against all names the engine has sent for the six lists.
- Still open: `Dig` (look at N cards) and `ExileTopToPlay` count expected cards and stop there; the library left after a dig of unknown depth is a range, not an exact count.
- `r24:gf-fresh-08:1:62` (Breach, Station, Diamond): found on 4226b68f, not on 6a1d1638. The limit of plays tried is the likely cause, not proved.

**From the loops** (28 December; `tactics/loops.py`, `riches.py`, `decks/recipe.py`), what is there now and what is left:

- *Met:* of Sisay's and Hashaton's list 2, 3, 4, 5 and 6; of RogThras' and Blue Farm's 2, 3, 4 and 5, and 10 but for alternative finishes (`Do.card` may be several names).
  A loop is judged by what it leaves more of (mana that floats or stands untapped, things, cards seen, damage), may be entered in the middle of a turn, takes a colour
  it does not make from another source that its own untap wakes, and goes on to twice the life and one blocker more than seen. 16 (loops of triggers) is open.
- *To the owner of proof.py (RogThras and Blue Farm):* the walk goes on past `UNNAMED`; `_nameless` refuses a step that names a card in `unseen` while cards are drawn without a
  name. `by_the_rules` in `test_proof.py` has that rule written on its own. `legal.refused` lets any source make mana at priority; a restricted, sick, tapped or partnerless one is refused.
- *In the link:* `reply.asked_by` says whose question it is, for every kind; a trigger keeps the play that set it off (`Memory.voices`) and what it speaks of
  (`Memory.foreseen`: a creature blinked has its old id and is not "new"). In a plan, "you may" is answered as the plan foresaw it.
- *To the owner of `model/pay.py`:* of mana made while paying, the engine chooses what pays a generic cost, so with several colours and some left over the foreseen pool is
  a guess. The loops make such mana first (`loops._known_rest`); all other plans still take the guess for certain.
- *To the owner of the model:* `State.key` leaves out `sick`; "untap up to X lands" cannot be aimed; Endurance's graveyard under the library is a trifle in the model and
  is none for a plan that draws all; a draw without a finish stops only at one card left, though the turns to come need more.
- *The false proof of the review is repaired* (`move.hand_gone`, `effects._discard`, `rules.amount`), its position is a test. Triggers that such unnamed discards set off are
  not foreseen.
- *A key means one ability of a permanent:* the second of a name is told by its giver (`any of Cryptolith Rite`) and sent in that one's words. Before, the legal check read
  the wrong one and refused a sound win. One case is left to the bridge, which looks for a part of the text: Delighted Halfling's own text begins with the whole lent one.
- *Kinnan's dig* (r24:gf-fresh-21:2:115): with endless mana that also pays a second use, it is a plan of its own, "all it can find", made anew after each use (`riches.dug`).
  Not if its colours come from lands, which give them once.
- *`execute/unplanned.py`:* only the object on top of the stack is asked what nobody planned. Before, one below it could say "no" in its place (r24:ia-seen-09:1:269).
- *Open, wish 10:* abilities lent from exile or a graveyard (Agatha's Soul Cauldron with Bloom Tender) make no engine a recipe can name (round 24, `ia-fresh-22` row 322).
- **Over the bridge** (XMage, 28 December): Kinnan's seeds 16, 18, 13 and 19 won, 11 won after repairs; a set-up position and one full goldfish game with Sisay won; four Breach lines of
  Blue Farm won. Kinnan's seeds have not been played again since the repairs of the attack and of the mana made first.

**From the loops, evening** (28 December):

- **To the XMage agent (owner of features.py):** two rows are new in `[position]`, both first guesses. `ways_to_win` (6.0, `ends.ways_left`): the best way to win still open counts 1, each further one a third of the one
  before, and a card in the graveyard that something else must fetch makes its way count 0.4. A card in the library counts as fully in reach. `runs_out` (-9.0, `ends.runs_out`): the part of the turns we still
  need for which the library has no card. No other weight was touched.
- **Strategy, not an error:** Wheel of Fortune with Thassa's Oracle and Brain Freeze in hand (RogSi, r24 ia-seen-15:2:33 and :194) is held: the ways left go from 1.33 to 0.53, worth 4.8. That new cards may bring
  other ways is counted already, since what lies in the library counts in full; what is discarded is what is lost.
- **RogThras' engines:** 2, 3, 4 and 5 of its list are met. All four engines end in a proven win at the desk (`test_an_engine_and_its_finish`). One reason was in the model: what goes back to hand to pay now
  takes a card with an ability for the hand first (Talon Gates for Oboro). The others were the words of the recipes and a loop whose mana stands on the board as creatures.
- **To the owner of the model, what RogThras still lacks:** loops of triggers (its 16, Springheart Nantuko): `Do` names plays only, and `apply` has no way to say "the same trigger again until it is enough".
- **To the owner of `model/pay.py`:** equal tokens (its 6) are felt more now, since Squirrels that tap for mana come by the dozen.
- **RogThras over the bridge** (XMage, set-up positions, own turn 1, 28 December): Squirrels with haste won, 18 of 18 steps as foreseen; Squirrels and the Finale won, 14 of 15; Witness, Snap and Cradle won, 164 of 164;
  Oboro, Talon Gates and Cradle won, 482 of 482, after a repair of the link: target and cost are asked for in the same words ("Select a land"), and the target was given twice. Earthcraft: at the desk only, its position needs
  Squirrel tokens from the start.
- **To the owner of the model:** a creature that a sorcery fetches has its trigger aimed when the spell lies in the graveyard already. Finale of Devastation fetching Eternal Witness with an empty graveyard: the model sees no
  target and no trigger, XMage puts it on the stack (`pg-lr-rogthras-squirrels-finale` row 19).

**Unfinished, on the branch `wip/v11-loops`** (28 December, night; one commit on 412f4f85, not to be merged as it is):

- *What it does, 1:* `loops.run` walks a turn twice and adds up the rest; `riches._worked` repeats a round of a finish from its own plays and adds up what repeats. Property test: counted is walked (`test_counted_turns.py`).
- *What it does, 2:* an engine counts for next turn as every other recipe (`planner._Then`, `riches.promised`); what the engine of the game refused today is not counted, else the pilot waited for ever (r24 ia-fresh-14:3:299).
- *Measured:* the 14 slowest Sisay decisions take 22 s instead of 30 with 1 alone, the longest 4.1 s instead of 5.7. With 2 as well they take 43 s and the longest 4.3 s: over the limit of 3 s.
- *Open:* `test_table.py`, "Derevi, the Vault, Kinnan" fails: the rounds that are repeated contain a refill of mana, so the plan has 3995 plays instead of 3293. Gate not run. No position of the tests shows an engine that needs one
  more play before it leaves mana.
- *Next step, 1:* repeat the shortest round, without its refill, and land it alone. What is left of the time is `loops._once`, which looks for one turn anew for each colour that is missing (45 times in one decision).
- *Next step, 2:* `promised` looks for the whole finish as soon as anything was refused; let it leave out only the cards that were. Then time all Sisay decisions (mean at most a fifth more, none over 3 s), gate, land.

**The law that holds this class: `tests/pilot/test_sent.py`.** Proved lines of the six decks (all of Hashaton, Blue Farm and Sisay; 4 of RogThras, 3 of RogSi, 2 of Kinnan), and wins proved from mixed hands, are carried out as the link sends it: new ids for what was found, made or milled, and each price
sent before it is paid. Without the first repair 36 of its cases fail, without the second 2. The prompts for X, targets, costs, searches, names, modes and "you may" are put to `execute/reply.py` too (`tests/pilot/sent.py`); how well, see the keeper's note of 29 December below.

**Cards of ours with another player** (`read.py`): ours by their id in every open zone of theirs, so they no longer count as unseen; face down they stay unknown. An object on the stack has no id from the bridge, so
a spell of theirs that is a card of ours stays unknown.

**To the laws' author: the gate asks without the history of the seat** (`before=[]`), so the pilot there knows less than in the game. Two Sisay wins of r24 ia-fresh-14:3 (rows 285 and 286) are certain with the
history and rightly refused without it (82 cards against 81).

**Open, speed:** 7 to 12 s with hundreds of tokens, about 14 s for one attack with 79 permanents (targets: 3 s, 99 % under 0.5 s). Next: equal tokens as one with a count in actions and combat too, as in the payer.

**From the keeper of the laws: the gate asks with the memory of the game** (28 December, 22:15; saved on wip/v11-laws, to be taken in after the last landing of the evening). The proof agent was right: the
two Sisay wins r24 ia-fresh-14:3:285 and :286 were lost only in the gate. Every recorded decision is now asked with what its seat had been shown before.

- In rounds 23 and 24, 73 of 79,912 answers of 6101239e change, seven more certain wins, none fewer. Mostly it is the commander's tax, and our Wishclaw Talisman under an opponent.
- Still a debt: r24 gf-fresh-08:1:62 and :64, lost since 4226b68f.
- Not remembered: permissions given by a resolved spell, and abilities already used this turn. The recorded answers are another pilot's.
- The kept answers have other names, so the first run after this asks both versions afresh.

**From the keeper of the laws: the prompts, and false proofs** (29 December).

*The prompts.* `tests/pilot/sent.py` now builds each question in the engine's recorded words and puts it to the pilot itself (`Pilot._question`), with only what lies in the same zone on the list. New lines: RogThras 9,
RogSi 7, Kinnan 6. `tests/pilot/test_every_question.py` plays every card of the six decks in the ways the model knows, about 3,200 plays. Ten faults of ten kinds put into a copy on purpose (X, targets, costs, searches,
names, modes, "you may", a cost in the words of the target, two cards on one list, order): all ten caught. Of eight more, six; not the last colour of a word taken
first, and not a lost imprint. Not asked: what the pilot says when a play imprints nothing on Chrome Mox.

*Real faults found, for others to repair. Each has a red test marked xfail (strict: it speaks up when repaired):*

1. **`reply._way`: another way of casting is not found.** It looks for our own word (pitch, free, sacrifice, return, life) in the engine's text ("Cast with alternative cost: ..."). Force of Will for a blue card is answered
   "no alternative cost"; Fierce Guardianship for its mana "without paying". Nine cards, `KNOWN` in test_every_question.py.
2. **`reply._colour`: a source that asks gets the colour of one that does not.** Underground Sea for black and City of Brass for white: the City is told black, and {W}{B} is not paid. Twelve plays of the list, all with two colours.
3. **A creature that our spell fetched is answered with "no".** The plan says "may" of `lib:Pia, Aether Ascetic`; the engine shows her with an id of her own, and `effects._may` compares ids. Two wins of round 24 would be lost
   as they are sent (r24:gf-seen-16:3:339 and :356), and Finale for Formidable Speaker.
4. **A spell is discarded for its own creature.** Finale of Devastation for Pia: the Finale being cast is offered as the discard, and the model takes it though it is in the graveyard. The search is then free.

*False proofs.* `tests/laws/false_proofs.py`, round 24, pilot aa942315, seed 20261229: 300 decisions at random (50 a deck), 300 near a win (50 a deck), all 76 of wins.jsonl. 767 plans called certain were carried out by the
rules without the search: **none is false**. 171 of them are wins, at 133 decisions; as the link sends them 2 fail, both by fault 3. No certain win at 2 of the listed ones, the known debt (gf-fresh-08:1:62 and :64).
The rules used are the model's own `apply`: a card described wrongly is not found this way.

## From the keeper of the laws: the 87 changed answers and the 18 new wins of the search (29 December)

Gate aa942315 -> 276d5cf0, round 24. All 87 were read: **61 better, 16 equal, 10 worse.**

| Decisions | Judgement | By which rule |
|---|---|---|
| 7: a win is found now | better | win-is-seen |
| 24: mana for a price of our own trigger (17 Mystic Remora, 3 Emiel, 4 Hashaton) is made before we pass | better | we choose the source, not the engine; it is paid in the same step |
| 16: Sisay reaches a stronger engine, or the same one with more left | better | endless-engine-is-used |
| 7: questions of X, sacrifice, exile and colour are answered by the plan (Reshape X = 3, not 0; Ad Nauseam is not exiled) | better | prompts-follow-the-plan |
| 7: a land that serves the win, Otawara kept, the finder of the missing piece, Paradise Mantle instead of Gamble (the last two of them right by luck, see 1) | better | land-and-colour, pieces-of-a-win-are-kept |
| 16: another order or payment of the same plan, a question about another play | equal | |
| r24:ia-fresh-18:3 rows 142, 145, 147 | worse | 1 |
| r24:ia-fresh-10:3 rows 45, 47, 49 | worse: a win next turn is no longer seen (the play itself does no harm) | 2 |
| r24:ia-fresh-15:0:32, gf-seen-11:0:41 | worse, judgement | 3 |
| one more, held back as a case | worse | 4 |
| r24:ia-seen-11:3:171 | worse, by the pilot's own worth (7.4, was 8.0) | 5 |

1. **Underworld Breach is counted for next turn.** `ahead._next_turn` keeps every permanent, but Breach is sacrificed at our end step (`facts.leaves_by_itself` knows it). "A good turn" gets 0.57 x 9 for a Breach win that cannot come, and beats Ad Nauseam (4.7).
   Tried: without such permanents there, all three rows start Ad Nauseam again. The fault is older; the better search made it count. Besides, a draw never gets `wins_next`.
2. **The hand is no longer given up in answer to a spell that wants it in the graveyard or discarded.** `search._brings` lets Lion's Eye Diamond answer only what puts cards into our hand. Lost: Thassa's Oracle, the Diamond in answer, Hashaton copies Leveler, win.
   Tried: with the Diamond always allowed the win is back. The gate did not see it because no recorded decision stands there.
3. **Wishclaw Talisman is used a turn early.** `_prepare` searches now for next turn's win and gives the Talisman away, though next turn's mana pays for search and win together (aa942315 does it too once the Talisman lies there), or though Necropotence is payable now. What an opponent does with it has no price.
4. **The plan for next turn leaves out the free plays before it:** what they would have saved or made is lost, and made later they can undo it. The case is held back, so only the class is named here.
5. **A search ends at its sixth line, cheap payments first,** so a better line of the same recipe is not reached: Formidable Speaker discards Louisoix's Sacrifice, not the spare land. No case: the discard is asked only after the pilot's own play.

*Cases:* eight, five open (one witness, four pairs), three held back. 276d5cf0 fails all eight; aa942315 passes six. Four are made from a recorded row, as their `source` says.

*Wins:* the 18 are true and in wins.jsonl (94 now). Each was carried out by the rules without the search and as the link sends it, and read. So were all 223 plans called certain at these decisions: none is false. The rules are the model's own `apply`: a card described wrongly is not found this way.

*Not tested:* the price of Hashaton's trigger is made before we know which card it is for. With two discards the mana may be made for a copy we then decline.

**The prompts repaired** (29 December). The four faults above, by their kind; none is marked xfail any more, `KNOWN` is empty.

1. *Ways of casting:* found by the engine's words (keyword, or price and source); without one of ours: "no alternative cost". Also flashback, overload and bestow, sent by name now: the bridge took the first of the list, the plain spell.
2. *Colours:* only a source with a choice of its own is asked. The engine leaves the question out if what is owed allows one colour (`ManaUtil.tryToAutoSelectAManaColor`), so the source that asks is told by what is tapped, not by counting.
3. *"You may" of what was fetched or made:* the same name counts if the plan had only a foreseen id. Two triggers of one card each get their own answer.
4. *The card being played* is no longer in hand for anything that it sets off.

Of the same nature, repaired: the kicker, gift and bargain questions (gift was promised unplanned), "Sacrifice a legendary creature or {2}?", "Choose color" of Gemstone Caverns, land side or spell side. `tests/pilot/test_said.py` holds the variations.

*Prices on top* (bargain, kicker, gift) are now ways to cast like every other: `rules.ways` gives each way once more with the price, also by escape ("escape+bargained"). Four cards of the six decks have one: Beseech the Mirror, Into the Flood Maw, Orim's Chant, Sowing Mycospawn (searched in the engine's sources). What Beseech finds is cast with its own targets, choices and triggers. Left out there, so that it comes to the hand: a card that asks for a further cost, an X or a mode, and a second search.

*The way of a spell nobody planned:* for nothing if that is offered, else the best we can pay for. The engine lists the printed cost without asking whether it can be paid.

*Still open there:* a lock of an opponent is not taken away before a win (Grafdigger's Cage, by Into the Flood Maw with its gift), and no attack is foreseen in an opponent's main phase (a kicked Orim's Chant). For a spell nobody planned the position decides, not a win it could lead to.

## The search (measured 28 December, landed 29 December)

- **Measured** on 575 recorded positions (RogSi's 12 deals, the slowest hundred decisions of all decks): a certain win in 96, against 76 with the search of 6101239e and 71 with that of 6a1d1638 at ten times its limits. Nothing the search of 6101239e found is lost there. These positions are mostly RogSi: the first version lost 13 proved Hashaton wins that only the deck tests showed (pieces that come into play without being cast; the price a trigger asks). Repaired in the bound and in `_costs`.
- **Time** is the same, measured in pairs on 115 of them: recipes 200 against 203 ms, a whole decision 634 against 633 ms. Plays tried 249,000 against 327,000. The speed gate is still not met.
- **Time as landed**, on 2818 recorded decisions of round 24 (one game in six) against aa942315, processor time: together 201 against 189 s, 99th percentile 1.27 against 1.06 s, longest 6.1 against 5.6 s. The cost is searches that go on where a start of the Breach loop that leads nowhere
  ended them before. The last round, with every payment, is left to searches for a win: with an endless engine it took seven seconds.
- **The four red tests are judged** by the keeper of the laws: the wins are real, the tests asked for too much mana and too small a chance. A fifth case (r24 gf-seen-01:2, row 97) was withdrawn the same way: Breach wins there.
- **Two faults of this search, found by the keeper and by the gate after the rebase, repaired:** (1) the search with one play after the other took only the best payment of each play, and the colour for the second use of a finder was gone (r24:gf-seen-08:1:52); it looks at
  several payments at once now. That is what `in_turn` is for. The later round of the first position also came before its first plays. (2) `_left` held a card in the graveyard for far away though our trigger was about to bring it back, and a sacrificed artifact for work not done (r24:ia-fresh-13:3:35).
- **Rows 62 and 64** of r24:gf-fresh-08:1 have their win again; the cause was that six starts of a loop that lead nowhere ended the search. Their `missing` marks are off.
- **Open: four positions** the tenfold search wins and this one does not: pg-nk RogSi 08 rows 197 and 207, 16 rows 218 and 220 (600 to 4,000 plays). What is left there is independent plays in every order.
- **Open: the list of wins** has not been filled from the tenfold search over the records of round 24; that takes hours of computing.
- **Open: the same class elsewhere** (first n kept, then "nothing found"): WAYS and WORK in `develop`, FUELS and SETUPS in `_prepare`, EACH in `wanted`, WIDTH in `loops`. The record now names recipes whose search ended at its limit (`cut`).
- **`riches.finish`** takes about 2 s in Sisay's slowest decisions, more than all searches together (`_filled` turns the loop one by one).
- **Upkeep price:** the engine took the mana we made (RogSi 09); the forecast repair after it is tested on that recorded game only, not in a new one.
- **Next:** the 12 RogSi deals and Kinnan's 12 on two versions with the standard error. Twelve deals show only big changes.

## The search, second landing (29 December): what the keeper found worse

- **The Diamond in answer** (2 above): it may answer any object of ours if that comes out otherwise than breaking it right afterwards: the position itself is asked, not the kind of spell. The open case is green.
  Its variation `~twin` is red and cannot be won: Badlands takes the place of Underground Sea, so {U}{U} for the Oracle is not there before the Diamond. For the keeper to judge.
- **The Talisman** (3): `_prepare` gives an opponent nothing for a piece that next turn finds and pays for itself. That is the cause of the open case. Besides, `GiveItself` puts the card on the board of
  an opponent, and `their_gift` counts what it can find for them. Weight -0.3, **a first guess like the others**, about what a searching card of theirs counts (0.15 of ours). It was first -1.8, as much as ours: then
  the pilot waited with nothing else to do instead of fetching Necropotence for the next turn, at five or more decisions. 0, -0.3, -0.6 and -1.8 were held against the cases and those decisions, so it is no blind guess.
  Still unpriced: that an opponent with a search is likelier to win before our next turn (`a_turn_of_theirs`), and that a big draw next turn is worth more than a card (a draw never gets `wins_next`).
- **The best end** (5): a search for cards or an engine goes on until six ends in a row are no better. `planner._worth` compares them by value and the answers we can still pay for, as strategy does.
  At r24:ia-seen-11:3:171 the spare land is discarded again (worth 8.0). A search for a win still ends at six.
- **Hashaton's trigger: real.** The engine shows two triggers alike and names the card only when it asks. The mana was made before, and the answer looked at the price alone, so a copy of Leveler was paid for with nothing to win by.
  Now no mana is made until the card is known, and the copy is paid for if the position is better with it. This is in `execute/unplanned.py`. If the engine asks while we hold no mana, it chooses what is tapped.

## Two causes of the slow deals (29 December, evidence/10-slow-deals.md, 3 and 5)

- **What opens our graveyard helps every win**, though it is no piece of the recipe: `_helps` and `_zones` say so, and `_prepare` asks `_helps` too. With it a piece may find the next one and be played again (`_reachable`).
  The quick look at next turn is longer there (`TWICE`, 300 plays against 90). A search nobody planned is weighed with the win it brings next turn (`later`), as a plan is.
  A piece the deck does not want otherwise is fetched only if such a win comes of it: else it stood before Ad Nauseam or a tutor merely by its worth in hand (six decisions of round 24).
- **A piece known to lie on top** is in reach if something we hold draws. Opt is not counted on: after its scry the model does not know the top card.

## Faults of the slow deals: checker, carrying out, prices (29 December)

- **Mana and price are told apart** (10-slow-deals, 1): a payment knows which thing each mana came from (`Tap.gone`, `Tap.partner`); what is left is the price (`Payment.price`). Checker, effects, link and answers all read that.
- **A plan is thought over when an engine comes to stand** (6), or the last piece of a win is held, that was not there when it was made. A plan that wins goes on.
- **A price asked while an object resolves is weighed** (4): "yes" with up to six payments and "no" are each carried out, and the best plan of the turn after it counts. What asks for more each turn counts for less with its age; a draw that waits for opponents counts for what they have done so far. The weights are as they were.
- **Colours before the dig** (7), **cards in exile that the engine offers** (8), **a card its limit of life forbids to use counts as a plain card** (9).
- **Open:** a card in exile is known only once the engine has offered it, so not in the forecast of the spell that puts it there.
