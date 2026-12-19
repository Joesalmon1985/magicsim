# Behavioural regression register

Brief: `docs/briefs/training-methodology-v3.md` section 4. One row per confirmed substantive mistake. A row is
**fully validated** only when all of these hold: a regression test that fails on the old code and passes on the new;
the original game replayed on the new build with the same seed, seating, decklists and configuration (cell replay
with `scripts/train_round.py --only <cell>` under a new round id, compared with `scripts/compare_games.py`); and the
corrected line shown to execute in XMage (the replay itself, or a `scripts/line_bench.py` scenario when the replay
diverges before the decision). Status words: proposed / implemented / tested / replayed / fully validated.

Replays cannot pin the other seats to the old code: all four pilots run from one checkout. Where a fix has a param
switch, the other seats can be given the old behaviour through their agent config; otherwise the isolation comes
from the targeted scenario. Recorded in each row.

Game ids are the last four characters of the game folder under `runs/<round>-<cell>/`. Seeds are engine seeds.

| ID | Original game, seed, seats | Deck and cards | Root cause | Original behaviour | Expected behaviour | Original outcome | Improved outcome | Test | Status, build |
|---|---|---|---|---|---|---|---|---|---|
| R-001 | Joe's human games play-20261217-225020 / -230240 / -231539 (CommanderAILab-play); training tr-r05 gf g02-0d8e | Sisay: Selvala, Heart of the Wilds, Emiel, Derevi, Agatha's Soul Cauldron, Mount Doom | Selvala's X-mana colour split had no intent answer, so the loop executor and planner could not use her as a repeatable source (combo recognition) | AI Sisay planned only Derevi + Emiel + Cradle/Bloom Tender | Selvala counted as a net-positive source; the split keeps B/R for Mount Doom and G for her next activation | Joe won three times with the line; AI never assembled it | Scenario `scenarios/sisay/selvala-l1.toml` won on own turn 1 in XMage (36 blinks, 14 pings) | `tests/test_sisay_selvala.py` (10) | tested + demonstrated in scenario; live play pending (merged 55c2e68) |
| R-002 | open item from RESUME.md (no single game) | all: Lion's Eye Diamond, Underworld Breach, Brain Freeze; Signets | Keep rule did not recognise the one-land Breach + LED + Brain Freeze hand | one-lander with the Breach line thrown back | kept; LED never counts as general mana; {2} rocks not counted from one land | n/a | n/a | `tests/test_keep_rule.py` (3 new) | tested (merged d3f7573) |
| R-003 | scenario runs `runs/bench-selvala-s2`, `-s3` | Sisay (all decks via the lethal check) | `our_lethal_attack` summed every opponent's life against total damage, so the lethal-hold guard stopped a killing loop for an attack that could not kill all three | loop held, one opponent survived a turn | lethal only when an attacker assignment kills every opponent; loop never held when its own plan kills | won own turn 2 (scenario) | `selvala-l1-five` won own turn 1 | `tests/test_lethal_hold_split.py` (6) | tested + scenario; not a matched A/B (merged 1bdc246) |
| R-004 | tr-r07 gf-fresh-dup-RogThras+Sisay 77b9, seed 2089142107, seats Sisay2 RogThras1 Sisay1 RogThras2, seat RogThras1 rows 304-335; also e90e (gf-fresh-dup-Kinnan+RogThras, 1158747708) RogThras2 rows 346-361 | RogThras: The Unbeatable Squirrel Girl, Samut, Cryptolith Rite; opposing Spider-Woman | F-120: planner assumed new Squirrels untapped while an opposing "enter tapped" effect applied; planner and executor used different lethal tests; payment tapped attackers | 14 Squirrel Girl activations to the 500 cap, attackers tapped for mana, no attack, loss | enter-tapped read from the board; one per-opponent lethal test; attackers not tapped below lethal; no-progress guard | RogThras1 lost (RogThras2 won) | pending replay | `tests/test_rogthras_squirrel.py` (7; 6 fail on old code) | tested (merged before cf76d39); replay pending |
| R-005 | tr-r07 77b9 (as above) seat Sisay2 rows 181, 225, 280; gf-seen-single 1a75, seed 1978183741, seat Sisay row 99; 13f8 row 361 | Sisay: her own search, Agatha's Soul Cauldron, Mana Confluence | Mana plans tapped the payer (Sisay) and her spell-only mana for her own ability; the bridge cancels such payments and hides the ability for the turn (resource accounting) | searches silently failed on three turns | plans never tap the payer or spell-only mana for an ability; Cauldron pips generic; failed-search guard | Sisay2 lost | Scenario `scenarios/sisay/search-cauldron-pay.toml` fetched (not run on old code); replay pending | `tests/test_sisay_search_payment.py` (5; fail on old code) | tested + scenario (merged 2026-12-19, merge commit after cf76d39) |
| R-006 | tr-r07 gf-fresh-single a674, seed 1175073500, seats Kinnan RogThras Sisay BlueFarm, seat Kinnan rows 82-88 | Kinnan (all decks: commanders and line pieces) | F-087 fixed only for Sisay: the general attack rule sent an engine creature into a blocker that killed it for 2 damage | Kinnan died on own turn 3, recast for 2 more | engine pieces stay home against killing blockers unless the table is lethal | Kinnan lost | pending replay | `tests/test_engine_attack_guard.py` | tested (merged cf76d39); replay pending |
| R-007 | tr-r07 ia-seen-dup-BlueFarm+Sisay bf9e, seed 826793677, seats BlueFarm1 Sisay1 BlueFarm2 Sisay2, seat BlueFarm2 rows 199-212 | Blue Farm: Silence, Underworld Breach, Final Fortune; opposing Pact of Negation | Held one-turn protection not cast before an all-in verified win (F-015/F-065 family) | Breach cast with Silence in hand on a Final Fortune turn, countered, lost at end of turn | protection first when the line still pays; forced when all-in | BlueFarm2 lost | pending replay | `tests/test_protect_first.py` (4) | tested (merged); replay pending |

R-008 (added 19 Dec):

| id | behaviour | fix | test | replay / scenario | status |
|---|---|---|---|---|---|
| R-008 | Keepable paid seven thrown back (I-035; human benchmark sisay #3) | wip/mulligan-keep d3efefb (keep.py keep-paid-seven) | tests/test_mulligan_keep.py (8 fail before) | replayed on the original deal (c548 seed, dealcheck path, build 9354fa8): kept, won own turn 4 vs original loss | fully validated |

### Goldfish gate log (19 Dec)

| run | build | BF | Kinnan | RogThras | Sisay | note |
|---|---|---|---|---|---|---|
| tr-r07 | tp-b8 | 11 (5) | 6 (5.5) | 5 (9) | 2 (7.5) | round 7 reference |
| tr-r07g-b8 | tp-b8 replay | 11 | 6 | 5 | 2 | noise baseline: 19/24 same winner |
| tr-r07g-b9rc1 | tp-b9rc1 | 12 (5) | 4 (7.5) | 4 (8) | 4 (8) | engine guard on |
| tr-r07g-b9rc1-noguard | tp-b9rc1, guard 0 | 10 | 6 (5.5) | 6 (7) | 2 | 23/24 finished |
| tr-r07g-b9rc2 | tp-b9rc2 (guard off for Kinnan goldfish) | 11 (5) | 7 (6) | 2 (8) | 4 (7.5) | RogThras 4 vs 2 on identical RogThras code (rc1 vs rc2): run-to-run noise of about +-2 wins per deck at 24 seats |

Reading: before engine patch 0013, the same code gives RogThras 2-4 goldfish wins on the same deals, so single 24-game gates cannot confirm a change of 1-2 wins. Decision: deploy patch 0013 (exact replays) and repeat R-004..R-007 acceptance as deterministic A/B gates; tp-b9 is not tagged until then.

### v4 acceptance gates (19 Dec, exact replays: patch 0013 + COMMANDER_LAB_DETERMINISTIC=1, 12 goldfish games, seed 1724 round 7 layout)

Old build = tp-b8det (tp-b8 with only the planner wall-time cut made count-based). Cells: wins / median own turn.

| candidate | BF | Kinnan | RogThras | Sisay | verdict |
|---|---|---|---|---|---|
| tp-b8det (reference) | 6 / 4.5 | 4 / 6.0 | 2 / 8.0 | 0 / - | - |
| tp-b9rc3 | 5 / 4 | 2 / 6.0 | 3 / 6 | 2 / 8 | FAIL: Kinnan Finale cast into blockers (3 attackers); BlueFarm protect-first vetoed a tutored Ad Nauseam |
| tp-b9rc4 | 6 / 5.0 | 3 / 7 | 2 / 6.5 | 1 / - | FAIL |
| tp-b9rc5 | 5 / 5 | 2 / 6.0 | 3 / 6 | 1 / 9 | INCOMPLETE: Kinnan+Sisay stall (general loop after the dig cut, Finale surveilled away) |
| tp-b9rc6 | 6 / 5.0 | 3 / 5 | 2 / 6.5 | 1 / 9 | ACCEPTED as tp-b9 by the overseer, with Kinnan:wins and BlueFarm:median explained |

tp-b9rc6 explanation: 7 pairs have the same winner on the same turn, including both regressed games (Kinnan T5, BlueFarm T5) and the stalled game (Kinnan1 T5). Each of the 5 changed pairs first diverges at another seat's changed choice, not at a rule of the losing deck: Sisay's keep-paid-seven mulligan, RogThras's tutor pick, and Kinnan's fetch tie-break (Tropical Island over Breeding Pool) three times. The overseer spot-checked seen-dup BlueFarm+Kinnan: the first decision difference is Kinnan1's at turn 2; the other seats differ only in game_seq. The cause is the shared game RNG, so every seat's draws move when one seat shuffles. Per-seat RNG (engine patch 0014) is in progress, to remove this drift from future gates.
