# Resource module catalogue (DRAFT)

Status: draft inventory for the goldfish architecture programme (brief v5 sections 2 and 6). Inventory only: nothing here is implemented as a module yet. Built on `cedh-agent-v1` d87704f.

A **resource module** is a reusable operation that combines card capabilities into a named resource, with explicit **prerequisites, costs, outputs and limits**, so that combo planners ask for "N flexible mana" or "untap this permanent repeatedly" without caring which cards supply it. This catalogue lists the operations the routes in `COMBO-CATALOGUE.md` need, which cards/engines can provide each of them in the four exact lists, and where the code does this **today** (almost always embedded inside a deck-specific executor). Card capability tags: `CARD-CAPABILITIES.md`.

Notation: `N` = creatures we control; `S` = Squirrels; `X` = a chosen announced value; `B` = bridge interaction budget (`bridge_max_interactions_per_turn` = 500 per turn; `cushion.budget_left`). "Providers" list only cards present in the relevant deck list.

## Index

| # | Module | Primary users |
|---|---|---|
| M1 | `flex_mana(n)`: n mana of any colours | all |
| M2 | `coloured_mana(colour, n)` | Kinnan, Sisay, RogThras |
| M3 | `colourless_mana(n)` / unbounded colourless engine | Kinnan |
| M4 | `mana_filter(from, to)`: convert colourless/restricted mana to coloured | Kinnan, Sisay |
| M5 | `untap(permanent)` once | all |
| M6 | `repeat_untap(permanent)` (bounded count) | Sisay, Kinnan, RogThras |
| M7 | `repeat_untap_legendary_creatures()` | Sisay |
| M8 | `flicker(creature)` / repeated flicker | Sisay, RogThras |
| M9 | `draw(n)` and `draw_library_safely()` | Kinnan, RogThras, Blue Farm |
| M10 | `tutor(card)` / `tutor(restriction)` | all |
| M11 | `tokens(n)` | RogThras |
| M12 | `storm_count(+n)` | Blue Farm, RogThras |
| M13 | `repeat_cast_or_recur(spell)` | Blue Farm, RogThras |
| M14 | `deal_damage_each_opponent(n)` / lethal assignment | all |
| M15 | `haste_for_attackers_and_abilities()` | RogThras, Sisay, Kinnan |
| M16 | `cost_reduction(abilities)` | RogThras |
| M17 | `copy(permanent or ability)` | Kinnan, RogThras, Sisay |
| M18 | `pay_taxes_while_looping()` | Kinnan, RogThras, Sisay, Blue Farm |
| M19 | `mana_cushion(colours)` (make >= 50 of each colour before spending) | Kinnan, RogThras, Sisay |
| M20 | `finisher_alpha(x, attackers)` (Finale of Devastation, Samut army) | Kinnan, RogThras |
| M21 | `self_mill_to_empty()` / library exile | Blue Farm |
| M22 | `protected_win_window()` (goldfish: always off) | Blue Farm, all |

---

## M1 `flex_mana(n)`: n mana, any colours

* **Providers (per deck)**
  * Blue Farm: City of Brass, Mana Confluence, Starting Town (1 life), Mox Diamond, Chrome Mox (imprinted colours), Mox Opal (metalcraft), Lotus Petal, Lion's Eye Diamond (3 of one colour), Arcane Signet, Fellwar Stone, Cavern of Souls (restricted), Gemstone Caverns (luck counter).
  * Kinnan: Birds of Paradise, Delighted Halfling (legendary spells only), Mox Diamond, Chrome Mox, Mox Opal, Mox Amber (legend colours), Lotus Petal, Springleaf Drum, Command Tower, City of Brass, Mana Confluence, Stonework Packbeast ({2} filter), Treasure Vault (X Treasures), Mirage Mirror (copy a land).
  * RogThras: Birds, Halfling, Chrome/Diamond/Amber/Petal, Springleaf Drum, Cryptolith Rite / Enduring Vitality (every creature taps for any colour), Talon Gates of Madara ({1},{T}: any colour), Shang-Chi (two of one colour, creature abilities only), City of Brass, Command Tower.
  * Sisay: Birds, Noble/Ignoble Hierarch (3 colours each), Deathrite Shaman (needs a graveyard land), Cryptolith Rite / Enduring Vitality, Selvala X, Bloom Tender (one per colour), Relic of Legends, Loki's Scepter, Mox Diamond/Chrome/Amber/Petal, Command Tower, City of Brass, Mana Confluence, Starting Town, Tarnished Citadel (3 damage), Exotic Orchard, Forbidden Orchard (gives opponents Spirit tokens), Agatha's Soul Cauldron (spend any mana as any colour for creature abilities).
* **Prerequisites**: untapped, non-summoning-sick source (or a haste source: Samut, Shang-Chi, Tyvar); no Collector Ouphe for artifact sources (`kinnan.engine` `artifact_lock`, `sisay_dev` ouphe check); life above the pain floor for pain sources.
* **Costs**: tap, life (City of Brass 1 damage, Mana Confluence 1 life, Tarnished Citadel 3, Mount Doom 1), card discard (Mox Diamond, Chrome Mox imprint), sacrifice (Petal).
* **Outputs**: mana of a chosen colour per source; Kinnan adds a matching extra for nonland sources; Nyxbloom triples.
* **Limits**: Delighted Halfling and Shang-Chi colours are restricted (legendary spells / creature abilities); Mox Amber is colourless without a legend; Fellwar Stone / Exotic Orchard depend on opposing lands.
* **Today**: no single module. Seat-visible unit models exist in `sisay_dev.py` (units = set of colours per mana, exact pip matching), `rogthras.pay` (`Payment`), `kinnan.amount`/`green_rock`, `model.pay`/`parse` (Blue Farm) and `competitive/mana.py`. A colour-payment helper `csi/colour_pay.py` exists only on unmerged `wip/hg2-sisay3`.

## M2 `coloured_mana(colour, n)`

* **Providers**: all of M1 filtered to the colour; Gaea's Cradle (G x N), Selvala (X in any combination, `{G}` to activate), Bloom Tender (one of each colour among permanents, up to 5), Sol Ring/Basalt are colourless.
* **Prerequisites**: as M1. Special cases the code already respects: Selvala's split prompt (`sisay_convert.selvala_amounts`), Bloom Tender colours = colours of permanents, not identity (`_bloom_colours`), black eaten by the blink payment order.
* **Costs / Limits**: for Kinnan, Finale needs `{G}{G}` kept from lands (`kinnan.check_win`, `specialist._kinnan_step`); Mount Doom needs `{B}{R}` per ping; Sisay's search needs one each of W U B R G.
* **Today**: embedded in `sisay_convert._pay`, `sisay_dev` matching, `rogthras.pay`, Kinnan payment code in `specialist.py` (`pool_mana_plan` in `competitive/combo.py`).

## M3 `colourless_mana(n)`: colourless / unbounded colourless engine

* **Providers**: Sol Ring ({C}{C}), Mana Vault ({C}{C}{C}, {4} untap upkeep), Basalt Monolith ({C}{C}{C}, `{3}` untap), Grim Monolith (`{4}` untap), Talisman/Signet filters, Treasure Vault, Ancient Tomb, City of Traitors (Blue Farm only), Gemstone Caverns, lands. Kinnan: +1 per nonland tap; Nyxbloom: x3.
* **Engines**: `Kinnan + Basalt` (net +1 per cycle), `Nyxbloom + Basalt` (9 for 3), `Nyxbloom + Grim` (9 for 4), `Hullbreaker + two rocks` (not on this branch).
* **Prerequisites**: engine pieces on battlefield and the monolith untapped (or untap payable); no Collector Ouphe; an outlet that spends colourless (Thrasios, Finale X, Kinnan dig with a filter).
* **Costs**: `{3}` / `{4}` per cycle; interactions per cycle (about 3-4 bridge decisions per Basalt cycle; `cushion` per-iteration estimates).
* **Outputs**: colourless pool of any size (cushion target 250 colourless).
* **Limits**: the bridge interaction budget (B = 500 per turn), wall-time bounds (Kinnan 100 s dig, 180 s turn), Kinnan + Grim nets 0.
* **Today**: `kinnan.engine`, `kinnan.check_win`, `specialist._kinnan_step`, `cushion.target` (COLOURLESS = 250, X cap 500).

## M4 `mana_filter(from, to)`

* **Providers**: Stonework Packbeast (`{2}`: one mana of any colour, repeatable, no tap, no Kinnan trigger), Simic Signet (`{1},{T}`: GU), Talisman of Curiosity (`{T}`: G/U with 1 damage), Springleaf Drum (tap a creature), Treasure Vault (X Treasures for `{X}{X}`, one shot), Mirage Mirror (copy a land, `{2}`), Chrome Mox (colour from card), Agatha's Soul Cauldron (spend any mana as any colour for creature abilities: Sisay search, Selvala's `{G}`, Thrasios, Squirrel Girl), Talon Gates (`{1},{T}`: any colour), Cryptolith Rite / Enduring Vitality (turn creatures into any-colour sources).
* **Prerequisites**: the input mana is in the pool or the filter is untapped; Cauldron needs a creature-ability sink.
* **Costs**: input mana (e.g. 2 colourless per Packbeast colour), taps.
* **Outputs**: coloured pips for Finale (`{G}{G}`), Kinnan's dig (`{G}{U}`), Thrasios partner colours, Sisay `{W}{U}{B}{R}{G}`, Mount Doom `{B}{R}`.
* **Limits**: Packbeast has no tap so it is a repeatable converter but gives no Kinnan bonus; Signet once per untap; Vault/Mirror once.
* **Today**: Kinnan only (`kinnan.GREEN_ROCKS`, `pool_filter_cost`, `pool_filter_repeats`); Sisay: Cauldron rule in `sisay_dev`/`sisay_convert`; Vault/Mirror not modelled (the unmerged `wip/kinnan-routes` adds `kinnan_routes.py`).

## M5 `untap(permanent)` (one activation)

* **Providers** (once or per activation): Derevi ETB (via blink), Ioreth `{T}` (another permanent) / `{T}` (two other legendary creatures), Marvin (copy of Ioreth), Tyvar +1 (creature, once per turn), Formidable Speaker (`{1},{T}`: another permanent), Deserted Temple (`{1},{T}`: land), Minamo (`{U},{T}`: legendary permanent, e.g. Cradle), Candelabra of Tawnos and Magus of the Candelabra (`{X},{T}`: X lands), Oboro Breezecaller (`{2}`, return a land: untap a land), Snap (two lands), Cloud of Faeries (two lands, ETB), Basalt (`{3}`) / Grim (`{4}`) self, Tezzeret +1 (two artifacts), Dramatic Reversal (all nonland), Seedborn Muse (all permanents each other player's untap step), Teferi, Who Slows the Sunset +1 (artifact, creature, land), Earthcraft (tap a creature: untap a basic land), Legolas's Quick Reflexes (creature), Valley Floodcaller (Birds/Otters/Frogs/Rats on noncreature cast), Mana Vault (`{4}` upkeep).
* **Prerequisites**: the untapper is itself untapped and (if a creature) not summoning sick or hasted (Samut/Shang-Chi/Tyvar); no `can't activate` effects (Collector Ouphe for artifacts).
* **Today**: split over `sisay_convert._untap_target` (Derevi), `sisay_loops.moves/untap_keys` (Ioreth, Marvin, Tyvar), `rogthras.untappers/untap_step` (Candelabra, Magus), `kinnan` (Basalt untap in the loop), model `_vault_untap` (Mana Vault). Not modelled: Speaker, Deserted Temple, Minamo, Cloud of Faeries, Seedborn Muse, Tezzeret +1, Dramatic Reversal, Teferi +1, Legolas's Quick Reflexes, Earthcraft (blocked by bridge).

## M6 `repeat_untap(permanent, count)`: bounded repeated untap

| Engine | Pieces | Net effect | Cost per repeat | Limit |
|---|---|---|---|---|
| Derevi + Emiel | Derevi, Emiel | untap any permanent (target chosen each time) | `{3}` blink; ~11 bridge decisions | needs a source netting > 3 per tap |
| Ioreth + Marvin | Ioreth, Marvin (copy of Ioreth) | each untaps the other + a third permanent or two legends | free (taps only); ~5-6 decisions | summoning sickness (haste source), Marvin needs the copied ability |
| Basalt + Kinnan/Nyxbloom | monolith | untap itself | `{3}` / `{4}` | colourless only |
| Snap + Witness | Eternal Witness, Snap | untap Cradle + a land | `{1}{U}` + `{1}{G}{G}` | N >= 5 |
| Oboro + Talon Gates | Oboro, a land that re-enters | untap Cradle | `{2}` (+ replay) | N >= 6 or 5 with reducer |
| Earthcraft | Earthcraft, basic Forest | untap Forest per creature tapped | free (tap a creature) | needs bridge support |

* **Bound**: the executor must compute a count from B (interaction budget per turn), wall time and the outlet's need; never open-ended (`sisay_convert.simulate` is bounded by budget, a step cap and a no-progress check; `rogthras._kill_plan`; Kinnan's `_kinnan_step`; `cushion.keep_building`).
* **Today**: three separate implementations (see above), no common interface.

## M7 `repeat_untap_legendary_creatures()`

* **Providers**: Ioreth (`{T}`: untap two other target legendary creatures), Marvin with Ioreth, Relic of Legends (taps legends for mana), Tyvar +1 (any creature once), Minamo (legendary permanent), Selvala/Kinnan/Sisay/Marvin/Ioreth/Derevi/Emiel/Shang-Chi/Samut are legends in Sisay's list.
* **Outputs**: with Relic, any-colour mana per tapped legend; with Selvala, X mana per untap.
* **Today**: `sisay_loops` only as search moves toward a Derevi + Emiel goal; no standalone module (route S7 missing).

## M8 `flicker(creature)`

* **Providers**: Emiel `{3}` (any creature you control, returns untapped, re-fires ETBs, +1/+1 counter trigger), Snap (bounce own creature, replay), Touch the Spirit Realm (channel exile-return), Eternal Witness ETB with bounce, Talon Gates ETB phasing.
* **Prerequisites**: `{3}` available after the source taps; the target's ETB is the payoff (Derevi untap; Witness return; Selvala untapped).
* **Today**: `sisay_convert` (Derevi), `sisay_loops` (Emiel on a tapped creature), `rogthras` (Snap/Witness).

## M9 `draw(n)` / `draw_library_safely()`

* **Providers**: Thrasios `{4}` (scry 1, land to battlefield tapped or draw; Kinnan and RogThras), Kinnan's dig `{5}{G}{U}` (non-Human creature from top five), Ad Nauseam, Necropotence, Wheel of Fortune, The One Ring, Prophet of Distortion `{3}{C}`, Faerie Mastermind, Consecrated Sphinx, Wan Shi Tong, Thassa's Oracle (win, not draw), Tataru Taru, Gran-Gran loots, Cloud of Faeries cycling, Waterlogged Grove, Treasure draw engines.
* **Prerequisites**: mana per draw (Thrasios: 4; 2 with Training Grounds/Biomancer's Familiar), tax payments (Smothering Tithe `{2}`, Rhystic `{1}`, Mystic Remora `{4}`: pay from pool, `cushion.tax_*`), a finisher left in the library or an alternative kill.
* **Safe stop rules today**: Kinnan: never past the last two cards (`_kinnan_step`); RogThras: dig keeps one card for the next draw, stops on empty library, interaction budget, 100 s wall time (`rogthras.draw_deck`, `test_no_card_draw_from_the_empty_library_during_the_attack`); Blue Farm Ad Nauseam: reveal while life > 10 (Joe 16 Dec), draws valued by `model.ad_nauseam_cards`.
* **Limits**: opposing draw triggers (Rhystic/Remora) and Esper Sentinel / Bowmasters; hidden library order (the plan is "dig", not "verified win", unless the finisher is known: `finisher_in_library`).
* **Today**: duplicated: `specialist._kinnan_step`/`_kinnan_dig` (Kinnan) and `rogthras.draw_deck` (RogThras), `model.py`/`specialist._ad_nauseam` (Blue Farm); no shared "draw the deck safely" module.

## M10 `tutor(card)` / `tutor(restriction)`

| Restriction | Cards | Destination |
|---|---|---|
| any card | Demonic Tutor (B, S), Vampiric Tutor (B, S, top), Imperial Seal (B, top), Diabolic Intent (B), Gamble (B, R; random discard), Beseech the Mirror (B; bargain free-cast MV <= 4), Gifts Ungiven / Intuition (B; opponent splits) | hand / top |
| artifact | Fabricate, Transmute Artifact, Reshape, Trophy Mage (MV 3), Tezzeret -X, Moonsilver Key, Drift of Phantasms (transmute) (K); Enlightened Tutor (B, S: artifact or enchantment to top); Magda (S) | hand / battlefield |
| creature | Chord of Calling (K/R/S, X, battlefield), Green Sun's Zenith (K/R/S, green, battlefield), Finale (K/R, battlefield, library or graveyard), Nature's Rhythm (K/R), Invasion of Ikoria (K/R, non-Human), Eladamri's Call, Worldly Tutor (S), Formidable Speaker (R, discard), Ranger-Captain of Eos (B, MV <= 1), Kinnan's dig (K) | battlefield / hand / top |
| legendary permanent MV < power | Sisay (S) | battlefield |
| land | Crop Rotation, Sylvan Scrying, Sowing Mycospawn, Vibrance, Moonsilver Key | battlefield / hand |
| enchantment / instant-sorcery | Pia (R), Spellseeker (R, MV <= 2), Enlightened Tutor | hand |

* **Prerequisites**: mana (X announced at the target's MV; "X tutors announce the piece's mana value"), target present in the library (`I-010` verified plan named a tutor target not in the library), colour of the cost.
* **Today**: `rogthras-lines.toml [tutors]` + `rogthras.tutor_finds`; `kinnan.CREATURE_TUTORS` / `ARTIFACT_TUTORS` + `kinnan_dev`; Blue Farm `model._tutor` / `planner._tutor_relevance`; Sisay `sisay_dev` behaviour 3 and `sisay_loops.search_pick`. Four unrelated tables.

## M11 `tokens(n)`

* **Providers**: The Unbeatable Squirrel Girl (ETB/attack: one Squirrel; `{1}{G}{G}{G}`: X = Squirrels), Chatterstorm (storm Squirrels), Springheart Nantuko (landfall Insect), Smothering Tithe / Lotho / Magda / Ragavan / Professional Face-Breaker (Treasures), Sokenzan channel (two Spirits), Orcish Bowmasters (Orc army), Sevinne's copy.
* **Prerequisites** (Squirrel Girl): `{1}{G}{G}{G}` per activation, S >= 4 for net mana with Rite/Vitality; creature enter-tapped effects (Spider-Woman) change attacker counts (`tokens_enter_tapped`).
* **Today**: `rogthras.squirrel_step`, `doublings_for`, `chatter_step`.

## M12 `storm_count(+n)`

* **Providers**: any spell cast (Brain Freeze and Flusterstorm copy per spell cast before; Chatterstorm). Breach loop: +2 per LED + Freeze cycle; Witness + Snap loop: +2 per iteration.
* **Today**: `model._breach_loop` (Blue Farm), `rogthras.chatter_iters` / `chatter_ok`.

## M13 `repeat_cast_or_recur(spell)`

* **Providers**: Underworld Breach (escape: card cost + exile 3), Eternal Witness + Snap (return Snap), Sevinne's Reclamation (flashback copy), Nature's Rhythm harmonize, Flash Photography flashback `{4}{U}{U}`, Hullbreaker Horror recast loop (Kinnan; unmerged), Marwyn (lands), Colossal Skyturtle channel return, Mnemonic Betrayal (opponents' graveyards).
* **Today**: `breach.py`, `model._breach_loop/_station_loop`, `rogthras` Witness loop; others unmodelled.

## M14 `deal_damage_each_opponent(n)` / lethal assignment

* **Providers**: Mount Doom ping (`{1}{B}{R},{T}`: 1 to each opponent per untap), combat damage with haste (Finale X >= 10; Samut army), Brain Freeze mill (library out), Thassa's Oracle (devotion >= library), Deathrite Shaman drain, Mayhem Devil, Orcish Bowmasters, Tymna/Kraum combat, Squirrel army.
* **Prerequisites**: attackers must kill **every** opponent, not the sum of life totals (`csi/combat.py` assignment; `tests/test_lethal_hold_split.py`, `tests/test_lethal_split_attack.py`); blockers per opponent; protected players (The One Ring: `sisay_convert.protected_opponents`).
* **Today**: `csi/combat.py` (shared), `sisay_convert.simulate` (Doom damage per living opponent), `rogthras.lethal_now`, `kinnan.finale_attackers`.

## M15 `haste_for_attackers_and_abilities()`

* **Providers**: Samut, Hazoret's Champion (haste for all creatures), Shang-Chi (creature abilities as though haste), Tyvar (same), Finale X >= 10 (haste to attackers), Loki's Scepter (steal + haste), Rograkh (free body).
* **Today**: `competitive/combo.HASTE_FOR_ABILITIES` (Samut, Shang-Chi, Tyvar) read by `sisay_loops`, `sisay_convert`, `rogthras`.

## M16 `cost_reduction(abilities)`

* **Providers**: Training Grounds, Biomancer's Familiar (creature activated abilities cost `{2}` less, min 1): Thrasios `{4}` -> `{2}`, Oboro `{2}` -> `{1}`, Emiel `{3}` -> `{1}`, Squirrel Girl `{1}{G}{G}{G}` -> `{G}{G}{G}`... (reduction applies to generic only), Selvala/Marvin copies; Gran-Gran (noncreature spells, conditional on Lessons).
* **Today**: only `rogthras.REDUCERS` for the Oboro line cost; not applied to Thrasios, Squirrel Girl or (Sisay) Emiel because Sisay's list has no reducer.

## M17 `copy(permanent or ability)`

* **Providers**: Phyrexian Metamorph, Clever Impersonator, Mirrormade, Copy Enchantment, Mirage Mirror, Imposter Mech (opponent creature) (K); Mockingbird, Phantasmal Image, Flesh Duplicate (R, S: Mockingbird); Marvin (all creature activated abilities), Flare of Duplication (spells), Flash Photography (token copy of a permanent).
* **Uses**: Nyxbloom/Basalt copy (K), Eternal Witness/Derevi second ETB, Selvala ability via Marvin.
* **Today**: only Marvin (`sisay_loops`) and Flash Photography (Blue Farm model); the rest is a `copy` role.

## M18 `pay_taxes_while_looping()`

* **Providers/Sources of tax**: opposing Smothering Tithe (`{2}` per draw), Rhystic Study (`{1}`), Mystic Remora (`{4}`), Esper Sentinel (X), Deafening Silence (spell limit), Collector Ouphe, Lavinia.
* **Rule**: the pool covers every tax before the trigger resolves; the loop's untap is kept (`cushion.tax_answer`, `tax_need`, `untapped_tax_answer`, `tax_per_draw`; `test_c145_*`; issue I-038).
* **Today**: shared `cushion.py`.

## M19 `mana_cushion(colours)`

* **Rule (owner 19 Dec)**: with unbounded mana make at least 50 of each colour (250 colourless, X cap 500) before spending, then Finale at X in the hundreds / many pings.
* **Today**: `cushion.target`, `reached`, `keep_building`, `finale_x`; `sisay_convert.cushion_target`/`_cushion_step`; `specialist._kinnan_cushion`; `rogthras.finale_cushion`. Tests `tests/test_mana_cushion.py` (10).

## M20 `finisher_alpha(x, attackers)`

* **Providers**: Finale of Devastation (X >= 10), Samut + Squirrel army, Chatterstorm tokens for attackers, Tezzeret -5 (artifact creatures 5/5), Shang-Chi/Tyvar not.
* **Prerequisites**: `{G}{G}` kept, X from the pool, one hasty attacker per living opponent past untapped blockers; do not tap the attackers for mana; nothing cast after Finale before combat.
* **Today**: `kinnan.finale_attackers`, `rogthras.finale_payment/pumped_lethal`, tests `test_gate_fixes_r07acc.py`, `test_lethal_*`.

## M21 `self_mill_to_empty()`

* **Providers**: Brain Freeze with storm (Breach + LED loop), Grinding Station (sacrifice an artifact: mill 3; untaps on artifact ETB), Demonic Consultation / Tainted Pact (exile library, no mill), Necropotence/Ad Nauseam (draw), Thassa's Oracle finishes.
* **Today**: Blue Farm only (`model._breach_loop`, `_station_loop`, `breach.py`).

## M22 `protected_win_window()`

* In goldfish rounds protection/disruption/reservation is disabled; the owner rule is "do not delay a winning attempt to obtain protection". Today `csi_goldfish` (`csi/goldfish.py`, `player.py`) zeroes the protect/disrupt/conserve weights and sets speed mode; `rogthras.protect_step` / `test_protection_first_only_in_interactive_games`. Not a resource module; listed so planners can query it.

---

## Interaction: reading a card by what it does

Not resource modules, but the same idea for opponents' cards and our answers (`commander_lab/agents/csi/interact/`):

* **`lines.draws(rules)`**: the cards a permanent still brings in a round of turns, for what its removal is worth.
* **`lines.read(rules)`**: a permanent's jobs in a winning line (blinks for mana, untaps as it enters, multiplies mana, lets creatures use
  their abilities at once ...), its repeatable search (cost, colours, what it finds), its repeatable look at the library, its mana,
  what it untaps besides itself, and how much cheaper it makes creatures' abilities.
* **`seen.Ledger`**: the opposing spells one seat saw in one game; `shown()` gives each opponent's searched cards still held and how
  often each spell was cast.
* **`lines.lines(catalogue)`**: the lines of `data/cedh/lines.toml`, `data/csi/rogthras-lines.toml` and, for RogSi and Hashaton, `data/csi/six-lines.toml` as slots; a slot takes the named
  card or one that does its job.
* **`aim.effect_of(text)`**: what a line of rules text does to an opposing permanent (gone, back in hand, ours, damage) and what it may hit.
* **`resolve.read_spell(rules)`**: the search a spell brings (its words, whether straight into play) and the cards it draws;
  `resolve.worth(player, spell, ...)` is what it adds to its caster's clock, for an opponent's spell and for one of ours.
  `resolve.from_graveyard(seat)`: the searches and returns among the spells it can cast again from its graveyard.
* **`win_search.unseen_stack(ctx)`**: something is on the stack that our view leaves out, because its owner has left the game;
  `coordinator.begin` puts `unseen_item()` on `ctx.view.stack` for it, a trigger of nobody that no part answers.
* **`tonight.read_tonight(seat, catalogue, now)`**: a seat's clock while its own turn runs, from the mana it has left
  (`tonight_of`, `mana_left`); `endless` and `outlet` say whether endless mana is there and whether anything uses it.
* **`pace.holds(ctx, cards, chance, beside, covered)`**: asked wherever a win was found and would begin; whether the seat's pace (fast, shielded, patient; drawn once a game) holds it.
  `pace.guard` keeps the cards, one-shot mana and answer mana of a held win; `pace.waits` tells other parts that it waits. Held to `data/training/forced-pace.toml`.
* **`against_win`, `covered_by`, `cover_ahead`, `seek_cover`, `beaten`** (`interact/stand.py`, through the port): the chance that somebody answers our win now and next
  turn, from public facts; what covers it; the search for protection; whether an opponent wins or kills us first.
* **`answer_facts`** (`Effect`, `effect_of`, `card_effect`, `may_hit`, `free_now`, `clean`): what a removal text does to a permanent, what it may be aimed at and
  whether an answer costs no mana. Neutral, so that `unlock` and `upkeep_tutor` read it without the interaction part.
* **`cardfacts`** (`COUNTERS`, `COUNTER_BODIES`, `REDIRECTS`, `ABILITY_COUNTERS`, `LAND_COST`, `COMBAT_ANSWERS`): what each answer can hit and what
  it costs besides mana, one table for the six decks, held against the rules texts by `tests/test_counter_table.py`.
* **`cardfacts.helps_target(text, asked)`**: whether what a text does to its target is good for that permanent's controller; `asked` is the
  prompt, for a card that does two things. Held against every card of the six lists by `tests/test_helps_target.py`.
* **`abilities.ability_worth(ctx, item)`**: what an ability on the stack brings its controller, in the clock's pressure, read from its words;
  `graves.grave_answer(ctx, case)`: the card in a graveyard without which a spell does not win.
* **What an answer was cast for**: `csi_answer_intent` (a spell on the stack, `answers.note_answer`) and `csi_removal_for` (a permanent,
  `aim.note_removal`) are written when the cast is decided and read by its mode and target prompts. `csi_kicker` = (turn, card,
  needed) says whether the reason for the cast needs its kicker (`moment._waits`); the rule for optional costs reads it.
* **`cardfacts.identity(name, catalogue)`**: the colours of a card's identity with its colour indicator, for any seat's commander.
* **`graves.emptied(ctx)`**: the opponent about to win with an empty library whose graveyard, put back, is more than that win allows.
* **`spare.Sparing`**: `_answer_worth` (the turns each held answer takes from the nearest win) and `_our_loss` (the turns our own win loses
  without a card): one price for any prompt that takes a card out of the hand; `spare.makes(name, catalogue)`: the colours a land taps for at once.
* **`handcost.ours_only(req)`** (for goldfish games too, called first in `CsiPlayer.decide`): the prompt without the hidden cards the engine
  lists beside our hand (Chrome Mox). All 100 such prompts of rounds 13 to 16 were for that card.
* **`answers.crowd_mana(view)`**: the mana of abilities that tap several other permanents of ours, read from their words; the frozen mana
  plan does not count it.
* **`port.keeps(ctx)`** (`keep.py`): the held answers whose cost a payment should leave payable, while the clock has an opponent winning
  on their next turn; `any_payment=True` on a veto (`arbiter.py`) makes it hold however the cast is paid for.

## Observed duplications and conflicts (inventory, for the architecture audit)

* **Four tutor tables** (rogthras-lines.toml, kinnan.py tuples, `model._tutor`, `sisay_dev` behaviour 3), four payment helpers (`model.pay`, `rogthras.pay`, `sisay_convert._pay`, `competitive/combo.pool_mana_plan`), two draw-the-deck loops (`_kinnan_step`, `rogthras.draw_deck`), three repeat-untap loops (M6).
* **Frozen shared code**: `competitive/plans.py`, `data/cedh/lines.toml`, and the shared payer in `competitive/combo.py` are hash-frozen (`tests/test_reference_freeze.py`; `csi/colour_pay.py` exists on `wip/hg2-sisay3` because of it): new modules cannot extend them in place.
* **Different "goal" definitions**: Blue Farm planner = verified win search over the model; Kinnan = `check_win`; RogThras = `simulate`; Sisay = `sisay_loops.plan` goal "Derevi + Emiel out and `sisay_convert.simulate` wins" (no module composition: "produce infinite untaps" and "convert untaps to damage" are fused).
