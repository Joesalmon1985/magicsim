# Iteration 07 - Kinnan goldfish: engine built by round 9, then 10 rounds of 14-28 unused mana because the {5}{G}{U} dig is never activated

Game: `runs/iter-07-goldfish-kinnan/20261215-080316-g01-970b/` (seat 1 Kinnan vs three inert seats). Kinnan WON, 77 player-turns.
Row numbers are 0-based indexes in `decisions/seat1.jsonl`; "round" = the decision's `turn` field, which matches the
timeline's round number for Kinnan's own turns. Line numbers are under `commander_lab/agents/` as read.

## 1. How and when it won

Combat attrition, not a combo. Finale of Devastation, Nyxbloom Ancient and Hullbreaker Horror never appeared in hand or on
the battlefield (`privileged/game_events.jsonl` snapshots), so no combo win was ever available. Opponents fell to
4-7 creature swings of about 6-13 damage: RogThras died round 16 (row 345, "attack ... (lethal)"), BlueFarm round 20
(row 487), Sisay round 21 (row 524, "attack Sisay with 7 for ~13 (lethal)"). The Kinnan + Basalt loop did run on rounds
19, 20 and 21, but only toward Thrasios draws (3 to 5 per turn) and found nothing that converted.

## 2. Plan by round, tutors, pieces, loop

Plan field (`plan.plan`, read at Kinnan's own decisions): rounds 1-9 `dormant`, empty `lines`; rounds 10-19
`develop` (`kinnan_basalt: develop`); round 19 gets "missing 1" for Thrasios (row 401); rounds 20-21 `ready`
(plus `nyxbloom_basalt`/`nyxbloom_grim` at `develop`). It never reached ready before Thrasios was on the battlefield.

| Round | Event |
|---|---|
| 1 | Boseiju, Fyndhorn Elves, Lotus Petal (opening 7 had 2 lands, kept after a free mulligan, rows 0-1). |
| 3 | Drift of Phantasms cast as a creature (rows 47-48). Hand is only Commandeer/Misdirection from here to R12. |
| 4 | Kinnan cast (row 76). Mox Diamond. |
| 9 | Trophy Mage tutors Basalt Monolith (row 186), cast at once. Kinnan + Basalt are both on the battlefield from here. |
| 10-18 | 14-28 mana available, no spells in hand. Kinnan's dig is offered in every main phase (e.g. row 229, 250, 265, 271) and never chosen. |
| 15 | Transmute Artifact (sacrificing Mox Opal) fetches Grim Monolith (rows 318-320). Useless without Nyxbloom. |
| 19 | Green Sun's Zenith X=2 fetches Thrasios (row 401-406). Loop ran: tap/untap Basalt, 5 Thrasios draws (rows 407-441). |
| 20 | `ready`. Loop to pool 12, 3 draws (rows 463-468). Crop Rotation -> Gemstone Caverns. No Finale found. |
| 21 | Same loop, 3 draws (rows 499-504), then lethal swing. |

Loop rationale lines (examples): row 407 "kinnan_basalt: tap Basalt Monolith for mana (pool 3/24 for Thrasios, Triton Hero)",
row 463 "... (pool 0/12 ...)". Why not earlier: `LoopExecutionSpecialist` (competitive/specialists.py:1032-1048) only
runs with an outlet (Thrasios or Finale) on the battlefield or in hand, and there was none until round 19.

## 3. First round it could plausibly have won

Round 5-6 with a better line at round 3 (Transmute Drift for Basalt, Kinnan round 4) and a dig from round 6;
realistically round 10-12 with the dig from round 10. Reasoning: from round 10 Kinnan had 14+ mana, i.e. two digs a turn
(7 each, G and U available from lands, which is non-loop mana), 10 cards deep of about 80 per turn with Thrasios,
Nyxbloom, Hullbreaker, Consecrated Sphinx, Seedborn Muse etc. as hits. Then Thrasios -> Finale needs luck; I am not sure
a Finale would have been found, so "a win by round 12" is an estimate, not something the data proves.

## 4. Biggest mistakes

1. Kinnan's `{5}{G}{U}` dig is never activated (rows 222-440, every main phase from round 10; offered in `legal.choices`,
   chosen zero times). The mana went unused or into "make tokens" on Treasure Vault (rows 207, 229, ...: rationale
   "activated: [activated] make tokens", the chosen ability is `{T}: add {C}`, so it did nothing). Cause:
   `ActivatedSpecialist._score` (generalist/specialists.py:927-991) has no case for the dig, so it falls to
   "generic ability" at line 991 (0.75, below pass 1.0-2.0). The card analysis (docs/cedh/cards/kinnan.md lines 59 and
   119) already flagged this as P1. Fix: a competitive recommendation (CardAdviserSpecialist, competitive/specialists.py:441)
   or a case before line 991: if Kinnan's dig text ("look at the top five", non-Human creature) is offered in our main
   phase, `{G}{U}` can be paid from non-loop sources, and the plan lacks an outlet or any hand, score about 6.0
   (above pass), repeating until mana is short. Also sort mana so the loop's colourless goes to the generic part.
2. Round 3 Drift of Phantasms was cast as a creature instead of transmuted (rows 47-48). Row 47 had `assembly` "tutor
   for the best available engine", but at row 48 (GAME_CHOOSE_ABILITY, options "Cast" vs "Transmute {1}{U}{U}") the
   `sequencing` mode picker scored cast first. Cause: `_modes` in generalist/specialists.py:1268, `text.startswith("cast ")`
   gives +2.0 to every cast option, and transmute only gets +1 for no good word. Transmute (MV 3) would find Basalt Monolith
   (also MV 3) with Kinnan cast next turn, six rounds before it happened. Fix: when the plan is dormant/tutor and a
   transmute option exists whose target is a line piece, score it above cast (competitive adviser on `choose_ability`).
3. Waterlogged Grove: 12 of 26 life lost (rows 216, 238, 259, ... 372, 393): the specialist picks "draw with spare mana"
   (`ActivatedSpecialist` line 981; ability `{1},{T},sacrifice: draw a card`), then the ability picker `_modes` (line 1250-1271)
   chooses option 0, `{T}, pay 1 life: add {G}`, because "sacrifice" scores -1.5 and "draw" only +1. It taps the land
   for mana nobody uses, paying 1 life each postcombat, every round 10-21. Fix: when the activation specialist's
   intent is "draw", prefer the option containing "draw" in `_modes`, or never pick a pain mana ability when nothing is
   to be cast.
Minor: Transmute Artifact (round 15) fetched Grim Monolith for `nyxbloom_grim` without Nyxbloom; nothing in the deck
turns Kinnan + Basalt into a win via an artifact, so this was a wasted Mox Opal.

## 5. Stats

527 decisions; latency (decisions with a value) mean 2.3 ms, p95 3.8 ms, max 11.5 ms. Life lost to own sources: 26 of
40 (Waterlogged Grove 12, Ancient Tomb 4, Talisman of Curiosity 3, City of Brass 3, Breeding Pool 2, Misty Rainforest 1,
Polluted Delta 1); never in danger. Kinnan's end-of-game life was about 14.
