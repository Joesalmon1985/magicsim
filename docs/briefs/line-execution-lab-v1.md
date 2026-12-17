# Brief: Blue Farm winning-line execution lab (LEL-001)

Written 16 Dec 2026 for a focused session on 17 Dec. Owner: Joe. Branch: `cedh-agent-v1` (create `line-execution-lab` from its head if working in a separate worktree; merge back when green).

## Why

CSI-001 with turn plans now beats the frozen reference across 600 unseen goldfish games (468 against 429 wins, faster 168 against 81) and won the last mirror 32 to 16. But it still wins at a median of own turn 6–7, not 5. The 40-game review (`docs/cedh/bluefarm/04-held-out-game-review.md`) shows why. About 2 turns per game are lost, mostly in two ways:

1. **Lines the pilot does not recognise.** It holds a win and doesn't see it.
2. **Lines it recognises that go wrong between the agent and XMage:**
   - LED cracked for the wrong colour, or before its spell;
   - sacrifice mana it can't name;
   - Tymna casts failing on the colour choice;
   - Cavern of Souls and Gemstone Caverns misread;
   - escape fuel exiling combo pieces.

So far these were found one at a time in whole-game batches, where a line is only tested when a shuffle happens to set it up. This session tests every winning line directly, from chosen positions, through the real agent and the real XMage engine, until each one is recognised and executed cleanly.

## Ground rules (unchanged)

- The XMage engine is authoritative. The agent sees only seat-visible information.
- **Setting up a position is allowed:** choosing the starting hand, board, graveyard and library contents for a test.
- **What the agent may know:** it may know what its own library contains (from the decklist, as in games), but not the order of unknown cards. It must play the position as it would in a game: no test-only hints and no scripted answers.
- **No LLM in games.** Claude is used only via `claude -p` on Joe's subscription, never a paid API. No credentials are committed (the repo is public).
- **Never claim a test passed without running it.** Never fabricate results.
- **Engine changes ship only as numbered patches** in `patches/mage-bench/` with tests, applied by `scripts/setup.ps1`. Keep them narrow.
- **Card behaviour stays real.** Don't change any card's rules to make a line work. If XMage implements a card wrongly against the Oracle text, fix it in a patch and say so.
- **Branches:** push to `cedh-agent-v1` (or the lab branch), never main.
- **Stop and report** at each milestone below.

## Step 0: settle two questions before tuning anything

1. **The inert opponents' choice for Intuition and Gifts Ungiven.** The review saw the opponent always hand over the first-listed card. Confirm from the engine and bridge code. If true, make the inert seat choose adversarially: the card worst for us, using our own evaluation, or at least the most valuable card by a simple fixed ranking. Re-measure nothing yet; just make the benchmark honest.
2. **Can a test start from a chosen position, through the real bridge and agent?** Investigate, in this order of preference:
   - **(a)** XMage's existing test or cheat mechanism for adding cards to zones at game start, if the server can enable it for lab games;
   - **(b)** a small engine patch that loads a scenario file (hand, battlefield, graveyard, exile, library top and contents, life, turn, step) into a new game before the first priority;
   - **(c)** at worst, stacked libraries with a fixed opening hand and draws.

   Pick the simplest one that gives deterministic positions, then report the choice in a few lines.

## Step 1: the line catalogue

Write `docs/cedh/bluefarm/lines.md` from the actual 100-card list (`decks/benchmark/cedh-pod-v1/bluefarm.txt`): one entry per winning line or line-enabling engine. For each:

- the cards;
- the exact steps in order;
- the mana and colours at each step;
- the timing windows;
- what can substitute (other tutors, other fast mana);
- what XMage needs to allow it.

It must include at least:

- **Thassa's Oracle + Demonic Consultation**, both orders. Consultation first, naming a card not in the library, is safe against no interaction and needed when mana is short.
- **Thassa's Oracle + Tainted Pact.**
- **Underworld Breach + Lion's Eye Diamond + Brain Freeze** (self) into an escaped Oracle.
- **Underworld Breach + LED + Wheel of Fortune.**
- **Underworld Breach + Grinding Station + a 0-cost artifact** (Chrome Mox, Lotus Petal, LED, Mox Opal, Mox Diamond).
- **Breach as an escape engine:** escape a tutor (Demonic Tutor, Gamble, Imperial Seal) or a missing piece. Escape-cost fuel must never include combo pieces.
- **Beseech the Mirror bargained:** free-cast Oracle, Consultation, Pact or Necropotence (mana value 4 or less), including sacrificing a tapped mana rock or a token.
- **Tutor to the top, then draw it the same turn:** Tymna's postcombat draw, a cantrip, or Borne Upon a Wind.
- **Necropotence as a setup turn:** reach BBB via rituals, Rain of Filth, Petal or Chrome Mox; choose how much to pay; protect a tutored card from Necropotence's exile.
- **Ad Nauseam:** at the last opponent's end step, with mana floating, paid with rituals.
- **Gifts Ungiven and Intuition piles:** for the missing piece, or a Breach backup, with an adversarial opponent.
- **Mnemonic Betrayal, Final Fortune, Culling the Weak, Cabal Ritual, Rite of Flame, Simian Spirit Guide, Mana Vault, City of Traitors, Gemstone Caverns:** any genuine line or enabler they provide. Check the list for others.

Mark each line **supported**, **needs an engine/bridge fix**, or **not possible in XMage**, with evidence.

## Step 2: the scenario bench

Build `scripts/line_bench.py` plus scenario files (e.g. `scenarios/bluefarm/*.toml`).

- **A scenario** is a position, plus the expected outcome: win this turn, win next turn, or a correct setup (e.g. Necropotence resolved with enough life left). It also sets the step and turn limits.
- **Each run** starts a real XMage game through the bridge, with the real CSI-001 pilot and three inert seats. It runs to the limit and records the decisions.
- **The result is:**
  - pass or fail;
  - the first wrong decision (from the decision record);
  - plan aborts and payment refusals;
  - any XMage error;
  - the time taken.
- **Speed:** many scenarios run in parallel, each with its own port range (reuse the gate's sharding and its 4-shard cap). The target is the whole suite in a few minutes.
- **Levels for each line,** as in the sequential brief:
  1. all pieces and mana ready;
  2. exact mana and colours required (no slack);
  3. one piece missing but tutorable (each relevant tutor);
  4. several prerequisites to assemble over two turns;
  5. needs temporary mana (LED, rituals, the Vault burst, Petal, Simian Spirit Guide, Treasures, sacrificed lands);
  6. a piece in the graveyard, reachable by Breach or escape;
  7. the first attempt fails (e.g. a key card exiled or binned), so it must recover to another line.
- **Cover the bugs already found** as scenarios too, from the review's section 8:
  - the any-colour pick returning nothing (Tymna);
  - Cavern of Souls naming and its colour restriction;
  - the Gemstone Caverns exile prompt;
  - Kraum affordability;
  - illegal tutor targets in planner dependencies;
  - cleanup discards keeping dead cards over needed colours;
  - Rain of Filth's sacrifice mana;
  - the Valley Floodcaller trigger over Consultation.
- **Each scenario's result** feeds a coverage table in `docs/cedh/bluefarm/line-coverage.md`: each line × level is recognised (plan found), executed (won or set up correctly), or failed and why.

## Step 3: fix until green

For each failure, decide which of these it is:

- **recognition:** the planner has no route, or the search misses it;
- **choice:** the route was found but outranked;
- **execution:** the agent's answers to XMage's prompts are wrong;
- **bridge or engine:** XMage won't accept a correct action.

Then fix it at the broadest sensible level: shared planner or mana model, a card adviser, the Staple Card Specialist, or a bridge or engine patch. Add a regression test for each fix:

- a Python test where possible;
- a Java engine test for patches;
- the scenario itself.

Use the review's priority list as the order of work:

1. tutor targets by turns-to-win;
2. opponent-dependent cards valued from the observed state, plus the hard rule that dead permanents never take mana the line needs;
3. remove the veto rules that block wins, and add the missing routes;
4. rituals, the Vault and Petal only inside the plan step that spends them;
5. Necropotence and Ad Nauseam as first-class setup plans;
6. Tymna timing and attack spread.

## Step 4: confirm in real games

When the suite is green (or every remaining failure is explained):

1. Run dev40 for a quick check.
2. Run one **never-used** 100-seed held-out set for CSI-001 and the frozen reference.
3. Report wins by own turn 3, 4, 5, 6 and 10, the median, paired results, plan aborts, payment refusals and latency.

**Spent seeds**, never to be used for validation again: 86420, 27182, 16180, 14142, 17320, 22360. Write `docs/cedh/bluefarm/seeds.md` (dev, spent, held-out) before choosing.

Then run a Blue Farm mirror of 48 games, rotating seats, on the final build.

## Milestones (stop and report briefly at each)

1. **Step 0 answered:** the Intuition/Gifts choice, and the position-start method chosen and working for one scenario.
2. **Catalogue written and the bench running:** at least levels 1–2 for every supported line, with the first coverage table.
3. **All levels covered, failures classified,** the first batch of fixes in.
4. **The suite green or explained,** the held-out result and the mirror.

## Done when

- Every supported line passes levels 1–6 through XMage.
- Level 7 recovery passes for the main Oracle and Breach lines.
- Every remaining failure has a stated cause: an engine limit with evidence, or a deliberate deferral.
- The held-out median moves towards own turn 5 without self-inflicted losses.

If the median doesn't move, the coverage table and review should show why, with evidence rather than a lowered target.

## Keep it light

- Short evidence notes per fix, and the coverage table, rather than long documents.
- Keep decision latency in mind: mean under 100 ms, p95 under 500 ms, unless a slower decision is shown to buy wins.
- Don't start RogThras or Sisay work, or any new decks. Kinnan starts only on the trigger below.

## Pilot mistakes from two real four-pilot games (16 Dec)

The game: `runs/sim-20261216-225057/20261216-225143-g01-cc15`, seed 1612202301. CSI-001 Blue Farm played the CCA-001 Kinnan, Sisay and RogThras pilots, and RogThras won. Add both as bench scenarios, and fix them in the shared logic (they apply to every deck):

1. **Sacrificing a land to copy Chain of Vapor while mana-light (own turn 3).**
   - What happened: Blue Farm had 3 lands and no land in hand. It sacrificed Badlands to copy Chain of Vapor, just to bounce RogThras's Pia, Aether Ascetic. Its stated reason: "sacrifice Badlands: plan value 5.6".
   - The cost: it stayed on 2 lands until own turn 10 and never cast a combo.
   - The fix: optional land sacrifices (Chain of Vapor copies, and similar) must weigh the land against the pilot's mana needs: land count, lands in hand, the colours the planned lines need. Only accept when the target is a real threat to our plan, or the mana isn't needed. Bouncing a cheap creature never justifies dropping below the mana our lines need.
2. **Sending a temporarily exiled commander to the command zone (own turn 5).**
   - What happened: Sisay exiled Tymna with Touch the Spirit Realm, which returns it at the next end step. When XMage asked "Move Tymna the Weaver to the command zone or leave it in current zone (EXILED)?", the pilot answered yes. So Tymna never returned for free, and was never recast (it would cost 2 more mana in tax).
   - The fix: the commander-zone replacement choice must check whether the exile is temporary (it returns at end step, or when the source leaves, e.g. Touch the Spirit Realm, Oblivion Ring-type effects, flicker). Leave it in exile when it will come back. Move it only when the exile or graveyard is permanent, or when recasting is better.
   - Add a Java engine test or a bench scenario for both cases.

A second four-pilot game, the same evening (`runs/sim-20261216-225529/20261216-225616-g01-26ac`, seed 1612202302), was a draw. It exposed two more shared bugs:

3. **Accepting XMage's "Draw game because of infinite looping?" while winning (all pilots, critical for Kinnan).**
   - What happened: Kinnan was running Kinnan + Basalt Monolith infinite mana towards Finale of Devastation, at pool 19 of 27. XMage's loop detector asked every player, and Kinnan's own pilot answered yes ("[sequencing] accept optional beneficial effect"). So the game became a draw.
   - The fix: never treat this prompt as a generic optional effect.
     - The player running a loop that leads to a win answers no.
     - It must also end its loop with a finite, non-repeating sequence. That means a bounded number of iterations to the mana or effect it needs, then the payoff. Then the engine's loop detection isn't triggered by needless extra cycles.
     - A player who would otherwise lose may accept.
   - Also check why the loop needed so many repetitions: the planner should compute the exact number of iterations.
4. **Not stopping a visible opposing win to protect a combo piece; tapping out with an opponent's combo on board (Blue Farm, own turn 6 / Kinnan's turn).**
   - What happened: Kinnan cast Basalt Monolith with Kinnan on the battlefield, and the pilot's staple layer already knows this as `kinnan_basalt`. XMage offered Force of Negation, and Blue Farm passed. It was tapped out after casting Arcane Signet and Gleaming Splendor in its own main phase. So the only way to cast Force was to pitch its only blue card, Thassa's Oracle, which it guards as a combo piece. The Oracle had had no partner in hand since turn 1.
   - The fix:
     - When an opponent's win or combo is on the stack and we can answer it, stopping it outranks preserving a combo piece. This is especially true for a piece without its partner or a reachable line this turn.
     - The pitch-cost guard must be releasable for "prevent defeat". This is precedence level 2 of the CSI brief.
     - In addition, when an opponent visibly holds known combo pieces, keep mana or a free answer available rather than spending it main phase on low-value permanents.
   - Add a bench scenario for each. These go beyond goldfish, but they decide real games, so fix the shared logic now and keep them in the suite.

## Joe's guidance on Ad Nauseam and Necropotence (16 Dec)

Joe: "drawing almost the entire deck, then winning from that, should be something our agent can do, maybe happy to go down to 3 life, or stop only after the life total is 10 or less, as long as there is a win in hand. Not sure about necropotence, I'd say drawing to a hand of 15 / 20 is fine as long as life doesn't drop below 10".

### Ad Nauseam: aim to draw most of the deck, then win

- **Keep revealing while life is above 10.**
- **Below 10:** keep going, down to a floor of 3, only if a win is already in hand or the next reveals are likely to complete one. A win in hand means:
  - the pieces are in hand;
  - the mana and colours to cast them are available this turn or next;
  - nothing is exiled that the line needs.
- **Stop at once** when the win is assembled, unless more cards clearly improve its odds or its protection.
- **Each mana value costs that much life.** Use the known remaining library composition to estimate the expected loss per reveal and the chance of finding missing pieces. Never reveal into a likely death.
- **Cast it at the last opponent's end step,** with mana floating, so the cards arrive before our untap and the discard-to-7 problem doesn't apply. In a pinch, cast it in our main phase with mana left over to use the cards.

### Necropotence: pay to a hand of about 15–20 cards while life stays at 10 or more

- **Rules note:** Necropotence's cards arrive at the beginning of our end step, and cleanup then discards down to 7. So a 15–20-card hand is only worth it if the pilot can act during that end step or plans the discard. It can act with:
  - instants;
  - flash (Valley Floodcaller, Borne Upon a Wind);
  - Breach escapes.

  To plan the discard, it keeps the line's pieces and colours and bins the rest. Otherwise it should pay for "enough to find the win next turn" and keep the best 7.
- **Stop early** once the win's pieces are found.
- **Never exile a card we've tutored to the top:** Necropotence exiles discarded cards and takes from the top.

### Benchmark both as scenario lines

Make both scenario lines in the bench (level 1: engine resolves with mana; level 5: needs rituals). Report how often each converts to a win the same turn or the next turn, and the life left.

## Then straight on to Kinnan (Joe, 16 Dec)

Joe: "tomorrow I'd like to work through this brief until we've got our required win rates and speed, then immediately move onto Kinan."

**The trigger is Blue Farm's stop condition,** met on a never-used held-out set of at least 100 seeds against three inert seats:
- median winning turn of own turn 5 or earlier;
- at least 90% wins by own turn 10;
- no self-inflicted losses.

It must then be confirmed by a 48-game Blue Farm mirror in which CSI-001 does at least as well as the frozen reference.

**When it's met:**
1. Freeze the pilot as `BlueFarm-Trained-v1`: a git tag, plus config, decklist, engine pin, tests and results in `docs/cedh/bluefarm/trained-v1.md`.
2. Report briefly.
3. Without waiting for approval, start Kinnan (Kinnan, Bonder Prodigy) using the same method:
   - inherit all shared intelligence (planner, turn plans, mana model, card advisers, the Staple Card Specialist, the bench);
   - freeze the current Kinnan pilot as a reference;
   - write Kinnan's line catalogue and scenarios;
   - fix until green;
   - validate to the same stop condition on never-used seeds.
4. Re-run the Blue Farm scenario suite after any shared change, so BlueFarm-Trained-v1 doesn't regress.
5. Once Kinnan's goldfish is reliable, test it in balanced pods against the frozen BlueFarm-Trained-v1.

**Until the trigger is met,** stay on Blue Farm. If the targets look unreachable after the bench is green, report the evidence rather than lowering them.
