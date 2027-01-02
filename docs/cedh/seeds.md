# Seed registry (all four benchmark decks)

A run's base seed (`--seed`) fixes every game in it: game *i* gets the *i*-th number of a generator seeded with the
base seed, and the engine is seeded with that (engine patch 0004). So a set of games is named by its base seed and
its size. Once anyone looks at a set's games to find fixes, the set is **spent**: it can no longer judge a build.

Rules:

- **Dev** sets are for trying changes; look at them as much as needed.
- **Held-out** sets are reserved and never run until a validation. A held-out set that is diagnosed becomes spent.
- Before choosing a new held-out base seed, check this file, `runs/` and the docs.
- The line bench (`scripts/line_bench.py`) uses base seed 4242 for every run; its positions are chosen, so the seed
  only orders the unknown library and opponents' hands.

## Blue Farm

| Base seed | Games | Use | State |
|---|---|---|---|
| 7100 | 5-10 | goldfish gate default, dev10 | dev |
| 5001.. | 10 each | early CSI checks | spent |
| 31415 | 40 | dev40 | dev |
| 86420 | 100 | held-out 1 (16 Dec) | spent (40-game review) |
| 27182 | 100 | held-out 2 (16 Dec) | spent |
| 16180 | 100 | held-out 3 (16 Dec) | spent |
| 14142 | 100 | held-out 4 (16 Dec) | spent |
| 17320 | 100 | held-out 5 (16 Dec) | spent |
| 22360 | 100 | held-out 6 (16 Dec) | spent |
| 60221 | 100 | held-out 7: CSI validation of 312b1c9 (17 Dec, 85/100); g04 diagnosed | spent |
| 70711 | 100 | held-out 8: CSI validation of 93cbc76 (17 Dec, 81/100, 1 loss); g01, g06, g31, g94 and others diagnosed | spent |
| 41421 | 100 | held-out 9: CSI validation of 5263c50 (17 Dec, 86/99 by turn 10, median 6, 0 losses; g86 an engine 408 at start) | spent |
| 91138 | 100 | held-out 10: CSI validation of 3680578 (17 Dec): 80/100, 4 self-inflicted (fixed) | spent |
| 52817 | 100 | held-out 11: CSI validation of the held-out-10 fixes (17 Dec): 94/100, median 6, 0 self-inflicted | spent |
| 60913 | 100 | held-out 12: the Blue Farm freeze candidate (17 Dec) | spent |
| 1, 2, 3 | 24-48 | mirrors (sim seed) | spent |
| 4 | 48 | mirror of 8bb0beb (17 Dec) | spent |
| 5 | 48 | mirror of 2e15bdc, the Blue Farm freeze candidate (17 Dec) | spent |
| 6 | 48 | mirror: reserved | held-out |

## Kinnan

| Base seed | Games | Use | State |
|---|---|---|---|
| 7200 | 5 | goldfish gate default | dev |
| 3300, 3400 | 4 | CCA-001 iterations | spent |
| 27200 | 40 | dev40 (17 Dec) | dev |
| 57721 | 100 | held-out 1: reserved | held-out |
| 69314 | 100 | held-out 2: reserved | held-out |

## Sisay

| Base seed | Games | Use | State |
|---|---|---|---|
| 7300 | 5 | goldfish gate default | dev |
| 27300 | 40 | dev40 (17 Dec) | dev |
| 44721 | 100 | held-out 1: reserved | held-out |
| 52915 | 100 | held-out 2: reserved | held-out |

## RogThras

| Base seed | Games | Use | State |
|---|---|---|---|
| 7400 | 5 | goldfish gate default | dev |
| 27400 | 40 | dev40 (17 Dec) | dev |
| 80779 | 100 | held-out 1: reserved | held-out |
| 91393 | 100 | held-out 2: reserved | held-out |

## Four-pilot pods

| Base seed | Games | Use | State |
|---|---|---|---|
| 1612202301, 1612202302 | 1 each | the two 16 Dec CCA/CSI pod games | spent |
| 1712 | 4-12 | diagnostic and calibration pod rounds (17 Dec, pod-cal-c2/c4/c6) | dev |
| 1713 | 48 | pod round 1, the strategy-layer baseline (17 Dec) | spent |
| 1714 | 48 | pod round 2 (17 Dec, build 7bb8cce: round-1 fixes and combat threats) | spent |
| 1715 | 48 | pod round 3 (17 Dec, build 7fe4632: trigger waits, shields, win modes; stopped at 32 finished games, 22:24) | spent |
| 1716 | 48 | pod round 4 (17 Dec, build fcf679c: live trigger shape, exile and library guards, Pact guard) | spent |
| 1717 | 48 | pod round 5 (registered 17 Dec, 21:05) | held-out |
| 1718 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1719 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1720 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1721 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1722 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1723 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1724 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1725 | 48 | loss-driven round (registered 17 Dec, 22:45, before any use) | held-out |
| 1717 (A-G) | 48 | loss-driven round 5 with varied tables (brief addendum 2): composition k (A=1 ... G=7) uses run seed 1717*100+k, scripts/pod_round.py; later rounds the same from their seed | held-out |
| 7100, 7200, 7300, 7400 | 24 each | goldfish regression seeds (brief addendum 4): the gate's per-deck seeds, games 1-24, reused every round | regression |
| 7100, 7200, 7300, 7400, 7500, 7600 (games 1-12 each) | 72 | goldfish benchmark (`scripts/goldfish_gate.py --benchmark`): Blue Farm, Kinnan, Sisay, RogThras, RogSi, Hashaton, each alone against three inert seats; game i = draw i of Random(base seed), written seat order rotated left by i-1; replayed for every build | regression |
| 7500 (games 13-24), 7500 (games 25-48) | 12, 24 | RogSi alone, for its turbo plan of 26 Dec 2026: 13-24 studied while it was built; 25-48 first played with e3f10aea and 5be091ff to check it on deals nobody had read (registered 26 Dec 2026 before any use) | regression |
| 181701-181712 | 24 a deck | fresh goldfish seeds, one per round in order (registered 17 Dec, 22:58, before any use) | held-out |
| 1716 (games 1-6), 171701 (games 1-6) | 6 each | training-round regression games, one of each deck: goldfish on 1716, interactive on 171701 (continuous-training brief, 18 Dec; `docs/cedh/training/PROGRAMME.md`), replayed every round | regression |
| 180001-180006 | 1 each | training-round regression games, duplicated pairings, active goldfish (registered 18 Dec before any use) | regression |
| 180101-180106 | 1 each | training-round regression games, duplicated pairings, interactive (registered 18 Dec before any use) | regression |
| 1718 | 24 | training round 1 fresh half (tr-r01): cells 171801, 171802, 171811-171816, 171821-171826 (assigned 18 Dec before any use) | held-out |
| 1718 (replay) | 24 | tr-r01g: the goldfish half of training round 1 replayed on build tp-b1g (goldfish guard), 18 Dec; these 24 deals are now seen | spent |
| 1719 | 24 | training round 2 fresh half (tr-r02, build tp-b2): cells 171901, 171902, 171911-171916, 171921-171926 (assigned 18 Dec before any use) | held-out |
| 1720 | 24 | training round 3 fresh half (tr-r03, build tp-b4): cells 172001, 172002, 172011-172016, 172021-172026 (assigned 18 Dec before any use) | held-out |
| 1721 | 24 | training round 4 fresh half (tr-r04, build tp-b5): cells 172101, 172102, 172111-172116, 172121-172126 (assigned 18 Dec before any use) | held-out |
| 1722 | 24 | training round 5 fresh half (tr-r05, build tp-b6): cells 172201, 172202, 172211-172216, 172221-172226 (assigned 18 Dec before any use) | held-out |
| 1723 | 24 | training round 6 fresh half (tr-r06, build tp-b7): cells 172301, 172302, 172311-172316, 172321-172326 (assigned 18 Dec before any use) | held-out |
| 1724 | 24 | training round 7 fresh half (tr-r07, build tp-b8): cells 172401, 172402, 172411-172416, 172421-172426 (assigned 19 Dec before any use; not yet played) | held-out |
| 1725 | 24 | training round 8 (tr-r08, build tp-b9, v4 24-game layout: 3 seen + 3 unseen seeds per half; exact-replay mode) (assigned 19 Dec before any use) | held-out |

## Registering a seed for a six24 round (six decks, methodology v7)

A `--layout six24` round needs one new seed R: its 12 unseen deals are draws 0-11 of `Random(R*100+70)` (0-5 goldfish,
6-11 interactive). Add the row to "Four-pilot pods" before any game. The seen halves are the previous six24 round's
unseen deals with their own pods; the first six-deck round takes earlier registered game seeds with new pods, marked
"seen seed, new pod" in the manifest (a seed with another pod is another game).

## Registering a seed for a dev24 round or a tournament (methodology v8)

A `--layout dev24` round needs one new seed R: its 12 unseen deals are draws 0-11 of `Random(R*100+80)` (0-2 goldfish, 3-11
interactive). A tournament (`--layout eval60`) needs one of its own: draws 0-59 of `Random(R*100+90)`. A tournament row's use
begins with the word "tournament"; until its state begins with "spent" its deals are held out: no development round, replay,
scenario or fix uses them. Mark it spent once the tournament is analysed, then register a new one.

## Registering a seed for a dev96 or a val192 round (brief v9)

A `--layout dev96` round needs one new seed R: its 48 unseen deals are draws 0-47 of `Random(R*100+45)`, 24 goldfish then 24
interactive. The seen halves are the previous round's unseen deals, filled up from earlier rounds. A validation (`--layout
val192`) needs a seed of its own whose use begins with the word "validation": its 96 unseen deals are `Random(R*100+95)`, held
out from everything else until the row's state begins with "spent".

## Registering a seed for a gf24 round (methodology v5)

A `--layout gf24` round (`scripts/train_round.py`, PROGRAMME.md "Round layout v5") needs one new registered seed R for its
12 unseen deals. The owner registers it; agents never pick one.

1. Choose R not used anywhere above, in `runs/` or in the docs (check `runs/*/manifest.json` seeds) and not reserved by a
   held-out row. R is a four- to six-digit integer.
2. Before any game is run or looked at, add a row to the "Four-pilot pods" table: `R | 24 | training round N (tr-rNN, gf24:
   12 unseen goldfish deals = game seeds 1-12 of Random(R*100+50)) (registered <date> before any use) | held-out`.
   The gf24 layout uses base seed R*100+50 only, so it cannot collide with the v3/v4 cells of the same R (R*100+1..R*100+40).
3. Run `--layout gf24 --seed R --number N --manifest-only` and commit the row. The round's 12 seen deals come from earlier
   rounds (rule in PROGRAMME.md), not from R.
4. When the round has been played and reviewed, mark the row `spent`: its 12 unseen deals are now seen and the next round
   takes them (unseen ones first) as part of its seen half. A replay (`--replay-of`) uses no new seed.
| 1726 | 24 | training round 9 (tr-r09, build tp-b10m0, v5 gf24 layout: goldfish only, one of each deck per game, 12 seen deals from tr-r08/tr-r07 + 12 unseen; engine patch 0014 per-seat streams; baseline round for the architecture migration) (assigned 20 Dec before any use) | spent (its 12 unseen deals are round 10's seen half) |
| 1727 | 24 | training round 10 (tr-r10, build tp-b11 = main 874410e: gf24 layout, goldfish pilots; 12 seen deals from tr-r09 + 12 unseen; engine b16 with patches to 0019) (assigned 22 Dec before any use) | spent (its 12 unseen deals are round 11's seen half) |
| 1728 | 24 | training round 11 (tr-r11, gf24 layout, goldfish pilots: 12 seen deals from tr-r10 + 12 unseen = game seeds 1-12 of Random(172850)) (registered 22 Dec before any use) | spent (reviewed 22 Dec; its 12 unseen deals are round 12's seen half) |
| 1729 | 24 | training round 12 (tr-r12, gf24 layout, goldfish pilots: 12 seen deals from tr-r11 + 12 unseen = game seeds 1-12 of Random(172950)) (registered 22 Dec before any use) | held-out |
| 1730 | 24 | training round 13 (tr-r13, mix24 layout: 6 goldfish + 6 interactive unseen = draws 0-11 of Random(173060); 12 seen deals from earlier rounds) (registered 23 Dec before any game) | held-out |
| 1731 | 24 | training round 14 (tr-r14, mix24 layout: 6 goldfish + 6 interactive unseen from draws of Random(173160); 12 seen deals from earlier rounds) (registered 23 Dec before any game) | held-out |
| 1732 | 24 | training round 15 (tr-r15, mix24 layout: 6 goldfish + 6 interactive unseen from draws of Random(173260); 12 seen deals from earlier rounds) (registered 23 Dec before any game) | held-out |
| 1733 | 24 | training round 16 (tr-r16, six24 layout, the first with six decks: 6 goldfish + 6 interactive unseen = draws 0-11 of Random(173370); 12 earlier game seeds with new pods) (registered 23 Dec before any game) | held-out |
| 1734 | 24 | training round 17 (tr-r17, six24 layout: 6 goldfish + 6 interactive unseen = draws 0-11 of Random(173470); seen = round 16's unseen deals) (row added 24 Dec, after the round: it was missing) | spent (its 12 unseen deals are round 18's seen half) |
| 1735 | 24 | training round 18 (tr-r18, six24 layout: 6 goldfish + 6 interactive unseen = draws 0-11 of Random(173570); seen = round 17's unseen deals) (row added 24 Dec, after the round began: it was missing) | spent (9 of its 12 unseen deals are in round 19's seen half) |
| 1736 | 24 | training round 19 (tr-r19, dev24 layout: 3 goldfish + 9 interactive unseen = draws 0-11 of Random(173680); 12 seen deals, the unseen ones of round 18) (registered 24 Dec before any game) | held-out |
| 1737 | 24 | training round 20 (tr-r20, dev24 layout: 3 goldfish + 9 interactive unseen = draws 0-11 of Random(173780); 12 seen deals, the unseen ones of round 19) (registered 24 Dec before any game) | held-out |
| 1738 | 24 | training round 21 (tr-r21, dev24 layout: 3 goldfish + 9 interactive unseen = draws 0-11 of Random(173880); 12 seen deals, the unseen ones of round 20) (registered 24 Dec before any game) | held-out |
| 1739 | 24 | training round 22 (tr-r22, dev24 layout: 3 goldfish + 9 interactive unseen = draws 0-11 of Random(173980); 12 seen deals, the unseen ones of round 21) (registered 24 Dec before any game) | held-out |
| 1740 | 96 | training round 23 (tr-r23, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174045); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1741 | 96 | training round 24 (tr-r24, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174145); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1742 | 96 | training round 25 (tr-r25, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174245); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1743 | 96 | training round 26 (tr-r26, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174345); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1744 | 96 | training round 27 (tr-r27, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174445); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1745 | 96 | training round 28 (tr-r28, dev96 layout from 26 Dec, dev24 before: 24 goldfish + 24 interactive unseen = draws 0-47 of Random(174545); 48 seen deals) (registered 24 Dec before any game) | held-out |
| 1746 | 96 | round A of new against old pilots (duel96 layout, docs/architecture-review/ROUNDS.md: 48 deals, each played twice; run name tr-r25, which row 1742 meant for a round never played) (registered 28 Dec before any game) | held-out |
| 1747 | 96 | round B of new against old pilots (duel96 layout; run name tr-r26, which row 1743 meant for a round never played) (registered 28 Dec before any game) | held-out |
| 1748 | 96 | swap test of new and old pilots within one game (swap96 layout, docs/architecture-review/SWAP.md: 24 deals of round A and 24 unseen = draws 0-23 of Random(174835), each played twice; run name tr-s01; also the seed of the handovers tr-s08 to tr-s12, which deal nothing new) (registered 29 Dec before any game) | held-out |
| 1749 | 96 | gate G3: new against old pilots at the table (table96 layout, docs/architecture-review/v12/PREMORTEM.md: 48 unseen deals = draws 0-47 of Random(174935), each played twice; run name tr-s07) (registered 30 Dec before any game) | held-out |
| 1765 | 108 | matched comparison of one seat in three versions: old pilot, new pilot before and after the repairs of 30 December (focal layout, docs/architecture-review/THREE-WAY.md: 108 unseen deals = draws 0-107 of Random(176535), each played three times; run name tr-f01) (registered 30 Dec before any game) | held-out |
| 1761 | 60 | tournament after round 23 (eval60 layout, interactive: draws 0-59 of Random(176190)) (registered 24 Dec before any game) | held-out |
| 1762 | 60 | tournament after round 28 (eval60 layout, interactive: draws 0-59 of Random(176290)) (registered 24 Dec before any game) | held-out |
| 1763 | 192 | validation 1 (val192 layout: 48 goldfish + 48 interactive unseen = draws 0-95 of Random(176395); the seen half are earlier rounds' deals) (registered 26 Dec before any game) | held-out |
| 1764 | 192 | validation 2 (val192 layout: 48 goldfish + 48 interactive unseen = draws 0-95 of Random(176495)) (registered 26 Dec before any game) | held-out |
| 1766 | 159 | wide comparison over the deck pool, development pass (wide layout, docs/pool/BASELINE.md: one unseen deal for each playable deck = draws 0-158 of Random(176660), each played once by every version; run names tr-w00 for the trial and tr-w01) (registered 31 Dec before any game) | held-out |
| 1767 | 318 | wide comparison over the deck pool, held-out deals for judging version D and later ones against the older pilots (wide layout, up to two passes = draws 0-317 of Random(176760); run tr-w02: first pass played 31 December 21:28 to 1 January 01:55 with A, C and D = d-4 (92731b71); second pass unplayed by then; run tr-w02n, decided 1 January 14:30 before any of it was played: d-11 (N) on all 318, A on the second pass; the question is whether N wins more than A, and than D on the first pass) | held-out |
| 1768 | 126 | wide comparison with the generic decks in the focal seat against the whole pool (wide layout, `--pool all`; one unseen deal for each playable generic deck = draws from Random(176860); run name tr-w03) (registered 31 Dec before any game) | development |
| 1769 | 252 | the same with held-out deals, up to two passes = draws from Random(176960), for judging D; run name tr-w04 (registered 31 Dec before any game) | held-out |
| 1770 | 144 | specialist parity, development (parity layout, `scripts/parity_layout.py`: the unseen half = draws 0-143 of Random(177036); the seen half are deals of earlier six-deck rounds); run names tr-p01 and later (registered 1 Jan before any game) | development |
| 1771 | 288 | specialist parity, validation (parity layout, --number 2: draws 0-287 of Random(177136), all unseen), for the first generation of D that development shows at parity (registered 1 Jan before any game) | held-out |
| 1772 | 288 | specialist parity, second validation (draws 0-287 of Random(177236)) (registered 1 Jan before any game) | held-out |
| 1773 | 5 | other deals of the Teneb table of `data/training/human-targets.json` (draws 0-4 of Random(177336)), beside the one deal a person won (registered 1 Jan before any game) | development |
| 1774 | 5 | other deals of the Araumi table of `data/training/human-targets.json` (draws 0-4 of Random(177436)), beside the one deal a person won (registered 1 Jan before any game) | development |
| 1775 | 5 | other deals of the Baral table of `data/training/human-targets.json` (draws 0-4 of Random(177536)), beside the one deal a person won (registered 1 Jan before any game) | development |
| 1776 | 6 tables | the general pilot against XMage's own AI, one seat to three, decks drawn by the seed (`scripts/against_xmage_ai.py`); table t plays 1776000 + t (registered 1 Jan before any game) | development, decks none of the pilots has met |
| 1777 | 5 | other deals of the Edgar table of `data/training/human-targets.json` (draws 0-4 of Random(177736)), beside the one deal a person won (registered 1 Jan before any game) | development |
| 1778 | up to 48 | native pilot in the arena, development, 2 Jan 2027 | dev |
| 1779 | up to 48 | native pilot in the arena, held out, 2 Jan 2027 | held out |
| 1780 | up to 48 | native pilot in the lab harness against D and the specialists, development, 2 Jan 2027 | dev |
| 1781 | up to 48 | the same, held out, 2 Jan 2027 | held out |
| 1782 | up to 200 | native pilot against its own earlier versions, two against two in the arena, development, 2 Jan 2027 | dev |
| 1783 | up to 200 | the same, held out, 2 Jan 2027 | held out |
