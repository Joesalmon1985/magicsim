# What the old pilots knew, asked of the new pilot: Kinnan, Sisay, RogThras

**Since this was measured, repaired:** gaps 1 to 4 of the list at the end. The table shows the state before.

Measured with `probe_a.py` (same folder). Run from the repo root with `PYTHONHASHSEED=0`; about 3 minutes. A probe id in
the tables (`kw.basalt_finale`) is a small made position in that file; give a part of an id to run only those.

How to read the verdicts:

- **KNOWN**: a plan wins (or has a chance to win), or the play is listed and the model carries it out.
- **PARTLY**: some of it: an estimate instead of a proof, or listed but not planned.
- **GAP**: asked in a position that a person could use, and the new pilot does not. Positions marked "by hand" were
  checked by making the first play for the pilot and seeing that the win is then there.
- **NOT SURE**: the position or the card reading may be at fault.

Limits: the positions are made, not taken from games. The tables give one opponent's board and three opponents at 40 life
unless said. "0.60 draw" is the flat estimate `win_by_dig` (weights.toml:81), not a proof of a kill. Not probed: the old
multi-turn planners (sisay_dev.py `search`, rogthras.py `later_army`), mulligans, attacks and blocks.

Old source `K-…`, `S-…`, `R-…` = the rule of that id in `data/combos/<deck>.json`. `csi/` = `commander_lab/agents/csi/`.

## Kinnan

| capability | category | cards | old source | probe result | verdict |
|---|---|---|---|---|---|
| Endless mana, then Finale | combination | Kinnan, Basalt Monolith, Finale of Devastation | K-E1 kinnan.json:1585, K-F2 :2261 | `kw.basalt_finale` certain win | KNOWN |
| Grim Monolith with Nyxbloom | combination | Grim Monolith, Nyxbloom Ancient | K-E2 :1612 | `kw.grim_nyx_finale` certain win | KNOWN |
| Two rocks return each other | combination | Hullbreaker Horror, Sol Ring, Arcane Signet | K-E3 :1640 | `kw.hull_rocks_finale` certain win | KNOWN |
| Floodcaller untaps Birds on each cast | combination | Hullbreaker, Valley Floodcaller, Birds, two free rocks | K-E4 :1692 | `kw.hull_floodcaller_birds`, `…2` no win (the single cast is modelled: `kw.floodcaller_free_rocks`) | GAP |
| Tezzeret -5 with Badgermole Cub | combination | Tezzeret the Seeker, Badgermole Cub, Basalt | K-E5 :1716 | `kw.tezzeret_no_kinnan` no win; `kw.tezzeret_play`: -5 does nothing in the card description | GAP |
| Endless colourless made coloured | mana | Stonework Packbeast, Treasure Vault | K-C1 :1738, K-C2 :1757 | `kw.packbeast_finale_colourless`, `kw.vault_finale` certain wins | KNOWN |
| Extra mana of Kinnan, Cradle, Cub, Vitality, rocks | mana | | csi/resources.py:520 | `km.sources`, `km.rocks` | KNOWN |
| Untap the rocks | activated | Dramatic Reversal, Tezzeret +1 | csi/kinnan_dev.py:347 | `km.dramatic_reversal`, `km.tezz_untap` | KNOWN |
| Kinnan's dig as outlet | combination | Kinnan | K-T0 :1918, csi/kinnan_dev.py:418 | `kw.basalt_dig` 0.60 draw; `kd.dig_only` the dig is planned | KNOWN |
| Outlets that draw, without Kinnan | combination | Thrasios, Prophet, Faerie Mastermind (Nyxbloom + Grim) | K-D1 :1780, K-D2 :1800, K-D6 :1895 | `kd.nyx_thrasios`, `kd.nyx_prophet`, `kd.nyx_mastermind` nothing | GAP |
| Wan Shi Tong for X | combination | Wan Shi Tong | K-D3 :1825 | `kd.nyx_wanshitong` 0.35 estimate | PARTLY |
| One Ring loop draws the deck | combination | The One Ring, Hullbreaker | K-D4 :1848 | `ka.one_ring` draws; `kw.ring_hullbreaker` found only Kinnan's dig | NOT SURE |
| Copy an opposing Thrasios | combination | Phyrexian Metamorph | K-D5 :1869 | `kr.metamorph_their_thrasios` copy works; drawing with it falls under the outlet gap | PARTLY |
| Blockers: Nyxbloom copies | combination | Finale, clone cards | K-F1 :2237 | `kw.nyx_copies_blockers` 0.60 draw only | PARTLY |
| Deck the table | combination | Hullbreaker, Endurance, Dramatic Reversal, Mastermind | K-F3 :2284 | `kw.f3_deck_table_pool` no win with 70 mana floating | GAP |
| Mastermind with the larger library | combination | Faerie Mastermind | K-F4 :2309 | `kw.f4_bigger_library_pool` no win (opponents 4 cards, we 10) | GAP |
| Artifact and creature tutors | tutors | Fabricate, Trophy Mage, Drift, Reshape, Transmute, Key, Tezzeret, GSZ, Rhythm, Chord, Finale, Ikoria, Crop Rotation | K-T1..T13 :1943-2215 | `kt.*` listed and modelled (`kt.Key_in_play` for the Key) | KNOWN |
| One tutor short of the engine | sequencing | Fabricate etc. to Basalt | csi/kinnan_dev.py:205 | `ko.*_to_basalt` engine planned | KNOWN |
| Recursion | recursion | Colossal Skyturtle, harmonize, Finale from graveyard, Woodland | K-S1 :2331 | `kr.skyturtle`, `kt.harmonize`, `kt.finale_from_grave`, `ka.woodland`, `kw.skyturtle_finale` | KNOWN |
| Remove the lock, then win | sequencing | Pongify, Into the Flood Maw vs Collector Ouphe | csi/interact/locks.py | `ko.pongify_follow`, `ko.floodmaw_follow` no win: Finale is spent first. By hand: certain win (`ko.pongify_by_hand`, `…floodmaw…`) | GAP |
| Same with a cheap land channel | sequencing | Otawara vs Ouphe | csi/interact/locks.py | `ko.otawara_ouphe_first` removes it and wins (0.60) | KNOWN |
| No false win under a lock | sequencing | Ouphe, Deafening Silence, Spider-Woman, Bowmasters | kinnan.json hate list (:2360 on), csi/bf_go.py:80 | `kh.*`, `ko.rootrap_ouphe_nofalse` no claim | KNOWN |
| Lavinia and X spells | sequencing | Lavinia vs Finale X=39 on 5 lands | csi/bf_go.py:80 | `kh.lavinia_steps` claims a certain win; the cast is illegal | GAP (false win) |
| Counterspells | interaction | Force of Will/Negation, Guardianship, Pact, Flusterstorm, Misstep, Swan Song, Dispel, Mindbreak, Misdirection, Commandeer, Sink, Subtlety | csi/interact/answers.py:211 | `ki.*`, `kp.answers_commandeer` | KNOWN |
| Remove a permanent | interaction | Pongify, Flood Maw, Sink, Otawara, Boseiju, Gilded Drake, Hullbreaker | csi/interact/aim.py | `kx.*`, `kx.Hull_returns` | KNOWN |
| Protect our spell on the stack | protection | Force of Will, Flusterstorm, Swan Song | csi/interact/protect.py:109 | `kp.fow_our_finale`, `kp.flusterstorm_built` | KNOWN |
| Spellskite redirect | protection | Spellskite | csi/interact/redirects.py | `kp.spellskite_offered` | KNOWN |
| Hexproof against removal | protection | Legolas's Quick Reflexes | csi/interact/answers.py:211 | `kp.reflexes_offered`, `kp.reflexes_bolt` nothing offered | GAP |

## Sisay

| capability | category | cards | old source | probe result | verdict |
|---|---|---|---|---|---|
| Derevi untaps the source | combination | Sisay, Emiel, Derevi, Cradle/Tender/Selvala, Mount Doom | S-E1 sisay.json:1543, S-F1 :1955 | `so.*`, `sc.*`; tests/pilot/test_deck_sisay.py | KNOWN |
| Haste and blink a mana creature | combination | Emiel, Samut, Selvala/Tender | S-H1 :1525, S-E2 :1573 | `sw.emiel_ioreth_haste_tender` certain win | KNOWN |
| Ioreth, Marvin, three holders | combination | Ioreth, Marvin, Mockingbird, Relic | S-E3 :1600, S-E4 :1631, S-F2 :1975, S-F3 :1996 | `sw.three_holders`, `sw.emiel_ioreth_haste_cradle` wins | KNOWN |
| Cauldron pays with any mana; copies abilities | mana / activated | Agatha's Soul Cauldron | S-C1 :1707 | `sw.cauldron_colourless_sisay`, `sa.cauldron_exile_then_use` | KNOWN |
| Tithe + Kinnan + Splendor | combination | Smothering Tithe, Gleaming Splendor, Kinnan | S-E5 :1662 | `sw.kinnan_tithe_splendor` no; `sw.e5_splendor_use`: the second player never draws in the model | GAP |
| Splendor empties the libraries | combination | Gleaming Splendor | S-F4 :2012 | `sw.f4_splendor_pool`, `sw.splendor_with_inf` no win | GAP |
| Relic taps Magda: Treasure | mana / combination | Relic of Legends, Magda, Emiel, Derevi, Kinnan | S-E6 :1683 | `sw.e6_magda_by_relic` no Treasure (by Cryptolith Rite there is one: `…by_rite`); `sw.magda_relic_kinnan` no | GAP |
| Blink for cards | combination | Tataru Taru, Selvala | S-D1 :1902, S-D2 :1928 | `sw.tataru_draws`, `sw.selvala_blink_draw` no win without Mount Doom; with Doom the search wins | PARTLY |
| Sisay's search | tutors | Sisay | S-T0 :1749 | `st.sisay_ability` | KNOWN |
| Other tutors | tutors | Demonic, Vampiric, Worldly, Enlightened, Eladamri, Chord, GSZ, Magda | S-T2..T6 :1800-1881 | `st.*`, `st.magda_treasures5` | KNOWN |
| One tutor short | sequencing | | csi/sisay_dev.py:838 | `so.Demonic/Eladamri/Chord/Green_one_short` wins | KNOWN |
| Untap chain to the engine | sequencing | Tyvar, Teferi, Derevi, fetch land | csi/win_chain.py:1432 | `sc.tyvar_untaps_tender`, `sc.teferi_untaps`, `sc.cast_derevi_then`, `sc.fetch_land_colour` wins | KNOWN |
| Ioreth first untaps Cradle for two searches | sequencing | Ioreth, Cradle | csi/win_chain.py:62 | `sc.ioreth_untaps_cradle` no win; colours may not suffice | NOT SURE |
| Mana sources | mana | Tender, Selvala, Deathrite, Relic, Rite, Shang-Chi, Cabbage, Kinnan | csi/resources.py:520 | `sm.*`, `sa.cabbage_mana` | KNOWN |
| Recursion | recursion | Skyturtle, Tyvar -2 | csi/sisay_convert.py:325 | `sr.skyturtle`, `sr.tyvar_loyal` | KNOWN |
| Abilities | activated | Emiel, Ioreth, Marvin, Doom, Ertai, Loki's Scepter | csi/sisay_loops.py:439 | `sa.*` | KNOWN |
| Counters and redirects | interaction | Force, Guardianship, Pact, Flusterstorm, Swan Song, Misstep, Offer, Mindbreak, Swat, Redirect | csi/interact/answers.py:211 | `si.*`, `si.redirect_swords`, `sa.ertai_counter_at` | KNOWN |
| Remove a permanent | interaction | Abrupt Decay, Dismember, Rift, Otawara, Boseiju, Touch | csi/interact/aim.py | `sx.*` (`sx.Teferi` returned nothing: enchantment, position not right) | KNOWN |
| No false win under a lock | sequencing | Cursed Totem, Ouphe | sisay.json hate list | `so.totem_nofalse`, `so.ouphe_vault_nofalse` | KNOWN |
| Protect our spell on the stack | protection | Swan Song | csi/interact/protect.py:109 | `sp.swan_built` | KNOWN |
| Cast the shield first | protection | Silence | csi/interact/protect.py:320 | `so.silence_before_chord`: a known counter is seen (risk 1.00), no plan casts Silence first | GAP |

## RogThras

| capability | category | cards | old source | probe result | verdict |
|---|---|---|---|---|---|
| Engines with a finisher in hand | combination | Squirrel Girl + Vitality or Earthcraft + Forest; Oboro + Talon Gates + Cradle; Witness + Snap + Cradle | R-E1..E4 rogthras.json:1844-1919 | `rw.earthcraft_forest`, `rw.engine_finale40_control`; tests/pilot/test_deck_rogthras.py | KNOWN |
| Earthcraft on an Island with Wild Growth | combination | | R-E1 :1844 | `rw.earthcraft_wildgrowth_island` no win (the recipe asks for Forest) | GAP |
| This Town + Witness + Cloud of Faeries | combination | | R-E5 :1948 | `rw.thistown_witness40` no win | GAP |
| Nantuko on Dryad Arbor | combination | Springheart Nantuko, Dryad Arbor, Cub, Shang-Chi | R-E6 :1976 | `rw.nantuko_forest`, `rw.nantuko_arbor_bestowed` no; one turn is modelled (`rw.nantuko_forest_play`) | GAP |
| Thrasios draws with endless mana | combination | Thrasios + any engine | R-D1 :1995, csi/rogthras.py:1974 | `rd.squirrel_thrasios`, `rd.oboro_thrasios`, `rd.witness_thrasios` nothing | GAP |
| Wan Shi Tong draws | combination | | R-D2 :2020 | `rw.inf_wanshitong7` 0.35 estimate | PARTLY |
| Mastermind draws | combination | | R-D3 :2047 | `rw.inf_mastermind_only7` nothing | GAP |
| Haste from Samut in hand, library or graveyard | mana / sequencing | Samut, Finale | R-H2 :1756, R-H4 :1792 | `rw.finale_samut_grave`, `rw.samut_control` | KNOWN |
| Woodland becomes Samut | recursion | Shifting Woodland | R-H3 :1773, csi/rogthras.py:1718 | `rw.woodland_samut12` no win; the copy itself is modelled (`rr.woodland`) | GAP |
| Witness brings back the Finale | recursion | Eternal Witness | R-R1 :1810, csi/rogthras.py:1492 | `rw.witness_returns_finale12` no win; the play is modelled (`rr.witness`) | GAP |
| Clones of Witness | recursion | Mockingbird, Phantasmal Image, Flesh Duplicate | csi/rogthras.py:1468 | `rr.*_copies_witness` | KNOWN |
| Chatterstorm to start the Squirrels | sequencing | Chatterstorm | csi/rogthras.py:1129 | `rw.chatter_small` no plan; by hand certain win (`rw.chatter_small_by_hand`) | GAP |
| Untap Cradle again for a large Finale, no engine | mana / sequencing | Magus, Candelabra, Temple | csi/rogthras.py:1288 | `rw.magus_finite_finale`, `rw.candelabra_temple` no; the untap is modelled (`ra.magus_on_cradle_solring`, `ra.temple`) | GAP |
| Vibrance damage in the loop | combination | Vibrance | R-F3 :2345 | `rw.vibrance`, `ra.vibrance_play`: position poor | NOT SURE |
| Tutors | tutors | GSZ, Rhythm, Ikoria, Chord, Finale, Speaker, Pia, Crop Rotation, Spellseeker, Scrying, Gamble, Mycospawn, Kinnan | R-T1..T10 :2068-2275 | `rt.*` (`rt.kinnan_dig` stops at unseen cards, as it must) | KNOWN |
| One tutor short | sequencing | Spellseeker, Crop Rotation, Speaker | csi/rogthras.py:1731 | `ro.spellseeker_snap`, `ro.crop_talon40`, `ro.speaker40` | KNOWN |
| Keep the Finale, tutor with the other card | sequencing | Chord + Finale | rogthras.json R-T5 :2162, csi/rogthras.py:1731 | `ro.chord_girl40` no win: Finale fetches the Girl. Chord by hand: certain win (`ro.chord_first_by_hand`) | GAP |
| Mana sources and untappers | mana / activated | Vitality, Cradle, Cub, Marwyn, Wild Growth, Earthcraft, Temple, Minamo, Speaker, Oboro | csi/resources.py:520, csi/rogthras.py:1244 | `rm.*`, `ra.*` | KNOWN |
| Counters | interaction | Force, Guardianship, Pact, Flusterstorm, Swan Song, Misstep, Mindbreak, Commandeer, Swat, Flare, Louisoix | csi/interact/answers.py:211 | `ri.*` | KNOWN |
| Remove a permanent or land | interaction | Rift, Snap, This Town, Otawara, Boseiju, Gilded Drake, Mycospawn | csi/interact/aim.py | `rx.*` | KNOWN |
| Protect our spell on the stack | protection | Deflecting Swat | csi/interact/protect.py:109 | `rp.swat_our_finale` | KNOWN |
| Veil of Summer against a counter | protection | Veil of Summer | csi/interact/protect.py:109 | `rp.veil_built` nothing offered; by hand Veil saves the spell | GAP |
| No false win under a lock | sequencing | Cursed Totem | rogthras.json hate list | `rh.ouphe_nofalse` | KNOWN |
| Lavinia and X spells | sequencing | Finale X=10 on 6 lands | csi/bf_go.py:80 | `rw.lavinia_finale` claims a certain win | GAP (false win) |

## The biggest gaps

Ranked by how often the old pilot would meet each. The ranking is judgement, not a count from games.

1. **Endless mana with a drawing outlet is no win** (RogThras always; Kinnan without his commander).
   `rd.squirrel_thrasios`: Squirrel Girl, Enduring Vitality, Shang-Chi, Thrasios, four Squirrels, Forest, Taiga, Tropical
   Island, Command Tower, Breeding Pool; nothing in hand. Also `rd.oboro_thrasios`, `rd.witness_thrasios`,
   `kd.nyx_thrasios`. Only "dig the top cards" abilities (Kinnan's) are counted (tactics/riches.py `dug`); Thrasios's
   reveal is not.
2. **The finisher is spent as a tutor.** `ro.chord_girl40`: hand Chord of Calling, Finale; board Enduring Vitality,
   Shang-Chi, Thrasios, Ragavan, Rograkh, Faerie Mastermind, Birds, Badgermole Cub, Sol Ring, Gaea's Cradle, five lands.
   The plan casts Finale for the Girl; casting Chord instead wins.
3. **Remove the lock, then win is not seen** (Kinnan). `ko.pongify_follow`: hand Finale, Pongify; board Kinnan, Basalt
   Monolith, Birds, Llanowar Elves, Elvish Mystic, Forest, Island, Breeding Pool, Tropical Island, Command Tower;
   opponent's Collector Ouphe. Pongify first wins for certain; the pilot casts Finale first and loses the finisher.
4. **False win under Lavinia** (any deck with an X finisher). Same board as 3 with Lavinia instead of Ouphe, only Finale
   in hand: the plan casts Finale with X=39 on five lands. `model/rules.py` `matches` compares the printed mana value,
   without X.
5. **Some protection is never played.** Veil of Summer against a counter on our spell (`rp.veil_built`); Legolas's Quick
   Reflexes against removal on Kinnan (`kp.reflexes_offered`); Silence before a spell-based line while an opponent's
   counter is known (`so.silence_before_chord`).
6. **RogThras's side routes to the kill.** Witness returns Finale (`rw.witness_returns_finale12`), Woodland copies Samut
   (`rw.woodland_samut12`), Chatterstorm to reach enough Squirrels (`rw.chatter_small`), Magus untaps Cradle for a large
   Finale (`rw.magus_finite_finale`). Each play is modelled; no plan joins them.
7. **Engines with no recipe.** Floodcaller + Birds (`kw.hull_floodcaller_birds`), Tezzeret + Cub
   (`kw.tezzeret_no_kinnan`), This Town + Witness (`rw.thistown_witness40`), Nantuko + Arbor (`rw.nantuko_forest`),
   Earthcraft on an Island (`rw.earthcraft_wildgrowth_island`).
8. **Rare finishes.** Decking with Mastermind or Gleaming Splendor (`kw.f4_bigger_library_pool`, `sw.f4_splendor_pool`),
   Tithe + Kinnan + Splendor, Relic + Magda (no Treasure when Magda is tapped for the Relic).
