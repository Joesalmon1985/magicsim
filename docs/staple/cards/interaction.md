# Interaction advisers (Agent D1)

Counterspells, free interaction, protection and win-window enablers. Code: `commander_lab/agents/staple/categories/interaction.py`; tests: `tests/test_staple_interaction.py`.
Shared mechanics: `stack_importance` (threat grade, Oracle follow-up check, interaction into our win window, counter wars), `counter_war`, `win_window`, `protection_reservations`, `_cca_protects_costs`.

## Force of Will

* Power: Free hard counter (1 life, exile a blue card); stops any spell.
* Play / hold: Hold for an opposing win, tutor or engine, or to counter the counter on our key spell. Never against a harmless card.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Counterspell.cast` (importance from threat grading; victory band only for an imminent win; counter war 9/35), `target` (pitch prompt: the most expendable blue card; live pieces get -40 for non-CCA pilots, CCA pilots rank only), `reserve` (soft protection hold while a live line exists), `mulligan` +1.2.

## Force of Negation

* Power: Noncreature counter, free by exiling a blue card on the opponents' turn.
* Play / hold: Opposing turn only for free; on our turn it is a {1}{U}{U} counter. Pitch never a line piece.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast` vetoes the free mode on our turn; same pitch hook; reservation.

## Fierce Guardianship

* Power: Noncreature counter, free while we control a commander.
* Play / hold: Keep a commander out (Tymna early); hold for the win attempt or an opposing combo spell.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast` vetoes the free mode without a commander on the battlefield; reservation.

## Pact of Negation

* Power: Free counter now; {3}{U}{U} at our next upkeep or we lose.
* Play / hold: Only when we can pay next upkeep (five mana sources, two blue) or it is our winning turn.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `PactOfNegation.economics` gates by `win_window` / mana sources; `ask` answers the upkeep payment from available mana.

## Mana Drain

* Power: UU counter that adds {C} equal to the spell's MV at our next main phase.
* Play / hold: Prefer opponents' expensive spells when our hand can use the mana.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `ManaDrain.economics` adds up to +3 for usable refund, lowers the importance bar by 1.5 for MV 4+.

## Swan Song

* Power: {U} counter for enchantment, instant or sorcery; the controller gets a 2/2 flyer.
* Play / hold: Protect the win turn or stop a tutor; not against creatures.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: scope `ench_inst_sorc` via CCA `counter_applies`; the Bird is a -1 gift and +0.5 bar.

## Flusterstorm

* Power: {U} soft counter for instants and sorceries with storm.
* Play / hold: Only when the controller cannot pay {1} (plus one per spell already on the stack); a tapped-out opponent.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Flusterstorm.economics` compares the controller's open mana with the tax and vetoes when they can pay.

## Mental Misstep

* Power: Counter an MV1 spell for {U/P}.
* Play / hold: Only on MV1 that matters (tutors, engines, early accelerants); never below 10 life.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `MentalMisstep.economics`: MV1 gate, life gate, accelerant-early relief of the importance bar.

## An Offer You Can't Refuse

* Power: {U} noncreature counter; the controller gets two Treasures.
* Play / hold: Only against a real threat: the Treasures are a -2 cost and +1 bar.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Counterspell` with `gift`/`bar` parameters.

## Mindbreak Trap

* Power: Exile any number of spells; free when an opponent has cast three this turn.
* Play / hold: Best against storm or combo chains: score grows with each opposing spell on the stack.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `MindbreakTrap.economics`: +1.5 per extra opposing spell, free mode when the hard cost is unaffordable.

## Commandeer

* Power: Steal a noncreature spell; exile two blue cards or pay {5}{U}{U}.
* Play / hold: A game-deciding spell; pitching two cards must be worth it.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Commandeer.economics` (+1.5 steal bonus at importance 8+, bar +1); pitch `target` hook shared with Force of Will; veto when fewer expendable blue cards than the cost for non-CCA pilots.

## Pyroblast

* Power: {R} counter a blue spell, or destroy a blue permanent.
* Play / hold: Beat opposing Force/Counterspell; destroy a dangerous blue permanent (Rhystic Study, Remora) when the stack is empty.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Blast.cast` (blue scope local check, destroy mode at danger 6+), `target` chooses the mode from the stack.

## Red Elemental Blast

* Power: Same as Pyroblast with the same modes.
* Play / hold: Same.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Blast`, same parameters.

## Misdirection

* Power: Change the target of a single-target spell; exile a blue card instead of paying.
* Play / hold: Removal or a counter aimed at our key piece; the redirect cannot hit our own permanents.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Redirect.cast` (aimed-at-ours check from stack targets or inferred from the counter war), `target` (pitch selection and new target: never our own permanent).

## Deflecting Swat

* Power: Change targets of a spell or ability; free with a commander.
* Play / hold: Same as Misdirection, and abilities too. Needs a commander on the battlefield for the free mode.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Redirect` with `free_commander`; CCA's stack specialist never casts it, so the cast advice carries the whole value (+11, victory 25 on a winning step).

## Silence

* Power: Opponents cannot cast spells this turn. It does not stop abilities or spells already on the stack.
* Play / hold: Before a win attempt when opponents hold cards or open mana; in response to an opposing spell whose follow-up is the threat (Oracle waiting for Consultation); at their upkeep when their board shows a combo turn. Never otherwise.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `Silence.cast` branches (window / response / upkeep); negative when the object is an ability or already wins on resolution; reservation while a live line exists.

## Grand Abolisher

* Power: Opponents cannot cast spells or activate artifact/creature/enchantment abilities on our turn.
* Play / hold: Deploy the turn before the win attempt.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast` 9 with a ready line, 7 with a live line; `threat` returns level imminent 'protected win window' for an opposing Abolisher.

## Ranger-Captain of Eos

* Power: 3/3 that tutors an MV<=1 creature and sacrifices to stop noncreature spells for the turn.
* Play / hold: Cast before a win attempt; sacrifice during it.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast`, `target` (line piece first, then Esper Sentinel/Abolisher-style priority, only MV<=1 creatures), `activate` (sacrifice only inside a win window).

## Teferi's Protection

* Power: Instant: life total fixed, protection from everything, our permanents phase out.
* Play / hold: In response to a board wipe with a real board, to a lethal attack, or to a damage/life-based win; never as value.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast`: wipe detection by regex on the catalogue rules, lethal combat from tapped opposing creatures, life-based threat reasons (victory band).

## Hexing Squelcher

* Power: Our spells cannot be countered; ward, and other creatures have ward.
* Play / hold: Before the win attempt when opponents have open mana and cards.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast` 10 when a line is ready and the opposition has mana and cards, 7 with a live line; `threat` marks an opposing one 'powerful' (restricts counter_our_spells).

## Glacial Chasm

* Power: Land: sacrifice a land on entry, creatures cannot attack, damage to us is prevented, cumulative upkeep of 2 life.
* Play / hold: A fog lock when low on life; never when we need to attack.
* Before / after: counters answer the top opposing object; protection is cast before the attempt, redirects and Teferi's Protection in response.
* Mistakes avoided: countering harmless Game Changers, pitching or paying with live line pieces, casting windows with nobody able to respond.
* Opponent disruption: counter wars (the advisers counter the counter), and Silence/Abolisher gaps (abilities, spells already cast).
* Value over the game: low early (a few mana of tempo), highest at the win turn; reservations hold the best two protection cards while a live line exists and release them when it dies.
* Hooks: `cast` (not reachable today: land plays do not reach the cast hook; see the report).
