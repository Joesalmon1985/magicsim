# Brief: Competitive Commander Agent v1 (CCA-001)

The owner's brief for the next development cycle, kept verbatim (received 13 December 2026). The Generalist
Combat Agent as pushed at the end of the previous cycle is frozen as the reference competitor **GCA-001**.

---

Magicsim — Competitive Commander Agent v1

1. Project context
Continue development of: https://github.com/Joesalmon1985/magicsim
Review the latest repository state before beginning.
The project already has:
- XMage as the authoritative Magic rules engine.
- An entirely LLM-free Generalist Combat Agent.
- 19 specialist heuristic agents.
- A deterministic weighted decision arbiter.
- A machine-readable card classification catalogue.
- Deck-specific strategy profiles.
- Structured decision recording.
- Automated headless simulations.
- Configurable heuristic genomes for future evolutionary optimisation.
- Four Bracket 2 benchmark decks.

We have demonstrated that four independent heuristic players can complete a genuine Commander game with a legitimate winner.
The next objective is to extend this architecture to support competitive Commander (cEDH).

2. Primary objectives
Develop four competent cEDH pilots using entirely local, programmatic decision-making. These pilots must:
1. Understand their respective deck strategies.
2. Identify, assemble and execute their principal winning combinations.
3. Recognise and disrupt opposing win attempts.
4. Manage tutors, mana, protection and interaction intelligently.
5. Complete genuine four-player cEDH games.
6. Play against the existing Bracket 2 preconstructed decks.
7. Produce detailed, explainable decision records.

No LLM inference, neural networks, external decision APIs or random strategic fallbacks are permitted during gameplay.
Claude may research, implement and improve the agents during development, but the finished agents must operate entirely independently of Claude.

3. Selected cEDH benchmark decks
Create a permanent benchmark called `cedh-pod-v1`.
Use the following four tournament-winning decklists. These were selected from leading archetypes by tournament wins over the preceding 90 days.

Blue Farm — Tymna the Weaver / Kraum, Ludevic's Opus
Tournament: Brainstorm Tacoma cEDH Open $10K. Pilot: Isaiah Wright. Result: First place, 108 players, 21 November 2026.
Tournament source: https://topdecksociety.com/tournaments/brainstorm-tacomas-cedh-open-10k
Strategy primer: https://mtgcommand.app/primer/cedh/kraum-ludevic-s-opus-tymna-the-weaver/
Primary strategic themes: midrange resource development; Tymna and Kraum card advantage; Thassa's Oracle combinations; Underworld Breach combinations; efficient tutors; protected win attempts; stack interaction.

Kinnan, Bonder Prodigy
Tournament: Bonfire Presents The Feast. Pilot: Jesse Musick. Result: First place, 71 players, 21 November 2026.
Tournament decklist: https://www.edhtop16.com/tournament/bonfire-presents-the-feast/decklist/QKH3EZmEmjXlhAgdLnlj1OWhc4g2
Strategy primer: https://mtgcommand.app/primer/cedh/kinnan-bonder-prodigy/
Primary strategic themes: mana multiplication; fast mana development; Basalt Monolith combinations; Hullbreaker Horror combinations; creature tutors; repeatable mana generation; converting mana into a legitimate winning outcome.

Sisay, Weatherlight Captain
Tournament: Chimera Gaming $1K. Pilot: Joseph Hynes. Result: First place, 45 players, 22 November 2026.
Tournament decklist: https://yestcg.com/decks/mtg/cedh/event/94354?d=916165
Strategy primer: https://mtgcommand.app/primer/cedh/sisay-weatherlight-captain/
Primary strategic themes: legendary permanent tutor chains; five-colour mana management; commander power manipulation; mana-producing creatures; untap and blink combinations; multi-stage combination assembly; legendary protection and disruption.

RogThras — Rograkh, Son of Rohgahh / Thrasios, Triton Hero
Tournament: Mulligan Championship Series. Pilot: Phelan Reedy. Result: First place, 74 players, 1 November 2026.
Tournament source: https://yestcg.com/decks/mtg/cedh/event/93331
Strategy primer: https://mtgcommand.app/primer/cedh/rograkh-son-of-rohgahh-thrasios-triton-hero/
Primary strategic themes: explosive early resource development; commander-dependent effects; creature-based mana engines; repeatable untap combinations; instant-speed gameplay; Thrasios as a mana outlet; Finale of Devastation and other finishers.

4. Decklist verification
Verify all tournament details and retrieve the exact submitted decklists. Do not use generic EDHREC average lists or substitute unrelated contemporary lists.
For every deck: record tournament, pilot, date, placement and source; preserve the exact original 100-card list; validate Commander legality; validate commander and partner designations; verify all cards are implemented in the pinned XMage version; verify current banned-list compliance; calculate mana curves, card types, colour requirements and mana production.
If a deck cannot be retrieved or a card is unsupported, investigate the problem and document it. If necessary, update XMage carefully, preserving the existing bridge functionality and regression tests. Do not silently substitute cards.
Store the pinned benchmark lists under `decks/benchmark/cedh-pod-v1/`. The existing Bracket 2 lists must remain unchanged.

5. Research programme
Research each deck thoroughly using: tournament decklists; published primers; Commander Spellbook (https://commanderspellbook.com/); official Oracle card text; established cEDH strategy resources; tournament gameplay and strategic analysis where available.
Identify every principal win condition and meaningful supporting combination actually present in each selected decklist. Do not assume that a combination exists merely because it is commonly associated with that commander.
Produce an original strategy document for every deck. For each deck, establish: ideal opening hands; mulligan priorities; early-game sequencing; commander deployment; resource development; tutor priorities; primary and secondary win conditions; required combination pieces; protection requirements; relevant opposing threats; recovery plans; common strategic mistakes.
Translate these findings into executable strategic rules. Natural-language documentation alone does not constitute implementation.

6. Preserve and extend the existing architecture
Do not replace the Generalist Combat Agent with four unrelated implementations. The intended architecture is:
XMage → player-visible observation → legal decision specification → shared specialist agents → card advisers → strategic planner → decision arbiter → XMage.
Maintain the existing player abstraction so that all agents can compete against one another. Preserve existing Bracket 2 functionality. Where practical, new specialist capabilities should also be usable by the Bracket 2 agents.
The original Generalist Combat Agent should remain available as a frozen reference competitor, identified as GCA-001. The new competitive agent should initially be identified as CCA-001.

7. Individual card advisers
Implement a reusable card adviser framework. Every unique card across the four cEDH decks must be assigned a strategic adviser. An adviser may be: a reusable generic adviser; a reusable adviser with card-specific parameters; a bespoke adviser for a particularly complex card; a combination adviser shared by several interacting cards. Avoid unnecessary duplication.
Each adviser should understand, where relevant: whether the card should be cast; whether it should be retained in hand; when it should be activated; which legal targets should be chosen; which costs should be paid; which alternative costs should be used; which cards should be discarded or exiled; whether it is required for a current strategic plan; how it interacts with other cards; whether it should be protected; whether it should be sacrificed or otherwise expended; whether it is useful in the current game state.
An adviser must be able to recommend against using its card, even when that card is playable. For example, Thassa's Oracle should not ordinarily be cast simply because two blue mana is available.
Every adviser should return structured recommendations, including: proposed legal action; strategic score; reason; relevant features; adviser identifier; associated strategic plan, if applicable; resource commitments or reservations.
Provide a coverage report showing every card and its associated adviser.

8. New shared specialist agents
Implement the following additional specialists, reusing existing functionality where appropriate.
- Strategic win-condition planner: identify the available routes to victory; evaluate each route based on missing cards, required mana, required zones, available tutors, required permanents, timing requirements, opposing interaction, probability of successful execution, resource expenditure, alternative routes; select a persistent strategic objective.
- Combination assembly agent: track which pieces of each combination are available; identify missing components; recommend actions that move the player towards an executable winning line.
- Combination execution agent: execute known winning combinations through sequences of genuine engine decisions; maintain progress between priority windows; revalidate each subsequent step after opposing interaction; abort or revise a plan if its prerequisites cease to be satisfied.
- Combination interruption agent: identify dangerous opposing combinations from public information; recognise which component or ability must be disrupted; avoid wasting interaction on irrelevant components when more effective interruption is available.
- Tutor agent: choose tutor targets according to strategic need, not simply mana value. Priorities: immediate victory; missing combination pieces; protection; mana development; card advantage; threat removal; recovery. Support conditional tutors, creature tutors, legendary tutors and graveyard-based searches.
- Exact mana planning agent: replace colourless affordability approximations where strategic decisions depend on exact costs. Account for individual coloured mana requirements, colourless mana, generic mana, restricted mana, hybrid mana, alternative costs, cost reductions, commander tax, Treasures, mana-producing creatures, summoning sickness, mana already reserved for subsequent actions. Support planning across multiple sequential actions. Do not treat unlimited colourless mana as unlimited coloured mana.
- Fast mana agent: evaluate when to use rituals, Moxen, Lotus Petal, Treasures, temporary mana effects, sacrificial mana sources, Lion's Eye Diamond. Consider the entire intended sequence before expending temporary resources.
- Resource reservation agent: prevent unrelated specialists from consuming resources required for an active strategic plan. Reserve mana, combination pieces, protection spells, discard and exile resources, graveyard cards, untapped permanents. Release reservations when a plan is abandoned.
- Stack interaction agent: evaluate spells and abilities currently on the stack. Distinguish immediate win attempts, combination assembly, protection, resource development, removal, disruption. Counter the most strategically important spell or ability when justified.
- Counter-war agent: evaluate when to protect a spell or ability, accounting for available counterspells, alternative costs, remaining mana, expendable cards, multiple opposing players, the consequences of losing the counter war.
- Win-window assessment agent: identify opportunities to attempt victory based on legally observable information: opponents' untapped mana, visible protection effects, hand sizes, previously revealed information, known restrictions on casting, whether opponents recently expended interaction. Never inspect hidden hands or future draws.
- Stax assessment agent: recognise effects that restrict casting spells, activated abilities, mana production, tutors, graveyard usage, card draw, untapping, combination execution. Determine whether a restriction helps or harms the current strategic plan.
- Graveyard economy agent: manage graveyard resources, recursion, escape costs and cards that should be retained for future combinations.
- Life economy agent: treat life as a strategic resource. Evaluate life expenditure for Ad Nauseam, Necropotence, alternate casting costs, fetch lands and shock lands, other resource-generation effects. Avoid suicidal life expenditure.
- Draw engine agent: identify and exploit recurring card advantage. Account for the strategic costs of paying taxes, triggering opposing draw engines and consuming available mana.
- Copy, blink and untap agent: identify valuable targets for these effects. Recognise when they enable repeatable mana production or combination execution.
- Loop execution agent: execute productive repeatable combinations using bounded, verified sequences. Recognise the difference between an accidental decision loop and a deliberate, productive combination.
- Recovery agent: when an intended victory is disrupted, reassess the remaining resources, identify alternative combinations, preserve strategically important cards, rebuild resource engines, abandon obsolete reservations.

9. Persistent strategic plans
The existing Generalist Combat Agent primarily evaluates individual actions. For cEDH this is insufficient. Implement persistent multi-action strategic plans. Each plan should contain: plan identifier; intended winning outcome; required cards; required card zones; exact resource requirements; preconditions; ordered actions or conditional branches; interaction checkpoints; reserved resources; current execution stage; completion criteria; failure conditions; recovery options.
The planner should be able to distinguish: a win available immediately; a win available after tutoring; a win requiring further resource development; a win blocked by an opposing permanent; a win that is currently too risky to attempt.
The arbiter must not blindly prioritise short-term value over an executable winning sequence. All actions remain subject to XMage's legality checks.

10. Deck-specific advisers and capabilities
Blue Farm: implement dedicated advisers for the cards and combinations actually present in the pinned decklist, including where applicable: Tymna the Weaver; Kraum, Ludevic's Opus; Thassa's Oracle; Demonic Consultation; Tainted Pact; Underworld Breach; Lion's Eye Diamond; Brain Freeze; Ad Nauseam; Necropotence; Intuition; Silence; Grand Abolisher; relevant tutors and counterspells. Tymna's attack strategy should prioritise safe attacks against distinct opponents to generate card advantage. Thassa's Oracle combinations must correctly manage the Oracle trigger, library depletion and priority. Underworld Breach combinations must correctly manage mana, storm, graveyard resources and escape costs. Implement and verify protected winning lines as well as unprotected lines.
Kinnan: implement dedicated advisers for Kinnan's mana multiplication; Basalt Monolith; Hullbreaker Horror; relevant mana-producing permanents; creature tutors; Kinnan's activated ability; relevant mana outlets; Seedborn Muse, if present. The agent must recognise repeatable positive-mana sequences. It must understand how to convert generated mana into an actual win. Generating a large amount of mana alone is not successful combination execution.
RogThras: implement dedicated advisers for Rograkh; Thrasios; Gaea's Cradle; Earthcraft; Cryptolith Rite; Enduring Vitality; Valley Floodcaller; Training Grounds; Biomancer's Familiar; Finale of Devastation; other relevant engines actually present in the list. Reuse Kinnan's mana-planning and loop-execution capabilities. Account for creature-based mana production, untap sequences, cost reduction and instant-speed opportunities. Thrasios should be used both as a resource-development tool and as a combination outlet.
Sisay: implement dedicated advisers for Sisay's power and activated ability; legendary colour representation; five-colour mana generation; legendary tutor chains; Derevi; Emiel; Bloom Tender; Ioreth; Marvin; Selvala; relevant legendary protection and disruption; actual winning outlets in the selected list. Implement a bounded strategic search capable of identifying viable legendary tutor chains. Account for changing Sisay power and mana availability after every step. Do not simply tutor for the highest-mana-value legendary permanent.

11. Combo Laboratory
Before attempting full competitive games, create an automated Combo Laboratory. Every principal winning combination must have repeatable scripted test scenarios. For each combination, test:
1. All necessary pieces already available.
2. One missing piece and an available tutor.
3. Insufficient mana.
4. Incorrect coloured mana.
5. Opposing interaction.
6. Available protection.
7. Relevant opposing stax effects.
8. A disrupted combination requiring recovery.
9. Successful execution leading to a legitimate win.
Where possible, execute these scenarios on the real XMage engine rather than relying exclusively on mocked game states. Test that the agent does not attempt combinations when their actual prerequisites are missing.
Produce a combination coverage matrix showing which lines are: documented; implemented; unit-tested; engine-tested; successfully executed; successfully protected; successfully interrupted.

12. Infinite combinations and loop safeguards
The current Generalist agent contains activation caps and loop guards. These may obstruct legitimate cEDH combinations. Do not disable safeguards globally. Instead, implement explicitly recognised productive loops with: verified prerequisites; a known resource gain or state change; a defined execution objective; a maximum iteration count; interruption checkpoints; a termination condition.
For example, if a combination requires 30 additional mana to execute its winning outlet, generate the necessary mana rather than arbitrarily repeating the loop thousands of times.
All generated mana, spells, abilities and triggers must be processed through the actual rules engine. Do not inject resources, skip mandatory interactions or artificially modify game state. If a rules-compliant shortcut facility is available, investigate whether it can be used safely.

13. Upgrade the existing generalist infrastructure
Address limitations identified during the Bracket 2 benchmark. In particular: commanders being cast too late; failure to reserve mana for commander deployment; colourless affordability approximations; excessively defensive combat; poor multi-action sequencing; incomplete understanding of optional costs; incomplete modal spell evaluation; generic treatment of planeswalkers; inadequate X-spell evaluation; card catalogue classifications that are documented but not consumed by the decision system.
Where changes would materially alter GCA-001, create an improved version rather than modifying the frozen reference agent.

14. Experiment A — isolated deck competency
Develop and verify each competitive pilot independently. Suggested implementation order: 1. Kinnan. 2. Blue Farm. 3. RogThras. 4. Sisay.
Use the Combo Laboratory to establish that each pilot can execute its principal winning lines. Also run solo goldfish tests against inert test opponents where supported.
Record: earliest available winning turn; actual winning turn; missed winning opportunities; tutor decisions; mana sequencing; mulligans; combination failures; unsupported decisions.
Do not use goldfish success as evidence of multiplayer competence.

15. Experiment B — cEDH versus cEDH
Create `configs/cedh-pod-v1.toml`. Seats: Blue Farm, Kinnan, Sisay, RogThras — each a competitive heuristic agent.
Run the first genuine four-player cEDH game. Inspect every important strategic decision. Identify: missed combination opportunities; premature combination attempts; poor mulligans; incorrect tutor targets; wasted interaction; counter-war mistakes; incorrect resource reservation; failure to recognise opposing win attempts; engine limitations; stalled games.
Fix general strategic defects and rerun the experiment. Continue until a legitimate winner is produced, or a documented technical blocker prevents completion.
Once all four agents have demonstrated their principal winning lines, run a balanced 20-game diagnostic benchmark.

16. Experiment C — Bracket 2 reference benchmark
Rerun the existing benchmark (Pantlaza, Lathril, Wilhelt, Éowyn) using the frozen GCA-001 reference agent. This establishes the current baseline for game completion, turn count, combat damage, resource development, runtime, decision latency. Run 20 games with balanced seating. Do not change the original decklists or retrospectively alter the reference strategy.

17. Experiment D — one cEDH deck versus three precons
For each of the four competitive decks, test it against every possible selection of three of the four existing Bracket 2 decks: 16 distinct pod configurations. Run four games per configuration initially, rotating seating positions. Total: 64 games.
Measure: competitive deck win rate; winning turn; method of victory; whether the precons meaningfully disrupt the cEDH strategy; whether the cEDH agent fails to exploit available winning opportunities; whether the cEDH agent loses through its own strategic mistakes.
We expect strong cEDH pilots to outperform the precons substantially, but do not manufacture or assume these results.

18. Experiment E — two cEDH decks versus two precons
Test every pair of competitive decks against every pair of Bracket 2 decks: six cEDH pairs × six precon pairs = 36 configurations. Four games per configuration, rotating seating. Total: 144 games.
Investigate: whether competitive agents recognise each other as the primary threats; whether they waste interaction on comparatively harmless precon cards; whether the precons benefit from competitive players disrupting each other; whether competitive agents successfully navigate counter wars; whether longer games favour particular decks.

19. Experiment F — three cEDH decks versus one precon
Every selection of three competitive decks against each of the four precons: 16 configurations, four games each. Total: 64 games.
Measure whether a precon can occasionally exploit the competitive players' mutual disruption and resource expenditure. This is also a test of threat assessment and multiplayer strategic behaviour.

20. Experiment G — isolate agent quality from deck power
Deck strength and pilot competence are different variables. Where compatible, evaluate: native XMage AI piloting the cEDH decks; Generalist Combat Agent piloting the cEDH decks; Competitive Commander Agent piloting the cEDH decks; Generalist Combat Agent piloting the precons; Competitive Commander Agent piloting the precons.
Use the same deck configurations and balanced seating wherever possible. Run specialist ablation tests, disabling one important specialist at a time. Investigate how much performance comes from: individual card advisers; combination planning; exact mana planning; tutor selection; stack interaction; threat assessment; resource reservation.
The objective is to establish that improved strategic intelligence, rather than merely stronger decklists, produces better results.

21. Experiment scheduling
Do not immediately launch the entire benchmark programme. Proceed in stages:
1. Unit tests and Combo Laboratory.
2. One completed cEDH game.
3. One completed mixed-power game.
4. Small diagnostic batches.
5. The full benchmark matrix.
The main benchmark matrix contains 312 games: 20 cEDH-only games; 20 precon-only games; 64 games with one cEDH deck; 144 games with two cEDH decks; 64 games with three cEDH decks.
Additional competency, comparison and ablation experiments are separate.
Respect available CPU, memory and disk resources. Provide configurable concurrency and checkpointed batch execution.
If the complete programme cannot reasonably finish within the development cycle, prioritise completing the smaller diagnostic experiments, commit the full experiment runner and report exactly which games remain outstanding. Do not fabricate completion.

22. Reporting
Produce detailed reports for every experiment. Include:
Game outcomes: games attempted; games completed; failed and incomplete games; winners; elimination order; winning mechanisms; winning turns and rounds; win rates by commander; win rates by agent; win rates by seat; win rates by pod composition; confidence intervals.
Strategic performance: mulligans; commander casting turn; first combination opportunity; first combination attempt; successful combinations; failed combinations; missed winning opportunities; tutors cast and targets selected; mana generated and spent; temporary mana wasted; protection spells used; opposing win attempts disrupted; counter wars won and lost; recovery following disruption; cards deliberately retained for strategic reasons.
Technical performance: runtime; decision latency; memory consumption; unsupported cards; unsupported decision types; invalid decisions; conservative fallbacks; loop interventions; engine failures; hidden-information audit results; LLM requests: zero.
Distinguish verified measurements from estimates and unavailable telemetry. Produce full timelines for representative games, with particular emphasis on the winning sequences and critical strategic decisions.

23. Evolutionary optimisation compatibility
Preserve the existing configurable genome architecture. Make the new strategic weights and thresholds evolvable, including: mulligan aggressiveness; combination risk tolerance; protection requirements; tutor priorities; resource reservation; interaction thresholds; threat assessment; mana development; recovery behaviour.
Do not allow evolutionary optimisation to mutate legality enforcement, hidden-information boundaries or engine integrity. Version and freeze successful baseline agents.
The future objective is an Axelrod-style tournament where different entirely local strategies compete and improve through experimentation. Do not implement neural network training during this development cycle.

24. Development organisation
Use subagents where appropriate. Suggested workstreams:
- Lead agent: architecture, integration and verification.
- Agent A: card catalogue and reusable card advisers.
- Agent B: mana planning, combination execution and loops.
- Agent C: Blue Farm.
- Agent D: Kinnan and shared mana engines.
- Agent E: RogThras.
- Agent F: Sisay and legendary tutor chains.
- Agent G: Combo Laboratory and competency testing.
- Agent H: benchmark execution, reporting and strategic analysis.
Assign clear file ownership. Avoid multiple agents independently implementing equivalent shared functionality. Integrate and test continuously.

25. Acceptance criteria
The development cycle should demonstrate: four validated tournament-winning cEDH decklists; complete card classification coverage; every card assigned a strategic adviser; principal winning combinations implemented for every deck; engine-verified legitimate winning sequences for every deck; persistent strategic planning; exact mana planning; intelligent tutoring; opposing combination disruption; successful four-player cEDH gameplay; successful mixed cEDH/precon gameplay; structured decision records; zero runtime LLM requests; zero detected hidden-information violations; no random strategic fallbacks; reusable specialist architecture; preservation of the existing Bracket 2 benchmark; automated tests and documented results.
Target a game completion rate above 95%, and investigate any systematic failure to complete games.
Do not claim that the agents are competent cEDH players merely because they complete games. Strategic competence must be demonstrated through combination execution, interruption, recovery and comparative performance.

26. Final deliverables
Commit and push all completed work to https://github.com/Joesalmon1985/magicsim. Provide:
1. Final branch and commit hash.
2. Exact tournament decklists and sources.
3. Updated architecture documentation.
4. Card adviser coverage report.
5. Combination catalogue.
6. Per-deck strategic implementation guides.
7. Combo Laboratory results.
8. Automated test results.
9. cEDH-only game results.
10. Mixed-power game results.
11. Agent-quality comparison results.
12. Representative full game timelines.
13. Known strategic weaknesses.
14. Known engine and scalability limitations.
15. Exact commands required to reproduce every experiment.
16. A prioritised plan for the next development cycle.

Do not stop after producing research or an implementation plan. Implement, test, execute genuine games, analyse the results and push the completed work.
The immediate objective is to demonstrate four independent, entirely LLM-free cEDH players that understand and execute their decks' actual winning strategies, compete against each other and demonstrate their effectiveness against the existing Bracket 2 agents.
