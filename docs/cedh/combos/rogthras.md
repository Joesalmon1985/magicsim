# RogThras (Rograkh / Thrasios): independent combo audit

> Position proofs, missed-win lines and proposed scenarios (they name real hands and libraries) are in `rogthras-SPOILERS.md`. Do not read that file if you are going to play this deck.

Derived from the pinned list `decks/benchmark/cedh-pod-v1/rogthras.txt` (24 resolved decks of round tr-r09m4 are byte-identical) and the card classes in `upstream/mage-bench/Mage.Sets`. Part 1 was written to disk before any pilot code, pilot data or `docs/cedh` file was opened.

Notation: `n` = creatures you control (what Gaea's Cradle taps for), `S` = Squirrels you control, `u` = untapped creatures, `y` = mana one fresh creature gives. Basics in the list: exactly one Forest and one Island. Dryad Arbor is not basic. There is no Squirrel Nest or other token-making land Aura in the list.

## 1. Engines (unbounded resources)

### RT-E1 Squirrel Girl doubling
The Unbeatable Squirrel Girl, `{1}{G}{G}{G}`: make `S` Squirrels. She is herself a Squirrel; ability has no tap symbol, so her own sickness does not matter. After each activation there are `S` new untapped, summoning-sick Squirrels. The engine runs for ever when a fresh Squirrel can be turned into mana and `S*y >= cost`.

| converter for fresh tokens | needs | y |
|---|---|---|
| Earthcraft + own basic (Forest) | the basic only; sickness irrelevant (no tap symbol) | 1, +1 Wild Growth on that basic, +1 Badgermole Cub if that basic is earthbent |
| Cryptolith Rite or Enduring Vitality | haste for abilities: Shang-Chi, or haste: Samut, Hazoret's Champion | 1, +1 Kinnan, +1 Badgermole Cub |

* Cost 4 (`{G}{G}{G}`, 3, with Training Grounds or Biomancer's Familiar; the second reducer does nothing).
* Net per activation: `S` tokens and `S*y - cost` green. With y=1 it is self-paying from S=4.
* Start-up: simulate. From S=2 (she has just entered) and y=1, activations cost 4,4,4..., fresh taps give 2,4,8...; she and her first token are fresh too. Mana needed outside the squirrels: 4 for the first, less 2 from the first two bodies, then 4-2=2 for the second, then nothing.
* Colour: Forest gives green. **Island alone does not work** (GGG), unless Wild Growth is on it (U+G each, S>=3... pays) or another converter supplies green.
* Shang-Chi's own `{T}` (2 of one colour) may pay for this ability (creature source).
* Breaks: loss of Earthcraft/basic, Cursed Totem type effects, no haste for the Rite route. Collector Ouphe, Deafening Silence, Lavinia, Smothering Tithe, Rhystic Study do not touch it (no spells, no artifacts, no draws). Orcish Bowmasters only pings.

### RT-E2 Oboro Breezecaller + Talon Gates of Madara + Gaea's Cradle
`{2}, return a land: untap target land` returning Talon Gates, then `{4}: put Talon Gates from hand onto the battlefield` (activated ability from hand: not a land drop, instant speed).
* Loop: tap Cradle (n), tap Talon Gates (1), Oboro (2) untaps Cradle, Talon Gates (4). Net `n+1-6`. **n>=6** unbounded green; n=5 breaks even; with Training Grounds or Biomancer's Familiar Oboro costs 1: **n>=5**.
* Talon Gates' ETB phases out *up to one* creature: choose none.
* Colour: Talon Gates `{1},{T}`: any colour, so each extra loop converts 1; every colour is unbounded.
* Each loop is a landfall: unattached Springheart Nantuko makes an Insect a loop, so n=5 (n=4 with a reducer) also becomes unbounded.
* Start: Oboro may be sick. Talon Gates on the battlefield or in hand (+4 first). Talon Gates cannot be paid for with Shang-Chi mana (not a creature source); Oboro can.
* Cradle may be Shifting Woodland copying a Cradle in the graveyard (delirium, `{2}{G}{G}`).

### RT-E3 Snap + Eternal Witness + big land (land-untap recursion)
Snap returns Eternal Witness and untaps two lands; recast Witness, take Snap back. Cost `{1}{U}` + `{1}{G}{G}` = 5. Income: `n` (Cradle, tapped with Witness on the battlefield) + second land (needs one U a loop).
* Net `n + l2 - 5` where l2 is the second land's yield: **n>=5** with a one-mana blue land. n=4 breaks even (storm and ETBs only).
* Extra income: Cryptolith Rite/Vitality with haste (+1 for the recast Witness, +Kinnan, +Cub); Valley Floodcaller untaps Birds of Paradise and Mockingbird on each Snap.
* After banking green, loops untapping two blue lands turn green into blue.
* Breaks: Deafening Silence (one noncreature spell), counterspells, Lavinia does not (mana is spent), Rhystic/Remora give cards to opponents, not a stop. Phantasmal Image as the Witness fails (Snap targets it, it is sacrificed).

### RT-E4 This Town Ain't Big Enough + Eternal Witness + Cloud of Faeries + Cradle
The Town costs `{1}{U}` when it targets a permanent of yours; returns Witness and Cloud. Costs 2+3+2=7, income `n + l2`. **n>=7** with a one-mana blue land.

### RT-E5 Springheart Nantuko bestowed on Dryad Arbor
Each Arbor token is a land entering: landfall, pay `{1}{G}`, another Arbor. Each fresh Arbor must give 2 mana, at once.
* Shang-Chi or Samut (Hazoret's Champion) lets the Arbor tap; +Badgermole Cub = 2: **unbounded Arbors at zero net mana**.
* Earthcraft + Forest with Wild Growth = 2 without haste (zero net); Forest also earthbent with Cub = 3, net +1.
* Needs one land to enter first. Without the +1 it is net -1 a loop: a near miss.
* Mana comes only at the end, from an untapped or untappable Cradle.

### Bounded, but large
* Oboro + Cradle and K other lands: `K*(n-2)` (`n-1` with a reducer), one use of each land.
* Magus of the Candelabra / Candelabra of Tawnos (X lands), Deserted Temple, Formidable Speaker, Cloud of Faeries, Snap, each once a turn: every Cradle untap is `n` minus its cost.
* Crop Rotation + Witness copies through Springheart on Eternal Witness: one library land a loop.
* No untap ring exists: only Formidable Speaker untaps a nonland nonlegendary permanent and it costs its own tap; Magus, Candelabra, Temple untap lands only; Minamo untaps legendary permanents only and no untapper in the list is legendary.

## 2. Operations: providers and consumers

| card | provides | consumes | conditions |
|---|---|---|---|
| Gaea's Cradle | coloured mana G x n | untap | legendary |
| Earthcraft | converts any untapped creature (sick or not) to a basic untap; colour G/U by basic | untapped creatures | own (or any) basic |
| Cryptolith Rite, Enduring Vitality | coloured mana any, per creature; colour conversion | untapped creature, not sick or haste enabler | |
| Shang-Chi | 2 of one colour for creature-source abilities (Thrasios, Squirrel Girl, Oboro, Magus, Kinnan, Speaker, Faerie Mastermind); lets sick creatures use {T} abilities | | does not let them attack |
| Samut, Hazoret's Champion | haste for the whole army: lethal conversion and {T} mana | tokens | {1}{R}; Human |
| Kinnan | +1 for each nonland tapped for mana; outlet {5}{G}{U}: any non-Human creature | mana | (5 with reducer) |
| Badgermole Cub | +G for each creature tapped for mana, earthbent land with haste | | |
| Wild Growth | +G on a land | | |
| Training Grounds, Biomancer's Familiar | -2 generic on creature abilities, floor 1 | | Thrasios 2, Kinnan 5, Oboro 1, Speaker 1, Mastermind 2, Magus X-2 |
| Springleaf Drum | any colour from an untapped creature, sick ones too | creature | an artifact |
| Birds, Halfling, Arbor, Sol Ring, Petal, Moxen, Spirit Guide, lands | mana | | Halfling colours: legendary spells only |
| Magus, Candelabra, Deserted Temple, Oboro, Speaker, Minamo, Cloud of Faeries, Snap | untap | mana | see above |
| Thrasios | **draw outlet**, 4 (2) generic; lands go to play tapped | any mana | safe on an empty library in XMage |
| Wan Shi Tong X | draw floor(X/2), flash | {X}{U}{U} | a draw outlet in his own right; do not draw past the library |
| Faerie Mastermind {3}{U} | each player draws | U | see finishers |
| Finale of Devastation, Green Sun's Zenith, Chord of Calling (convoke with sick tokens), Nature's Rhythm (+harmonize), Invasion of Ikoria | creature tutor to play | mana/creatures | GSZ green only; Invasion non-Human only |
| Formidable Speaker, Pia, Spellseeker, Gamble, Crop Rotation, Sylvan Scrying, Sowing Mycospawn, Vibrance | tutor | mana, a discard | Spellseeker: instant/sorcery MV<=2 (Snap, Chatterstorm, Crop Rotation, Gamble, Scrying, not Finale: MV of X{G}{G} is 2, so **Finale and Nature's Rhythm are legal Spellseeker targets**, GSZ is MV 1 too) |
| Eternal Witness | recursion | mana, a re-entry | |
| Marwyn | returns lands to hand | 2 | |
| Shifting Woodland | copy of a graveyard permanent | 4, delirium | |
| Squirrel Girl, Chatterstorm, Springheart, Sokenzan channel | tokens | mana, storm, landfall | |
| Cyclonic Rift overload {6}{U} | clears all blockers | mana | |
| Valley Floodcaller, Emergence Zone, Borne Upon a Wind | sorceries at instant speed: Finale after blocks | | |

## 3. Finishers, and whether they win through blockers

Combat arithmetic used throughout: the seat needs, for each living opponent i, enough attackers that `(attackers_i - blockers_i) * power >= life_i` (trample, menace, flying only help).

| id | finisher | needs | through blockers? | three life totals? |
|---|---|---|---|---|
| RT-F1 | Finale of Devastation X>=10 | 12 mana with GG, main phase 1 (or instant speed in combat), creatures already on the battlefield count even if sick (all gain haste) | needs `blockers_i+1` attackers for each opponent once X >= life_i; also Finale may fetch one more body | yes with X >= the highest life and sum(blockers_i + 1) attackers |
| RT-F2 | Samut, Hazoret's Champion with a token army | {1}{R}, or Chord X=2 convoked by five green tokens, or Nature's Rhythm / Finale X=2 (4 mana, all green) | by numbers: sum(life_i + blockers_i) 1/1s | yes, unbounded tokens |
| RT-F3 | Thrasios with unbounded mana | 4 (2) a card | not itself a win: draws F1, F2 | yes via F1/F2 |
| RT-F4 | Wan Shi Tong X | {X}{U}{U} | same as F3 | |
| RT-F5 | Kinnan's ability repeated | 7 (5) each | puts every non-Human creature into play, no haste by itself (Samut and Shang-Chi are Human): **does not win alone this turn**; Vibrance put into play deals nothing (no RR spent) | |
| RT-F6 | Vibrance recast with RR | 5 (evoke 2) + a recursion loop: 3 damage each | ignores blockers | only inside E3/E4 with unbounded mana, 14 casts for 40 |
| RT-F7 | Faerie Mastermind {3}{U} repeated | unbounded mana incl. U | ignores blockers | wins only if own library >= largest opposing library + 4 (one extra draw for each opponent's second card); otherwise it kills the seat too |
| RT-F8 | attack with a non-sick army | | by numbers | |

**A summoning-sick army still wins this turn** by any of: Finale X>=10 (haste to all); Samut (cast, or fetched with Chord convoked by the sick tokens themselves, or Rhythm/Finale X=2); Earthcraft + basic turning the army into mana for Thrasios, Wan Shi Tong or Finale; Rite/Vitality with Shang-Chi or Samut doing the same; Springleaf Drum for one. Tapping tokens for mana takes them out of the attack, so keep `sum(blockers_i + 1)` untapped, or double once more at the end.

## 4. Near misses
* Earthcraft with only Dryad Arbor, duals or Cradle: no basic, no mana.
* Earthcraft with Island only and Squirrel Girl: no green.
* Squirrel Girl + Rite/Vitality without Shang-Chi or Samut: fresh tokens are sick; one doubling, not a loop.
* Oboro + Cradle without Talon Gates: bounded by lands.
* Talon Gates + Oboro with n<=4 (3 with a reducer); n=5 without Springheart.
* Snap + Witness with n+l2 <= 5, or no blue source.
* Springheart on Arbor with haste but no second mana.
* Unbounded Arbors, no Cradle, no Finale mana: infinite but cannot win this turn unless Samut is the haste source and an untapped army is left (each Arbor was tapped for the next, so it is not).
* Unbounded mana, Kinnan only: no win this turn unless a draw/tutor outlet is reached.
* Finale at X<10: no haste, no pump.
* Finale in main phase 2 or after attackers are declared (without prior attack): no combat left.
* Collector Ouphe (own card, too): Springleaf Drum, Candelabra, Sol Ring, Moxen, Petal off. None of E1-E5 uses an artifact.

---
# Part 2 (written after part 1 was on disk; pilot code, data and docs read from here on)

## 5. Additions and corrections to part 1

Found while searching the logged positions with `rt_search.py`; part 1 above is left as first written.

- **Badgermole Cub is an engine piece, not just a mana creature.** Put its earthbend counter on Gaea's Cradle: Cradle is then itself a creature (+1), Cub is a body (+1), and Cradle tapped is a creature tapped for mana (+{G}). About +3 a Cradle tap. The Snap + Witness loop then nets 3 at five real creatures, and 1 at three.
- **Cub or Kinnan in the Squirrel Girl engine** makes every fresh Squirrel worth two (three with both), so it pays for itself from two Squirrels, not four. Cub is the best X=2 tutor target there.
- **Witness loop start-up.** Cradle must be tapped with Witness on the battlefield, while Snap is being paid. Without three floating mana the first pass has to tap it with Witness on the stack, one less. Four creatures break even (seen-01 T5 is such a board: not a win).
- Cloud of Faeries, then Snap on Cloud, is the ramp that gets the loop started from three creatures. Invasion of Ikoria also fetches from the graveyard, but Eternal Witness, Squirrel Girl, Kinnan, Pia, Shang-Chi and both Samuts are Human in this engine, so it cannot fetch them.
- Pia finds Training Grounds, which makes the Oboro loop work at five creatures.

## 6. Gaps in the pilot, ranked by how often the pieces come together

Frequency: seats out of 24 and own turns out of 111 in round nine (`tr-r09m4`), pieces counted when on the battlefield or in hand. File references are to `commander_lab/agents/csi/rogthras.py` unless named.

| # | gap | kind | where | how often |
|---|---|---|---|---|
| 1 | **Badgermole Cub has no role.** The name does not occur in the file. Tutors never look for it; a Squirrel is always counted as one mana (`m - 4 + s`); the Cradle loops count creatures only. Kinnan's extra mana is ignored in the same places. | recognition | `:501`, `:542`, `:505-547`; no entry in `data/csi/rogthras-lines.toml` | two of the three Squirrel pieces plus a creature tutor: 11 seats, 26 turns. Cradle plus a creature tutor: 8 seats, 21 turns. **2 missed wins** |
| 2 | **Loop mana is spent on side steps.** During a dig, Squirrel Girl's activation and the "assemble" casts tap Cradle and the blue land that the Witness loop needs next. The loop then stops with "Snap is not offered". | execution | `:1686-1693`, `assemble_step :1527`, stop at `:1206` | Witness + Snap + Cradle: 3 seats, 4 turns. **1 missed win** |
| 3 | **Payments list the floating mana before the forced tap.** `pay_forced` is documented as tapping Cradle first, but `Payment.plan` writes pool words first. The engine is satisfied by the pool, Cradle stays untapped, and Oboro untaps an untapped land. At net +1 the pool cycles 0 to 5 for ever and never reaches the 6 a draw needs (4, and 2 for an opposing Tithe). | execution | `:430-432`, `:1158-1175`, used at `:1245` | Oboro + Talon + Cradle: 3 seats, 9 turns. **1 missed win** |
| 4 | **"No progress in 24 steps" ends a loop that is making mana.** For a dig only the library and creature count are progress, not the pool. | execution limit | `:2069-2084` | ended the fresh-01 loop at row 545 (with gap 3) |
| 5 | **Earthcraft + basic is never planned.** `steps = []`, never in `engines()`. The reason given is that a basic cannot be tapped to float mana at priority through the bridge. That is the engine of the 20 Dec human game. | recognition, bridge | `data/csi/rogthras-lines.toml` (`squirrel_earthcraft`), `:505-547`; note in `docs/cedh/training/ROGTHRAS-LINES.md:426-446` | Earthcraft + basic: 5 seats, 14 turns; with Squirrel Girl: 4 seats, 11 turns |
| 6 | **Cost reducers count for Oboro only.** Squirrel Girl's activation is always charged 4 (3 with a reducer) and Thrasios 4 (2 with a reducer), in the plan, the payment and the pool target. Every dig is budgeted at twice its cost. | too narrow | `:501`, `:1312-1314`, `:1323`, `:1733`, `:2058`, `:3299` | a reducer in play or hand: 9 seats, 30 turns; with Squirrel Girl 5 seats, 7 turns |
| 7 | **Thrasios is the only draw outlet.** Wan Shi Tong and Faerie Mastermind are never outlets; without Thrasios the plan is "none". Same fault as Kinnan's Prophet (I-048). | recognition | `:969-992`, `simulate :1018-1093` | an engine shell with either: 3 seats, 5 turns |
| 8 | **The dig is "not a verified win" and is not committed to.** With Thrasios and more than one mana a pass the whole library is drawn, so Finale, Samut and Chord are certain; the plan still estimates "about 15 draws" and re-plans at each priority. `draw_deck` draws everything only when a kill is already verified. | commitment | `simulate :1080-1090`, `draw_deck :933`, toml `thrasios_dig` | every engine without its finisher in hand: both looping losses |
| 9 | **Finishers and enablers not used:** Chord with convoke by sick Squirrels for Samut ("convoke (not used by the payer here)"), Vibrance recasts, Cyclonic Rift overload as a blocker clear (used only against Deafening Silence), sorceries at instant speed from Floodcaller, Emergence Zone and Borne. | too narrow | toml `tutors."Chord of Calling"`; `:342` | not counted |
| 10 | **Springheart only counts in the Oboro loop**, and only as "grows". Springheart on Dryad Arbor, and the Town + Witness + Cloud loop, are unknown. | recognition | `:532`, `:2577` | Springheart + Arbor 1 seat, 1 turn; Town loop 0 |
| 11 | **Untappers beyond Candelabra and Magus** (Cloud of Faeries, Snap on another creature, Deserted Temple, Formidable Speaker, Minamo on a legendary) are not mana steps. Cloud and Snap are what start both fresh-06 lines. | recognition | `:57-58`, `untappers :602` | not counted |

No card in the list other than these is unknown to the table, the tutor list or the general advisers in a way that cost a win here.
