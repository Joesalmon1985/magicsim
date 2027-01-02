# Brief of 2 January 2027: a general pilot from scratch (12 hours, 08:41 to 20:41)

In force from now; the specialist parity programme rests at 7a8f2307. Condensed from the owner's text.

1. **Native simulation.** Future states come from XMage's own engine, as MAD does it, at MAD's efficiency or better. XMage says what is legal and what follows; the pilot finds and judges what is worth doing. Simulations never touch the live game and never show hidden information.
2. **Two card pools.** Its own whole deck, and the probable pools of the opponents (commander, revealed cards, archetype). Combinations, loops, synergies, engines, other ways to win, what they need, how they are broken. Relations between mechanics, not only between names.
3. **A persistent strategic plan**, abstract, outliving actions and turns: aims, dependencies, resources, threats, other routes, reasons to change. Strategy says what; tactics says how. Reviewed regularly.
4. **Competing aims weighed**: win now, prepare, stop a win, break an engine, mana and cards, board, protection, flexibility; by what they add to winning, chance, time, cost, risk. Resources count for what they enable. Structured records for later training; no networks yet.
5. **Multiplayer** from the start: each opponent's aim, power to win, power to answer; neither all-knowing nor passive opponents.
6. **Faults sorted**: rules, interface, execution (software defects) against search and judgement. Failures become tests. No deck-specific workarounds.
7. **Tests**: the six cEDH decks first, matched against the specialists; MAD also at its highest skill under comparable budgets; frozen benchmarks; B2 to B5 now and then; held-out deals.
   Measures: wins, speed, winning chances seen and carried out, interaction, reliability, throughput, decision time, search efficiency, unfamiliar decks.
8. **Engineering**: simple, correct, modular, fast. Remove what has a validated replacement. Do not play to the tests.
9. **Conduct**: twelve hours alone, few tokens, a good share of it on games. Commit often. At the end: architecture and why, what was kept or replaced, comparisons, weaknesses, evidence, next priorities. No claim that was not shown.

## Refinements from the interim review (2 Jan 2027, same session, nothing restarts)

1. State equivalence and loop acceleration must keep native simulation correct: positions that differ in substance are never equal because their resource counts are.
2. Opponents must not simply pass in simulations: plausible opposition, disruption and threats over several turns, efficiently. Their card pools are inferred from what may be known, not read from exact hidden decklists.
3. Strategic planning beyond the nearest combination: compare disruption, development, combat, protection and other routes to victory.
4. Real synergy understanding, not single-card categories and static values; tactical knowledge makes the search cleverer and cheaper.
5. Compare early: a first benchmark of E against D, the six specialists and MAD before much more development, at comparable computing budgets, not equal difficulty settings.
6. Execution failures keep becoming general regression tests; strategic weaknesses are not answered with piles of scoring adjustments and special cases.
7. Explicit, lasting tactical plans over several turns: a structured sequence of intended actions with assumptions, dependencies and conditional alternatives, used, checked and revised as the game goes on; a configurable horizon; earlier planning and simulation reused. Need not be complete this session, but the architecture must carry it without another redesign.

## Empirical validation (2 January, about 15:05, same session)

The emphasis moves to measurement. Condensed:

1. Freeze E; benchmark it against the strongest D, the six specialists and MAD at its highest setting, on matched deals (same lists, opponents, seats,
   deals, seeds, settings), at comparable computing budgets. Measure strength, win speed, reliability, throughput, decision time, search efficiency.
   The six cEDH decks for at least the first two rounds; B2-B5 from time to time after that.
2. Review wins as well as losses and sort the causes: rules simulation, interface and execution, tactical knowledge, search, strategic evaluation,
   opponent model, computing limits. Keep simulated wins, predicted but unconfirmed wins and failed executions apart.
3. Cycle: benchmark, root cause, general improvement, regression test, benchmark again. Better decisions of specialists or MAD become test cases.
   Test the components (multi-turn plan, synergy, opponent model, strategic evaluation) one by one. Keep held-out deals.
4. Principles unchanged: native simulation, general card understanding, opponents by probability, explicit conditional plans, competing objectives,
   reliable execution, structured decision data. Simple and reusable over card or deck exceptions and piled-up scores; remove what does not earn its place.
5. Go on by itself for the rest of the session, commit and publish results regularly, and keep "built" apart from "shown to help".

## Who plays whom (ruling of 2 January 2027, about 17:00)

- For now only the six specialists, E, D and XMage's own AI at its highest setting (`mad:10`) play, with the six cEDH decks.
- The wider B2–B5 pool starts only once E beats both the specialists and XMage's AI. Then only E and XMage's own AI play there.
