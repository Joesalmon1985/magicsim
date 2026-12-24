# Goldfish gate

The question: can each deck's CCA-001 pilot win on its own within 10 of its own turns? Joe asked for this before
any more pod rounds or training: "for each of the 4 decks just goldfishing it for 10 turns max or so many
decisions, and checking the agent piloting it can get a win within that time."

## How a gate game runs

- **Seats:** the pilot (CCA-001, the deck's exact list) plays three inert seats, which never cast, attack or block.
- **Limits:** the game is cut off when the engine's turn count passes 4 × the own-turn limit, which covers every
  one of the pilot's own turns up to the limit. It is also cut off when a seat reaches the decision cap.
  - The decision cap is 6000 a seat.
  - The bridge's per-turn loop cut-off is raised to 3000, since a long Kinnan or Sisay loop turn runs over 1000
    decisions.
  - The stall watchdog allows 30 minutes without a new turn.
- **PASS:** the pilot wins by the end of its own turn 10.
- **FAIL:** a loss (self-kill, decking), the turn cut-off or the decision cap. A win after own turn 10 is a FAIL
  too, shown as "won late".
- **Seeds:** fixed per deck (BlueFarm 7100, Kinnan 7200, Sisay 7300, RogThras 7400), so runs compare.
- **Recording:** every game is recorded in full (decisions, observations, the engine's game log).
- **Per game, the gate reports** the pilot's own turn of the win, the win method (the combo line from the pilot's
  rationale, or combat), the decisions made and the decision latency.
- **No LLM:** every seat is CCA-001 or inert, and no request leaves the machine.

## Rerun it

All four decks, 5 games each, run at the same time on their own ports (about 15-25 minutes). The second command
also rewrites the results section below.

```powershell
.venv\Scripts\python.exe scripts\goldfish_gate.py --label g13
```

```powershell
.venv\Scripts\python.exe scripts\goldfish_gate.py --label g13 --doc
```

One deck, or re-reading a finished run:

```powershell
.venv\Scripts\python.exe scripts\goldfish_gate.py --decks sisay --games 5 --label sisay-check
```

```powershell
.venv\Scripts\python.exe scripts\goldfish_gate.py --summary-only gate-g12
```

What each run writes:
- run folders: `runs/gate-<label>-<deck>/`;
- logs: `runs/gate-<label>-<deck>.log`;
- the table: `runs/gate-<label>.out`;
- the per-game rows: `runs/gate-<label>.json`.

## The benchmark of six decks

The gate above asks whether a pilot can win at all. The benchmark asks whether a build is faster or slower than another, deal by deal.

- **Deals:** each deck alone on 12 fixed deals against three inert seats, 72 in all (`docs/cedh/seeds.md`: 7100 to 7600). The pilot sits
  in each seat three times.
- **Pilots:** the goldfish pilots of the training rounds, with the rounds' engine settings and caps. The limit is own turn 10.
- **Build:** the pilots play from the export of a commit (`commander_lab/exports.py`), never from the working tree.
- **Repeatable:** the hash seed and the engine's random numbers are fixed, and no clock limits a search. The record holds a mark of the
  engine files, because another engine can change a game too.

```powershell
.venv\Scripts\python.exe scripts\goldfish_gate.py --benchmark --build HEAD --store
```

```powershell
.venv\Scripts\python.exe scripts\gate_compare.py --benchmark --old 762fc89 --new 363928f
```

`--workers N` is the most engines at once; fewer start when the memory does not hold them. The run refuses to start beside a person's game.
A stopped run goes on where it was when the same command is given again. The process ids are in `runs/gf-bench-<commit>/pids.json`.

Where the time goes: XMage checks each deck list once for a build's export and keeps the answer, so the check does not come again on a
later run; the 72 deals sit at only three tables, and a worker keeps its engine while the table stays the same. What remains for each
deal is the join (13 to 30 seconds in rounds 16 to 18) and the play. Run it when the machine is quiet, with `--workers 4` or more.

What it reports, each as n of N:

| Figure | Meaning |
|---|---|
| Won, median, mean, earliest, latest | the pilot's own turn of the win; "median (all deals)" counts a deal without a win as later than any win |
| How it won | read from the engine's log, not from the pilot's reasons |
| Certain wins missed | turns with a win certain by `scripts/win_audit.py` that was not taken, of all turns with one |
| Wins made that the audit did not see | the blind part of the line above: a small number of missed wins says little when this one is large |
| Possible wins missed | the same for wins the audit only suspects; never added to the certain ones |
| Wins begun and finished | turns on which the pilot started a winning line, and how many of them won |
| Payments that failed | casts the engine took back because they were not paid, of all casts |

`--store` keeps the record in `data/training/goldfish-benchmark/<commit>.json`, only when all 72 deals were played. The comparison says for each
deal faster, same or slower, and names the first decision that differs: "the pilot answers otherwise" (same question, other answer) or "the game
itself differs" (another question after the same answers: the engine, or a game that does not repeat). It ends with exit code 1 when a
deal became slower. A slower deal needs its reason written down before the build is accepted.

## Run history

| Run | Code | BlueFarm | Kinnan | Sisay | RogThras | All |
|---|---|---|---|---|---|---|
| g1 | f09cb82 (gate added) | 0 / 5 | 0 / 5 | 1 / 5 | 1 / 5 | 2 / 20 |
| g2 | 55be083 | 1 / 5 | 1 / 5 | 0 / 5 | 3 / 5 | 5 / 20 |
| g3 | 51e1c67 (stopped; Kinnan picked up later fixes mid-run) | 1 / 5 | 0 / 2 | 0 / 5 | 3 / 5 | - |
| g4 | 94fc926 | 1 / 5 | 3 / 5 | 0 / 5 | 2 / 5 (one engine crash) | 6 / 20 |
| g5 | 063909e | 1 / 5 | 5 / 5 | 0 / 5 | 4 / 5 | 10 / 20 |
| g6 | 3cb2d3c | 1 / 5 | 5 / 5 | 3 / 5 | 5 / 5 | 14 / 20 |
| g7 | 34d26e3 | 1 / 5 | 5 / 5 | 4 / 5 | 5 / 5 | 15 / 20 |
| g8 | a4b5a42 | 2 / 5 | 5 / 5 | 5 / 5 | 4 / 5 | 16 / 20 |
| g9 | e88b42f | 3 / 5 | 5 / 5 | 5 / 5 | 4 / 5 | 17 / 20 |
| g10 | c6caa8a | 3 / 5 | 5 / 5 | 5 / 5 | 5 / 5 | 18 / 20 |
| g11 | 567ba61 | 3 / 4 (g01 not played: its bridge failed to start) | 5 / 5 | 4 / 5 | 5 / 5 | 17 / 19 |
| g12 | 8a9829d | 4 / 5 (g01 replayed alone as g12b) | 5 / 5 | 5 / 5 | 5 / 5 | 19 / 20 |
<!-- history -->

## What the gate found and what was fixed

Each fix is its own commit on `cedh-agent-v1` with a test built from the failing game's recorded decisions.

- **Payment** (all decks)
  - The bridge's auto-tap never uses a filter land or Signet, so spells that needed Simic Signet were cancelled
    every turn. Such spells now carry a mana plan (54cedb3).
  - A dual land paid the colour the other sources had plenty of (54cedb3).
  - Activations the floating mana pays in full are paid from the pool by plan. This avoids the bridge's
    ten-pool-payment cancel (5593893).
  - Thassa's Oracle was paid with the only source of Consultation's {B}. Payments now keep the line's next colour
    (51e1c67).
  - Painful lands paid while painless ones stood untapped (Tarnished Citadel took 27 of Sisay's 40 life). Painful
    lands are now avoided (51e1c67).
- **Phantom mana:** Mox Opal without metalcraft, Lion's Eye Diamond, Exotic Orchard against landless opponents, and
  Dryad Arbor as a nonland were counted as mana (c5fb1e9).
- **Mulligans:** RogThras shipped working sevens and kept a landless six. Mulligans are now gentler and send back
  landless hands (f40e962).
- **Tutors**
  - A line two pieces short never tutored, and Beseech the Mirror, Gifts Ungiven and Intuition were never cast
    for it (b94be59).
  - A 'discard a card and search' trigger is now taken when the hand has a spare card (f6f5b60).
- **Kinnan**
  - With Finale of Devastation in the library, Thrasios now hunts for it one draw at a time (0a89e83).
  - Without Thrasios, Kinnan's own dig is the loop's outlet (0a89e83).
  - The hunt and dig loops spent Basalt's whole output and stranded Basalt tapped. They now keep its untap cost
    floating (510fffc).
  - Finale's X comes down after a cancelled attempt (168d05e).
  - The One Ring's burden killed a goldfish Kinnan (21 life). Its activations now stop in time (d41111c).
  - Draw activations no longer deck us (38bc64e).
  - The hunt now lets each Thrasios draw resolve before the next Basalt untap. g4 stacked 74 draws and decked
    itself (35e53bf).
- **Sisay**
  - The engine could not start from an untapped Gaea's Cradle. Its first blink now taps the Cradle by mana plan
    (f918c51).
  - Mount Doom pings now take {B}{R} from untapped lands and dorks instead of requiring them floating (2afbc5b).
  - Otawara's Channel ability was 'played' as a land about 90 times a turn. That loop is broken (f0e12a5).
  - Without Mount Doom, Derevi untaps the lands that give Sisay her five colours, so she can fetch it (4ff587f).
  - Mount Doom pings dealt no damage: with a mana plan held, the bridge answered Doom's ability picker with its
    first ability, '{T}, Pay 1 life: Add {B}'. Pings now go without a plan (063909e), and with `auto_tap` so the
    bridge drops a plan left over from the previous payment (ad19edc).
  - Painless sources pay first whenever a painful one could, and below 15 life a spell that only a painful land
    can pay is not cast (9e53595).
  - Cryptolith Rite's granted '"{T}: Add one mana of any color."' was counted as the Rite's own ability. Every plan
    that tapped it was cancelled (507b5b1).
  - Deathrite Shaman's targeted '{T}: Exile target land card ... Add one mana' is not a mana ability. Derevi was
    cancelled three turns running (a4b5a42).
  - `selvala_tyvar_emiel` and `marvin_ioreth` are now 'documented' lines. Nothing executes them, yet once
    'ready' the Selvala line was the best line, so Derevi was never pushed and the engine never started (8a9829d).
  - Gemstone Caverns' 'Choose color' prompt was answered Blue, so Doom's payment failed and the bridge barred Doom
    for the rest of the turn (34d26e3).
- **RogThras**
  - The token engine stops once the board is already winning (782d4c2).
  - Hybrid pips ({R/G}) are tracked while a cost is paid. Vibrance's evoke had tapped 87 Squirrels for Blue (3cb2d3c).
  - A kicker with a colourless pip is declined. Sowing Mycospawn's {1}{C} kicker was outside the spell's mana plan,
    and the bridge's auto-tap tapped all 90 creatures (whose granted mana is coloured) for 181 white, so the board
    that won the same game in g7 never attacked (e88b42f).
  - Gamble is not cast for a piece beside fewer than three other cards. Its random discard binned The Unbeatable
    Squirrel Girl, fetched beside a lone Force of Will (05a8143).
- **BlueFarm**
  - A binned Thassa's Oracle now escapes with Underworld Breach (94fc926).
  - A tutor in the graveyard (Vampiric Tutor, Gifts Ungiven) escapes with Breach, Breach in hand being cast first.
    Escape's exile cost takes lands before tutors and line pieces (a667f50).
  - Breach no longer escapes cards no line or tutor needs (Ad Nauseam, Mental Misstep with no target) (a9bb9b1).
  - A Spirit Guide pays for a tutor with its mana ability and is no longer cast as a 2/2 (959f01a).
  - Floating mana counts toward a ready line. Consultation and Oracle were in hand with their exact mana floating,
    and Gamble was cast instead (cb4c383).
  - Gamble is not cast for a card no line is missing while a line piece is in hand. Its random discard binned
    Thassa's Oracle (9ebd3fa).
  - Chrome Mox's imprint takes a spare card. The land specialist read the prompt as a fetch and imprinted Thassa's
    Oracle with Red Elemental Blast in hand (76078b1).
  - Demonic Consultation is escaped only as a combo step. Breach escaped it on a generic score with Thassa's Oracle
    uncastable, exiling the library (9b1f50e). An optional draw from an empty library (Tymna) is declined
    (567ba61).
  - Not fixed: seeds 7100 g03 and g04 are mana screw. The deck had one or two real lands for six or more turns, and
    Exotic Orchard and Fellwar Stone make nothing when the inert seats have no lands.
- **Gate**
  - The bridge interaction cap, the stall watchdog, and the reporting of a pilot loss (55be083, d619022, bd5d18b).
  - Own turns are also counted from the pilot's decisions. The game log has no state from the opening turn of
    whoever moves first, so a pilot that moved first was reported one turn early. Re-reading g7-g9 changed no
    verdict, and the median win turns rose by 0.5-1 (c6caa8a).

<!-- results -->

### Latest run: `gate-g12`

| Deck | Passed | Median win turn (passes) | Win methods | Fails |
|---|---|---|---|---|
| bluefarm | 3 / 4 | 8 | combo: oracle_consultation 2, combo: oracle_pact 1 | cut off: max_turns at own turn 11 |
| kinnan | 5 / 5 | 8 | Finale of Devastation + combat 3, combat 2 | - |
| sisay | 5 / 5 | 8 | combo: Mount Doom pings (Sisay engine) 5 | - |
| rogthras | 5 / 5 | 9 | combat 5 | - |

BlueFarm g01 did not start in `gate-g12`: the first session failed with a Windows file lock (WinError 33), and in
`gate-g11` its bridge never came up. Both runs started straight after the previous run's shutdown. The same game
(game seed 1631701281) was replayed alone as `gate-g12b`: PASS on own turn 8 (oracle_consultation, 214
decisions, latency 1.41 / 2.4 ms). With it, g12 is BlueFarm 4 / 5 and 19 / 20 in all. The one fail, BlueFarm g03,
is the mana-screw seed: two real lands for nine turns.

| Deck | Game | Seat | Result | Own turns | Method / reason | Decisions | Latency mean / p95 (ms) |
|---|---|---|---|---|---|---|---|
| bluefarm | 20261215-121545-g02-b189 | 3 | PASS | 10 | combo: oracle_consultation | 165 | 2.39 / 3.6 |
| bluefarm | 20261215-121642-g03-c7ec | 2 | FAIL | 11 | cut off: max_turns at own turn 11 | 162 | 1.61 / 2.8 |
| bluefarm | 20261215-121750-g04-f803 | 1 | PASS | 7 | combo: oracle_consultation | 65 | 1.9 / 3.8 |
| bluefarm | 20261215-121819-g05-9f48 | 0 | PASS | 8 | combo: oracle_pact | 189 | 1.53 / 2.6 |
| kinnan | 20261215-121436-g01-be23 | 1 | PASS | 10 | combat | 417 | 3.05 / 5.5 |
| kinnan | 20261215-121536-g02-2a34 | 0 | PASS | 10 | Finale of Devastation + combat | 447 | 2.34 / 4.4 |
| kinnan | 20261215-121646-g03-74d1 | 3 | PASS | 7 | Finale of Devastation + combat | 556 | 3.45 / 7.0 |
| kinnan | 20261215-121822-g04-366e | 2 | PASS | 8 | Finale of Devastation + combat | 391 | 3.04 / 6.0 |
| kinnan | 20261215-121920-g05-f47c | 1 | PASS | 8 | combat | 587 | 2.16 / 3.5 |
| sisay | 20261215-121507-g01-0fa0 | 2 | PASS | 8 | combo: Mount Doom pings (Sisay engine) | 2198 | 2.7 / 4.5 |
| sisay | 20261215-121920-g02-f4fc | 1 | PASS | 10 | combo: Mount Doom pings (Sisay engine) | 2996 | 1.86 / 3.3 |
| sisay | 20261215-122205-g03-7daa | 0 | PASS | 9 | combo: Mount Doom pings (Sisay engine) | 3875 | 1.45 / 2.2 |
| sisay | 20261215-122448-g04-cbf0 | 3 | PASS | 8 | combo: Mount Doom pings (Sisay engine) | 2050 | 1.97 / 3.5 |
| sisay | 20261215-122643-g05-44cf | 2 | PASS | 6 | combo: Mount Doom pings (Sisay engine) | 2031 | 1.19 / 1.6 |
| rogthras | 20261215-121540-g01-2cd8 | 3 | PASS | 9 | combat | 469 | 3.24 / 5.6 |
| rogthras | 20261215-121704-g02-edf3 | 2 | PASS | 8 | combat | 481 | 4.35 / 7.8 |
| rogthras | 20261215-121814-g03-dbae | 1 | PASS | 10 | combat | 407 | 3.37 / 6.7 |
| rogthras | 20261215-121916-g04-f35b | 0 | PASS | 8 | combat | 320 | 4.32 / 7.5 |
| rogthras | 20261215-121952-g05-3d06 | 3 | PASS | 9 | combat | 317 | 2.94 / 5.4 |
