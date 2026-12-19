# Primer gap analysis: our four cEDH pilots against published primers (19 Dec 2026)

Analysis only. No decklist or code was changed (owner rule: do not change decklists). Written on `cedh-agent-v1`.
Method: web primers (summarised in my own words, no long quotes) compared with `data/cedh/lines.toml`,
`data/csi/rogthras-lines.toml`, `docs/cedh/cards/*.md`, `docs/cedh/bluefarm/lines.md` + `line-coverage.md`, the planners
(`commander_lab/agents/csi/kinnan_dev.py`, `sisay_dev.py`, `sisay_convert.py`, `rogthras.py`, `planner.py`, `model.py`,
`keep.py`, `competitive/breach.py`) and `docs/cedh/training/ISSUES.md` (I-001..I-041, not duplicated here; cited by id).

Our lists (from `runs/tr-r07-*/decks/*.resolved.dck`): Blue Farm (Tymna + Kraum), Kinnan (commander Kinnan, Thrasios
in the 99), RogThras (Rograkh + Thrasios, Kinnan and Squirrel Girl package in the 99), Sisay (Sisay; Kinnan,
Selvala, Derevi, Emiel, Marvin, Ioreth, Mount Doom in the 99).

Status legend for routes: **(a)** modelled and executed; **(b)** modelled, planner knows it, executor cannot run it;
**(c)** not modelled (including "documented only" lines that no planner reads). Status is read from code on this
branch; work on other branches (`wip/sisay-untap-loops`, `wip/mana-cushion`) is noted but not counted.

## 1. Sources

What I read (fetched and read) versus what I could not:

| Deck | Read | Not read (reason) |
|---|---|---|
| all | cEDH Decklist Database home page https://cedh-decklist-database.com/ (entries, archetype blurbs, deck links; page is 113k chars, I read the first 100k) | EDHTop16 (not searched or fetched); all Moxfield pages (HTTP 403 for automated fetch) |
| Blue Farm | https://learncedh.com/decklists/tymna-kraum ; https://draftsim.com/blue-farm-edh-deck/ ; https://edhrec.com/articles/a-cedh-guide-to-tymna-the-weaver (no win routes in it) | CDD Moxfield lists 2zSXC86KokyKs6vAS9-_sw, 7O1sCuIti0igU6Us_Jhadg (+ /primer), RZ9n7bcoekGb7o6IGFPn8g (403). A search snippet said a Blue Farm primer wants turn-1/2 draw engines and 7+ mana turbo hands, but I did not read that page myself |
| Kinnan | https://edhrec.com/articles/building-kinnan-bonder-prodigy-for-cedh/ ; https://learncedh.com/decklists/kinnan | CDD Moxfield lists "No Bad Cards" Mi4yPy0jFUGPx6pI5x3OVw and "Mana Printer" b2x5nTi6gEuSlyWhdqDlQQ (403, not tried individually) |
| RogThras | https://edhrec.com/articles/building-rogthras-rograkh-and-thrasios-for-cedh ; https://commandersherald.com/an-introduction-to-rograkhs-bouncy-house-rog-thras-in-cedh (Sam Black, a different, Dockside/Curio build) ; https://learncedh.com/decklists/rograkh-thrasios | CDD Moxfield "Thras-and-Silent Rog" BNWjUa_lA0mzxNpgpHDGSA (403); hipstersofthecoast primer (found in search, not fetched) |
| Sisay | https://learncedh.com/decklists/sisay ; https://edhrec.com/combos/rgw/527-4499-6791 (Selvala + Emiel loop) | https://tappedout.net/mtg-decks/sisay-waifu-deck-legendary-breasts-cedh (403: I only have the search-result summary, treat as secondhand); CDD Moxfield Sisay lists (403) |

Caveat that matters: **none of the readable primers gives a mulligan or tutor-by-situation table for these decks**
(Learn cEDH gives card-type guidance for Blue Farm/Kinnan; the Sam Black article gives real rules for a different
RogThras build). Where I write "primer says", it is that source only. Our lists differ from the primer lists (e.g.
no Dockside Extortionist, Cloudstone Curio, Hullbreaker in RogThras; no Isochron Scepter or Cephalid Coliseum in
Kinnan; no Aminatou, Bolas or Oath of Teferi in Sisay), which removes many primer routes (listed per deck as excluded).

Existing results for context (`docs/cedh/training/SCOREBOARD.md`, tr-r07 goldfish, median own turn): Blue Farm 5
(11 wins/24), Kinnan 5.5 (6/24), RogThras 9 (5/24), Sisay 7.5 (2/24). Primer speed claims: Blue Farm turn 3 storm
kill with rituals, turn 3-5 typical (Learn cEDH/search snippet); Kinnan turn 2 Kinnan, turn 3 engine; RogThras
turbo (turn 1 Rograkh, Cradle early); Sisay "wins once it makes ~3+ mana" per a secondhand snippet.

## 2. Blue Farm (Tymna + Kraum)

### 2.1 Win routes (every card in our list)

| Route | Cards | Sequence | Status |
|---|---|---|---|
| Oracle + Consultation | Thassa's Oracle, Demonic Consultation | cast Oracle, respond to trigger naming a commander | (a) `oracle_consultation` (lines.toml, executable); `planner.py` ROUTES |
| Oracle + Tainted Pact | Oracle, Tainted Pact | same, decline every Pact pick (no duplicate names) | (a) `oracle_pact` |
| Flash Photography Oracle | Oracle, Flash Photography | token Oracle after library exiled | (a) `photo_oracle` route (planner.py); "supported" A4 in bluefarm/lines.md |
| Breach + LED + Brain Freeze, mill self, escape Oracle | Underworld Breach, Lion's Eye Diamond, Brain Freeze, Oracle | Breach, loop LED + Freeze to empty library, Oracle | (a) `competitive/breach.py`; planner route `breach_led_brainfreeze`. (lines.toml still says "documented": stale) |
| Breach loop milling opponents (Oracle gone) | Breach, LED, Brain Freeze | Freeze copies target opponents | (a) `breach_mill_opponents`, scenario `bf-l7-oracle-exiled` (b5) |
| Breach + Grinding Station + 0-cost artifact | Breach, Grinding Station, Petal/Opal/Diamond/Mox/LED | station loop | (a) scenarios `station-l1..l3` pass (b5); lines.toml says "documented": stale |
| Breach + Lotus Petal + Freeze | Breach, Lotus Petal, Freeze | as B1 with Petal | (b) "partly": Petal escape in the model, not in the reference loop executor's scripts (bluefarm/lines.md B2) |
| Breach + LED + Wheel of Fortune | Breach, LED, Wheel | refill hand each loop | (b) "partly" (B3): Wheel loop runs in the model; executor takes red |
| Ad Nauseam (into Oracle/Freeze/Breach) | Ad Nauseam + payoff in library | cast with mana and life, draw until win | (a) `fx ad_nauseam` in model.py, stop rule per Joe 16 Dec (reveal above 10 life) |
| Necropotence one-turn line | Necropotence + extra-turn enabler (Borne Upon a Wind, Valley Floodcaller, Final Fortune) | pay life, finish with enabler at end step, win next turn | (a)/(b) `necro` dig and end-step enablers in model; "partly, no setup plan" (D1); Final Fortune only with a proved win (D4) |
| Gifts/Intuition piles | Gifts Ungiven, Intuition + Oracle/Breach/pieces | worst-case-split pile | (a) proved against every split (C3) |
| Beseech the Mirror bargained | Beseech + Oracle etc. | free cast of an MV<=4 tutor target | (a) C1 |
| Mnemonic Betrayal, non-combo finishers (Kraum/Bowmasters combat, Mayhem Devil, Wheel as a "refill" win) | listed by Learn cEDH | | (c): Mnemonic Betrayal is "not a line here" (B6); combat finishers not planned |

Excluded primer routes (missing cards): Dockside Extortionist flicker lines (Dockside not in list), Hermit Druid + Oracle
(not in list), Wishclaw (not in list).

### 2.2 Primer guidance on speed and how ours compares

* Draw engine on turn 1-2 (Rhystic Study, Mystic Remora, Esper Sentinel, or a commander); fast mana into the
  commander or a protected win; mulligan hands that cannot develop by turn 1-2; keep hands that can reach 7+ mana for
  Ad Nauseam/Breach early (Learn cEDH).
* Tutors: Demonic Tutor / Intuition / Diabolic Intent for the win piece midgame; Consultation/Pact as the library
  exiler; instant-speed tutors for the extra-turn enabler on the Necropotence lines (Learn cEDH).
* Ours: `keep.py` is one generic rule for all four decks (keep.py docstring): it counts a "cheap card-draw engine" as a
  play, and has a Breach branch (`_led_line`), but nothing says "turbo hand (7+ mana) keep" or "no engine, no fast
  mana, mull". Open as I-003 (3 Blue Farm goldfish seats in r07). Tutor choice: I-002 (Vampiric took Gifts while the
  plan named Oracle + Pact), I-019 (fetch/tutor order ignores Oracle's UU).
* Learn cEDH warns that Esper Sentinel and Kraum can force a draw from an emptied library around the Oracle trigger,
  so remove them or leave a few cards (Pact). I found no handling of this in `model.py`/`planner.py` (grep for
  "Sentinel" hits only `turnplan.py`/`knowledge.py` as draw engines). **Uncertain**: I did not trace whether the
  engine's trigger ordering makes it a real risk for our own Sentinel/Kraum; it is worth one scenario test.

### 2.3 Cards in our list never used (or only generically) that primers say matter

* Mnemonic Betrayal (only in `roles.py` hold and `goldfish.py`), Mayhem Devil (only `knowledge.py`), Orcish Bowmasters /
  Kraum / Tymna combat as a finisher, Grand Abolisher / Voice of Victory as win protection on our own turn (reactive
  specialists only), Delney, Lotho, Tataru Taru, Valley Floodcaller beyond "flash enabler" (roles only for Delney, Tataru),
  Starting Town, Mistrise Village (no deck-specific role).
* None of these is a primer speed lever except Mnemonic Betrayal and combat finishers, both slow routes.

### 2.4 Top 5 gaps, ranked by expected effect on goldfish win turn (judgement; no measurement)

1. **Mulligan/keep tuned to the deck** (I-003). Primer: keep draw-engine and 7+-mana hands, mull the rest; ours is a
   shared threshold rule with only a Breach special case. Test: a fixed seven of two lands, Mystic Remora, Chrome Mox,
   Thassa's Oracle, Force of Will, Rite of Flame (should keep) versus seven with two lands, three reactive spells and one
   rock (should mull), run through `keep.py`; then 20 goldfish seeds per hand class on `configs/cedh/goldfish-bluefarm.toml`.
   Files: `csi/keep.py`, `scripts/line_bench.py`.
2. **Tutor selection for the plan's missing piece** (I-002, I-019). The win turn is set by whether the first tutor
   finds the right card. Test: position with Oracle + Consultation both missing, Vampiric/Demonic/Gifts in hand and four
   lands (scenario family `oc-l3-*`, `escape-dt-l6`); assert the tutor finds the piece the planner named. Files:
   `csi/planner.py` (`_tutor_relevance`), `csi/model.py` (`_tutor`, `pile_splits`).
3. **Necropotence setup plan** (D1 "no setup plan"; `necro-l5` passes only about 36% next turn). The primer's one-turn
   Necropotence line (pay life, enabler at end step) is a turn-2/3 win when the hand holds Necro + Borne/Final Fortune/
   Floodcaller. Test: scenario with Necropotence, Dark Ritual, Borne Upon a Wind, 4 lands (`necro-l1`, `necro-l5`).
   Files: `csi/model.py` (`necro`), `csi/planner.py` (`necro_hand`, `necro_life_floor`).
4. **Oracle-line hazards** (Esper Sentinel/Kraum draw from empty library; Deafening Silence, I-018; Voice/Abolisher, I-014).
   Mostly an interactive-game issue, but a goldfish self-inflicted version exists if our own Sentinel is out. Test:
   Oracle + Pact in hand with our Esper Sentinel on the battlefield (`oc-l5-*` family). Files: `csi/model.py`, `csi/specialist.py`.
5. **Non-combo finishes when pieces are missing** (Mnemonic Betrayal, Kraum/Tymna/Bowmasters combat, Wheel loop executor
   for red). Small effect on median turn, larger on win rate in games where Oracle/Breach are exiled or countered.
   Test: `bf-l7-oracle-exiled` variants with Freeze missing. Files: `competitive/breach.py`, `csi/planner.py` ROUTES.

Also housekeeping: `data/cedh/lines.toml` marks `breach_led_brainfreeze`, `breach_grinding_station`, `breach_petal_*`
as "documented" although `breach.py`/planner execute them; that file is hash-frozen (`tests/test_reference_freeze.py`)
so the stale labels should be fixed in `docs/cedh/bluefarm/lines.md` terms only, not by editing the toml.

## 3. Kinnan, Bonder Prodigy

### 3.1 Win routes (every card in our list)

| Route | Cards | Sequence | Status |
|---|---|---|---|
| Kinnan + Basalt Monolith, outlet Thrasios or Finale | Kinnan, Basalt Monolith, Thrasios / Finale of Devastation | tap Basalt (3 + 1), untap (3): net +1 per cycle; Thrasios draws deck, cast creatures, Finale X>=10 | (a) `kinnan_basalt` (executable), `kinnan.py`, `kinnan_dev.py` |
| Nyxbloom Ancient + Basalt / Grim | Nyxbloom, Basalt or Grim Monolith | triple mana loop, same outlets | (a) `nyxbloom_basalt`, `nyxbloom_grim` |
| Colour conversion for the outlet (Packbeast) | Stonework Packbeast ({2}: any colour) | colourless to {G}{G} / Kinnan's dig | (a) `kinnan_dev.py` header (Packbeast), `kinnan.py` |
| Mirage Mirror conversion (copy a land for colours, copy Basalt to untap) | Mirage Mirror, Basalt, Kinnan | EDHREC route to infinite coloured mana | (c): Mirage Mirror is only a "dork/rock" token in `kinnan.py` PIECES list and an adviser cast; no loop, no conversion plan |
| Hullbreaker Horror + two mana-positive rocks (Mox Amber + Lotus Petal, Sol Ring, Mana Vault) | Hullbreaker Horror, Kinnan, Mox Amber, Lotus Petal / Sol Ring / Mana Vault | cast rock, bounce another with Horror's trigger, recast: infinite mana (storm) | (c): in lines.toml as `hullbreaker_*` "documented" only; no planner or executor reads it. `specialists.py:1458` only stops the 500-prompt trigger spam |
| Kinnan's own dig as outlet | Kinnan, coloured mana | {5}{G}{U}: non-Human creature from top five | (a) in `kinnan_dev.py` rule 4, needs colour (Packbeast) |
| Treasure Vault conversion | Treasure Vault + colourless engine | pay {X}{X}, tap, sac: X Treasures = coloured mana for Finale {G}{G} and the dig | (c): Treasure Vault is only in `knowledge.py`/`roles.py`; not in `kinnan_dev.py`. Learn cEDH mentions it for infinite Treasure (secondhand reading: I did not verify the exact loop; treat as uncertain) |
| Faerie Mastermind / Endurance decking | Mastermind, Endurance, infinite mana | opponents draw out | (c); **uncertain** whether it is a win without Cephalid Coliseum (not in list): we would deck first unless library sizes favour us |

Excluded (missing cards): Isochron Scepter + Dramatic Reversal (Scepter not in list), Cephalid Coliseum lines, Whir of
Invention / Copy Artifact / Mystical Tutor (not in list), Tidespout Tyrant.

### 3.2 Primer guidance versus our planner

* Primer: Kinnan on turn 2, artifact ramp and dorks on turn 3, go off by turn 3-4; hold interaction; activate Kinnan's
  ability at end of turn. Artifact tutors (Transmute Artifact, Whir) exist to find the Monolith; Basalt is the single
  critical piece, Hullbreaker is the backup engine (EDHREC), Mirage Mirror the colour fixer.
* Ours: `kinnan_dev.py` rules 1-8 match the Basalt plan closely (Kinnan first, missing monolith from hand, then
  Tezzeret -X, then artifact tutor; Thrasios/Finale as outlet; Packbeast conversion). Gaps: it has **only one engine**,
  so any game without Basalt/Grim + Nyxbloom has no development target; the backup (Hullbreaker + rocks) is the primer's
  own answer and is absent. Mulligan is the shared `keep.py` (no "T2 Kinnan" criterion: it counts dorks and rocks but
  nothing says "Kinnan castable turn 2 with G + U source").
* Tutor comparison: planner fetches the nearest missing piece (rule 5); primer agrees for Basalt. Primer does not rank
  GSZ/Chord/Nature's Rhythm targets beyond "Thrasios"; ours fetches Thrasios, matching.

### 3.3 Cards in our list never planned (or only generic) that matter for speed

* Hullbreaker Horror as an engine (only a generic big creature), Treasure Vault, Mirage Mirror (conversion role),
  Clever Impersonator / Phyrexian Metamorph / Mirrormade (copying Nyxbloom Ancient doubles the tripling: x9 per tap each,
  or a second Basalt; `kinnan.md` notes the `copy` adviser has no cEDH branch), Seedborn Muse (untaps our permanents on
  others' turns), Imposter Mech and Moonsilver Key (listed as rocks only), Consecrated Sphinx (value only).
* Dramatic Reversal has no partner in the list (Isochron absent): correctly unused.

### 3.4 Top 5 gaps for Kinnan

1. **Backup engine: Hullbreaker Horror + Kinnan + two mana-positive rocks.** The deck has about 15 rocks; Basalt/Grim is
   one or two cards. Adding this as a second goal in `kinnan_dev.py` (plus an executor, the trigger spam guard already
   exists) raises P(engine by turn 4) the most. Test: Kinnan, Hullbreaker, Mox Amber on battlefield, Lotus Petal in hand
   with Thrasios in library: expect infinite mana and Thrasios dig. Files: `data/cedh/lines.toml` is frozen: add the line
   CSI-side (as `data/csi/rogthras-lines.toml` does), `csi/kinnan_dev.py`, `csi/kinnan.py`, `competitive/specialists.py` (~1458).
2. **Colour conversion beyond Packbeast: Mirage Mirror and Treasure Vault** (Finale needs {G}{G}, dig {G}{U}; engine
   is colourless). I-006/I-015 show colour accounting already hurts. Test: Kinnan + Basalt untapped, no green source,
   Treasure Vault or Mirror in play; expect Finale or dig within the turn. Files: `csi/kinnan_dev.py`, `csi/kinnan.py`.
3. **Copy effects on the engine** (Metamorph / Clever Impersonator / Mirrormade onto Nyxbloom, Basalt or Mana Vault).
   Turns a missing second piece into a castable one. Test: Basalt + Phyrexian Metamorph in hand, no Nyxbloom (copy
   Basalt gives a second untapper), and Nyxbloom out + Impersonator. Files: `csi/kinnan_dev.py`, `competitive/roles.py`.
4. **Deck-specific keep rule** (turn-2 Kinnan: G/U source + dork/rock, or a tutor path to Basalt). Shared rule today;
   Kinnan goldfish median 5.5 with 6/24 wins (r07) suggests slow or no starts. Test: hands with Kinnan + one land +
   Sol Ring vs Kinnan + no mana; compare keep decisions and turn-of-Kinnan across 20 seeds. Files: `csi/keep.py`.
5. **Resource-accounting bugs that delay Kinnan a turn** (I-006, I-007, I-008, I-009, I-039: existing issues, not new);
   fixing them is likely worth more than any of 1-4 individually, because they hit the same seats. Test: existing r07
   replays (521b, e1f9, 1a75, 90a4). Files: `competitive/specialists.py`, `csi/payment.py`.

## 4. RogThras (Rograkh + Thrasios)

### 4.1 Win routes (every card in our list)

| Route | Cards | Sequence | Status |
|---|---|---|---|
| Eternal Witness + Snap + Gaea's Cradle (+ a blue land) | Eternal Witness, Snap, Cradle, blue land | Snap Witness (untap Cradle + land), recast Witness returning Snap; N-4 net green; storm +2 | (a) `witness_snap_cradle` (rogthras-lines.toml, rogthras.py `engine_step`); in primer (EDHREC, Sam Black) |
| Oboro Breezecaller + Talon Gates + Cradle | Oboro, Talon Gates of Madara, Cradle | Oboro returns Talon, replay Talon (landfall), untap Cradle; N-5 net | (a) `oboro_talon_cradle`; in EDHREC primer |
| Squirrel Girl + Enduring Vitality / Cryptolith Rite + Shang-Chi / Samut | Unbeatable Squirrel Girl, Vitality or Rite, Shang-Chi or Samut | double Squirrels each activation | (a) `squirrel_vitality_shangchi` (list-specific; not in the primers I read) |
| Squirrel Girl + Earthcraft + basic land | Squirrel Girl, Earthcraft, a Forest | tap each Squirrel to untap the basic | (b) in rogthras-lines.toml, `steps = []`, "not executed by rogthras.py (the reference plays it)" |
| Finale of Devastation X>=10 haste alpha | Finale + creatures | finisher after any engine | (a) `finale_haste` |
| Samut + Squirrel army | Samut, Squirrel Girl | haste army | (a) `samut_squirrel_army` |
| Thrasios dig to a finisher | Thrasios + unbounded mana | draw the deck | (a) `thrasios_dig` (honest "not a verified win") |
| Chatterstorm as a storm finisher with the Cradle loop | Chatterstorm + Snap/Witness storm | tokens (Squirrels) with storm count | (c): outlet text in lines.toml (`witness_snap_cradle`), but rogthras.py uses it only as a tutor target (line 1447), no step |
| Valley Floodcaller loop (EDHREC) | Floodcaller, rock, Banishing Knack/Retraction Helix | | excluded: Knack and Helix not in list |

Excluded (missing cards): Cloudstone Curio lines, Dockside/Barrin/Recruiter, Devoted Druid + Machine God's Effigy,
Hullbreaker + Mana Crypt, Displacer Kitten + Etali, Breach + Freeze + LED (Breach not in list), Kinnan + Basalt (Basalt
not in list).

### 4.2 Primer guidance versus our planner

* Primer (Sam Black, explicit): keep only hands with two or more lands **and** an accelerant; mulligan two or more
  purely reactive spells unless castable proactively; mulligan decent hands without the best cards on the first or
  second look; value mana and card-draw engines over a specific combo; empty the hand, do not hold situational cards.
  All primers: land Gaea's Cradle early (Crop Rotation best, Sylvan Scrying also); Rograkh turn 1 (free) to enable turn-1
  Mox Amber / Springleaf Drum / Earthcraft / Deflecting Swat / Fierce Guardianship; Training Grounds and Biomancer's
  Familiar make Thrasios cheap; Candelabra of Tawnos (or Emerald Charm) untaps Cradle.
* Ours: Rograkh is cast free for bodies (rogthras.py 2146-2151, correct); Crop Rotation/Sylvan Scrying are in the tutor
  table; cost reducers are used for Oboro (REDUCERS). Gaps: the line planner is unstable (I-001: flips targets, holds lines
  whose pieces no tutor reaches, spends mana off-line) which is the main reason the goldfish median is turn 9; the
  keep rule is shared (no "needs an accelerant", no "reactive-spell glut"); Candelabra is unused.
* Tutor comparison: Sam Black's chain (Spellseeker -> tutor, creature tutors lead to a win when mana allows) is
  partly mirrored: ours lists Spellseeker (`instant_sorcery_2`), GSZ, Chord, Finale, Nature's Rhythm, Invasion. Not
  modelled: Spellseeker fetching Crop Rotation/Snap as a Cradle or loop enabler is not a ranked choice.

### 4.3 Cards never used (or generic only) that primers say matter

* **Candelabra of Tawnos** and **Magus of the Candelabra** (`roles.py` only; primers: untap Cradle for mana, X-untap of
  lands). **Valley Floodcaller, Cloud of Faeries** (untap effects; roles only; no partner for the primer loop).
  **Marwyn, the Preserver** (no code reference). **Wild Growth** (with Earthcraft the primer values enchanted basics:
  roles only). **Mockingbird, Phantasmal Image, Flesh Duplicate, Gilded Drake** (copy/swap bodies; Drake in goldfish only).
  **Chatterstorm** as finisher (above). **Springleaf Drum** is used (good: primers want it turn 1-2). **Louisoix's Sacrifice,
  Flare of Duplication, Veil of Summer** are reactive (I-031: Veil cast turn 1 as draw).

### 4.4 Top 5 gaps for RogThras

1. **Stabilise the line planner (I-001).** The existing top priority; primers say the turbo plan is Cradle + bodies +
   one engine, not line-hopping. Test: seven with Rograkh, Mox Amber, Springleaf Drum, Birds of Paradise, Crop Rotation,
   Eternal Witness and a Forest, Cradle in library; assert the same target line for three consecutive turns and a Cradle
   by turn 2-3. Files: `csi/rogthras.py` (`target_line`, `distances`, `develop`), `tests/test_rogthras_lines_*.py`.
2. **Execute the Squirrel Girl + Earthcraft line** (b). It needs one fewer piece than Vitality + Shang-Chi, no haste source,
   a Forest the deck has, and Wild Growth boosts it. Today it is modelled but `steps = []` in `rogthras-lines.toml`. Test:
   Squirrel Girl, Earthcraft, Forest, three other creatures on the battlefield, Samut in hand: expect an army and win. Files:
   `csi/rogthras.py` (`engine_step`, `squirrel_step`, `squirrel_runs`), `data/csi/rogthras-lines.toml`.
3. **Candelabra of Tawnos (and Magus) as a Cradle untap / mana multiplier.** Both primers name it; with Cradle at N=5
   it is +4 net once a turn, a speed lever for Oboro/Witness lines (which need N>=5 or 6). Test: Cradle, Candelabra, five
   creatures: line distance for `oboro_talon_cradle` should drop. Files: `csi/rogthras.py` (`mana_per_turn`, `distances`).
4. **Deck-specific keep rule** (needs two lands plus an accelerant; mulligan two-plus reactive spells; value Cradle
   access). Shared `keep.py` today. Test: seven of two lands, Force of Will, Force of Negation, Pact, Fierce Guardianship,
   Cradle versus seven of two lands, Springleaf Drum, Rograkh, Crop Rotation. Files: `csi/keep.py` (I-003).
5. **Chatterstorm as an executed finisher for the Witness/Snap storm loop** and Finale X choice (I-030: verified win
   dropped for a dig, Finale spent on Oboro). Test: Witness + Snap + Cradle loop running with Chatterstorm in hand and
   no Squirrel Girl/Finale. Files: `csi/rogthras.py` (`simulate`, `finisher_in_library`), `data/csi/rogthras-lines.toml`.

## 5. Sisay, Weatherlight Captain

### 5.1 Win routes (every card in our list)

| Route | Cards | Sequence | Status |
|---|---|---|---|
| Derevi + Emiel + Bloom Tender, then Mount Doom pings | Derevi, Emiel, Bloom Tender, Sisay (fetch Doom), {1}{B}{R} per ping | Emiel blinks Derevi ({3}), Derevi untaps Tender / Doom | (a) `sisay_convert.py` |
| Derevi + Emiel + Gaea's Cradle (N>=4) | Derevi, Emiel, Cradle | same, Cradle as source | (a) `sisay_convert.py` |
| Derevi + Emiel + Selvala (X mana, G to activate) | Derevi, Emiel, Selvala | blink nets X-4 | (a) `sisay_convert.py` header (Selvala as third source, colour split answered) |
| Cryptolith Rite + creature mana | Rite plus the loops above | no extra work | (a) "needs nothing extra" per `sisay_convert.py` header |
| Selvala + Emiel + Tyvar (no Derevi) | Selvala, Emiel, Tyvar (haste for abilities) | Emiel blinks Selvala, Tyvar lets her tap again; X>=4 nets | (c): lines.toml `selvala_tyvar_emiel` "documented"; Tyvar appears in `sisay_convert.py` only in a comment (line 280). EDHREC shows the Selvala + Emiel loop with a haste enabler |
| Marvin + Ioreth untap loop with a legendary mana creature (Selvala, Kinnan with rocks) | Marvin, Ioreth, Selvala | infinite untaps | (c) on this branch (`marvin_ioreth` documented); I-037 in progress on `wip/sisay-untap-loops` |
| Relic of Legends with the Marvin/Ioreth untaps | Relic, Marvin, Ioreth, any legendary creature | tap each legend for any colour, untap | (c): Relic of Legends appears in no code file; candidate extra mana source for the same loop |
| Sisay tutor ladder to loop pieces | Sisay + legends in library | WUBRG per search, MV below power | (a) `sisay_dev.py` (uniform-cost search for the fastest board) |

Excluded (missing cards): Aminatou + Nicol Bolas + Oath of Teferi (Learn cEDH's first line), Emiel + Orcish Bowmasters
(infinite damage), Faeburrow Elder, Jegantha companion lines, Shivan Gorge, Dynaheir.

### 5.2 Primer guidance versus our planner

* Learn cEDH: mana dorks and rocks first so Sisay's {W}{U}{B}{R}{G} search becomes affordable; legends out early to
  raise her power; Ragavan, Lotho, Smothering Tithe as mana engines. Win by assembling Emiel + Derevi + a source and a
  finisher (Mount Doom). No mulligan or ordered tutor list. Secondhand (tappedout snippet): the deck can win as soon as
  it can make three or more mana; tutoring Derevi (or having Tyvar) is the access point to the Emiel loop.
* Ours: `sisay_dev.py` implements a better-than-primer search (power model, mana units, horizon 4 turns) and its
  "fetch order Derevi before Marvin" is right (I-037 note). Gaps: the planner considers **one** loop family
  (Derevi + Emiel) and **one** search a turn (I-017); the benchmark game 5 win line (Selvala + Ioreth + Marvin) is not
  in the model (I-037); the mulligan chain problem is open (I-003: 4 Sisay-gf seats).
* Tutor comparison: primer fetches loop pieces for the *fewest* mana; ours matches in principle but ignores
  Agatha's Soul Cauldron as a development piece (it makes every unit pay Sisay's colours; `sisay.md` flags it P1: payment
  logic knows it, but the planner never fetches or casts it as a step, since a colourless legend adds no power).

### 5.3 Cards never used (or generic only) that matter for speed

* **Relic of Legends** (no reference), **Gran-Gran, Magda, Lavinia, Spider-Woman, The Queen of Dale, Cabbage Merchant,
  Touch the Spirit Realm, Loki's Scepter, Tyvar as a loop piece, Tataru Taru** (all `roles.py` generic or absent from
  `sisay_dev.py`). **Teferi, Who Slows the Sunset / Time Raveler** (untap/bounce effects, no role in the loop planner).
  **Kinnan in the Sisay list** is modelled as a generic-mana bonus (`_kinnan` units) but not as a Selvala/rock doubler
  target. **Ragavan, Lotho, Smothering Tithe** (primer mana engines): Treasures count as units, but the cards are not
  development targets.

### 5.4 Top 5 gaps for Sisay

1. **Marvin + Ioreth untap loop with Selvala / Relic of Legends (I-037, in progress on `wip/sisay-untap-loops`).** Joe's
   game 5 won this way on own turn 5; our pilot goldfish median is 7.5. Test: Marvin, Ioreth, Selvala on battlefield and
   Sisay in command zone, Mount Doom in library; expect Doom fetched and a kill. Add Relic of Legends as a second source
   scenario. Files: `csi/sisay_convert.py`, `csi/sisay_dev.py` (`_goal`, `_convertible`), `tests/test_sisay_selvala.py`.
2. **Selvala + Emiel + Tyvar line** (no Derevi needed; Tyvar and Emiel are both Sisay fetch targets at MV 4-5 area).
   Gives a second loop family when Derevi is missing or exiled. Test: Selvala, Emiel, Tyvar on battlefield, Sisay out.
   Files: `csi/sisay_convert.py`, `csi/sisay_dev.py` (`_fetch_candidates`).
3. **Multiple searches per turn and Cauldron as a development step (I-017).** Sisay's search is only five mana; with
   ramp the right plan is two fetches a turn. Planner plans one (g04-a674: Derevi, then cheap casts instead of Emiel).
   Test: eight units of mana, Sisay out, Derevi and Emiel in library; expect both fetched this turn. Files:
   `csi/sisay_dev.py` (`search`, `_tutor_rec`).
4. **Deck-specific keep rule** (I-003, I-035 fixed one case): the primer's plan needs dorks/rocks and early legends.
   Four r07 Sisay-gf losses were mulligan chains. Test: two-land sevens in the human-benchmark set (R-008) plus a
   one-lander with Birds + Sol Ring; compare keep decisions and turn of Sisay. Files: `csi/keep.py`.
5. **Derevi untap target and enter-trigger choices (I-032), Mount Doom payment (I-027).** Existing open items; fixing
   them removes the most common "loop was there, did not finish" failures. Files: `csi/sisay_convert.py`, `competitive/sisay.py`.

## 6. Cross-deck summary

| Deck | (a) executed routes | (b) planner knows, executor cannot | (c) not modelled, all cards in list | Largest speed gap |
|---|---|---|---|---|
| Blue Farm | Oracle + Consultation/Pact, Photography Oracle, Breach+LED+Freeze, mill-opponents Breach, Grinding Station Breach, Ad Nauseam, Necropotence enabler, piles | Breach + Petal + Freeze, Breach + LED + Wheel (partly) | Mnemonic Betrayal, combat finishers; Sentinel/Kraum empty-library hazard (uncertain) | Mulligan and tutor choice (I-002/I-003), not missing routes |
| Kinnan | Basalt + Kinnan, Nyxbloom + Basalt/Grim, Thrasios/Finale outlets, Packbeast conversion | none | Hullbreaker + rocks, Mirage Mirror, Treasure Vault conversion, copying Nyxbloom (all four are gaps) | Single-engine dependence: no backup when Basalt is absent |
| RogThras | Witness+Snap+Cradle, Oboro+Talon+Cradle, Squirrel Girl + Vitality/Rite, Finale, Samut army, Thrasios dig | Squirrel Girl + Earthcraft | Chatterstorm finisher, Candelabra/Magus mana | Planner flipping lines (I-001) and generic keep rule |
| Sisay | Derevi + Emiel with Bloom Tender / Cradle / Selvala; Doom finisher | none | Selvala + Emiel + Tyvar; Marvin + Ioreth (+ Relic of Legends; I-037 in progress) | One loop family and one search a turn |

Cross-deck points:
* All four decks share one `keep.py`. The primers that give any mulligan advice (Learn cEDH Blue Farm/Kinnan, Sam Black
  RogThras) all describe deck-specific criteria; this is the most repeated gap (I-003).
* Three of the four decks have a missing second engine that primers treat as the standard backup (Kinnan: Hullbreaker;
  Sisay: Selvala/Marvin loops; RogThras: Earthcraft line). Blue Farm already has several (B1-B5).
* Several cards are "roles-only" across decks (Candelabra, Magus, Relic of Legends, Treasure Vault, Mirage Mirror,
  copy effects). They are the cheapest source of extra mana or conversion and are the least tested.
* The stale labels in `data/cedh/lines.toml` (frozen) mean the file understates Blue Farm's coverage; trust
  `docs/cedh/bluefarm/line-coverage.md` instead.

## 7. Uncertainties

* Treasure Vault loop (Kinnan) and the Faerie Mastermind decking line: read from Learn cEDH's summary only; not verified
  against card text. Treat as hypotheses.
* "Expected effect on goldfish win turn" ranking is my judgement from the primers and the r07 median turns, not measured.
* The Sisay tappedout primer was not readable (403); its statements are from a search snippet.
* I did not read any Moxfield list (403) and did not consult EDHTop16.
* Other branches (`wip/sisay-untap-loops`, `wip/mana-cushion`) may already close some (c) rows; I looked at this branch only.
