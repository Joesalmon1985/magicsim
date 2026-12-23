# Outstanding issues register

Brief: `docs/briefs/training-methodology-v3.md` section 8. Every confirmed or credible problem not yet fixed and
validated, with its blocker if it cannot be fixed. Root-cause IDs (F-NNN) are in `FINDINGS.md`; fixed and validated
cases move to `REGRESSION-REGISTER.md`. Sources: round 7 reviews (`runs/tr-r07/verdicts/`), overseer checks.

Status: open / in progress / blocked (with the blocker) / fixed -> R-NNN.

| ID | Deck(s) | Problem | Evidence | Class (brief s.7) | Status |
|---|---|---|---|---|---|
| I-001 | RogThras | F-119: line planner flips target line turn to turn, holds lines whose missing pieces no tutor reaches, spends development mana off-line; Cradle loop that nets 0 gets no step to add creatures. Main reason RogThras goldfish is turn 9. | r07 RogThras-gf reviewer, about 11 of 19 seats | poor development planning | open (top goldfish priority) |
| I-002 | Blue Farm | F-046: Gifts/Intuition piles valued as if every piece arrives; Vampiric Tutor took Gifts while the planner named Oracle + Tainted Pact (69d3 rows 123-139) | r07 BlueFarm-gf: 4 seats | tutor selection | open |
| I-003 | all | F-076: mulligan chains and thin one/two-land keeps | r07: BlueFarm-gf 3, Sisay-gf 4, RogThras-gf 1 | mulligan | open |
| I-004 | Blue Farm | Self-elimination: Final Fortune cast on a pile naming Breach not in hand (e534 rows 101-143); Ad Nauseam cast in goldfish at p=0.14 | r07 BlueFarm-gf 1 seat (F-081/F-006/F-015) | self-elimination | open |
| I-005 | Blue Farm | Beseech/Mox Opal payment order still fails: Mana Vault untap tapped the B source, Beseech never offered (dff9 rows 256-265); tp-b8 fix did not hold | r07 BlueFarm-gf 1 seat | resource accounting; recurrence | open (recurrence: find why the tp-b8 test missed it) |
| I-006 | Kinnan | F-071/F-070: upkeep payments, Mana Vault untaps and land/fetch choices tap or fetch the wrong colour; Kinnan a turn late | r07 Kinnan-gf 3 seats (521b x2, e1f9) | resource accounting | open |
| I-007 | Kinnan | F-075: selector retries an unpayable spell (Chord of Calling GGG three times) | r07 Kinnan-gf 2 seats | resource accounting | open |
| I-008 | Kinnan | F-094: Chrome Mox imprinted blue with three green cards in hand; Kinnan never cast (1a75) | r07 Kinnan-gf 1 | card knowledge | open |
| I-009 | Kinnan | F-121 (new): Transmute Artifact difference declined on a fixed total >= 3 (competitive/specialists.py ~1362) with 2 mana untapped (90a4 rows 99-104); also a674 | r07 Kinnan-ia, Kinnan-gf | card knowledge | open |
| I-010 | Kinnan | F-122 (new): verified plan names a tutor target not in the library (38a0 rows 462-471) | r07 Kinnan-ia 1 | combo execution | open |
| I-011 | Kinnan | F-123 (new): refused Basalt Monolith cast not retried, mana spent elsewhere (af89 rows 105-106) | r07 Kinnan-ia 1 | combo execution | open |
| I-012 | Kinnan | F-017: verified plan dropped for a harmless stack object (Kraum trigger, Mystic Remora); recurrence after tp-b8 fix | r07 Kinnan-ia 2 (a211 r216, 7888 r252) | combo execution; recurrence | open |
| I-013 | Kinnan | F-055: Endurance evoked pitching Finale of Devastation (the finisher) | r07 Kinnan-ia 2 (9d4a 147-149, c852 185-186) | card knowledge | open |
| I-014 | all | F-028: Voice of Victory / Grand Abolisher leave no window; Subtlety legal against Abolisher and passed (eb18 221-222); Boseiju named as answer to a creature | r07 Kinnan-ia 5 | threat assessment / interaction timing | open |
| I-015 | Kinnan | F-060/F-068: engine idle or one dig a turn with mana spare | r07 Kinnan-ia 3 | development | open |
| I-016 | all | F-027: free counters spent on low-value spells | r07 Kinnan-ia 2; earlier rounds | interaction timing | open |
| I-017 | Sisay | Development planner plans one search a turn (g04-a674: Derevi searched, then cheap casts instead of the Emiel search) | r07 Sisay-gf 1 (plausible) | development planning | open |
| I-018 | Blue Farm | Deafening Silence not modelled in the Blue Farm win search (g06, 9d4a) | r07 BlueFarm-ia 2 | state modelling | open |
| I-019 | Blue Farm | Tutor/fetch order ignores Oracle's UU (F-053, F-054/F-070) | r07 BlueFarm-ia 2 | resource accounting | open |
| I-020 | Blue Farm | Collector Ouphe-locked Mana Vault untapped for {4} (F-010), two own turns lost (4e97) | r07 BlueFarm-ia 1 | state modelling | open |
| I-021 | all | F-014: Gamble's random discard hits a key card (Squirrel Girl fa96, Tainted Pact); recurrence after tp-b7 fix | r07 RogThras-gf 1, BlueFarm-ia 1 | card knowledge; recurrence | open |
| I-022 | Blue Farm | Cavern of Souls names Human while Oracle is held (d0d9 row 41) | r07 BlueFarm-ia 1 | card knowledge | open |
| I-023 | Blue Farm | d0d9: a third spell cast first enabled the opponent's free Mindbreak Trap while Silence was held (not covered by R-007) | r07 BlueFarm-ia | interaction timing | open |
| I-024 | all | Stack order audit: records list the stack top first; some CSI comments assume top last | RESUME.md | state modelling | open |
| I-025 | all | Countering an opposing The One Ring to keep a kill available is not implemented | RESUME.md | interaction | open |
| I-026 | all | Seed replay cannot hold the other seats at the old code (one checkout runs all four pilots) | methodology | infrastructure | blocked: needs per-seat code isolation; mitigated by param switches and line_bench scenarios |
| I-027 | Sisay | F-085 recurrence: Mount Doom ping paid by auto_tap; the generic "Pick a mana color" answer fails the payment and the bridge hides Doom for the turn, about 1 ping a turn with a 28-ping kill computed (bf9e Sisay1 rows 366-372, overseer-verified; 13f8 Sisay1 rows 450-454) | r07 Sisay-ia 2 | combo execution; recurrence | in progress (wip/mana-cushion) |
| I-028 | RogThras, Kinnan | Finale of Devastation paid by tapping the attackers it counted (Cryptolith Rite), then Samut tapped for a Sol Ring: one attacker left (d0d9 RogThras2 rows 375-388, overseer-verified) | r07 RogThras-ia 1 | combo execution | in progress (wip/mana-cushion) |
| I-029 | all (owner rule) | Joe 19 Dec: once infinite mana is available make at least 50 of each colour before spending; Finale with infinite mana at X = 500 | owner request | combo execution | in progress (wip/mana-cushion) |
| I-030 | RogThras | Verified win reported then dropped for a dig (13f8 RogThras1 rows 471-476); Finale spent on Oboro and loop stopped at net zero (846b) | r07 RogThras-ia 2 | combo execution | fixed on wip/rog-routes (unit tests from 13f8 rows 471/476 and 846b row 209) |
| I-031 | RogThras | Veil of Summer cast turn 1 as card draw (9561, 2168 R2, af89); Pact discarded to a tutor cost (eb18); Crop Rotation sacrificed held line piece Talon Gates (2168 R2 row 92); GSZ into Opposition Agent (2168 R1 304-306) | r07 RogThras-ia | card knowledge / interaction timing | open |
| I-032 | Sisay | Derevi's enter trigger aimed at an opposing permanent instead of untapping our land (9561 row 178; possible win own turn 6); Emiel and Hierarch attacked so Derevi never cast (90a4) | r07 Sisay-ia 2 | card knowledge | open |
| I-033 | Sisay, RogThras, Kinnan | Held counters / Silence spent on low-value spells (Silence on Grim Monolith dfb3 row 119; 846b, 7888, e347); Fierce Guardianship not used on Gifts (a211) | r07 Sisay-ia 4, RogThras-ia 2 | interaction timing (F-027) | open |
| I-034 | Kinnan (goldfish) | Engine attack guard measured harmful for Kinnan in goldfish (gate: 4 wins with, 6 without): switched off for Kinnan in goldfish only (tp-b9rc2). Better rule wanted: chip damage value for combat finishers vs risk | gate tr-r07g-b9rc1 vs -noguard | weighting | mitigated (per-deck switch); open for a better rule |
| I-035 | Sisay (all) | Human goldfish benchmark game 3: the AI mulliganed a keepable 2-land seven (Tower, Tundra, Derevi, Esper Sentinel, Mockingbird, Remora, Legolas) to four cards; Joe kept the same seven and reached a winning position own turn 4 vs the original winner own turn 9. Review had classed the game "nothing" (missed that the discarded hand was keepable) | human benchmark sisay #3 | mulligan (I-003, F-076); review method | fixed and validated (R-008) |
| I-036 | Kinnan | Basalt + Kinnan loop with Thrasios online: drew Finale, then stopped, cast Signet and Rhystic Study and attacked for 2 instead of casting Finale (human benchmark sisay #4, Kinnan AI, game turn 14). Owner rule (Joe 19 Dec): draw the whole deck, protection first in interactive, cast all creatures keeping {G}{G}, Finale X=100 | owner report | combo execution | in progress (wip/mana-cushion) |
| I-037 | Sisay | Pilot models only the Derevi + Emiel blink loop: the Selvala + Ioreth + Marvin untap loop (human benchmark game 5, own turn 5) is never found or run; fetch order (Derevi before Marvin) already correct | human benchmark sisay #5 | combo search / execution | fixed on wip/sisay-untap-loops (sisay_loops.py; line bench marvin-ioreth-selvala passes; Tyvar and Relic lines unit-tested only) |
| I-038 | all (Kinnan seen) | Opposing Smothering Tithe tax declined while payable with no loop running ('[sequencing] decline costs that hurt us'); the Treasure paid the human's winning search (game 5 Kinnan1 rows 117, 192; Kinnan2 row 161) | human benchmark sisay #5 | weighting / interaction | in progress (wip/mana-cushion) |
| I-039 | Kinnan | Stonework Packbeast cast with Basalt Monolith in hand, kinnan_dev said Basalt 'missing' (game 5 Kinnan2 row 163); unverified whether Basalt was payable | human benchmark sisay #5 | development | in progress (wip/mana-cushion) |
| I-040 | Kinnan | Flash creature in hand (Hullbreaker Horror) offered as a blocker; engine rejected, recovered (game 5 Kinnan1 row 216) | human benchmark sisay #5 | rules handling (minor) | open |
| I-041 | benchmark tooling | Game 5 record stops at game turn 20 upkeep: the run was interrupted (rc 130) before the end, so the owner's win is not in the records; compare needs a finished attempt | human benchmark sisay #5 | tooling | fixed in tooling (wip/hgold2): detached runner records the attempt at start and end, game in its own window, partial compare |
| I-042 | Kinnan | Backup engines not modelled: Hullbreaker Horror + mana-positive rocks; colour conversion via Mirage Mirror / Treasure Vault; copy effects (Metamorph, Clever Impersonator, Mirrormade) on Basalt/Nyxbloom | primer gap analysis | combo lines | open |
| I-043 | RogThras | Squirrel Girl + Earthcraft line has no executor steps; Candelabra of Tawnos / Magus of the Candelabra unused as Cradle untap; Chatterstorm not used as storm finisher | primer gap analysis | combo lines | Candelabra/Magus and Chatterstorm done on wip/rog-routes; Earthcraft blocked: needs a bridge change (ROGTHRAS-LINES.md) |
| I-044 | Blue Farm | No setup plan for the Necropotence line (necro-l5 scenario wins about 36%); possible Esper Sentinel / Kraum forced draw around Thassa's Oracle (unverified) | primer gap analysis | development / combo safety | open |
| I-045 | all | Deck-specific keep criteria (turn-2 Kinnan; RogThras 2 lands + accelerant and no more than one reactive spell; Sisay chains) beyond the shared keep.py rules | primer gap analysis | mulligan | open |
| I-046 | Sisay | Selvala + Emiel + Tyvar line and Relic of Legends not modelled | primer gap analysis | combo lines | in progress (wip/sisay-untap-loops) |
| I-047 | all | Trigger floods: every AI seat is asked about every trigger; the bridge exposes no server-side F-key skips, so 128 Selvala triggers took about 5 minutes (benchmark 3 game 1) | `HG3-GAME1-ISSUES.md` | speed / engine bridge | fixed (`tp-b10sk`: engine patch 0015, `csi/skips.py`; AUDIT.md) |
| I-048 | Kinnan | Basalt + Kinnan + Prophet of Distortion never used to draw the deck: Prophet is not a draw outlet anywhere in the Kinnan code (only Thrasios or Finale) | `HG3-GAME1-ISSUES.md`; round 9 fresh-01 x3 | combo knowledge | open (after M4; priority 1) |
| I-049 | Sisay | Unbounded loop and Mount Doom found, then passed: Agatha's Soul Cauldron not modelled for Selvala's {G}, search payment mispredicted, Mount Doom not counted as mana, draw-step Chord spent the loop's mana | `HG3-GAME1-ISSUES.md` | resource accounting | open (after M4; priority 1) |
| I-050 | Kinnan | Draw loop with Thrasios stopped at a stale 300-interaction limit (a guard for the old watchdog); finisher held as not lethal; "deck is drawn" with 68 cards left (benchmark 3 game 2) | `HG3-GAME1-ISSUES.md` | resource budget | open (after M4; priority 1) |
| I-051 | all | Process: win checks share the pilot's blind spots (missed_win uses win_found); known win-blocking gaps not scheduled; reviews ask why a deck lost, not whether it could have won; stale guards not rechecked | `HG3-GAME1-ISSUES.md` | process | open (independent win audit, reviewer brief, priority rule, composition tests) |

All eight round 7 review batches are done (144 losing seats).

## Mixed rounds (tr-r13 to tr-r15)

Status says one of three things: **open**; **fixed** by the named commit but **not yet proved**; **proved** in a real game (the named replay
or round played the same deal and the fault did not recur). A passing test is not proof. "Not yet played" means no round has run that commit.

| ID | Deck(s) | Problem | Evidence | Class | Status |
|---|---|---|---|---|---|
| I-052 | all | Removal, theft and damage take the most valuable permanent, not the threat | r13 ia-fresh-06, ia-seen-04, ia-seen-05 | targeting | fixed `8f19300`, not yet proved |
| I-053 | all | A tutoring commander or engine is not a threat until combo pieces show | r13 interactive reviews | threat recognition | open (`2361064` only brings an answer when a win is next) |
| I-054 | all | Answers have no value when discarded, bottomed, imprinted or played as lands | r13 interactive reviews | card value | open |
| I-055 | Blue Farm, all | Restriction pieces mispriced: Deafening Silence as a tax of {1}; Lavinia not removed before a win she stops | r13 interactive | win planning | partly fixed `9b839f3`, `b8888b7`; not yet proved |
| I-056 | all | Blocks picked before survival is checked; planeswalkers never attacked | r13 ia-fresh-01 | combat | fixed `e7bff6c`, not yet proved |
| I-057 | all | Restricted mana planned for other spells, Mox Amber read as any colour: casts undone | r13 both modes | payment | fixed `f484e10`; proved in goldfish (r13b: 0 undone), interactive still had 18 |
| I-058 | Kinnan | Promised wins broken (mana order, ability index, clones, dig) | r13 gf-fresh-02, -05, gf-seen-02 | execution | fixed `7596abe`, proved in r13b |
| I-059 | Sisay | Deadpool's text-box swap declined | r13 gf-fresh-01 | win planning | fixed `29adf58`, not yet proved |
| I-060 | Kinnan | Finisher already used as a tutor not recovered through Endurance | r14 gf-fresh-01 | win planning | fixed `f4864f6`, proved in r14c |
| I-061 | Blue Farm | A Gifts Ungiven pile is not judged for a win this turn | r14 gf-fresh-03 | win planning | open |
| I-062 | Blue Farm | Free pile tutor off Beseech's bargain not modelled; Treasures not artifacts; card name skipped on long lists | r14 gf-fresh-04 | model | fixed `a1c859a`, `5562e05`; the same deal won two rounds sooner in r15 (gf-seen-04), which commit did it not isolated |
| I-063 | Blue Farm | Mana Vault spent before Tymna | r14 gf-fresh-06 | payment | fixed `99936a6`, `6c5d96d`, not yet proved |
| I-064 | all | Our own casts and attacks take the mana of a held answer | r14, r15 interactive | interaction | fixed `c0f96b9`, not yet played |
| I-065 | all | No answer is searched for when an opponent wins next | r14 ia (RogThras, Sisay tutors) | interaction | fixed `2361064`, not yet proved |
| I-066 | all | Wrong counter or wrong spell countered | r14 ia | interaction | fixed `180cacf`, not yet proved |
| I-067 | all | Counters vetoed as worth 0.00 on the winning turn; not aimed at the spell the win runs through | r15 ia-seen-02, -04, -05 | interaction | fixed `f3f0684`, not yet played |
| I-068 | all | A borrowed commander or engine is not recognised | r14 ia | win planning | fixed `8f06470`, `033b7a1`, not yet proved |
| I-069 | all | Free answers with a condition count as free; two-step answers not proposed | r14 ia | interaction | held Mindbreak Trap fixed `c0f96b9`, not yet played; the rest open |
| I-070 | all | Clock ignores seat order: instant removal spent too early | r14 ia | threat clock | open |
| I-071 | all | Enablers (Tyvar) not recognised as threats | r14 ia | threat recognition | open |
| I-072 | all | Gifts and Necropotence choose by generic rank: answers discarded, 9 to 12 cards bought | r14 ia-seen-01 and others | card choice | open |
| I-073 | Blue Farm | Gifts Ungiven paid with the wrong lands, Breach left uncastable | r15 gf-fresh-01 | payment | open |
| I-074 | Blue Farm | Necropotence vetoed as if the skipped draw lost the card tutored to the top | r15 gf-fresh-06 | plan value | open |
| I-075 | Kinnan | Hullbreaker + rock + Valley Floodcaller loop not found | r15 gf-fresh-06 | win planning | fixed `ef2162d`, proved (replay of r15 gf-fresh-06: Kinnan wins on turn 16) |
| I-076 | Kinnan | The mana colour under another player's ability answered green for blue: the loop ran 163 turns until all connections were lost | r15 ia-fresh-01 | execution | fixed `dc49c94`, `5bfc3b3`, `2c7e097`, proved (replay of r15 ia-fresh-01: Kinnan wins on turn 38) |
| I-077 | RogThras | Eternal Witness and Snap loop in the wrong order; Witness/Snap not an engine when unpaid | r15 ia-fresh-02 | execution | fixed `0ed1aff`, not yet played |
| I-078 | all | Redirects unused in a counter war; creature counters missing from the clock; no reserve for cheap counters | r15 ia-fresh-02, -03, -05, -06 | interaction | partly fixed `f3f0684`, not yet played; reserve open |
| I-079 | all | Mana reachable through an untapper or mana creature not counted, so instants not offered | r15 ia-seen-03 | payment | open |
| I-080 | RogThras | This Town and other answers unpayable under a targeting tax | r15 ia-seen-04 | payment | fixed `d45f6ce`, not yet played |
| I-081 | Kinnan and others | Announced target differs from the chosen one (Boseiju, Dismember) | r15 ia-seen-06 | execution | open |
| I-082 | Blue Farm | Rain of Filth with Necropotence sacrifices the mana base | r15 ia-fresh-02 | execution | open |
| I-083 | tooling | The audit reports illegal or unpayable lines as certain wins, and misses real ones | r14 ia-fresh-05, ia-seen-01; r15 ia-fresh-01, -03, ia-seen-04, -06, gf-fresh-01, -06 | audit | open |
| I-084 | all | Damage triggers spent on a creature they cannot kill: damage remembered across players' turns | r14 ia (Orcish Bowmasters at Kinnan) | targeting | fixed `180cacf`, not yet proved |
| I-085 | Blue Farm | Milled itself out: a self-inflicted loss | r15 ia-fresh-01 row 253 | execution | open |
