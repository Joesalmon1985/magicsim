# Iteration 08, pod 2 - Blue Farm pays 18 life into Necropotence in its main phase, discards 11 of the cards at cleanup, and dies at 2 life

Game: `runs/iter-08-pod-2/20261215-081103-g01-eb72/` (seat 0 BlueFarm, 1 Kinnan, 2 Sisay, 3 RogThras). RogThras WON, 32 player-turns,
127 s. Row numbers are 0-based indexes in `decisions/seatN.jsonl`. "turn" = the decision rows' `turn` field (the timeline's
"Round" label can differ by one). Line numbers are as read under `commander_lab/agents/`. Unsure items are marked.

## 1. How and when RogThras won
Combat with The Unbeatable Squirrel Girl, not a combo card pair. Chord of Calling X=4 fetched Squirrel Girl on turn 5 (rows 181-183).
Her "{1}{G}{G}{G}: create X tokens, X = Squirrels you control" doubled the army (rows 231, 234 turn 6; 279-285 turn 7; 349 turn 8),
Phantasmal Image copied Selvala (row 311), Biomancer's Familiar and Shang-Chi added mana and bodies. Turn 8: 34 attackers into Sisay
"for ~38 (lethal)" (row 421; Sisay 26 -> -12). Turn 9: 46 attackers into Kinnan "for ~51 (lethal)" (row 459). Plan field showed
`squirrel_girl_vitality_shangchi: ready` on turns 8 and 9 (rows 412, 436), but the win was the alpha strike. Elimination order
BlueFarm (turn 8, Sisay's swing) > Sisay (turn 8) > Kinnan (turn 9). Nobody ever interacted with RogThras (37 life all game).

## 2. Seat arcs
- BlueFarm (0): the one real failure. Turn 1 it cast Lion's Eye Diamond and Rain of Filth with no Breach in hand (rows 6, 12; the
  card adviser text on both said "only inside a line"), Tataru Taru, then Necropotence on turn 3 (row 60) with 3 lands. Paid
  6 life a turn on turns 3, 4 and 5. Never saw Oracle, Consultation or Tainted Pact. Held Breach + Brain Freeze + Ad Nauseam on turns 6-7
  but those lines are `implemented = "documented"` in `data/cedh/lines.toml` (only the two Oracle lines execute), so the plan
  sat at "dormant/tutor". Stuck on 5 lands. Smothering Tithe turn 5 made 12 mana by turn 7, used on Kraum alone at 2 life (row 348).
- Kinnan (1): free mulligan, Crop Rotation turn 1, Grim Monolith, Tezzeret, commander turn 4, Imposter Mech / Clever Impersonator
  copying Sisay. RogThras' Collector Ouphe (turn 4) put every Kinnan line at "blocked" from turn 5 to the end (plan rows 146+).
  It paid 4 life a turn to Ancient Tomb + two pain lands and was never a threat. Died turn 9.
- Sisay (2): mulligan to 6 then bottom a card; dorks into Selvala and commander turn 4; hit Kinnan for 5, then BlueFarm every turn
  and killed it on turn 8 (sensible: weakest player). Fierce Guardianship attempted 4 times, never cast (4.2). Died to the alpha.
- RogThras (3): clean. Mana dorks, Spellseeker, Collector Ouphe, Chord for Squirrel Girl, Thrasios turn 6, Invasion of Ikoria turn 8.
  Cyclonic Rift (single-target, row 223-225) on Selvala was a fair tempo play. Held Pact of Negation, Flusterstorm, Snap unused
  (correct: no threat worth it, and Pact was never cast).

## 3. Combo attempts and interaction
- BlueFarm: zero combo attempts. `oracle_consultation` stayed `dormant` all game (Oracle never in hand). No Oracle lines to mis-sequence.
- Kinnan: `kinnan_basalt` / `nyxbloom_*` all "blocked" by Collector Ouphe from turn 5. Basalt was tutored with Trophy Mage turn 7
  (row 247) and cast turn 8 (row 308) into the block anyway; Chord of Calling X=2 took Thrasios turn 6 (rows 199-201).
- Sisay: `marvin_ioreth` and `selvala_tyvar_emiel` dormant. No attempt.
- Interaction that did happen: BlueFarm's Snapback on Sisay's commander turn 6 (row 308; reasonable at 10 life, but the two earlier
  tries rows 256, 272, 297 aborted, see 4.2); Lavinia countered RogThras' Mox Diamond (seq 936, a static); RogThras' Rift on
  Selvala. No Force of Will / Pact was spent on a non-threat; none was cast at all.

## 4. Biggest mistakes, ranked
1. Necropotence as a main-phase life sink (seat0 rows 60-75, 130-141, 211-222, turns 3-5).
   Rationale each time: "card_adviser: Necropotence at N life, K this turn" (score 3.0). Six activations at PRECOMBAT_MAIN, three turns:
   40 -> 22 life. The exiled cards return at the end step, after sorcery-speed play is over, so BlueFarm discarded 11 cards at
   cleanup (events seq 319, 535, 732: Offer, Flood Maw, Opposition Agent; Rite of Flame, Cabal Ritual, Fellwar Stone, Bowmasters;
   Mox Opal, Mana Vault, Faerie Mastermind, Gleaming Splendor) while stuck on 4-5 lands. Combat then took it from 21 to 2 by turn 7.
   Rule: competitive/specialists.py:579-587 (cap `necro_per_turn` 6, floor `necro_life_floor` 14 only). Also the cast itself
   (row 60) is scored by the generic "card-advantage engine" role (roles.py:126, priority 9) with no line to feed.
   Fix: only activate in our own end step (or the opponent's end step before our untap); never above hand size 7 minus cards in
   hand; require an executable line with a missing piece in the library (here Oracle/Consultation/Pact), and a life floor that
   scales with the table's visible power (about 25 against two attackers); do not cast it at all with no such piece.
2. Free and alt-cost spells never get cast: `generalist/specialists.py:1176-1180` always chooses the normal cost.
   Sisay rows 158, 214, 338, 347 (Fierce Guardianship; the free "via commander" option was offered, e.g. row 214), BlueFarm
   Snapback rows 256, 272, 297. Each time the spell shows on the stack for one row and then vanishes with no cast event
   (Fierce Guardianship appears in no cast event for Sisay). Sisay had 1 untapped land on rows 338-347, so it could not pay
   {2}{U}. Row 347 was Squirrel Girl's trigger over Invasion of Ikoria on RogThras' own decisive turn. Fix: pick the free option
   whenever the normal cost is not payable right now (`ManaPlan.can_pay`) or the commander is on the field.
3. Kinnan tutors into a blocked line (rows 199-201, 247, 316) and has no Plan B against Collector Ouphe. `plans.py` marks the line
   BLOCKED correctly, but `cedh_target` still calls Basalt a "combination piece" (score about 24). Fix: when the best line is
   BLOCKED, tutor targets and Chord/Trophy Mage X should go to the answer (an enchantment/artifact removal if the 99 has one;
   unsure what it has) or to a threat; also stop paying 4 life a turn to Ancient Tomb/pain lands without a plan.
   Minor items: BlueFarm cast LED + Rain of Filth on turn 1 for nothing; BlueFarm repeated "develop Valley Floodcaller"
   rows 35, 44, 54, 61, 129, 157 with no cast event until turn 6 (unsure why); row 116 blocker `p343` rejected by the engine
   (a hand card chosen as a blocker; fallback passed, 2 invalid attempts in the summary).

## 5. Decisions and latency (latency_ms from decision rows; deterministic rows carry none)
| seat | deck | rows | competitive / deterministic | mean ms | p95 ms | max ms |
|---|---|---|---|---|---|---|
| 0 | BlueFarm | 401 | 359 / 41 (+1 fallback) | 3.0 | 4.7 | 6.2 |
| 1 | Kinnan | 392 | 123 / 269 | 3.3 | 5.1 | 15.2 |
| 2 | Sisay | 386 | 225 / 161 | 2.7 | 4.5 | 7.4 |
| 3 | RogThras | 464 | 205 / 259 | 4.6 | 6.6 | 15.3 |
Invalid decision attempts: 2 (both seat 0, row 116). No latency problem.
