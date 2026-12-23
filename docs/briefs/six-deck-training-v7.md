# Six-deck training (owner's brief, 23 December 2026)

Complete the current training work and expand the environment from four deck pilots to six: Blue Farm (Tymna and
Kraum), Kinnan, Sisay, RogThras, and two new ones: **RogSi** (Rograkh and Silas Renn) and **Hashaton, Scarab's Fist**
with Dack Fayden, Helping Hand as the secret commander and principal win condition. It extends
[mixed-rounds-v6](mixed-rounds-v6.md), whose review questions stay in force.

## 1. Select and pin the new decklists
- Research successful, recent tournament lists and detailed primers.
- RogSi: a proven traditional turbo list built around fast mana, rituals, Ad Nauseam, Underworld Breach and Thassa's Oracle.
- Hashaton: Taiga Watanabe's winning list from the 16th God of Commander tournament is the preferred starting point.
- Sources: metagame.info (The 16th God of Commander, Tokyo, 28 Oct 2026), commanderspellbook.com/combo/1068-1295-6281-8194,
  introtocedh.com/rogsi.
- Verify exact lists, Commander legality, card counts and XMage compatibility. Record source, pilot, tournament, result.
- The existing four decklists do not change.

## 2. Reuse the existing architecture
- No two new monolithic deck-specific heuristic systems. Reuse the card capability catalogue, resource and mana models,
  development planners, win search, committed combo executor, stack and prompt coordinator, interaction controller, tutor
  selection and mulligan systems.
- Missing capabilities become reusable components; check whether they also help the existing four decks.
- Extend the architecture rather than adding conflicting parallel implementations.

## 3. RogSi
- Rograkh's purpose: an immediately accessible zero-mana creature that enables acceleration, sacrifice costs,
  commander-dependent effects and storm.
- Understand and use well, as far as the list holds them: Culling the Weak, Infernal Plunge, Diabolic Intent, Mox Amber,
  Springleaf Drum, Dark Ritual, Cabal Ritual, Ad Nauseam, Necropotence, wheels, Underworld Breach, Lion's Eye Diamond,
  Brain Freeze, Thassa's Oracle, Demonic Consultation, Tainted Pact, Final Fortune, Borne Upon a Wind, and Silas Renn's
  artifact recursion.
- Reuse Blue Farm's Breach, Oracle and tutor capabilities.
- The development planner understands turbo sequencing, turning temporary mana into cards, and large hands into
  immediate wins.
- Ad Nauseam and Necropotence: explicit accounting for life, available mana, timing and what is needed to finish.

## 4. Hashaton
- The primary strategy is centred on Dack Fayden, Helping Hand, not generic Esper reanimation.
- The principal combo as reusable operations: establish Hashaton; Dack in hand; a legal discard outlet; discard Dack with
  mana left for Hashaton's trigger; resolve the token; resolve Dack's trigger; Leveler and Thassa's Oracle onto the
  battlefield; order and resolve the triggers; win through Oracle after Leveler empties the library.
- Track where every essential card is: Dack cannot find Leveler or Oracle once they have left the library.
- Every alternative line in the pinned list, including: Lion's Eye Diamond as outlet and mana; instant-speed discard and
  reanimation; Entomb and Shallow Grave; other reanimation; Oracle with Consultation or Pact; Grand Abolisher and
  opponent-turn protection; winning while a split-second spell is on the stack, where legal.
- Model triggers, priority, control changes and stack order accurately. Recognise windows on opponents' turns.

## 5. Tests before training
- Catalogue each deck's winning lines and essential development cards on its own.
- Individual card tests; resource production; tutor and discard; combo composition; positive winning positions; negative
  positions that resemble wins but cannot legally succeed; interrupted combos; full XMage execution.
- A proven line must end in an actual game win in XMage. A theoretical combo description is not evidence.
- Key cards and principal combos are covered before regular six-deck training begins.

## 6. The training matrix
- 24 four-player games a round: 6 goldfish seen, 6 goldfish unseen, 6 interactive seen, 6 interactive unseen.
- The six decks rotate through the pods. Each deck plays exactly 16 games a round: 8 goldfish, 8 interactive, 8 seen, 8
  unseen. In each six-game category every deck plays four times, once in each starting position.
- Matchups as even as possible, with combinations varied across rounds. Never six-player games.
- The four-deck deterministic replays stay as an independent regression benchmark. A seed with another pod is another game.

## 7. Goldfish
- Every seat, winners included: mulligans, land selection, mana sequencing, card draw, tutor targets, commander use,
  alternative win routes, combo recognition and execution. Generalisable improvements; replay the affected games.
- A separate absolute goldfish benchmark for every deck, so that faster opponents hide neither gains nor regressions.

## 8. Interactive
- For each losing seat: (1) could it have attempted a win sooner? (2) would it have succeeded? (3) could it have prevented
  the winner's win? (4) could it have better protected its own attempt? (5) was development and interaction in balance?
- The threat model recognises all six decks' principal lines, in particular RogSi's explosive mana and Hashaton's wins by
  triggered abilities at instant speed.
- Interaction, development and winning stay separate. Interactive improvements must not degrade goldfish competency.

## 9. Reporting
- Each deck by mode and seed category: wins and percentages; earliest, median and mean winning turn; independently
  identified available wins; conversion; missed winning opportunities; failed executions; missed disruption; self-inflicted
  losses; cards most cast, tutored and activated; frequency of each winning combo.
- Human benchmark banks for all six decks, with difficult goldfish seeds where the overseer cannot find a faster line.

## 10. Autonomy
- Lower-cost agents for games, reviews and independent testing; Opus for architecture, hard investigations and acceptance.
- Preserve verified work, add the decks incrementally, run the regression suite, update docs, commit and push regularly.
- Once both pilots have passed their principal combo execution tests, begin successive 24-game rounds with all six decks.

## Notes on earlier standing orders
- Mulligans: paused by the owner on 23 December; point 7 of this later brief puts them back into goldfish review. The
  pause holds for interactive mulligans until the owner says otherwise.
