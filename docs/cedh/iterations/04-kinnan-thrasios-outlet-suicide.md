# Iteration 04 - Kinnan goldfish: the loop was spent on Thrasios draws paid from pain lands, Finale never cast

Game: `runs/iter-04-goldfish-kinnan/20261215-073049-g01-5696/` (seat 1 Kinnan vs three inert seats). Kinnan LOST.
Row numbers are 0-based indexes in `decisions/seat1.jsonl`. "Turn N" is the decision file's `turn` field, which is Kinnan's
own turn counter (it stays N through the three opponent turns that follow), so turn N = round N. Line numbers are
`commander_lab/agents/competitive/specialists.py` as read; the tree was being committed to while I read it, so they may drift a few lines.

## 1. How and when Kinnan died

Round 17, RogThras's turn, at 3 life: `privileged/server_game_events.jsonl` lines 3745 (Ancient Tomb, 2 life), 3750
(Waterlogged Grove, 1 life), 3756 "Kinnan has lost the game" (also `game_events.jsonl` line 2347). No opponent did anything.

Life at end of round (from the timeline / observation): 40 through round 11; 37 (R12); 34 (R13); 30 (R14); 25 (R15); 17 (R16);
3 (R17 own turn); 0. From round 12 on it lost 3-5 life in every turn segment, including all three opponents' turns.

The loss is self-inflicted and comes from one thing: 33 of the 41 life points lost to lands were lost right after a
Thrasios activation (City of Brass 1, Ancient Tomb 2, Waterlogged Grove 1, Breeding Pool 2, fetches 1 each); 3 more after a
Basalt untap; the rest to fetchlands. Mana Vault never reached the battlefield (only revealed), so Mana Vault upkeep was not a factor this time.
Cause: 54 Thrasios activations and 71 Basalt untaps in the game; 44 of the 74 "loop outlet" Thrasios choices were not followed
by any payment decision (the engine auto-paid from lands, pain included), because the pool was empty (see mistake 1).

## 2. Why it never won

Timeline of the engine:
- Round 8: Kinnan cast (see mistake 3). Round 10: Fabricate fetched Basalt Monolith. Round 11: Basalt cast, and the new
  assembly fix fired: row 209 "tutor for Thrasios (kinnan_basalt missing 1)", Chord X=2 (row 210), then Green Sun's Zenith X=4 fetched
  Thrasios (rows 211-214). So the "outlets count as a missing piece" fix works. Kinnan + Basalt + Thrasios were all on board in round 11 (row 223).
- The loop then ran (kinnan_basalt "ready", 71 untaps over rounds 11-17) but only to feed Thrasios.
- Finale of Devastation was not in hand until a Thrasios reveal in round 14 (server events line ~2592, row 686 first shows it in hand).
  So round 11-14 had no Finale to cast; the earlier Thrasios draws just did not find it.
- Round 15 onward Finale was castable (it is in the legal choices at rows 747, 756, 774, 777). It was never cast and never scored as a finisher.
  The `_finale` rule needs X >= max(10, highest opposing life); opponents were at 26/26, so X >= 26 = about 28 mana.
  The board held about 14 mana at row 747. At +1 net mana per cycle (Basalt taps for 3, Kinnan adds 1, untap costs 3) that is about 14 more
  cycles = 28 loop actions, well inside the 100 cap, but the loop never aimed at it.
- Combat did its part but cannot win alone: it attacked every turn from round 3 (rows 36, 55, 74, 93...), a single opponent each swing, 2 per creature,
  5 creatures (Packbeast, Mastermind, Kinnan, Muse, Thrasios) = about 9 a swing. BlueFarm died round 15 (40 life took 7 swings); the other two were
  untouched at 26 when Kinnan died. Inert opponents never block, so the damage is real, but 120 life of opposition at 9 a turn is 13+ turns.
- Kinnan's own {5}{G}{U} activation (look at five, put a creature onto the battlefield) is in the legal list from round 15 and was never used.

## 3. First round it could plausibly have won

Round 15, Kinnan's precombat main (row 747 onward): Kinnan, Basalt, Thrasios and five creatures on board, Finale in hand, 14 mana available,
loop restart available. Keeping the loop going to about 28 mana and casting Finale with X >= 26 (GG from lands) gives +26/+26 and haste to five
or six creatures attacking three opponents. Rounds 11-14 had the engine but not the card. Evidence: row 747 plan `kinnan_basalt` stage develop, mana 14;
Finale in the legal choices at 747; `_finale` at specialists.py:512 gives -15 "hold" while X (about 12) < 26.

## 4. Biggest mistakes, ranked

### Mistake 1 (the one to fix first): the loop's target is always "Thrasios draws", Finale is never the target, and the draws are paid from pain lands

- `LoopExecutionSpecialist._target` (specialists.py:1034-1042) checks `Thrasios in battlefield` first and returns 4 * 12 = 48 loop actions.
  The `Finale in hand` branch below it is unreachable once Thrasios is out. Every turn the cap shows as "(n/48)" (rows 242-316, 325-456, 468-584...).
- 48 loop actions net only +24 mana, but the plan is 12 Thrasios draws at 4 mana each = 48 mana. `_spend_on_outlet` (specialists.py:1013-1031) fires
  "loop outlet: Thrasios activation k/12" without checking that the pool holds {4}. Result: the engine pays from lands. Rows 300, 321, 332, 380, 403 (and 39 more)
  are followed by no Pay decision; the life loss follows within the same few events (server events 3306-3322: Thrasios activation, City of Brass trigger,
  Ancient Tomb 2, Waterlogged Grove 1).
- The loop also runs mostly in opponents' turns (the memory key is Kinnan's turn counter, so one 48-step budget is shared by the next three opponent turns).
  Finale is a sorcery, so mana built in an opponent's turn is useless for it; it empties at end of step.
- The drawn cards are never cast: hand reached 14-17 and Kinnan discarded 6-9 cards at cleanup in rounds 12-17 (rows 357, 493-499, 624-629, 785-793, 910-916,
  1043-1051), including Green Sun's Zenith, Transmute Artifact, Pact of Negation, Birds, Wan Shi Tong.
- Suggested fix: (a) in `_target`, test `Finale of Devastation in hand` (or findable by a tutor in hand) before Thrasios, with target = 2 * (max opposing life + 2 - mana now)
  and require `view.my_turn and view.is_main_phase`; (b) in `_spend_on_outlet`, return nothing unless `pool_total(ctx) >= 4`; (c) do not run the loop on opponents'
  turns unless the outlet is an instant-speed one with pool covered; (d) once pool >= X + 2 with GG available, hand control to `CardAdviserSpecialist._finale` (+60).

### Mistake 2: loop stops after 7-13 actions in its own main phase, then passes to combat

Own-turn main-phase loop ends at "(13/48)" in round 12 (row 348), "(7/48)" in rounds 13, 15, 16 (rows 484, 774, 901), then the attack follows
(rows 350, 486, 778, 903). Row 777 / 902 is a "pass priority" with the loop's own untap still pending; the loop specialist deliberately skips while "a pending untap
of ours is on the stack" (specialists.py:~964) and the next decision is already declare-attackers. I do not know exactly why priority did not return
to the main phase (engine or harness behaviour); what is certain is that the one turn where Finale mattered (round 15) lost its main-phase loop after 7 actions.
Suggested fix: before passing with our own loop item on the stack in main phase 1, confirm the next decision returns to main; or re-enter the loop in main phase 2 and
treat "Finale castable this turn and X short" as a reason to hold the attack declaration (attack after Finale, which grants haste anyway).

### Mistake 3: two turns lost casting the commander

Rows 90-92 (round 6) and 115-117 (round 7): "cast the commander", then "Pick a mana color" answered Green (`choice 1`, rationale "produce the colour our hand needs"),
then pass; no Kinnan on the battlefield. Row 135-136 (round 8) answered Blue (`choice 0`) and the cast went through (server events line 691). Kinnan costs {1}{G}{U}; the colour
chooser (generalist/specialists.py:~361-367, `_color_rank` by hand pips) picked Green twice because the hand is green-heavy, and the cast cancelled. Mechanism inferred, not proven.
Suggested fix: for a commander cast or any spell being paid, choose the colour the spell's unpaid pips still need before ranking by hand pips.

## 5. Other observations

- Opening: free mulligan, then a mulligan to 6 (rows 1-3), kept a 6-card hand with 1 land / 3 fast mana (row 4). Rounds 1-5 only a land, Packbeast, Fellwar Stone, Simic Signet,
  Mastermind: slow for cEDH, but mostly dictated by the hand.
- No "Pay {4} to untap Mana Vault" prompt occurred (Mana Vault never entered play); `Pay {n}Basalt Monolith` prompts were all paid from the pool (rows 239-246 and similar).
- Plan JSON `stage` per round: `dormant` rounds 1-10, `tutor` at row 209, `develop`/`ready` alternating from row 215 (round 11) to the end; `hullbreaker_mana_vault` showed `develop` from
  round 14 (documented line only, no execution).

## 6. Decisions and latency

1059 decisions (competitive 903, deterministic 156 by the summary). Latency mean 2.17 ms, p95 3.9 ms, max 6.5 ms. 686 GAME_SELECT, 153 GAME_PLAY_MANA, 114 GAME_TARGET, 92 GAME_CHOOSE_ABILITY.
