# Project specification: Commander AI Laboratory, MVP 1

This is the owner's brief, kept as the requirements source. It was received on 12 Dec 2026.
Decisions made since then are recorded in [ARCHITECTURE.md](ARCHITECTURE.md). Where the two differ, ARCHITECTURE.md is current.

## 1. Project objective

Build an AI-powered Magic: The Gathering Commander (EDH) platform for simulation, gameplay and deck testing.

The long-term goal is a highly competent, specialised neural network. It should play four-player Commander across a wide range of decks without ongoing LLM inference or token spend.

The programme has five stages:

1. A human plays against three LLM-controlled Commander opponents.
2. Automated four-player LLM games generate high-quality training data.
3. Supervised learning trains a specialised neural network to imitate competent play.
4. Reinforcement learning and self-play improve the network beyond its initial training.
5. High-volume, fully local Commander deck testing and optimisation.

For now, deliver a fully working MVP for Stage 1, a basic version of Stage 2, and the foundations the later stages need.

## 2. Repository

- The repository was a placeholder in the brief. The owner later named https://github.com/Joesalmon1985/magicsim.
- Commit and push all project-specific development, documentation, configuration templates and tests to it.
- Use Git throughout, with meaningful commits at each completed milestone.
- Respect upstream licences and attribution requirements.
- Do not needlessly copy large upstream repositories, card databases or generated binaries into the repo.
- Pin upstream dependencies to identifiable versions or commits.

## 3. Existing projects

Do not build a Magic rules engine from scratch. Investigate:

- XMage: https://github.com/magefree/mage
- Mage-bench: https://github.com/GregorStocks/mage-bench, with results and docs at https://mage-bench.com/
- Forge: https://github.com/Card-Forge/forge
- Forge MCP Server: https://github.com/olaservo/forge-mcp-server
- Anvil: https://github.com/Tyrathalis/anvil
- Commander AI Lab: https://github.com/KoalaTrapLord/commander-ai-lab

The preferred approach is XMage as the rules engine and Mage-bench as the base for LLM-controlled play. Investigate the real implementations before committing to that. Establish:

- Whether a human on the standard XMage graphical client can play in a game alongside three Mage-bench-controlled agents.
- Whether independent LLM-controlled players can hold seats in the same Commander game.
- Whether Mage-bench exposes enough structured game state and legal actions for future neural network training.
- Whether existing game recording and replay can be reused.
- Whether the engine can later support high-throughput local simulation.
- Whether Forge is a materially easier way to meet the immediate requirements.

Prefer the simplest reliable architecture. Do not integrate more than one rules engine without a compelling reason. Document the architectural decision and its evidence.

## 4. Non-negotiable principles

The rules engine is authoritative.

The LLM must never decide whether an action is legal. It must never resolve card effects, calculate damage, keep game state or implement Magic rules. The AI receives observations and legal decisions from the engine and returns its chosen actions.

The engine handles all of the following:

- card interactions
- priority and the stack
- triggered and activated abilities
- replacement effects
- continuous effects
- state-based actions
- combat
- targeting
- mana payments
- Commander rules
- multiplayer interactions
- game termination

Avoid reimplementing functionality that already exists.

Every AI player works only with the information legally available to its seat. It must never see opponents' hidden hands, libraries, private reasoning, future draws or random number generator state.

## 5. Claude subscription integration

Use the owner's existing Claude subscription allowance instead of separate API charges, where that is legitimately supported.

Investigate the current official Anthropic documentation and supported authentication for:

- Claude Code
- non-interactive Claude Code execution
- Claude Agent SDK
- MCP integration
- persistent and independent agent sessions
- model selection
- subscription usage limits
- permitted automated use

Implement a Claude-backed player provider using an officially supported approach.

- Do not extract credentials, reverse-engineer private endpoints, circumvent usage limits or rely on undocumented authentication.
- If subscription inference cannot legitimately support the workflow, say so clearly. Then implement a configurable alternative that never incurs charges automatically.

The application should:

- default to a cost-effective model, preferably Haiku where supported
- let the model be changed through configuration
- support an independent session for each opponent
- reuse session context where that helps
- minimise redundant context and inference requests
- handle rate limits and exhausted allowances gracefully
- pause a game instead of switching to a paid API automatically
- require explicit opt-in before using separately billed inference
- never commit credentials or tokens

## 6. MVP gameplay requirements

The owner launches the application, selects four Commander decks and plays a normal game of EDH against three LLM-controlled opponents.

**Human player**

- Ideally the human uses the existing XMage graphical client, or an equivalent existing client if Forge is chosen.
- The human performs every normal Magic action through that interface. They never use a terminal or send prompts to Claude by hand.
- Do not build a new graphical client if an existing one meets these needs.

**AI opponents**

Each AI opponent must:

- control its own independent seat
- understand its commander and deck strategy
- evaluate its opening hand and mulligan sensibly
- play lands and manage mana
- develop its board
- understand relevant card synergies
- identify threats
- attack and block sensibly
- use removal and interaction appropriately
- evaluate the stack
- recognise chances to win
- respond to opponents' attempts to win
- decide using only information legally available to it

The AI plays to win, not to maximise short-term resources.

Optional for the first MVP: AI opponents talk through normal in-game chat, including politics and negotiation. This must not get in the way of play.

**Deck support**

Import normal Commander decklists from local text files. Each deck includes its commander or commanders and the right number of cards. Validate:

- card recognition
- deck size
- commander designation
- colour identity
- singleton restrictions
- format legality
- whether the engine implements each card

For development and automated testing, use four existing legal Commander preconstructed decks. The owner will supply personal decks later, including Licia, Morcant, The Ur-Dragon and Oloro. Do not invent the owner's decklists.

## 7. Efficient LLM decision-making

A major goal is to keep inference cost and play latency low.

- Do not call an LLM for every trivial priority pass or mandatory action.
- Implement or reuse a deterministic decision layer for decisions with no meaningful strategic choice. Examples:
  - mandatory actions with only one valid outcome
  - passing priority when no legal action is available
  - acknowledging routine game events
  - resolving genuinely equivalent mandatory choices
  - routine bookkeeping
- Be conservative. Do not auto-resolve a decision that might be strategic just because it looks simple.
- Log every auto-resolved decision so it can be told apart from LLM decisions.
- Where supported, let the LLM set conditional plans or priority-passing preferences that hold until relevant state changes.
- Do not resend the whole game history and full decklist when an incremental observation or a persistent session is enough.
- Measure efficiency rather than assume it.

## 8. Player abstraction

Implement one player interface so decision-makers can be swapped. The architecture should eventually support:

- HumanPlayer
- NativeEngineAIPlayer
- RandomLegalPlayer
- HeuristicPlayer
- LLMPlayer
- NeuralNetworkPlayer

Base the exact interface on the chosen engine and upstream design. Conceptually, each automated player receives:

- a player-specific observation
- a decision type
- the legal actions, or a structured legal-decision specification
- relevant game context

It returns a valid decision. Decisions can involve multiple targets, ordering, numbers, mana payments and other structured answers, so do not assume a flat action list.

For the MVP, implement the human, native AI and LLM players. A random legal player may help automated testing. The neural network player need not exist yet, but the interface must fit it without fundamental changes.

## 9. Game recording and training data

This is fundamental, not optional. Every game must produce structured, machine-readable records suitable for machine learning. A human-readable log alone is not enough.

For every meaningful decision, record:

- game identifier
- decision identifier
- turn number
- phase and step
- player identifier and seat
- commander
- decision type
- the player-visible observation just before the decision
- the legal actions or decision constraints
- the selected action or structured response
- who chose it: LLM, human, native AI or the deterministic layer
- model identifier and configuration, where applicable
- decision latency
- token usage, where available
- the next observable game state
- relevant resulting game events
- final game outcome

Game-level metadata:

- rules engine version
- application version or Git commit
- decklists
- player configurations
- seating order
- random seed, where supported
- game duration
- winning player
- elimination order
- termination reason
- errors, timeouts and invalid decision attempts

Further requirements:

- Keep player-visible observations strictly apart from privileged simulation data. Privileged data may serve auditing and analysis. It must never leak into player observations or policy-network training inputs.
- Where feasible, record human decisions in the same format as AI decisions.
- Reuse Mage-bench's recording where appropriate, extending rather than duplicating it.
- Create a documented, versioned schema. JSONL is enough at first. Consider Parquet later.
- Provide an export that produces a clean dataset of observation, legal decision specification, selected decision and outcome records.
- Do not build the training pipeline in this MVP.
- Before large-scale LLM data collection, check that the inference provider's terms allow using its outputs to train a specialised game-playing model.

## 10. Automated simulation mode

Provide a basic headless simulation mode. The owner can set:

- four decklists
- the player type for each seat
- the model for each LLM seat
- the number of games
- random seed configuration, where supported
- maximum runtime
- concurrency
- output directory
- inference usage limits

Example configurations: four native AI players; one LLM and three native AI; four LLM players; and other combinations of supported types.

- Support unattended runs, graceful interruption and recovery from individual failed games.
- Rotate or balance seats between games.
- Use configurable limits to stop stalled games and runaway inference.
- Do not run large numbers of LLM simulations during development without the owner's approval.

## 11. Performance and AI quality measurement

Basic reporting should show whether the LLM opponents are any good and whether the system is efficient enough. Track:

- games completed
- win rates, overall and by commander, player type and seat position
- average game length
- decision latency: average, median and 95th percentile
- LLM requests per game
- input and output tokens, where reported
- percentage of decisions resolved without LLM inference
- invalid decision attempts
- timeouts
- engine errors
- failed and incomplete games

Also:

- Show missing telemetry as missing. Never invent values.
- Provide basic human-readable game summaries next to the structured logs.
- Reuse Mage-bench's strategic analysis and replay where practical.
- Do not treat a handful of games as statistical proof that one AI or deck is better.

## 12. Installation and operation

Provide scripts or commands for:

- installing dependencies
- getting and preparing the rules engine
- building
- launching the server
- launching or connecting the graphical client
- authenticating Claude through the supported mechanism
- starting a human versus three LLM game
- running automated simulations
- reviewing saved games
- exporting training data
- running automated tests

Provide Windows instructions and PowerShell scripts, plus cross-platform notes where needed. Use sensible defaults. Avoid making the owner configure many services or open many terminals. Ideally a game starts with one launcher command followed by deck and player selection, though a simple config file is fine for the MVP.

## 13. Testing requirements

Write automated tests throughout. Cover at least:

- deck import and validation
- configuration validation
- player interface behaviour
- legal action handling
- invalid AI responses
- hidden information isolation
- independent LLM sessions
- automatic priority passing
- multi-part decisions
- rate-limit and authentication error handling
- game logging
- training data export
- graceful interruption
- reproducibility, where supported
- successful game termination

Further testing rules:

- Use mocked LLM responses for repeatable tests.
- Test representative Commander mechanics through the real engine. Do not reimplement them.
- Include integration tests showing several independent agents controlling separate seats in one game.
- Test headless play and graphical client interoperability where possible.
- Never claim a test passed unless it was actually run.

## 14. Development milestones

| Milestone | Scope |
|---|---|
| M0, investigation and architecture | Review repos and docs. Choose the engine, the integration approach and the Claude authentication method. Write the architecture document, requirements checklist and implementation plan. Commit them. |
| M1, working rules engine | Build or configure the engine. Run a four-player Commander game with native AI or other existing automated players. Show deck loading, game completion and logging. |
| M2, Claude-controlled player | Implement the Claude provider. Show it receives observations, reads legal decisions and returns valid responses. Test with mocked inference, plus a small live smoke test if the subscription legitimately allows it. |
| M3, four-player LLM integration | Show independent AI seats in a four-player Commander game. Verify session independence and hidden-information isolation. Improve latency and inference efficiency. |
| M4, human gameplay | Connect a human through the existing client. Show one human and three LLM opponents configured. Verify play proceeds normally, including combat, priority, triggers and interactive choices. Where a full game needs the owner present, write a manual acceptance test instead of claiming it was done. |
| M5, automated simulations and training data | Build the headless runner, decision logging and dataset export. Run at least 20 completed native-AI Commander games, within reasonable runtime, and inspect the data. Run a limited mixed or all-LLM smoke test if authentication and allowances permit. Incur no separately billed inference. |
| M6, MVP release | Finish the docs. Run the full test suite. Fix critical defects. Write the MVP evaluation report. Commit and push. Tag `v0.1.0-mvp` if the release criteria are met. |

## 15. MVP acceptance criteria

The MVP is complete when:

- the engine runs normal four-player Commander games
- the owner can import their own Commander decklists
- the owner can configure one human and three independent LLM opponents
- the owner can play through a graphical Magic client
- the LLM opponents make legal strategic decisions
- AI opponents cannot see information they should not have
- subscription Claude inference is available, or its absence is documented with a configurable alternative
- automated headless games run
- meaningful decisions are captured as structured training data
- game results and performance statistics are available
- installation and operating instructions are documented
- automated tests have been run and their results reported
- all work is committed and pushed to the owner's repository

Report each criterion as implemented, automatically verified, manually verified or outstanding.

## 16. Future development (roadmap only, do not implement)

**Stage 2, training data generation**

- large-scale LLM play
- diverse deck archetypes
- mixed-strength opponents
- human play data
- strategic decision assessment
- selection of a high-quality training set
- held-out evaluation sets

**Stage 3, imitation learning**

- structured card and game-state encoders
- card text and mechanical feature representations
- variable-sized observations and action spaces
- legal-action masking and structured action generation
- policy networks and value networks
- supervised learning from expert decisions
- generalisation to unseen decks and cards

**Stage 4, reinforcement learning**

- multiplayer self-play
- population-based training
- historical opponent checkpoints
- curriculum learning
- sparse terminal rewards
- intermediate reward shaping where justified
- evaluation against native AI and LLM opponents
- prevention of strategic overfitting and reward exploitation

**Stage 5, Commander deck testing laboratory**

- thousands of local games with no LLM inference
- balanced seating and controlled randomisation
- deck matchup analysis
- card substitution experiments
- land and ramp optimisation
- mulligan analysis
- card-level performance statistics
- automated deck improvement
- confidence intervals and significance testing

The long-term goal is a demonstrably strong, generalisable Commander player, not a model that imitates one LLM or memorises four decks.

## 17. Working instructions

- Work autonomously through the milestones.
- Use subagents where they help with parallel investigation, integration, testing and documentation. Give them clear ownership and avoid conflicting edits.
- The lead agent keeps the architecture consistent, reviews contributions and verifies integration.
- Put working end-to-end functionality ahead of elaborate infrastructure.
- Do not over-design future neural networks before play and data collection work.

When something is hard:

- Investigate the real upstream code.
- Read official docs.
- Test assumptions.
- Prefer simple, maintainable fixes.
- Record architectural compromises.
- Never silently substitute simulated functionality for real functionality.
- Never claim a feature works just because the code compiles.

Do not stop at a plan. Carry on through implementation, testing, documentation and commits. If an external dependency, authentication need or manual step blocks completion, finish everything else and document the exact blocker.

## 18. Final deliverables

1. The repository URL.
2. The final branch and commit hash.
3. A summary of the selected architecture.
4. A completed MVP requirements checklist.
5. Automated test results.
6. Actual simulation and performance results.
7. Known defects and limitations.
8. Exact instructions for launching the first human versus three LLM game.
9. Instructions for running automated games.
10. An example game recording and training dataset.
11. A prioritised roadmap for the next stage.

The most important outcome: the owner sits down and plays a real game of Commander against three independent Claude-powered opponents on a genuine Magic rules engine, with every meaningful decision recorded for future machine learning.
