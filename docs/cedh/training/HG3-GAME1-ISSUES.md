# Goldfish benchmark 3, game 1 (20 Dec 2026): three issues found by the owner

Game: benchmark 3 (set v3), RogThras game 1, the owner human as RogThras (seat 1). AI seats on build tp-b10m2:
Kinnan (seat 0), Sisay (seat 2), Blue Farm (seat 3). Deal: round 9 `fresh-01` (seed 1726).
Log: `CommanderAILab-hgold3/runs/play-20261220-214844/20261220-214928-g01-8c33`.
The owner reached a winning board on turn 8, but 128 Selvala triggers took minutes to resolve. The engine
connection closed at 22:19:37 before the game was recorded as finished.

The opponents' hands and libraries are left out on purpose: the owner may play this deal as those decks later.

Issue IDs continue the register in `ISSUES.md` (I-047 to I-049).

---

## I-047 Trigger floods: every seat is asked about every trigger (all decks; speed)

**What happened.** RogThras made about 128 Squirrel tokens. Each token triggered Sisay's Selvala, Heart of the Wilds.
Each trigger took about 2 seconds, so the stack took about 5 minutes (173 rounds of priority between 22:06 and 22:11).

**Where the time goes (measured from the decision timestamps).**
- The AI pilots answered every prompt in 10–37 ms.
- The rest is the engine. For each trigger, the XMage server passes priority to all four players in turn. For each
  player it builds and sends a view of the whole game (with a stack up to about 170 items). Each of the three AI hops
  takes about 0.4 s; the hop that includes the human seat and the resolution takes about 1.1 s.

**Root cause.**
1. The CSI pilots never use a skip. The bridge returns every priority callback to the pilot
   (`BridgeDecisionFlowService.finishChooseActionWithNextDecision`), and `seat.py` answers each one.
2. The bridge's existing `pass_priority` "until" options (`my_turn`, `end_of_turn`, `stack_resolved`, step names)
   are client-side yields. The server still sends every callback and view to that seat; the bridge declines it.
   They save only the Python round trip, which is the cheap part.
3. XMage's real skips (F4 next turn, F5 end of turn, F6 next turn skipping the stack, F7 next main phase,
   F9 my next turn, F10 stack resolved, F11 end step before my turn) are server-side player actions
   (`PlayerImpl.sendPlayerAction`). A skipping player costs no view and no callback. The bridge does not expose them.
   The only way the earlier LLM pilots could skip (`pass_until_my_turn`) refused whenever the stack was not empty.

**How big.** In the M3 replay, 74% of all AI decisions were plain passes and 61% were passes with something on the
stack; those passes took 67–85% of the seats' time.

**Fix.**
1. Engine patch 0015: a bridge tool that sends the F-key skip actions for the seat (the server-side skip flags).
2. A deterministic skip policy in the seat loop (`seat.py`, next to `_plan_auto`), with each deck supplying the
   windows its plan needs:
   - nothing to do at instant speed: skip until the stack resolves (F10), or to its next turn (F9);
   - end-step plays (Sisay or Thrasios activations, end-step tutors): skip to the end step before its turn (F11)
     and decide there;
   - an interaction plan (interactive mode only): no skip while an opponent's relevant spell is on the stack.
   Engine questions (targets, choices, "you may", blockers) are still asked during a skip.
3. Replays run with the same policy, so they stay deterministic.

**Check.** A scenario with a 100-trigger stack, timed before and after, with the same result and fewer decisions. The
24-game replay must give the same winners; the stall watch counts decisions, so fewer decisions are safe.

---

## I-048 Kinnan: Basalt Monolith + Kinnan + Prophet of Distortion not used to draw the deck (combo knowledge)

**What happened.** From Kinnan's turn 5, Kinnan had Kinnan, Bonder Prodigy, an untapped Basalt Monolith and Prophet of
Distortion. Kinnan plus Basalt is unbounded colourless mana. Prophet ({3}{C}: draw a card) turns it into drawing
the deck, and then the deck's finishers win. The pilot passed every window: each turn it used Kinnan's creature
dig once, untapped Basalt once, and passed. The same happened in three round 9 replays of this deal (tr-r09,
tr-r09m2c, tr-r09m3 `fresh-01`), which another deck went on to win each time.

**Root cause.** The Kinnan code defines a draw "outlet" as Thrasios, Triton Hero on the battlefield or Finale of
Devastation in hand. Prophet of Distortion is classed only as a "speculative dig", and is vetoed while a plan exists.
Every gate checks that outlet definition:
- `kinnan.py:30-31, 109-121`: `OUTLETS = (Thrasios, Finale)`; `check_win` has no branch for Prophet.
- `kinnan_dev.py:173`: `outlet = Thrasios on battlefield or Finale`, so the plan reports "missing outlet";
  `kinnan_dev.py:51, 369-372`: Prophet listed in `DIGS` and vetoed while a plan step exists.
- `specialist.py:1384-1387, 1560, 1620-1626`: the loop executor, the draw step (a choice named Thrasios at {4})
  and the dig all require Thrasios.
- `data/cedh/lines.toml:134` and `modules.py:272-278` (the M2 `kinnan_offer`): outlets list only Thrasios and Finale.
The gap was already documented as a known gap (`docs/cedh/cards/kinnan.md:83`, CARD-CAPABILITIES.md:195,
COMBO-CATALOGUE.md:156) but never fixed.

**Fix.** Treat Prophet of Distortion as a draw outlet equal to Thrasios (every activation draws, no scry or land
branch): add it to `OUTLETS` and `check_win`, to `kinnan_dev`'s outlet test (and stop vetoing it once the engine is
live), generalise the Thrasios-only executor, draw step, dig and deck-out guard in `specialist.py` to a set of draw
outlets, and add it to `lines.toml` and `kinnan_offer`. Check the interaction budget: a Basalt draw loop costs about
12 decisions per card. Second step: use instant-speed windows on opponents' turns.

**Check.** A unit test and a `scenarios/kinnan/` scenario with Kinnan + untapped Basalt + Prophet + a green source and
the finisher in the library (expect a win); a deck-out guard test; the `fresh-01` replay must show Kinnan drawing.
Also to check: five round 9 games where Kinnan had Basalt and Thrasios on the battlefield and still lost
(tr-r09 fresh-09, seen-12, fresh-11, seen-11; tr-r09m2c fresh-11).

---

## I-049 Sisay: unbounded mana and Mount Doom found, then passed the turn (resource accounting)

**What happened.** On Sisay's turn 8 the pilot started the Derevi + Emiel + Selvala loop (Emiel flickers Derevi,
Derevi untaps Selvala). Its own simulation said it killed every opponent. It ran three blink cycles, answered
Selvala's colour prompts correctly, and used Sisay to search for Mount Doom, which came onto the battlefield untapped.
Then it abandoned the loop ("no mana for the next blink (pool 1)") and passed the turn. On turn 9 it spent its lands
on Chord of Calling in the draw step, and passed again with the loop still marked ready.

**Root cause.**
1. **Agatha's Soul Cauldron not modelled (main cause).** With the Cauldron, any mana can pay Selvala's {G}. The
   simulation (`sisay_convert.py` `_rep_ready` 523-526 and `_pay` 460-490) demands a real green mana, so with W left
   in the pool it saw no ready Selvala and stopped. The file's own docstring (lines 43-44) lists the Cauldron as
   "not executed".
2. **The search payment was mispredicted.** The simulation assumed the engine would pay Sisay's WUBRG and leave a G
   floating (`sisay_convert.py` 777-790, `_keep` 511). The engine paid with the G and left W.
3. **Mount Doom not counted as mana.** `sisay_convert.py:336-337` skips Mount Doom, so its own {B}/{R} tap is ignored.
   That would have restarted the loop on turn 9.
4. **Turn 9: the loop's mana was spent before the main phase.** `sisay_convert` only runs in main phases
   (line 980-981). `sisay_dev._upkeep_veto` (1058-1078) protects only a planned fetch or cast, and the plan step was
   empty, so nothing stopped Chord of Calling in the draw step.

**Engine finding (M4 agent, 20 Dec, reproduced on the current build from the #747 and #788 boards).** The engine
itself does not list Emiel's blink or Mount Doom's ping at #747: XMage does not apply Agatha's Soul Cauldron's "spend
mana as though it were mana of any colour" to Selvala's {G}. So the pilot model was not the only gap: the engine's
handling of the Cauldron for creature mana-ability costs has to be checked first (a card-implementation bug in the
mage-bench fork, to be fixed with an engine patch and a Java test, or, if XMage's rules reading is right, the pilot must
plan around it). The search also has to leave a mana that keeps Emiel offerable: at #744 it spent 5 of the 6 floating
mana and the engine left W, after which Emiel was no longer listed.

**Fix.**
0. Check the engine: does the Cauldron let any mana pay a creature's mana ability's {G} (rule 609.4c and the card's
   rulings)? If XMage is wrong, an engine patch with a Java test; then the pilot model.
1. Pass `any_colour` to the payment model for creature-ability costs (Selvala's {G}, Sisay's WUBRG) when the Cauldron
   is on Sisay's battlefield and not switched off by Collector Ouphe; predict the engine's leftover mana rather than
   assuming a kept G.
2. Count Mount Doom's tap as one mana source (and that Derevi must untap it if it is also the ping outlet).
3. Hold any upkeep or draw-step spell that would spend the mana of a loop the simulation can win with this turn.

**Check.** A unit test built from this board (Selvala, Derevi, Emiel, Cauldron, Mount Doom untapped, W floating:
expect Emiel's blink and a win); the same for the turn-9 board (needs fix 2); a scenario
`scenarios/sisay/cauldron-selvala-doom.toml`; and a draw-step scenario with Chord of Calling in hand (fix 3).
Related round 9 cases to recheck: `tr-r09m3 seen-07` (Cradle loop assembled, mana already spent) and
`fresh-12` (kill verdict, then stalls at 6–8 pings).

---

## Order of work

All go on `wip/arch-mig` after M4 (one code branch at a time), in this order:
1. I-048, I-049 and I-050 (pilot code, priority 1: lost wins), with I-051's win audit built alongside, so the
   fixes are checked by something that does not share the pilot's model.
2. I-047 (engine patch 0015 and rebuild) last, when no replay is using the live engine.

---

# Game 2 (same evening): one more Kinnan failure

Game: benchmark 3, RogThras game 2 (`CommanderAILab-hgold3/runs/play-20261220-221943/20261220-222044-g01-3fac`).
The owner reached a winning board. Kinnan had Kinnan + Basalt Monolith + Thrasios (unbounded colourless and the draw
outlet) on its turn 5 and did not win.

## I-050 Kinnan: the draw loop stopped by a stale 300-interaction limit (resource budget)

**What happened.** On Kinnan's turn 5 the loop ran and Thrasios drew 18 cards (library 86 to 68). Then the pilot stopped
drawing: "turn length: 301 interactions of this turn used, the dig stops at 300". Its finisher was not lethal
(5 hasty attackers against 8 untapped blockers), so it held it, cast some creatures, discarded to hand size and passed.
The record also says "the deck is drawn" when 68 cards were still in the library.

**Root cause.**
1. `specialist.py:1714` `KINNAN_DIG_INTERACTIONS = 300`, applied in exact-replay mode, which the benchmark and the
   training rounds use (`specialist.py:1776-1779`). It was sized in round 7 to finish inside the old 20-minute stall
   watchdog. Since M0 the stall watch fails a game only after 12000 decisions per seat without a new turn, so the
   limit is obsolete and now cuts off a live, unbounded loop. The larger 900 "find" budget applies only while the
   finisher is still in the library, not when it is in hand but not lethal.
2. When the finisher is held for lack of attackers, nothing sends the loop back to drawing for bodies or for the
   deck's other kills: the dig stop is final for the turn (`mem["dig_stop"]`).
3. The "(the deck is drawn)" label follows the stop, not the library size (`specialist.py:1465`).
Round 9's metrics already showed the Kinnan dig stopping at 300 interactions. It was noted and not fixed.

**Fix.** With an unbounded engine live, the dig budget comes from the stall watch's real limit less the kill's own
cost, not 300; a held finisher sends the loop back to drawing; the "drawn" label reads the library.
Owner's rule (20 Dec): with the deck drawn and unbounded mana, blockers are not a reason to hold. Kinnan clears the
board with Hullbreaker Horror (each spell cast bounces an opposing nonland permanent; repeatable cheap casts make it
unbounded), then attacks. Modelled as a board-clear module the finisher can require, with its {U}{U} paid from a named
blue source (unbounded colourless does not pay it). The deck's other kills are considered too.

## Acceptance gate for I-048 to I-050 (owner, 20 Dec)

Before any further step, the AI pilots must win the exact positions they failed in, in real engine games in
exact-replay mode (scenario positions with every permanent and life total):
- game 1 Kinnan, its turn 5 (and turns 7–9): Kinnan + Basalt + Prophet;
- game 1 Sisay, before the Mount Doom search (#744) and on its turn 9 (#788);
- game 2 Kinnan, its turn 5: Kinnan + Basalt + Thrasios against 8 blockers.
Then the 24-deal replay, then the tag.

**Check.** The `drawall-*` scenarios at full length; a scenario with the finisher in hand but too few attackers
(expect it to draw on and win); a replay of the round 9 deals.

---

# How these slipped through (I-051, process)

All four failures are "a win on the table, not taken" by an AI opponent. The training rounds review every losing seat,
yet none was caught. The reasons:

1. **The checks share the pilot's blind spots.** The "missed winning turn" counter and the reviewers' `missed_win`
   field both rely on the pilot's own win check (`win_found`). If the pilot does not know a line (Prophet as an outlet,
   the Cauldron paying {G}), the instruments cannot see it either. The round 9 reviewer of this exact Kinnan deal
   wrote "No outlet (Thrasios/Finale) was ever in hand or on the battlefield, so no win was verified" and set
   `missed_win` to false, adopting the pilot's definition while Prophet sat on the battlefield.
2. **Known gaps were documented but not scheduled.** Prophet as a colourless outlet was listed as a known gap in
   `docs/cedh/cards/kinnan.md`, CARD-CAPABILITIES and COMBO-CATALOGUE; the Cauldron is listed in `sisay_convert.py`'s
   own docstring as "not executed"; the 300-interaction dig stop showed in round 9's metrics. All three were filed and
   left behind the architecture migration (M2 to M4), which was ordered by structure rather than by lost wins.
3. **Reviews ask "why did this deck lose?", not "could any deck have won earlier?"** A seat that loses to a faster deck
   is judged on its development. Three replays of this deal were recorded as "another deck won", with no check of
   whether Kinnan had a win before that.
4. **Tests use the owner's exact boards.** The scenarios cover the boards the owner reported, not "every engine with
   every outlet in the deck". A new outlet or a mana-fixing permanent is not tested until someone meets it.
5. **Safety limits outlived their reason.** The 300-interaction stop guarded an old watchdog; when M0 changed the
   watchdog, the guards that depended on it were not revisited.

**Process fixes.**
1. An independent win-position audit (`scripts/win_audit.py`), built from the card and combo catalogues, not from pilot
   code: for every decision state, flag any board with an unbounded engine plus an outlet or finisher the deck holds,
   or lethal on board, that was not converted that turn. It runs on every round, replay and benchmark game (the AI
   seats of the owner's games included) and appears in the round report.
2. Reviewers judge `missed_win` against the catalogues and the card text and list the unbounded resources and outlets
   on board; the pilot's own `win_found` is evidence, not the verdict.
3. A known gap that blocks a win is priority 1 and goes ahead of architecture steps; the issues register marks it.
4. Composition tests: for each deck, every engine module crossed with every outlet and finisher it can reach must win
   in a generated scenario (brief v5, section 6).
5. Every budget or stop rule names the limit it protects; when that limit changes, the rule is rechecked.
