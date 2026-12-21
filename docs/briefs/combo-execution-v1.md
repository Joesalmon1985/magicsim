# Combo execution programme (owner's brief, 21 Dec 2026, verbatim)

Continue the modular architecture programme, but make reliable execution of game-winning combos the overriding priority of this training session.
We are still seeing decks assemble genuinely winning positions and fail to win. This must be treated as a fundamental software defect, not an acceptable weakness of a heuristic pilot.

## 1. Suspend unrelated behavioural tuning
Temporarily deprioritise mulligans, general development heuristics, protection and disruption.
Complete the relevant architectural work on shared resource modules, committed execution plans and stack coordination.
Prioritise the outstanding infinite-combo failures, including I-047 through I-051.

## 2. Audit every principal combo
For each of the four decks, identify every practical combination that produces unbounded resources or directly wins.
Break these combinations into reusable operations:

* Generate coloured mana.
* Generate colourless mana.
* Convert mana between colours.
* Repeatedly untap permanents.
* Repeatedly blink creatures.
* Draw cards safely.
* Tutor for missing pieces.
* Recur spells.
* Generate tokens.
* Clear blockers where necessary to execute a winning line.
* Convert resources into lethal damage or another game-winning outcome.

Ensure every applicable card in the pinned decklists is recognised as a potential provider or consumer of these resources.
Do not restrict Kinnan's draw outlets to Thrasios, for example.

## 3. Test resource engines independently
For each engine, construct unit tests and actual XMage scenarios demonstrating:

* Correct identification of prerequisites.
* Correct starting costs.
* Correct net resource generation.
* Correct handling of mana colours and spending restrictions.
* Repeatable execution for a requested finite quantity.
* Preservation of resources required to continue the loop.
* Correct identification of non-functional engines.

Then test that different engines can satisfy the same higher-level resource requirement.

## 4. Build reliable end-to-end combo executors
Once the AI identifies a legal winning sequence, commit to it.
A winning executor must own all relevant decisions until the game is won or the plan is genuinely invalidated.
Ordinary advisers must not interrupt it, spend its reserved mana, change its tutor targets or abandon the objective.
The executor should not perform a full strategic reassessment after every mana activation, trigger or individual priority decision.
Use the stack coordinator to execute expected prompts and resolve planned operations.

## 5. Remove inappropriate execution limits
Audit every iteration cap, planning timeout, interaction limit and early termination condition.
Distinguish legitimate engine safety limits from arbitrary restrictions that prevent the AI completing otherwise legal winning sequences.
An infinite mana engine must produce enough mana to execute the complete win.
A draw-the-deck operation must not be considered complete when substantial numbers of cards remain in the library.
An executor must not stop generating resources simply because it reaches a historical, arbitrary interaction limit.
Retain genuine safeguards against non-progressing loops and engine failures.

## 6. Optimise stack handling
Investigate safe server-side priority skipping and other legitimate improvements to stack processing.
Expected triggers and priority passes must not result in expensive strategic planning.
Preserve all necessary decision windows, including optional triggers, mana abilities and instant-speed combo steps.
Measure actual wall-clock execution time as well as in-game winning turns.

## 7. Require an independent exact-position win audit
For every previously observed board where a legal win was available:

* Reconstruct the actual position.
* Establish the legal winning sequence independently of the pilot's current model.
* Run the improved AI from that position.
* Require it to complete the win.
* Preserve the scenario as a permanent regression test.

Include the positions exposed during my human benchmark games.
A pilot passing its own internal win check is not sufficient evidence.

## 8. Test robustness
Vary the constructed scenarios:

* Mana availability and colours.
* Tapped and untapped permanents.
* Alternative resource engines.
* Available draw outlets.
* Opponent life totals.
* Number and types of blockers.
* Cards in different zones.
* Relevant passive effects and taxes.

Include negative scenarios where an apparent infinite combo cannot actually produce a game win.
Avoid implementing narrow scripts that work only on the original test board.

## 9. Return to the 24-game goldfish benchmark
Only after the principal combo executors pass their scenario tests, replay the same 24 round-nine goldfish games.
Investigate every instance in which a deck reaches a winning board but fails to win.
Fix those failures and repeat.
Then run a new 24-game goldfish round with 12 seen and 12 genuinely unseen seeds to establish whether the executors generalise.

## 10. Acceptance criteria
For every principal winning route:

* Demonstrate successful execution in XMage.
* Demonstrate successful execution under varied conditions.
* Demonstrate that strategic advisers do not interrupt committed plans.
* Demonstrate that resource modules are reusable.
* Demonstrate that loops terminate correctly.
* Preserve all previously working routes.

Our target is effectively 100% conversion of independently verified, legally winning positions in goldfish mode, subject to genuine engine limitations.
Report recognition failures separately from execution failures and engine failures.
Do not resume general development training until the principal combo execution systems meet this standard.
Use Opus to oversee architectural consistency and acceptance, with lower-cost agents handling routine tests and simulation runs.
Commit and push regularly.

## I-047 (alongside the infinite-combo execution work)
Expose XMage's native server-side priority skipping functionality through the bridge, including the relevant F-key actions.
Do not merely automate repeated priority passes on the client side. The objective is to eliminate unnecessary server callbacks, state serialisation and decision requests.
Integrate skip selection with the stack coordinator and committed execution plans.
The pilot should automatically skip to the next meaningful decision point, while preserving every priority window required by its current plan.
In goldfish mode, aggressively skip unnecessary opponent turns and routine stack resolutions, but preserve opportunities for instant-speed tutors, commander abilities, resource generation and combo execution.
In interactive mode, never skip a priority window where meaningful protection or disruption may be required.
Test:

* Large stacks containing identical triggers.
* Infinite mana loops.
* Large token armies.
* End-step Sisay and Thrasios activations.
* Instant-speed tutors.
* Combo lines requiring responses to the pilot's own spells or abilities.

Benchmark the number of callbacks, planning calls, total execution time and game outcomes before and after the changes.
Verify deterministic behaviour and preserve all regression-tested winning lines.
Do not accept an optimisation that makes games faster by causing pilots to miss winning opportunities.
