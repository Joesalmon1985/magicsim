# Iteration 04 - RogThras goldfish: the whole Squirrel army was sent at one player each turn, so the win took a turn longer than it had to

Game: `runs/iter-04-goldfish-rogthras/20261215-073304-g01-a038/` (seat 3 RogThras vs three inert seats).
"Round N" is RogThras's Nth turn as printed by `scripts/game_timeline.py` (decision rows use the same number in `turn`).
Row numbers are 0-based indexes in `decisions/seat3.jsonl`; event numbers are 0-based line indexes in `privileged/game_events.jsonl`.
Everything below was read from those two files; "unverified" marks inference.

## 1. How it won, and the plan

Winner RogThras by combat, round 12 (the 42nd player-turn; round 11 was the second kill). Kill order BlueFarm (round 10, 57 attackers),
Kinnan (round 11, 71 attackers for ~84), Sisay (round 12, 77 attackers for ~90). All three kills were big Squirrel-token swings. It never
ran a combo loop. Final life 35, library 54, so no decking. Squirrels 3 (round 8) -> 63 (round 9) -> 64-65 after that.

| Round | What happened |
|---|---|
| 1-2 | Sol Ring, Rograkh, Tropical Island, Eternal Witness. Attack skipped in round 2 (1 creature, ~0 damage; fine). |
| 3-5 | Thrasios cast from command zone, Training Grounds, Elvish Spirit Guide; chip attacks with 2-4 creatures. First Thrasios use round 4. |
| 6-7 | Marwyn, Mystic Remora, Sowing Mycospawn kicked (fetched Cradle, row 176); Chord of Calling attempted at X=4 (row 132) and X=7 (row 167) but no cast event exists in either turn (events show only the round 8 cast). Cause unverified; likely GGG not payable. |
| 8 | Chord X=9 (row 216) tutored The Unbeatable Squirrel Girl (row 222, "combination piece", score 24.5) and put her onto the battlefield; 1 doubling. |
| 9 | 4 more doublings (rows 257, 259, 261, 264) -> 63 sick Squirrels. Then Chrome Mox, 3 Thrasios, Mockingbird (copied Rograkh, legend rule, row 283), nothing else. |
| 10 | GSZ X=13 for Enduring Vitality (row 318), Wan Shi Tong, Earthcraft, Rhystic Study, 3 Thrasios; attacked BlueFarm with 57 (row 338). |
| 11-12 | Birds, Biomancer's Familiar; Crop Rotation; one-player swings (rows 369, 390). |

Tutors: Sowing Mycospawn -> Gaea's Cradle (row 176, good); Chord X=9 -> Squirrel Girl (good, but see mistake 2: late); GSZ X=13 -> Enduring Vitality
(row 318, a 3-drop for 14 mana); Crop Rotation -> City of Brass (row 384, pointless); Chrome Mox imprint Commandeer. Fetchlands fetched Dryad Arbor,
Volcanic Island, Island etc.

## 2. First plausible win, and the Squirrel Girl finish

Opponent life by round (start of RogThras's turn): round 8 B33/K29/S35; round 9 33/29/24; round 10 33/29/6 (Sisay took 18 from 10 attackers in round 9).
- Round 9: not winnable. 63 of the 73 creatures were summoning sick; real attack was 10 creatures for ~18 (row 289).
- Round 10 (first plausible win): 120 -> 68 total opponent life. Creatures that could attack: 64 Squirrels, Thrasios 1, Elvish Spirit Guide 2,
  Marwyn 3, Mycospawn 3, Squirrel Girl 4, Witness 2, Dryad Arbor 1 = about 80 power, enough for 33+29+6 = 68 if split exactly. But the agent tapped
  7 Squirrels and every non-token creature for mana (Enduring Vitality makes creatures tap for mana; snapshot at event 989 shows them tapped) and
  attacked with 57 power, all at BlueFarm (33 life): 24 damage wasted.
- Round 11 (certain win missed): after BlueFarm died, Kinnan 29 + Sisay 6 = 35 life against ~84 power (row 369). It sent all 71 at Kinnan (ended at -55).
  Splitting 29+ at Kinnan and 6+ at Sisay wins in round 11, not round 12.
- Never assembled: Squirrel Girl + Earthcraft did exist together from round 10 (Earthcraft cast row 327, event 965; Forest and 57+ untapped Squirrels on
  board). Squirrel Girl + Vitality existed (Vitality came off GSZ), but Shang-Chi and Cryptolith Rite never appear in any RogThras zone (unverified where they
  were; presumably library: 54 cards left). So Vitality/Rite + Shang-Chi was never a real option; Earthcraft was, and the agent never activated it.

Card texts (catalogue): Squirrel Girl {1}{G}{G}{G} 4/4 Squirrel: "enters or attacks: create a 1/1 Squirrel" and "{1}{G}{G}{G}: create X 1/1 Squirrel tokens, X = Squirrels you control".
Earthcraft {1}{G}: "Tap an untapped creature you control: Untap target basic land." Enduring Vitality {1}{G}{G} 3/3: "Creatures you control have {T}: add one mana
of any color." Shang-Chi {1}{G}: "You may activate abilities of creatures you control as though they had haste. {T}: add two mana of one colour, only for
creature abilities." Cryptolith Rite {1}{G}: same mana grant as Vitality. Samut, Hazoret's Champion {1}{R}: creatures have haste. Finale of Devastation {X}{G}{G}: X>=10 gives +X/+X and haste.

Loop the agent would have to script (Earthcraft version; Squirrel Girl herself is a Squirrel). Prereqs: Squirrel Girl, Earthcraft, one untapped basic Forest, 4 or more creatures
that are Squirrels (or any creatures, to tap) and the first 1GGG available:
1. Tap Forest for G. Tap an untapped Squirrel to Earthcraft: untap Forest. Tap Forest for G again. Repeat once per untapped creature. (Earthcraft's cost is not a {T}
   ability, so summoning-sick tokens can pay it.) With N untapped creatures that is N+1 G.
2. Pay {1}{G}{G}{G} (4 of that G) and activate Squirrel Girl: N new untapped Squirrels (X = total Squirrels). Resolve.
3. The N new tokens are untapped, so repeat step 1 with them: another N+1 G, net positive once N >= 4. Each round at least doubles the army. Stop at a chosen N.
4. Keep the old, non-sick Squirrels untapped: only tap new tokens for Earthcraft, so they can still attack.
Is it unbounded? Yes in mana and bodies, bounded only by the number of repetitions you script (mana floats away at end of phase, so do it in one main phase). It is not
instant lethal: the tokens cannot attack the turn they appear (Shang-Chi's haste is for activated abilities, not attacking). To kill the same turn you also need Samut,
Hazoret's Champion in play, or Finale of Devastation at X>=10 (needs the mana from the loop; Cradle plus the tokens easily pay it). Otherwise the kill is the next turn's swing,
which in a goldfish is lethal against all three at once (one must split attackers). With Vitality/Rite + Shang-Chi the same loop works with creature taps for mana instead of Forest
(Shang-Chi lets sick tokens tap), but Shang-Chi was never available here. Real-pod caveat: one turn cycle gives opponents a window for a sweeper; I did not model it.

## 3. The biggest mistakes, ranked

1. **One defender per attack, huge overkill (cost: a full turn; the win could be round 11, possibly round 10).** Rows 338-339 (round 10, 57 for ~57 vs BlueFarm at 33), rows 369-370
   (round 11, 71 for ~84 vs Kinnan at 29 while Sisay sat at 6), rows 390 (round 12). Rationale "attack ... (lethal)" in each; `_choose_defender` then sends every attacker to the one planned
   defender. Cause: `plan_attack` (commander_lab/agents/generalist/combat.py:224) scores one defender at a time with the whole "everyone" set (combat.py:258 lethal test, plan built at :276),
   and its spread step (:283-299) only reassigns attackers that were left out of the best set; when the best set is all attackers nothing is left to spread. Specialist glue:
   commander_lab/agents/generalist/specialists.py:522-535 (declares `attackers: all` when all go to one defender), `_choose_defender` at :536.
   Fix: after choosing the lethal defender, keep only the cheapest attackers whose predicted damage covers that defender's life (sort by damage descending), then hand the remainder to the
   next-lowest-life opponents in order, repeating while the remainder is lethal for another opponent; fall through to the existing spread for leftovers. Add a goldfish test with 80 power
   vs 33/29/6 expecting a three-way split.
2. **Mana and bodies spent before combat (cost: round 10 win).** Round 10 rows 315-336: GSZ at X=13 (row 316 "largest X we can pay: 13 (mana 14, fixed 1)") to fetch a 3-drop (Vitality),
   Wan Shi Tong X=3, Earthcraft, Rhystic Study and 3 Thrasios paid by auto-tapping creatures and Squirrels after Vitality entered. Result: 7 Squirrels and 8 other creatures tapped,
   57 power instead of about 80. Responsible: the X rule (generalist/specialists.py:1226-1236 spends all available mana on X) and no combat-first rule when lethal is near.
   The engine chose the tapping order (the agent never answered a payment choice for those taps). Fix: in `_amount` cap X at the mana value of the best target actually wanted (a CCA
   target lookup: Vitality = MV3), and add a "keep creatures untapped when attack power >= remaining opponent life" gate to casts/activations in precombat main.
   Related: Squirrel Girl's doubling stopped at 4 in round 9 (rows 257-264) and the "make tokens" ability is capped by `activation_cap_per_turn = 3`
   (generalist/specialists.py:946, config configs/agents/cca-001.toml:91, the 4th was after one earlier use). With 10+ mana still floating after the 4th doubling
   (rows 270-286 spent on Thrasios, Mockingbird), the cap likely left a round-10 kill on the table (Cradle alone was worth ~70 G after the board grew; unverified whether it was
   already tapped). Fix: exempt Squirrel Girl's ability from the cap (e.g. a catalogue hint `uncapped` read at :946) or script the loop below as an "executable" line.
3. **Late Squirrel Girl (cost: ~2 turns) and wasted Chord attempts.** Chord X=4 at round 6 (row 132) and X=7 at round 7 (row 167) both ended with no cast event;
   Squirrel Girl was MV4 and in reach from round 6. Responsible: assembly picks the Chord (specialists "assembly" rationale rows 131, 166) and sequencing announces X from raw mana
   (generalist/specialists.py:1226) without checking the GGG colour requirement (cause unverified). Fix: before casting Chord/GSZ, check coloured pips against the available sources
   (Cradle counts only with creatures), and prefer the cast at the opponent's end step with convoke, as the card notes already say (docs/cedh/cards/rogthras.md Chord row).
Minor: round 12 Crop Rotation sacrificed the only basic Forest (row 382, "lowest value Forest 0.8") to fetch City of Brass (row 384): this breaks the Earthcraft line; harmless
here because the game was already won. Mockingbird copied Rograkh (row 283) for nothing.

Checks requested:
- Gaea's Cradle was never sacrificed (it entered round 7 and stayed). Collector Ouphe was never cast. Attacks: only round 2 was skipped (1 creature, 0 damage); none after.
- Thrasios guard (`CardAdviserSpecialist._thrasios`, commander_lab/agents/competitive/specialists.py:589-612): worked. Activations per round: r4 1, r5 3, r6 2, r7 3, r9 3, r10 3, r11 3, r12 1;
  no stacking over a spell, library never below 54, hand never above 8 at cleanup. No decking. Over-restriction: mild. It did not cost this game (it is never the bottleneck: 3 x 4 = 12 mana
  per turn, and the hand cap of 8 stopped round 8), but if Thrasios becomes a real outlet in a loop the `cedh_loops` bypass at the top of `_thrasios` must trigger.

## 4. Decisions and latency

395 decisions in seat3.jsonl: 253 competitive (CCA specialists), 142 deterministic engine/forced (rationale "forced" or "engine lists no playable"). Latency is recorded for the 253
competitive rows only: mean 3.17 ms, median 2.6 ms, p95 7.1 ms, max 13.6 ms. Over all 395 rows (missing as 0) mean is 2.03 ms. Whole game 56.3 s wall clock (summary.md).
