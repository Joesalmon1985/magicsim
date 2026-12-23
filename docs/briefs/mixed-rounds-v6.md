# Owner brief: mixed goldfish and interactive rounds (23 December 2026)

Supersedes the requirement of perfect goldfish play before interactive training resumes.

**Rounds of 24 games:** 6 goldfish on seen seeds, 6 goldfish on genuinely unseen seeds, 6 interactive on seen seeds,
6 interactive on genuinely unseen seeds. Every game has one Blue Farm, Kinnan, Sisay and RogThras, starting positions
balanced.

**Goldfish.** Keep improving the development planners, win planners and combo executors. Investigate every seat, winners
included: could it have won sooner? Make general improvements, regression-test them, replay the affected seeds.

**Interactive.** For every losing seat:
1. Could it have attempted a win sooner?
2. Would that attempt have succeeded?
3. Could it have stopped the winning opponent?
4. Could it have better protected its own winning attempt?
5. Did it balance development, protection and disruption correctly?

Priority: recognising each opponent's threats, from the existing combo catalogues and card capabilities.

**Architecture.** Follow `docs/cedh/architecture/INTERACTIVE-DESIGN.md`: development, winning and interaction apart, a
master controller deciding precedence, no loss of fastest-win ability. Improve shared card capabilities, resource
modelling and committed plan execution rather than adding narrow fixes for one scenario.

**Validation.** Replay the relevant seeds after a fix. Keep the goldfish regression benchmarks. Track goldfish and
interactive results apart: winning turns, missed wins, failed combo executions, missed disruption opportunities. Publish
per-card usage where practical: casts, tutor selections, activated abilities. Keep the human benchmark bank without
revealing unplayed games.

**Work.** Lower-cost agents for routine game analysis and testing; Opus for architecture, difficult investigations and
acceptance. Update the training documentation, commit and push regularly, continue through successive rounds.
