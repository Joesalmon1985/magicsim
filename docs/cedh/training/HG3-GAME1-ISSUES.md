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

**Fix.**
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

All three go on `wip/arch-mig` after M4 (one code branch at a time). I-048 and I-049 are pilot code and come first:
they turn three lost wins into wins on this deal. I-047 needs an engine patch and rebuild, so it goes last, when no
replay is using the live engine.
