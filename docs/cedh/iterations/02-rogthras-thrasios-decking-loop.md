# Iteration 02 - RogThras goldfish: Thrasios was activated until the library was empty, with Shang-Chi still on the stack

Game: `runs/iter-02-goldfish-rogthras/20261214-232506-g01-0391/` (seat 3 RogThras vs three inert seats).
Decision row numbers are 0-based row indexes in `decisions/seat3.jsonl`. "Round" is the game-log turn number as printed by
`scripts/game_timeline.py` (the decision rows use the same number in `turn`). Event numbers are 0-based line indexes in
`privileged/game_events.jsonl`.

## 1. Winner and how RogThras died

Winner: Sisay (inert seat 2), by default. Elimination order was BlueFarm, RogThras, Kinnan; Sisay was simply the last seat alive.
Kinnan (also inert) lost round 92 with "lost the game due draw from empty library" (inert seats just draw until they deck),
so the game's 199 player-turns are mostly four dead seats ticking over.

- BlueFarm died in round 7 to combat: RogThras attacked it with 24 creatures for about 29 (row 216, "attack BlueFarm with 24 for ~29 (lethal)").
- RogThras died in round 10 (its own turn) with 24 life and a perfectly healthy board: it **decked itself**. Game log event 1579:
  "RogThras lost the game due draw from empty library". Life was 24, library 0, hand 23 (`library_count` 0 at events 1571-1578).
- Mechanism: in its precombat main phase it cast Shang-Chi (row 468, event 1344), then **kept activating Thrasios's {4} ability
  with Shang-Chi still on the stack**, stacking about 30 activations on top of it (state at event 1404: stack of 30, bottom item
  Shang-Chi). Each activation draws if the top card is not a land. The stack resolved top-down, drained the library
  (25 cards in the library at row 471, 1 at event 1563, 0 at event 1571), and then the agent cycled Cloud of Faeries
  (row 584 "creature: develop Cloud of Faeries", event 1575-1576 "discards Cloud of Faeries ... activates: draw a card") with an empty
  library, which is the draw that lost the game. Shang-Chi was never allowed to resolve (it is still the bottom stack item at event 1578).
- This was the third round of the same behaviour. Round 8: 24 Thrasios activations in a row (rows 246-286; library 74 -> 50) before it
  passed priority. Round 9: 22 more (rows 367-388 plus more later; library 49 -> 26). Round 10: the rest. Total 77 Thrasios activations
  in the log (`grep -c "activates: scry 1"`). Library went 91 (start) -> 50 (end of round 8) -> 26 (end of round 9) -> 0.

## 2. RogThras's plan over the game

Mulligan: free mulligan on a 1-land hand (row 0), kept a 7 with 3 lands (row 1). Plan selected: `squirrel_girl_earthcraft`
(round 4 on), switching to `squirrel_girl_vitality_shangchi` from round 8 (row 330).

| Round | What it did |
|---|---|
| 1 | City of Brass, Rograkh from the command zone, Ragavan (rows 5-9). |
| 2 | Talon Gates, Borne Upon a Wind, Imperial Seal from exile (via Ragavan), tutored The Unbeatable Squirrel Girl (row 43, Imperial Seal). |
| 3 | Boseiju, Thrasios cast from the command zone, Elvish Mystic from exile. |
| 4 | Squirrel Girl cast (row 84, assembly "deploy for squirrel_girl_earthcraft"), Gaea's Cradle, first token-doubling activation. |
| 5-6 | Birds, Wan Shi Tong, Kinnan, Sol Ring, Squirrel Girl doublings (about 17 Squirrels in round 6). Crop Rotation (row 191-194, sacrificed Cradle, fetched Breeding Pool). Round 6 attack on Kinnan for 15. |
| 7 | Collector Ouphe, 24-creature swing killed BlueFarm. |
| 8 | Eternal Witness (returned Borne Upon a Wind), Enduring Vitality, Gamble (see mistake 2), Chrome Mox, Nature's Rhythm X=0, Pact of Negation, 24 Thrasios activations. No attack. |
| 9 | Green Sun's Zenith X=20 (found Elvish Spirit Guide), Springleaf Drum, Mox Amber, 22+ Thrasios activations, discarded 16 cards at cleanup. No attack. |
| 10 | Shang-Chi cast, then Thrasios until decked. |

Tutors used: Imperial Seal (Squirrel Girl, good), Crop Rotation (a land), Gamble (Pact of Negation, bad), Green Sun's Zenith X=20
(Elvish Spirit Guide, poor), Eternal Witness (Borne Upon a Wind). Most hands were cleaned out at cleanup by Thrasios overdrawing
(11 discards in round 8, 16 in round 9).

Lines and what they are in this list (from `data/cedh/lines.toml`, deck "rogthras"):

| Line | Outcome | `implemented` | Pieces | Notes |
|---|---|---|---|---|
| squirrel_girl_earthcraft | win | assembly | Squirrel Girl + Earthcraft (+ basic Forest, 4 Squirrels) | Earthcraft untaps the Forest for each tapped creature. |
| squirrel_girl_vitality_shangchi | win | assembly | Squirrel Girl + Enduring Vitality + Shang-Chi | |
| squirrel_girl_rite_shangchi | win | assembly | Squirrel Girl + Cryptolith Rite + Shang-Chi | |
| witness_snap_cradle | engine | assembly | Eternal Witness + Snap + Gaea's Cradle | outlet Thrasios/Chatterstorm |
| oboro_talon_cradle | engine | documented | Oboro + Talon Gates + Cradle | |

None is "executable" (no scripted loop), all are "assembly" (the agent assembles the pieces, then does not know how to finish).
There is no Thassa's Oracle, Underworld Breach or Brain Freeze in this list (checked against `decks/benchmark/cedh-pod-v1/rogthras.txt`).
The realistic win conversions are (a) just attacking with a huge Squirrel army (Squirrel Girl doubles the count and the
agent did get to 50+ Squirrels by round 8), optionally with Samut, Hazoret's Champion for haste, and (b) the Earthcraft/Squirrel Girl loop
to make unlimited Squirrels. I could not see the cost of Squirrel Girl's doubling ability in the data I read.

Combo pieces over time: Squirrel Girl on the battlefield from round 4 (alive until the end of the game log); Enduring Vitality in play
round 8 (drawn by a Thrasios reveal, event 814, cast event 827); Earthcraft in the library until it was revealed by Thrasios in round 9
(event 1190, in hand from row 409); Shang-Chi in the library until round 9 (event 1208, in hand from row 415); a basic Forest on the
battlefield by round 8 (row 330 board).

## 3. The first round it could plausibly have won

- Strongest case, round 8, row 340: Gamble resolved with 5 mana available (plan `mana: 5`) and a legal target list of 52 cards that
  includes Earthcraft (p94) and Shang-Chi. Squirrel Girl was on the battlefield since round 4, and a Forest was on the battlefield by
  row 330. Earthcraft ({1}{G}) would have completed `squirrel_girl_earthcraft` in that main phase; at the latest the win is available
  in round 9. The agent took Pact of Negation instead.
- Without any tutoring, round 7: 24 Squirrels killed BlueFarm (28 life) in one swing; Kinnan was at 23 and Sisay at 37. By round 8
  it had about 50 Squirrels, so two more swings (round 8 + 9) were enough to kill both remaining opponents by plain combat. It
  did not attack in rounds 8, 9 or 10: there is no "Select attackers" decision after row 216. I believe the Squirrels were being
  tapped for mana (Enduring Vitality gives creatures a mana ability, cast in round 8), funding the Thrasios spam, but I did not verify this.
- Hard evidence of a missed win: round 10, row 468. Hand: Earthcraft, Shang-Chi, Samut Tyrant, Snap, Cryptolith Rite, Commandeer,
  Force of Will, Oboro. Legal actions included "Earthcraft cast p94" and "Shang-Chi cast p138". Squirrel Girl, Enduring Vitality, a Forest
  and 125 mana ("plan mana: 125") were on hand. Either card would have completed a catalogued win line; it chose Shang-Chi, then
  could not cast Earthcraft because its own Thrasios activations (rows 471+) left Shang-Chi on the stack.
- Round 9 (rows 409-415): both pieces were in hand but the agent was mid-Thrasios-stack, so no sorcery-speed spell was castable.

## 4. Biggest mistakes, ranked

### Mistake 1: Thrasios activated without limit (loses the game)
Rows 246-286, 367-388, 471-583. Rationale on every one: `card_adviser: [card_adviser] Thrasios: turn spare mana into cards;
[activated] draw with spare mana`, score 2.0 + 0.5 (the competitive hand-off for non-line cards).
- `commander_lab/agents/competitive/specialists.py:562-565` scores Thrasios +2.0 whenever it is our turn (`ok = ... or ctx.view.my_turn`)
  with no check on library size, no check on the stack, no cap on activations, and no check that a stronger play is pending.
- `commander_lab/agents/generalist/specialists.py:980-981` adds "draw with spare mana" (+0.5 precombat, +2.0 postcombat/end of opponent's turn).
- The combo loop code has a guard, `thrasios_keep_library` (default 5) at `specialists.py:982-984`, but this free-standing "spare mana" path has none.
- Fix: in `specialists.py:562`, require `not view.stack`, `view.me.library_size > ctx.p("thrasios_keep_library", 20)` (a hard floor of about 15),
  a per-turn activation cap (the file already counts activations in `ctx.memory.activations`, see line 548), and only when no line piece is castable now.
  Also stop activating while one of our spells is on the stack. Also forbid cycling (Cloud of Faeries) and any draw when `library_size <= 1`.

### Mistake 2: Tutors chose "protection" and "mana" over the combo piece
- Row 340 (round 8), Gamble: choice Pact of Negation, `cedh_target: tutor target Pact of Negation: protection` (score 18.0, the winning
  contribution, with `plan.stage = tutor` for squirrel_girl_vitality_shangchi). Earthcraft was in the legal list (p94, index 12), and the
  plan said the line was missing one piece. Row 330 had previously said "assembly: tutor for Shang-Chi", but the target specialist
  (`cedh_target`) does not consult the plan for Gamble's target, only the card's static role.
- Row 437 (round 9), Green Sun's Zenith X=20: picked Elvish Spirit Guide ("mana development", score 6.0) from a list of 6, none of which
  was a line piece; the real use of a 21-mana GSZ was lost. GSZ (row 363) was also chosen by assembly with rationale "tutor for Shang-Chi
  (missing 1)", but Shang-Chi is not green-creature-searchable by this prompt; the tutor target logic (`tutor_can_find`, `specialists.py:404-411`)
  evidently accepted it anyway.
- Row 342, Chrome Mox imprint: exiled Sowing Mycospawn (row 338), fine. Row 341 Nature's Rhythm X=0 (row 331) wasted a tutor for nothing: it announced X=0 with 2 mana left.
- Fix: when a line is in TUTOR stage and the tutor can find the missing piece, `cedh_target` (the file `specialists.py` around 395-420) must
  score the missing piece well above the generic "protection" role score (18.0); and Nature's Rhythm should not be cast at X=0.

### Mistake 3: Plan stage never reached "ready" even with a winning piece castable
Row 468, round 10: lead `assembly: deploy Shang-Chi ... squirrel_girl_vitality_shangchi` score 7.0. `plan.lines` shows
`squirrel_girl_earthcraft: develop` although Squirrel Girl, a basic Forest and Earthcraft (in hand, castable) were all there. All three
catalogued win lines are `implemented = "assembly"`, so even when assembled there is no finishing script: the plan only "develops".
Then the fatal Thrasios spam used the leftover mana. Fix: add an executable finish for the Squirrel lines (cast Earthcraft first, since it is the
cheaper one-piece completion; then loop Earthcraft untap / Squirrel Girl activation to a fixed squirrel count; then attack with everything
including Samut). Also: attack with the whole Squirrel army each turn from round 8 (see section 3).

## 5. Decisions and latency

- 585 decision rows for seat 3 (416 from the "competitive" source with a latency, 169 from the "deterministic" forced/pass source with no latency).
- `latency_ms` over the 416 rows that have one: mean 2.96 ms, median 2.8 ms, p95 4.7 ms, max 32.4 ms. (Very fast; the game took 144 s wall clock
  for 199 player-turns across all seats.)
- 0 invalid decision attempts.
- Game ended at turn 199 (about 92 rounds), because nobody else was left to lose except by decking.

## Caveats (what I did not verify)
- I did not read `plans.py`/`combo.py` for why `squirrel_girl_earthcraft` never reached `ready`/`risky`; the table above only
  uses the logged `plan` JSON.
- The attack-less rounds 8-10 explanation (Squirrels tapped for mana) is a hypothesis; I only know there was no attack decision.
- The exact cost of Squirrel Girl's doubling ability and whether the Earthcraft loop would produce haste were not checked.
