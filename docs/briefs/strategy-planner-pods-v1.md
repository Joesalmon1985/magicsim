# Brief: strategy planner and four-deck pods (v1, 17 Dec 2026, evening)

Owner: Joe. Agreed in chat at about 18:00. Time box: about 6 hours (stop and report by 00:00).

## Why

Blue Farm has goldfished enough. The four cEDH pod decks (Blue Farm, Kinnan, RogThras, Sisay; lists in
`decks/benchmark/cedh-pod-v1/`) now play each other. The loop is:
1. run pods as many at once as the machine allows;
2. look at the decks that lost, and why;
3. improve the AI playing them;
4. run again on a fresh seed.

The AI's decisions are to be organised around **overall strategies chosen every turn, opponents' turns included**,
each carried out by **deck-specific experts**.

## Owner decisions (from chat)

1. **Improve the AI, never the lists.** All four decklists stay exactly as they are; no card substitutions. Deck
   observations may go in a separate note for Joe, clearly marked as suggestions.
2. **Parallelism versus fairness.** Each decision has a wall-clock cap (`csi_decision_ms` 400), so overloading the
   machine weakens every pilot. Measure first and run at the highest concurrency where the cap rarely binds (see
   Phase 1).
3. **Order of the decks.** Build the strategy layer on Blue Farm and Kinnan first. Give RogThras and Sisay basic
   experts (at least interaction and their own win), so the first pods are a fair baseline. Label every batch
   with the pilot and version each deck is on.
4. **Fold in the top benchmark fixes first** (`docs/cedh/bluefarm/human-benchmark-results-1.md`, proposals 1
   and 2): the irreversible step locks the line, and Oracle alone wins. They matter as much in pods.

## The strategy layer

At every decision point that matters (start of each step with priority, a spell or ability on the stack, and our
own main phases), the pilot picks one **strategy** and logs it with its reason:

| Strategy | Meaning |
|---|---|
| **Win** | A win (or a protected win) is available or within reach this turn: find and execute it, including protecting it (holding Force of Will or Pact of Negation for the opponent's answer). |
| **Develop mana** | Build mana for a faster or bigger turn later. |
| **Develop cards** | Draw, tutor, set up engines. |
| **Stop a win** | An opponent is threatening to win (on the stack, or likely this turn): answer it with counters, removal or stax, and choose which threat and which answer. |
| **Conserve** | Hold resources: keep counters and mana up, don't tap out or overextend into a likely opposing win, don't throw away cards. |

These are the minimum; add others if the games show a need (for example "Disrupt" for stax pieces).

- **How the choice is made:**
  - **Our own clock:** expected turns to win, from the existing rollouts.
  - **Each opponent's threat:** estimated from public information only.
    - Their battlefield (mana, engines, commander), graveyard, hand size and life.
    - Spells cast this turn and the stack.
    - Cards publicly revealed (a tutor that reveals, a card returned to hand in view).
  - **What we hold.**

  Rule-based and deterministic: no LLM, no neural network, no random fallback.
- **Experts:** each strategy is carried out by deck-specific experts, with generic fallbacks.
  - Reuse the CSI-001 machinery. `search_win` and routes become the Win experts, `_develop` and the valuer the
    Develop experts, and the existing Gifts/pile proofs stay.
  - The Stop-a-win expert is new. It needs:
    - threat recognition on the stack and on the board for the four decks' known lines (Thassa's Oracle with
      Consultation or Pact, Breach loops, Kinnan's Basalt Monolith engine, Sisay's chains, RogThras's lines);
    - a choice of which answer to spend, keeping protection for our own win when that's better.
- **Logging:** every decision record carries the strategy chosen, the threat estimate behind it, and the expert
  that acted. This lets each loss be traced to the wrong strategy or a bad execution of the right one.
- **Hidden information:** the pilot sees only what its seat may see, as always. Opponents' hands and libraries
  are never read.

## Plan

**Phase 0: benchmark fixes (≤ 45 min).**
- **The irreversible step locks the line.** Cast Consultation or Pact only with Oracle's trigger on the stack, or
  as the planned last step with the finish paid for. After it, reserve the finisher's mana and veto everything
  else. Never use a card the active plan needs as escape fodder. If the finish fails, name a card that is in the
  library.
- **Oracle alone wins** with library ≤ devotion.
- **Scenarios** (patch 0011 scenario start): build them from the H02, H03, H06 and H07 positions in the results
  doc, then run the bench and the dev goldfish to check for regressions.
- Freeze the result as `BlueFarm-Best-v2`.

**Phase 1: throughput calibration (≤ 30 min).**
- Run a short pod batch on a dev seed at concurrency 2, 4, 6 and 8 (the machine has 16 logical CPUs).
- At each setting, record: games per hour; the share of decisions where the 400 ms cap cut the search short; and
  stalls and time-outs.
- Pick the highest concurrency with the cap binding in under about 5% of decisions. Write the numbers down. If
  the cap binds badly even at low concurrency, say so; a node budget without a wall cap may be fairer, but ask
  Joe before changing that.

**Phase 2: strategy layer, Blue Farm and Kinnan experts.**
- Unit tests and scenarios for the choice itself, for example:
  - an opponent's Oracle trigger is on the stack and we hold a counter: Stop a win;
  - no threat and a verified win in hand: Win;
  - an opponent has a likely win next turn and we can't win this turn: keep the counter up (Conserve), not tap
    out.

**Phase 3: RogThras and Sisay basic experts.** At least: their own win lines (reuse CCA-001's specialists where
the CSI model isn't ready), and the shared Stop-a-win expert.

**Phase 4: baseline pods.**
- **Setup:** a fresh pod seed registered in `docs/cedh/seeds.md`, about 48 games, seats rotated, at the
  calibrated concurrency.
- **Report:**
  - win rate per deck and per seat position, and average winning turn;
  - stalls and time-outs;
  - the strategy mix;
  - for every loss, the cause.
- **Loss causes:**
  - an opponent won first with no answer available;
  - an answer was available but not used (wrong strategy);
  - the right strategy executed badly;
  - self-inflicted;
  - stalled.

**Phase 5: iterate.** Fix the largest causes, deck by deck, then run again on a new seed. Keep each round's
numbers so progress is visible.

## Rules (unchanged)

- Engine authoritative; seat-visible information only.
- No LLM, neural network, external decision API or random fallback in gameplay.
- No paid inference; no large LLM runs.
- Never invent decklists or substitute cards. Never claim a test passed unless it ran. Never fabricate results.
- Commit and push to `cedh-agent-v1` at sensible intervals; never main.
- Stop only processes you started. Leave `runs/human-bench/` and the pinned play folder
  (`..\CommanderAILab-play`) alone: Joe may be playing a game there.

## Deliverables by 00:00

- `docs/cedh/pods/REPORT.md` with:
  - the calibration numbers;
  - the strategy layer's design as built;
  - each pod round's results and loss causes;
  - what was fixed;
  - what's next.
- A short plain-English summary for Joe at the top.
- Tags for the frozen versions.

## Addendum (17 Dec 2026, about 20:40): executioners and weights

Joe, verbatim: "okay, keep going, lets keep doing 4 games at once, analyse the games after and make improvements to
each heuristic. We should ensure each deck's AI has a solid 'combo / win' executioner, and an improving 'win
protection' and 'win disruption' executioners, along with development executioners as well, which function well when
needed, so eventually we'll simply train the decks by switching the 'weights' between each of these well functioning
things, so games are lost because the right executioner wasn't selected, rather than something was missed or misplayed
by the agent"

What this asks for:

1. **Executioners per deck, each competent on its own.** These are the strategy experts above.
   - **win** (combo): finds and executes the deck's lines.
   - **protect** (win protection): protects our own win against counters, removal and stax.
   - **disrupt** (win disruption): stops an opponent's win, on the stack, on the board or in combat.
   - **development**: develop_mana, develop_cards, and conserve.
2. **A selector with explicit named weights per deck, kept in each agent's config, not in code.** The decks can then be
   trained later by tuning the weights over registered seeds with a deterministic search. No neural net, and no
   randomness in play.
3. **Loss attribution that separates two counts.** Each round's report shows both, per deck and per executioner. The
   aim is to drive the misplay count towards zero, so the losses left are selection losses.
   - **Wrong executioner selected:** a weight or selector problem.
   - **Right executioner selected but it missed or misplayed:** a competence problem.
4. **Competence evidence per executioner per deck.** Scenario or replay benches built from pod positions. Win
   protection and win disruption need their own positions, for example:
   - an opponent's Oracle on the stack;
   - a counter war over our win;
   - a lethal swarm;
   - a stax piece.
5. **Keep the loop.** Four games at once, analyse each round, fix the competence problems, and rerun on a fresh
   registered seed.

The 00:00 report includes the executioner and weights design as built, and the selection-versus-misplay counts for
each round.
