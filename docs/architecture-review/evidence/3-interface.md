# 3. The interface to XMage: protocol, states, faults, tests

Data: all 96 recorded games of round 24 (384 pilot seats, 129,132 pilot rows). No engine was started and no code was changed.
Paths: `lab/` = `commander_lab/`; `B/` = `Mage.Client.Bridge/src/main/java/mage/client/bridge/processor/` in the engine checkout with patches 0001 to 0024; `csi/` = `lab/agents/csi/`.
**[F]** is a fact read in code or counted in records, **[I]** an inference.

## 1. Short answer

- [F] The wire works. Every checkable answer the pilot sent is the answer the server received. The engine refused no command, the wrapper forced no pass, and 2 answers came from the fallback.
- [F] The faults are in payment. 30,074 payment questions were asked; the bridge answered 30,073 itself. It gave up 15 times, and undid 12 of 18,229 plays.
- [I] By hand reading: 5 of those 12 are true interface faults, 2 are shared, 2 are false offers by the engine, 3 are pilot faults. Three further interface faults were found outside the 12.
- [F] Two causes were not in the round-24 fault notes I read: the server ignores a plan's ability index in some payments, and the bridge never taps the source of the ability being paid for.
- [I] The rate is low, but some cases cost a win. The larger cost is indirect: the pilot carries much code to guess what bridge and server will do.

## 2. The protocol

One headless client (the bridge) per seat, called over HTTP by one Python thread. Two calls matter: `pass_priority` and `choose_action`.

| Prompt | Answer | Source |
|---|---|---|
| GAME_SELECT (priority, attackers, blockers) | id, `mana:pN`, yes/no, attackers, blockers | `B/BridgePublishedQueryBuilder.java` 364-450 |
| GAME_ASK | yes/no | 106-121 |
| GAME_TARGET | id or index; "no" if not required | 660-723 |
| GAME_CHOOSE_ABILITY | index or `text` | 725-768 |
| GAME_CHOOSE_CHOICE | index or text | 809-835 |
| GAME_CHOOSE_PILE, GET_AMOUNT, GET_MULTI_AMOUNT | pile, amount, amounts | 841-872 |
| GAME_PLAY_MANA | normally answered by the bridge from `mana_plan` or auto-tap | `B/BridgeDecisionFlowService.java` 1802-1994 |

**An answer is not tied to its question** [F]. `choose_action` has no prompt number (`B/tools/ChooseActionTool.java` 50-70). It applies to whatever is pending. The state does carry `game_seq`, but the answer never sends it back.

**Names of objects** [F]. The server gives short ids `pN` per game, shared by all seats (`ShortIdRegistry.java` 14-127); `lN` is a local fallback.

- An id follows the XMage card: hand, stack, battlefield and graveyard keep it. By the rules a card that left and returned is a new object, but it has the same id.
- Tokens, copies and abilities get new ids.
- Stack ids and rules text are removed from the stack summary (`BridgePublishedQueryBuilder.java` 1064-1080), so six Flusterstorm copies look alike.
- Not checked: flipped and double-faced cards beyond second faces having their own number.

**What the state leaves out** [F] (`B/BridgeGameStateBuilder.java` 40-222, `BridgeCardFormatter.java` 186-220):

| Missing | Effect |
|---|---|
| Cost after taxes and reductions (only the printed cost) | the pilot rebuilds it from rules text (`csi/unpayable.py` 72, 175) |
| X, mode and paid cost of stack objects | guessed or remembered |
| Source and restriction of floating mana (six totals only) | "spend only on..." is lost |
| What an Aura or Equipment is attached to | inferred |
| Card types and colours, damage, owner against controller | looked up or absent |
| Other players' revealed cards | public log only (patch 0024) |
| Names of some options | 530 of 6,216 ability pickers had an option with an empty description in the server's log |

**How failure shows**:

| Event | What Python sees |
|---|---|
| Refusal | `error`, `error_code`; up to 3 sends, then fallback (`lab/seat.py` 395-419) |
| Undone cast | the next prompt with `cancelled {id, prompt, reason}`; an older pilot row shows only an unchanged board |
| "No" to a required target, or an index out of range | the first target is taken and **success** returned (`BridgeDecisionFlowService.java` 537-568) |
| Amount out of range | silently clamped (665) |
| Interaction limit | a default action, **success** and only a `warning` (290-307), which `lab/decisions.py` 138-153 drops |
| Prompt replaced before its answer | log line only (`BridgeCallbackProcessorService.java` 217-243) |
| Callback exception | the seat is marked dead (396-413) |
| Timeout | none by default (`lab/bridge.py` 31) |

`cancelled`, `warning`, `error_code` and `action_taken` are not in the recorder's "next state" (`lab/recorder.py` 161-166), so an undone play is not marked on its own row.

## 3. The conversation as a state machine

```
PRIORITY -> object chosen -> [picker] -> [mode] -> [X] -> [targets] -> [extra costs] -> PAYMENT
PAYMENT  -> plan entries -> [source's own cost, a nested PAYMENT] -> auto-tap -> pool -> other sources
PAYMENT  -> paid: ON STACK -> PRIORITY ...      or      nothing left: UNDONE -> PRIORITY + "cancelled"
ON STACK -> resolves / countered / asks ("Pay {1}?" -> PAYMENT, outside any cast)
```

| State | Holder | Weakness |
|---|---|---|
| Rules, stack, payment owed | server | reliable |
| Mana plan, ability index, convoke, failed casts | bridge (`BridgeInteractionState.java` 17-38) | replaced only when an object is chosen at priority (411-434); GAME_ASK does neither |
| "Does the bridge still hold my plan?" | pilot's mirror `csi_plan_held` (`csi/player.py` 1033-1046) | a guess; no message confirms it |
| Which spell a question belongs to | pilot memory | lost between two prompts (case 1) |
| Casts this turn, taxes | pilot counts its own proposals (1057-1092) | counts casts that never happened |
| Loops | pilot plan | the bridge sees unrelated single steps |

Ambiguous states:

1. **Plan absent, empty or used up.** An empty plan left after convoke still counts as a plan and cancels the next payment (`BridgeDecisionFlowService.java` 1860-1869).
2. **Undone or countered?** Both end at priority with nothing on the stack.
3. **After a partial combat error.** The bridge has already moved on, so the retry can answer the next prompt (`BridgeChooseActionFlow.java` 403-419) [I: not seen in round 24].
4. **After a lasting error** the seat "reads" the state with `pass_priority {}` (`lab/seat.py` 438-440), which can pass priority [I: not seen].

## 4. Measurements

Join: pilot row `game_seq` = `seq` in `privileged/server_game_events.jsonl`. 123,267 rows matched; the other 5,865 are skips, which the server does not log.

| Prompt | Pilot rows | Refused | Fallback | Repeated in the same state |
|---|---|---|---|---|
| GAME_SELECT | 100,114 | 0 | 0 | 0 |
| GAME_TARGET | 16,876 | 0 | 2 | 5 runs |
| GAME_ASK | 9,431 | 0 | 0 | 2 runs |
| GAME_CHOOSE_CHOICE | 1,337 | 0 | 0 | 13 runs |
| GET_MULTI_AMOUNT / GET_AMOUNT | 778 / 116 | 0 | 0 | 0 |
| GAME_CHOOSE_ABILITY | 479 | 0 | 0 | 0 |
| GAME_PLAY_MANA | 1 | 0 | 0 | 0 |

Not verified one by one: 479 picks by index, 184 by key, 778 multi-amounts and 1,055 combat declarations. The loop guard never fired.

| Deck | Rows | Plays undone |
|---|---|---|
| Sisay | 43,582 | 1 |
| Kinnan | 23,277 | 3 |
| RogThras | 17,958 | 3 (and 1 cut off when the game died) |
| BlueFarm | 15,882 | 1 |
| RogSi | 15,378 | 1 |
| Hashaton | 13,055 | 3 |

- Plays chosen at priority: 18,229. Undone 12 (0.07%); of 2,289 plain casts, 6 (0.26%). 11 of the 12 were in interactive games.
- Of 159,592 server questions, 36,325 (23%) were answered by the bridge without asking the pilot. Nearly all are payments or ability pickers.
- Payment as planned: of 9,300 plays paid with a `mana_plan`, 9,206 used exactly the planned sources, 79 left one unused and 15 tapped one more. 6 of the 9,300 were undone.
- Games lost to the engine: 1 of 96 (`gf-fresh-11`).

### Cases read by hand

| # | Case (seat, row) | What happened | Verdict |
|---|---|---|---|
| 1 | gf-fresh-17 s1 35 | chose Thrasios's mana; at the picker answered with the draw ability | pilot |
| 2, 3 | ia-fresh-02 s0 835, 841 | Samut {1}{R}, plan "Island, ability 1 (any colour)"; the server tapped it for {U} against {1}; {R} unpaid. Same command repeated 6 rows later | **interface** (A) |
| 4 | ia-fresh-19 s3 112 | Ad Nauseam plan both sacrifices Rograkh and taps it | pilot |
| 5 | ia-fresh-23 s2 1532 | Thrasios {4}, 2 floating, Thrasios's own mana ability free: not tapped | **interface** (B) |
| 6, 7 | ia-seen-10 s0 39, 58 | the engine offers Urza's Saga {2},{T} though Mox Amber gives nothing | false offer; the pilot did not check |
| 8 | ia-seen-15 s3 267 | Necropotence with a {1} tax; Starting Town "ability 1" gave {C}; {B} unpaid. The plan also missed the tax | **interface** (A), pilot second |
| 9 | ia-seen-19 s1 283 | Oracle cast before Lion's Eye Diamond was used, one {U} short; right on the next try | pilot |
| 10 | ia-seen-21 s2 111 | Sisay's search, five colours: her own mana ability was the fifth source and was not used | **interface** (B) |
| 11, 12 | ia-seen-22 s3 62, 72 | Chord: the plan did not name what pays Simic Signet's {1}; the bridge met a convoke entry and gave up | shared; the plan is repaired since |
| 13 | ia-seen-22 s3 138 | "Pay {1}?" for Flusterstorm: yes, with 7 mana floating; cancelled by the used-up convoke plan; Chord countered | **interface** (C) |
| 14 | gf-fresh-11, all seats | three idle bridges reported game over with no result; the game failed after 584 s | **engine or interface**, cause unknown: no raw logs kept |
| 15 | gf-fresh-24 s1 20 | Talon Gates "ability 1" paid {1} instead of {U}; another source saved the cast | **interface** (A), no harm |
| 16, 17 | gf-fresh-02 s1 1245; ia-fresh-23 s2 296 | "no" to a required target; fallback took the first | pilot |
| 18-20 | gf-seen-10, ia-seen-05, ia-seen-06 | "no more targets" is asked twice by the server | harmless |

In case 13 the opponent's Flusterstorm was a real reply, but the tax was payable. After it the pilot went on for five rows "letting our step resolve" with the Chord gone: a pilot fault of recognition.

**Rate of true interface faults** [I]: 8 events in 129,132 rows (cases 2, 3, 5, 8, 10, 13, 14, 15), or 5 of 18,229 plays (0.03%). They touch 7 of 96 games.

**Limits.** This finds commands that were not carried out. It does not find a correct command chosen on a wrong or incomplete picture of the game; those look like tactical errors. The totals describe one round.

### Causes

- **A. The server chooses the ability itself** [F]. `playManaAbilities` (`HumanPlayer.java` 1886-1935) calls `ManaUtil.tryToAutoPay` (`ManaUtil.java` 66-90). When a land has only basic and "any colour" abilities, "any colour" is not counted as able to pay a coloured symbol. If no basic ability fits a colour and generic mana is owed, the first ability is used and no picker appears. The plan's index is then never consulted. Of 407 checkable taps by a non-first index without a picker (its colour was owed), 4 paid the wrong symbol.
- **B. A source is never tapped for its own ability** [F]. Three places exclude it (`BridgeDecisionFlowService.java` 1811, 1897, 2082). In 96 games it happened 0 times. [I] XMage permits it, since it listed the plays and, in case 10, the mana ability. No plan can express it; floating the mana first with `mana:pN` is the way round.
- **C. A used-up convoke plan survives** [F]: section 3, ambiguity 1. Known as finding 77; still open.

## 5. Replay against live

| Not reproduced by `scripts/pilot_replay.py` | Consequence |
|---|---|
| What follows a different answer | after the first difference the recorded prompts no longer belong to the pilot's line (line 12) |
| `on_rejected`, `revise`, `on_skip`, the loop guard, plan completion by the seat | the repair paths are untested |
| Rows with fallback, loop guard or invalid attempts are left out (71-72) | the difficult rows are the ones missing |
| Bridge and server state (held plan, failed casts, convoke) | faults A to C cannot appear |
| Wall time | replaced by counts (`lab/replay_mode.py`) |
| Switches of the run | convoke was once not told (now by date, 33 and 53-54); round 24 needs `COMMANDER_LAB_CHOICE=explore`, which the script does not set |

[I] A replay is a good regression test of a pure decision. It cannot show that a play works. A recording should therefore hold every switch, the bridge's `cancelled` and `warning`, and the pilot's state before the row.

## 6. An independent interface test

**Feasible: yes** [I]. The parts exist; the scripted driver does not.

- **Position.** Engine patch 0011 starts a game from a file: hand, battlefield, tapped, graveyard, exile, top of library, life, starting player. Cards must be in that seat's own deck. It cannot set the stack, counters, attachments, tokens, copies, floating mana or the turn number; scripted steps must make them.
- **Driver.** A `ScriptPlayer` replaces the pilot on each seat. Each step names the expected prompt, the answer, and the expected result. It has no choice logic: an unexpected prompt is a failure.
- **Judge.** The server's own event log, not the bridge's view. Checks: taps made, stack, zones, mana left, and `cancelled` absent or present as stated.
- **Cost.** [F] 47 line scenarios with a pilot took 7.3 to 72.3 s each, median 10.9 s (`runs/bench-b14.md`); in the log a table took about 7 s to be ready. Server start was 24 s in a round-24 game. [I] A scripted test should take 8 to 12 s after start, so 28 tests take about 5 minutes on one engine.

"Exists" below means related cover, not this test. Java tests fake either the bridge or the server; none goes from Python to the server and back.

| # | Test | Expected | Exists |
|---|---|---|---|
| 1 | Cast with exact sources | those tapped, no others; on stack | line bench, indirect |
| 2 | Dual land, second colour, for {1}{B} | {B} paid | no |
| 3 | Land with "any colour" as ability 1, for {1}{R} (fault A) | {R} paid, or refused aloud | **no** |
| 4 | Starting Town ability 1 under a tax (fault A) | {B} paid, 1 life lost | **no** |
| 5 | Filter (Signet) with its {1} named | both paid | `test_bridge_payments.py`, plan only |
| 6 | Source with its own mana ability pays for itself (fault B) | paid | **no** |
| 7 | X spell, X=2, pool and lands | X=2 on the stack | line bench, indirect |
| 8 | X larger than payable | undone, told, board unchanged | no |
| 9 | Modal spell, second mode | that mode on the stack | `bf-blast-mode` (recorded row) |
| 10 | Mode question while a plan is held | question reaches the script | pending patch 0025 |
| 11 | Two targets, then "no more" | asked, accepted, right targets | no |
| 12 | "No" to a required target | refused, not the first target | no |
| 13 | Convoke with named creatures | exactly those tapped | `skip/ia-convoke-chord`, never played |
| 14 | "Pay {1}?" straight after convoke (fault C) | paid | **no** |
| 15 | Alternative cost (pitch a blue card) | card exiled, no mana used | line bench, indirect |
| 16 | Flashback against escape, both offered | the named one used | no |
| 17 | Activated ability with sacrifice | cost paid once | `ia-food-mana`, with a pilot, read by hand |
| 18 | `mana:pN`, then a spell from the pool | mana floats, then is spent | LED patch 0010, Java |
| 19 | Lion's Eye Diamond in response | hand gone, 3 mana | `LionsEyeDiamondPriorityTest` |
| 20 | Two triggers, order chosen | stack in that order | Java only |
| 21 | "May" trigger: yes, then no | each as stated | no |
| 22 | Loop of 20 steps (tap, untap) | 20 rounds, mana +20, no guard fired | `skip/mana-loop`, pilot |
| 23 | Loop with 20 escapes | payments not counted together | patch 0012, Java |
| 24 | Refused command: unknown id | error, same prompt still pending, nothing passed | Java, bridge only |
| 25 | Late answer to an old prompt | refused by number | **impossible today** (no number) |
| 26 | Spell countered by a scripted opponent | told apart from an undone cast | no |
| 27 | Target gone before resolution | fizzles; state says so | no |
| 28 | Card leaves and returns | recognised as a new object | **impossible today** (same id) |

Order [I]: 3, 4, 6 and 14 first, since they reproduce known faults, then 1, 8, 12, 24 and 26.

## 7. What this means for the design

All [I].

1. An action needs a receipt: accepted, on the stack, undone, countered or resolved, from the server's events. Today success is inferred by comparing states.
2. Send the prompt number with each answer and refuse a mismatch.
3. Give payment one owner. Today the pilot plans, the bridge executes and corrects, and the server overrides. A plan should be carried out exactly or refused with a reason.
4. Report the real cost and the payable mana from the engine. The pilot should not derive them from rules text.
5. No silent substitution. First-target, clamped amounts and default actions should be errors in training.
6. Keep bridge and server logs of failed games. Case 14 cannot be explained without them.

These changes help whichever pilot architecture is chosen. A new pilot on the present bridge would inherit faults A to C.
