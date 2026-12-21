# Kinnan: independent combo audit (21 Dec)

> Position proofs, missed-win lines and proposed scenarios (they name real hands and libraries) are in `kinnan-SPOILERS.md`. Do not read that file if you are going to play this deck.

Written from the pinned list and the card source first; pilot code was opened only after `kinnan.json` was on disk. Nothing here was run
in the engine: lines are proved by card text, engine source and a mana ledger (`prove.py`). "Decision n" is the n-th decision in the seat log.

## 1. What wins

The deck has five engines, and Kinnan + Basalt Monolith is by far the commonest. It makes colourless mana only. Three facts matter most:

1. **Any one draw outlet, converter or creature tutor is enough.** Prophet of Distortion ({3}{C}) and Thrasios ({4}) draw with colourless
   alone. Stonework Packbeast ({2} to cast, {2} for any colour) or Treasure Vault turns colourless into colours, and then Kinnan's own
   {5}{G}{U} dig, repeated, finds an outlet. Moonsilver Key fetches Packbeast using colourless only.
2. **With the deck drawn, blockers do not matter.** Nyxbloom Ancient has trample. Phyrexian Metamorph and Clever Impersonator copy it, and
   Finale of Devastation gives all three haste and +X/+X. Each opponent gets one trampler.
3. **Hullbreaker's clear is bounded.** Each spell cast returns one permanent, so a drawn deck clears about 60 permanents. The two-rock mana loop
   clears nothing, because its single trigger returns the partner rock. The trample kill needs no clear, so it should be the default.

Cast the Nyxblooms before building X. With one Nyxbloom a Basalt turn nets 7, with three it nets 79, so X = 400 takes about six turns of the
loop instead of 400. The ledgers below use the slow order to stay easy to check.

## 2. Gaps against the pilot, most frequent first

Share of random 20-card hands that hold the pieces (each real tutor stands for one missing piece; mana and speed ignored):

```
kinnan  82.7%  Basalt + any outlet or converter in the catalogue
kinnan  77.5%  Basalt + Packbeast or Vault (any colour: Kinnan's dig finds the outlet)
kinnan  63.2%  Basalt + Thrasios or Finale (what the pilot knows)
kinnan  57.4%  Basalt + Prophet
kinnan  46.9%  Basalt + a clone (opponent has Thrasios)
kinnan  45.3%  Hullbreaker + two cheap rocks
kinnan  11.7%  Basalt + Wan Shi Tong + a colour source
```

| # | gap | where | effect |
|---|---|---|---|
| 1 | Packbeast and Treasure Vault are not a way to a win on their own. Packbeast counts only as Finale's green; the repeated {5}{G}{U} dig is never an outlet; Vault is only a utility land | `csi/kinnan.py:33` (OUTLETS), `:106` (Packbeast needs Finale or Thrasios), `csi/kinnan_dev.py:173-174`, `:216-220` (one dig, "nothing better"), `csi/knowledge.py:269`, `competitive/roles.py:120` | engine + converter reads "missing outlet" |
| 2 | Prophet is not an outlet, and is vetoed as speculative | `csi/kinnan.py:33`, `:109-121`; `csi/kinnan_dev.py:51`, `:173`, `:370`; `csi/specialist.py:1175`, `:1365-1368`, `:1541`; `csi/modules.py:273-277`; `data/cedh/lines.toml` (outlets of the three Kinnan engines) | game 1, turns 5 to 8 |
| 3 | No trample kill. Extra attackers are bodies only; Finale's own creature is chosen for flying, never trample; no code copies Nyxbloom | `csi/kinnan.py:179` (two bodies), `:256-262`; `csi/kinnan_dev.py:455-468`; `csi/specialist.py:1855`; `competitive/roles.py:184-185` (copies are generic) | a drawn deck still "not lethal" against blockers (game 2) |
| 4 | The draw stops early. 300 interactions with Finale in hand, 900 while it is in the library. A full draw needs about 15 per card, so 86 cards need about 1,300: **raising 300 to 900 is not enough** | `csi/specialist.py:1695`, `:1698`, `:1735-1743`, `:1757`; also the turn cap `:1696` and the 3,000-step cap `:1393` | game 2 |
| 5 | The win check ignores blockers. It accepts Finale with Thrasios in the library, or three attackers, whatever the opponents have; the Finale requirement is called without blockers, so it counts one attacker each | `csi/kinnan.py:113-117`; `csi/modules.py:147-148`, called at `csi/specialist.py:1377` | "verified win" that is not one, then a hold |
| 6 | Creature tutors look for Thrasios only. Chord, Nature's Rhythm and Invasion can also fetch Prophet or Packbeast (Green Sun's Zenith cannot: both are colourless) | `csi/kinnan_dev.py:202-215`, `:419-422` | an outlet in reach is missed |
| 7 | Moonsilver Key is not among the artifact tutors, only something to sacrifice; Drift of Phantasms' transmute is missing too | `csi/kinnan.py:318`, `:369`; `csi/kinnan_dev.py:48` | all-colourless route to a win not seen |
| 8 | An opponent's Thrasios can be copied for {3} and 2 life (Metamorph); nothing does so | no rule in `csi/`; `competitive/roles.py:184` | extra outlet in every pod with RogThras |
| 9 | Hullbreaker + two cheap rocks is documented but not executable, and Hullbreaker's clear has no module | `data/cedh/lines.toml` (`hullbreaker_*`, "documented"); `csi/kinnan.py:50-64` (three engines only) | second engine unused |
| 10 | Wan Shi Tong, Faerie Mastermind with coloured mana, and The One Ring recast by Hullbreaker are not outlets | `csi/kinnan.py:33`; `competitive/roles.py:128`, `:131` | rarer |
| 11 | No kill without Finale: Hullbreaker + Endurance + Dramatic Reversal + Mastermind decks the table on any turn | none in `csi/`; `csi/specialist.py:1714` ties the kill to Finale | needed when Finale is gone or combat has passed |

Order to fix: 2 and 4 are the recorded losses, 3 is what makes both convert, then 1.

## 5. Not settled

- No line was run in XMage. The points most worth a first run are kp01 (the clones choosing Nyxbloom, then the attack declaration) and kp07.
- K-F3 and K-F4 (decking the table) rest on card text and source only.
- Whether opponents' real hands could have stopped any of these lines was not examined.

## 6. Catalogue

### Engines

- **K-E1 Kinnan + Basalt Monolith**. Needs: `bf:Kinnan, Bonder Prodigy; inplay_or_castable:Basalt Monolith; untapped:Basalt Monolith or num:mana>=3`. Start: 0 with Basalt untapped, {3} if tapped, {3} to cast it (it enters untapped). One turn of the loop: {T}: CCC, Kinnan +C = 4; {3}: untap = -3; net +1 C. Timing: instant. Stopped by: no_artifact_abilities. Artifact, so no summoning sickness. The untap ability uses the stack, so the pool must be kept inside one phase. Kinnan's mana is colourless because Basalt makes only {C}. A copy of Basalt (Metamorph, Clever Impersonator, Mirrormade, Mirage Mirror for {2}) works the same.
- **K-E2 Nyxbloom Ancient + Basalt or Grim Monolith**. Needs: `inplay_or_castable:Nyxbloom Ancient; untapped:Basalt Monolith or untapped:Grim Monolith or hand:Basalt Monolith or hand:Grim Monolith`. Start: 0 with the rock untapped. One turn of the loop: CCC becomes 9; untap 3 or 4. Timing: instant. Stopped by: no_artifact_abilities. Works without Kinnan. Copies of Nyxbloom multiply again (x9).
- **K-E3 Hullbreaker Horror + two cheap mana rocks**. Needs: `inplay_or_castable:Hullbreaker Horror; num:rock_loop>0`. Start: mana to cast the first rock. One turn of the loop: cast A (trigger: return B, already tapped for mana), A resolves, tap A, cast B (trigger: return A), tap B. Timing: instant. Stopped by: no_artifact_abilities, one_noncreature_spell, free_spells_countered. Rocks are cast at sorcery speed unless Floodcaller is out. Every trigger is spent returning the partner, so the loop itself does NOT bounce opposing permanents: see near miss KN-6. Colour comes from any coloured rock in the pair.
- **K-E4 Hullbreaker + Valley Floodcaller + Birds of Paradise + two free noncreature permanents**. Needs: `inplay_or_castable:Hullbreaker Horror; bf:Valley Floodcaller; ready:Birds of Paradise; num:free_rocks>=2`. Timing: instant. Stopped by: one_noncreature_spell, free_spells_countered. Floodcaller untaps Birds on each noncreature cast and pumps Birds and itself without bound; two evasive-ish attackers only, so not lethal on a full table by itself.
- **K-E5 Tezzeret -5 + Badgermole Cub + Basalt Monolith**. Needs: `num:tezzeret_loyalty>=5; bf:Badgermole Cub; ready:Basalt Monolith`. Timing: sorcery. Stopped by: no_artifact_abilities. Tezzeret makes Basalt a creature, Badgermole adds {G} to a creature tapped for mana: CCC+G against {3}. No Kinnan needed. Basalt must have been under control since the turn began. Rare.

### Colour converters

- **K-C1 Stonework Packbeast**. Needs: `fact:INF_C; inplay_or_castable:Stonework Packbeast`. Timing: instant. Stopped by: no_artifact_abilities. Castable from colourless alone ({2}); a creature spell. This is the deck's cheapest bridge from Basalt to coloured mana.
- **K-C2 Treasure Vault**. Needs: `fact:INF_C; untapped:Treasure Vault or num:hand_land:Treasure Vault>0`. Timing: instant. Stopped by: no_artifact_abilities, sacrifice_punished. Needs an untapped Vault (played this turn is fine). A Vault put in by Thrasios is tapped.

### Draw outlets

- **K-D1 Prophet of Distortion**. Needs: `fact:INF_C; inplay_or_castable:Prophet of Distortion`. Cost each use: {3}{C}. Timing: instant. Stopped by: draw_punished. No tap, so usable the turn it arrives. {C} is true colourless: Packbeast or coloured mana cannot pay it, Basalt does. Drawing exactly the library count leaves an empty library: the win must come this turn, or stop with cards left.
- **K-D2 Thrasios, Triton Hero**. Needs: `fact:INF_C or fact:INF_G or fact:INF_ANY or fact:INF_ABIL; inplay_or_castable:Thrasios, Triton Hero`. Cost each use: {4}. Timing: instant. Stopped by: draw_punished. No tap. Lands go to the battlefield TAPPED, so they give no mana this turn. In this engine Thrasios on an empty library does nothing, so it cannot deck its controller.
- **K-D3 Wan Shi Tong, Librarian**. Needs: `fact:INF_C or fact:INF_ANY; hand:Wan Shi Tong, Librarian`. Cost each use: {X}{U}{U}. Timing: instant. Stopped by: draw_punished. X = twice the library draws it all at once (draw X/2). Overdrawing loses: X must be at most 2*library+1.
- **K-D4 The One Ring + Hullbreaker loop**. Needs: `fact:INF_C; fact:INF_STORM; inplay_or_castable:The One Ring`. Cost each use: {4}. Timing: sorcery. Stopped by: no_artifact_abilities, draw_punished. Each recast Ring resets its burden counters and draws one. Without Hullbreaker the Ring draws once a turn: not an outlet.
- **K-D5 Clone of an opponent's Thrasios**. Needs: `fact:INF_C; opp_bf:Thrasios, Triton Hero; inplay_or_castable:Phyrexian Metamorph or bf:Mirage Mirror or inplay_or_castable:Mirage Mirror or inplay_or_castable:Clever Impersonator`. Cost each use: {4}. Timing: sorcery. Stopped by: draw_punished. Metamorph's {U/P} is payable with 2 life, so colourless alone casts it. Mirage Mirror needs {2} and lasts the turn.
- **K-D6 Faerie Mastermind**. Needs: `fact:INF_U or fact:INF_ANY; inplay_or_castable:Faerie Mastermind`. Cost each use: {3}{U}. Timing: instant. Stopped by: draw_punished. Each PLAYER draws, so opponents see new cards and also run down. Needs {U} every time: colourless alone does not work. Opponents' second draws make you draw too.

### Tutors

- **K-T0 Kinnan's dig {5}{G}{U}**. Needs: `fact:INF_ANY or num:inf_gu>0; bf:Kinnan, Bonder Prodigy`. Cost each use: {5}{G}{U}. Timing: instant. Five new cards each time, the rest to the bottom, so repeating it reaches every non-Human creature. No tap. With only one {G}{U} it is a single random look, not a tutor.
- **K-T1 Moonsilver Key**. Needs: `inplay_or_castable:Moonsilver Key; bf:Moonsilver Key or fact:INF_C or num:mana>=3`. Cost each use: {1}. Timing: instant. Stopped by: no_artifact_abilities, search_stolen. All colourless: Kinnan + Basalt + Key fetches Packbeast (or Treasure Vault), so this alone reaches the win.
- **K-T2 Fabricate**. Needs: `hand:Fabricate`. Cost each use: {2}{U}. Timing: sorcery. Stopped by: search_stolen. 
- **K-T3 Trophy Mage**. Needs: `hand:Trophy Mage`. Cost each use: {2}{U}. Timing: sorcery. Stopped by: search_stolen. Basalt Monolith or Mirage Mirror only.
- **K-T4 Drift of Phantasms (transmute)**. Needs: `hand:Drift of Phantasms`. Cost each use: {1}{U}{U}. Timing: sorcery. Stopped by: search_stolen. 
- **K-T5 Green Sun's Zenith**. Needs: `hand:Green Sun's Zenith`. Cost each use: {X}{G}. Timing: sorcery. Stopped by: search_stolen. Thrasios is green; Prophet and Packbeast are colourless and cannot be found.
- **K-T6 Nature's Rhythm**. Needs: `hand:Nature's Rhythm`. Cost each use: {X}{G}{G}. Timing: sorcery. Stopped by: search_stolen. Harmonize {X}{G}{G}{G}{G} casts it again from the graveyard; harmonize may tap a creature to pay.
- **K-T7 Chord of Calling**. Needs: `hand:Chord of Calling`. Cost each use: {X}{G}{G}{G}. Timing: instant. Stopped by: search_stolen. Convoke: green creatures, even summoning sick, pay {G}. Three green creatures plus Basalt mana is enough.
- **K-T8 Finale of Devastation as a tutor**. Needs: `hand:Finale of Devastation`. Cost each use: {X}{G}{G}. Timing: sorcery. Stopped by: search_stolen. Library or graveyard. Spends the finisher: with X unbounded use it as the finisher when attackers suffice, otherwise fetch an outlet only if nothing else can.
- **K-T9 Invasion of Ikoria**. Needs: `hand:Invasion of Ikoria`. Cost each use: {X}{G}{G}. Timing: sorcery. Stopped by: search_stolen. 
- **K-T10 Reshape**. Needs: `hand:Reshape; num:artifacts>=1`. Cost each use: {X}{U}{U}. Timing: sorcery. Stopped by: search_stolen. Sacrifices an artifact, never the Basalt. X=0 puts Treasure Vault in untapped.
- **K-T11 Transmute Artifact**. Needs: `hand:Transmute Artifact; num:artifacts>=1`. Cost each use: {U}{U}. Timing: sorcery. Stopped by: search_stolen. Pay the mana value difference in generic.
- **K-T12 Tezzeret the Seeker -X**. Needs: `hand:Tezzeret the Seeker or bf:Tezzeret the Seeker`. Cost each use: {3}{U}{U}. Timing: sorcery. Stopped by: search_stolen. -0 Treasure Vault, -2 Packbeast, -3 Basalt.
- **K-T13 Crop Rotation**. Needs: `hand:Crop Rotation; num:lands>=1`. Cost each use: {G}. Timing: instant. Stopped by: search_stolen. Treasure Vault arrives untapped, so {G} turns colourless into any colour.

### Recursion

- **K-S1 Colossal Skyturtle channel**. Needs: `hand:Colossal Skyturtle; num:finale_in_graveyard>0`. Cost each use: {2}{G}. Timing: instant. Returns Finale (or any card) from the graveyard.

### Clearing blockers

- **K-B1 Hullbreaker with a hand full of spells**. Needs: `inplay_or_castable:Hullbreaker Horror; fact:DRAW_ALL; fact:INF_ANY or num:inf_gu>0`. Timing: sorcery. Stopped by: one_noncreature_spell. One nonland permanent returned per spell cast; the bound is the number of castable spells in hand (about 60 with the deck drawn), not infinite. Tokens cease to exist.

### Finishers

- **K-F1 Finale of Devastation, blocker-proof: Nyxbloom Ancient and its copies**. Needs: `hand:Finale of Devastation; fact:INF_ANY or num:inf_gu>0; inplay_or_castable:Nyxbloom Ancient; num:nyx_copies>=2`. Cost each use: {X}{G}{G}. Timing: main1. Stopped by: enters_tapped, noncreature_mv_cap. Nyxbloom has trample and so does every copy: Metamorph, Clever Impersonator, Copy Enchantment, Mirrormade, Mirage Mirror ({2}). Three tramplers with +X/+X and haste kill three opponents through any number of blockers. X at least life + total toughness of blockers. Under one_noncreature_spell use the creature clones (Metamorph and Clever Impersonator): Finale is then the only noncreature spell.
- **K-F2 Finale of Devastation, wide board**. Needs: `hand:Finale of Devastation; fact:INF_ANY or fact:INF_C or num:inf_gu>0; num:attackers>=blockers+opponents`. Cost each use: {X}{G}{G}. Timing: main1. Stopped by: noncreature_mv_cap. An opponent with b untapped blockers needs b+1 attackers. Attackers must be untapped when combat begins: do not tap dorks for mana. Haste covers everything in play when Finale resolves. Flying attackers ignore blockers without flying or reach. Finale's own creature adds one attacker.
- **K-F3 Deck the table: Hullbreaker + Endurance + Dramatic Reversal + Faerie Mastermind**. Needs: `fact:INF_ANY or num:inf_gu>0; inplay_or_castable:Hullbreaker Horror; inplay_or_castable:Endurance; inplay_or_castable:Faerie Mastermind; hand:Dramatic Reversal; num:library>=4`. Cost each use: {3}{U}. Timing: instant. Stopped by: one_noncreature_spell. Cycle: Reversal (trigger returns Endurance), Endurance (own graveyard to library), Mastermind (each player draws; you redraw Reversal). Opponents lose a card a cycle and you do not. No attack, so it works after combat, on other turns, through any blockers and any life total. Keep four or more cards in library for Mastermind's own triggers. Backup when Finale is gone.
- **K-F4 Faerie Mastermind with the larger library**. Needs: `fact:INF_ANY or fact:INF_U; inplay_or_castable:Faerie Mastermind; num:library_lead>=4`. Cost each use: {3}{U}. Timing: instant. Stopped by: draw_punished. Each player draws on every activation; Mastermind's own trigger gives you at most one more card per opponent a turn, so a library at least four cards larger than every opponent's outlasts them. Must be used INSTEAD of drawing your own deck. Resolving one Endurance on yourself adds your graveyard to the library. Not run in the engine.

### Near misses

| id | board | looks like | why not |
|---|---|---|---|
| KN-1 | Kinnan + Grim Monolith | 4 mana a tap | The untap costs {4}: net 0. Needs Nyxbloom, or Hullbreaker to recast it. |
| KN-2 | Basalt Monolith without Kinnan or Nyxbloom | taps for 3, untaps for 3 | Net 0. |
| KN-3 | Kinnan + Basalt, no outlet, tutor or converter reachable | unbounded mana | No win. Correct play is to leave it assembled and use the mana on whatever digs (One Ring, Kinnan's {5}{G}{U} if one G and one U are available). |
| KN-4 | Kinnan + Basalt + Prophet after combat or on another turn | draws the deck | Finale needs a combat after it. Drawing out then passing loses at the next draw. Only K-F3 wins there; otherwise draw all but a few cards and keep protection. |
| KN-5 | Kinnan + Basalt + Faerie Mastermind | a draw outlet | Each use needs {U}; colourless alone cannot pay it. |
| KN-6 | Hullbreaker + two rocks | clears every blocker | Each cast has one trigger. Returning the partner rock uses it, so a two-rock loop makes mana and spell count but clears nothing. Clearing is one permanent per further spell in hand, or unbounded with a second Hullbreaker (clone). |
| KN-7 | Finale in hand, unbounded colourless, no green source left | X is unbounded | {G}{G} cannot be paid from Basalt. Needs Packbeast, Treasure Vault, or two green sources; one with Kinnan if it is a nonland permanent such as Mox Amber, Birds or an elf. |
| KN-8 | Thrasios flips lands | lands give coloured mana | They enter tapped. Count only cards drawn: Elvish Spirit Guide, Lotus Petal, Mox Amber, Packbeast. |
| KN-9 | Finale for 10 or more, two attackers, three opponents | huge creatures | Only two opponents can be killed. Attackers must be at least blockers + opponents, or evasive. |
| KN-10 | Kinnan + Basalt with Collector Ouphe in play | unbounded mana | Basalt's abilities are both activated abilities of an artifact. |
| KN-11 | Finale with large X against Lavinia | lethal | Mana value on the stack is X+2 and may not exceed own lands. Remove Lavinia first. |
| KN-12 | Kinnan + Basalt + The One Ring | card draw | One card this turn, no more. |
| KN-13 | Kinnan + Springleaf Drum, Simic Signet or Packbeast in a loop | mana filter gains | Drum and Signet do not untap; Packbeast costs 2 for 1 and is not a tap, so Kinnan adds nothing. |
| KN-14 | Kinnan + Basalt + Green Sun's Zenith for Prophet | tutor for the outlet | Prophet has devoid: not green. GSZ must take Thrasios. |
| KN-15 | Mox Amber or Springleaf Drum mana counted when the same creature must attack | enough mana | A creature tapped for mana cannot attack. |

### Every card by operation

- **consumer:coloured_mana** (3): Faerie Mastermind, Finale of Devastation, Kinnan, Bonder Prodigy
- **consumer:colourless_mana** (9): Basalt Monolith, Grim Monolith, Prophet of Distortion, Simic Signet, Stonework Packbeast, The One Ring, Thrasios, Triton Hero, Treasure Vault, Wan Shi Tong, Librarian
- **protection** (13): Commandeer, Dispel, Fierce Guardianship, Flusterstorm, Force of Negation, Force of Will, Mental Misstep, Mindbreak Trap, Misdirection, Pact of Negation, Spellskite, Subtlety, Swan Song
- **provider:board_presence** (1): Kinnan, Bonder Prodigy
- **provider:clear_blockers** (10): Boseiju, Who Endures, Colossal Skyturtle, Endurance, Gilded Drake, Hullbreaker Horror, Into the Flood Maw, Legolas's Quick Reflexes, Otawara, Soaring City, Pongify, Sink into Stupor
- **provider:colour_conversion** (3): Simic Signet, Stonework Packbeast, Treasure Vault
- **provider:coloured_mana** (38): Arcane Signet, Badgermole Cub, Birds of Paradise, Boseiju, Who Endures, Breeding Pool, Chrome Mox, City of Brass, Command Tower, Delighted Halfling, Elvish Mystic, Elvish Spirit Guide, Enduring Vitality, Fellwar Stone, Forest, Fyndhorn Elves, Gaea's Cradle, Gemstone Caverns, Hedge Maze, Hullbreaker Horror, Island, Kinnan, Bonder Prodigy, Llanowar Elves, Lotus Petal, Mana Confluence, Mox Amber, Mox Diamond, Mox Opal, Nyxbloom Ancient, Otawara, Soaring City, Rejuvenating Springs, Shifting Woodland, Simic Signet, Sink into Stupor, Springleaf Drum, Talisman of Curiosity, Tropical Island, Waterlogged Grove, Yavimaya Coast
- **provider:colourless_mana** (14): Ancient Tomb, Basalt Monolith, Delighted Halfling, Emergence Zone, Gemstone Caverns, Grim Monolith, Hullbreaker Horror, Kinnan, Bonder Prodigy, Mana Vault, Nyxbloom Ancient, Sol Ring, Talisman of Curiosity, Treasure Vault, Yavimaya Coast
- **provider:copy** (6): Clever Impersonator, Copy Enchantment, Imposter Mech, Mirage Mirror, Mirrormade, Phyrexian Metamorph
- **provider:draw** (10): Consecrated Sphinx, Faerie Mastermind, Kinnan, Bonder Prodigy, Mystic Remora, Prophet of Distortion, Rhystic Study, The One Ring, Thrasios, Triton Hero, Wan Shi Tong, Librarian, Waterlogged Grove
- **provider:haste** (1): Finale of Devastation
- **provider:lethal** (11): Clever Impersonator, Copy Enchantment, Endurance, Faerie Mastermind, Finale of Devastation, Invasion of Ikoria, Mirage Mirror, Mirrormade, Nyxbloom Ancient, Phyrexian Metamorph, Tezzeret the Seeker
- **provider:spell_recursion** (4): Colossal Skyturtle, Endurance, Hullbreaker Horror, Shifting Woodland
- **provider:timing** (2): Emergence Zone, Valley Floodcaller
- **provider:tokens** (1): Treasure Vault
- **provider:tutor** (18): Chord of Calling, Crop Rotation, Drift of Phantasms, Fabricate, Finale of Devastation, Flooded Strand, Green Sun's Zenith, Invasion of Ikoria, Misty Rainforest, Moonsilver Key, Nature's Rhythm, Polluted Delta, Reshape, Scalding Tarn, Tezzeret the Seeker, Transmute Artifact, Trophy Mage, Verdant Catacombs
- **provider:untap** (7): Basalt Monolith, Dramatic Reversal, Grim Monolith, Legolas's Quick Reflexes, Seedborn Muse, Tezzeret the Seeker, Valley Floodcaller
