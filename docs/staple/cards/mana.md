# Mana advisers (Agent B / B2)

All 59 mana cards. Code: `commander_lab/agents/staple/categories/mana.py`; tests: `tests/test_staple_mana.py` (mocked; every card has at
least one appropriate-use and one inappropriate-use test; names below are abbreviated, grep the test file).
Common ground: "early" means our first `scs_early_turns` (3) turns. Artifact mana is switched off by an opposing Collector Ouphe,
Null Rod, Stony Silence or Karn, the Great Creator (`artifact_mana_disabled`; cast score -3). `_cca_protects_costs(s)` is true when a
CCA-001 pilot is behind SCS (`s.cedh` set): CCA's keep logic then guards live line pieces and SCS only ranks the remaining
candidates for exile / imprint / discard / sacrifice costs; without a pilot a wanted line piece gets -40 expendability.
Temporary mana (rituals, Petal, spirit guides, Jeska's Will) is held (soft -15, band `reservation`) when `_line_near` finds an executable
live line (ready, risky, tutor, or one piece short) that uses the card or counted it as hand mana; a `reserve` hook records the same
soft reservation (kind `temporary_mana`, expires after two turn cycles, released when the line dies). Land plays are advised through the
`cast` hook (difference over a plain land); the generalist land specialist scores the base drop.

## Permanent rocks

### Sol Ring
Best rock: +2 mana for one. Cast turn one (`scs_rock_early` 8 + 1, +1.5 when it enables a follow-up this turn). `modify` refuses to
sacrifice it to another card's "sacrifice an artifact" cost (-4). Dead under Ouphe/Null Rod. Opposing Sol Ring: `threat` powerful 3.0.
Mulligan +2.5. Tests: `test_sol_ring_early_cast...`, `test_sol_ring_modify_refuses...`, `test_rock_threat_sol_ring...`, `test_decide_scs_casts_sol_ring...`.

### Arcane Signet
Fixes the commander's identity: +1 when a needed colour is missing, -1 in mono-colour. Early 8, late 3. No threat grading (net 1).
Tests: `test_arcane_signet_early_with_a_missing_colour...`, `test_arcane_signet_is_dead_under_null_rod`.

### Fellwar Stone
Makes only colours an opposing land can make. No visible coloured opposing land: held (-3, a blank). Otherwise a normal rock, +1.5 when
it fixes a missing colour. Tests: `test_fellwar_stone_fixes_with_an_opposing...` (also covers a colourless opposing land).

### Springleaf Drum
Needs an untapped creature to tap (a summoning-sick creature is fine). No creature: -2 and held. Tests: `test_springleaf_drum_needs_a_creature...`.

### Mana Vault
Front-loaded 3 mana, does not untap normally, 1 damage a turn while tapped. Deploy early (+1 net bonus), but only tap for a planned
action. `activate` tap: +4 if it makes a hand card castable that is otherwise unaffordable (or a line is ready), else -6 and hold;
the {4} untap ability is -3 (no loop). Upkeep untap `ask`: yes only when the burst makes a hand card castable and {4} is spare, else no.
Dead under Ouphe/Null Rod. Mulligan +2. Tests: `test_mana_vault_cast_early...`, `..._tap_only_when...`, `..._untap_ask...`, `..._untap_ability...`.

### Basalt Monolith / Grim Monolith
Poor alone (three mana for one burst of 3); a mana engine beside an untapper or multiplier (Kinnan, Rings of Brighthearth, Forsaken
Monument, Power Artifact, Nyxbloom Ancient...). `cast`: partner on battlefield 10; in hand or command zone 7; only in the deck 3 (1.5 with
under four mana); none -4 and hold. The untap ability is -3 unless a partner is on the battlefield, where the CCA-001 loop specialist owns
the infinite line (SCS stays silent). Opposing copy: `threat` remove_now 9.5 when a combo partner is also on their battlefield, imminent 8
when a partner is visible elsewhere (command zone, graveyard), powerful 4 alone. Mulligan +0.8 with a partner in hand, else -0.3.
Tests: `test_basalt_monolith_*`, `test_grim_monolith_*`, `test_monolith_untap_ability...`, `test_monolith_threat...`, `test_grim_and_basalt..._remove_now...`,
`test_decide_scs_holds_chrome_mox_and_basalt_monolith...`, `test_decide_scs_casts_basalt_monolith_when_kinnan_waits...`.

## Moxen

### Chrome Mox
Imprint the most expendable coloured nonartifact nonland card, preferring a colour we are missing (`imprint_candidates`); a colourless hand
or nothing to imprint is a blank (-4). Without a CCA pilot, if every candidate is a plan piece (< -5) it is held. `ask` imprints the best
candidate; `target` ranks cards, anything not a candidate -12. Early 6.5, late 2.5. Mulligan +1.2 with three other spells, else 0.5.
Tests: `test_chrome_mox_imprints...`, `..._ask...`, `test_cca_protects_costs_is_true...`, `test_chrome_mox_protects_a_plan_piece...`, `test_decide_scs_holds_chrome_mox...`.

### Mox Diamond
Costs a land from hand: only with a spare land (two in hand, or one when five on the battlefield / land drop used with three). Otherwise -5.
`ask` yes/no accordingly; `target` discards the lowest-value land (one that supplies a missing colour is kept). Mulligan 1.2 with three lands.
Tests: `test_mox_diamond_discards_the_spare_land...`, `test_decide_scs_holds_mox_diamond_without_a_spare_land...`.

### Mox Opal
Metalcraft: with two other artifacts out cast it (base + 1); with the artifacts in hand cast them first (2.0); otherwise -3. Mulligan 0.3.
Test: `test_mox_opal_needs_metalcraft`.

### Mox Amber
Colours of our legendary creatures and planeswalkers. With one out: cast; commander still in the command zone: -1 (cast it first);
no legend anywhere: -4. Mulligan 0.3. Test: `test_mox_amber_needs_a_legendary_creature`.

## Temporary mana

### Dark Ritual / Cabal Ritual / Rite of Flame
Mana that expires: cast only for an identified follow-up that is unaffordable without it (`profitable_follow_ups`), ranked combo
piece > tutor > engine; else -8 and hold. Score 3 + 4 (a wanted line piece) + 2 (early). Ready line: planner sequences it (+2, our own hold
removed). A live line one piece short: reserved (-15). Cabal's threshold gives 5 mana with seven graveyard cards (net +3); Rite adds one
mana per Rite of Flame in any graveyard. Mulligan +1.0 with a payoff in hand, else -0.3. Tests: `test_dark_ritual_held_without...`,
`test_cabal_ritual_with_threshold...`, `test_rite_of_flame_grows...`, `test_temporary_mana_*`, `test_ritual_in_a_ready_line...`, `test_mulligan_rituals...`.

### Culling the Weak
BBBB for a sacrificed creature. No creature: -20 (cost cannot be paid). Otherwise a Ritual, and `target` sacrifices the cheapest creature
(tokens first, the commander and wanted line pieces last, mana creatures slightly protected). Tests: `test_culling_the_weak_needs_a_creature`,
`..._sacrifices_the_cheapest_creature...`, `..._never_sacrifices_the_commander...`.

### Lotus Petal
Cast it only when the mana makes a follow-up castable (5, +2 for a plan piece); otherwise -3 (it is also fodder). `activate` (sacrifice):
6 with a follow-up, -8 without. Reserved by a near line. Tests: `test_lotus_petal_cast_for_a_follow_up...`, `test_lotus_petal_sacrifice_only...`,
`test_decide_scs_casts_sol_ring_on_turn_one_and_plays_the_petal...`.

### Elvish Spirit Guide / Simian Spirit Guide
Casting the 3-mana body is -4 (-1 with eight mana). `activate` (exile for G / R): 5.5 with a follow-up of that colour, -8 without, -10
(reservation) when a near line needs it, +3 in a ready line. Mulligan 0.6. Tests: `test_spirit_guides_are_never_cast...`, `test_ritual_in_a_ready_line...`.

### Jeska's Will
Red mana equal to the largest opposing hand, and/or exile three cards to play (both with a commander out). `cast`: 4 (+3 both modes) with a
follow-up the red mana makes castable; 3 for the exile mode with the commander out; 1 with three spare mana; else -6 hold. `target` mode
prompt: add-R mode 6 with a follow-up, exile mode 5, "Done" 7 after one mode unless both are allowed, Cancel -50. Tests: `test_jeskas_will_*`.

## Dorks

### Birds of Paradise / Delighted Halfling
Deploy turn one or two (`scs_dork_early` 7.5, late 2); +1 when it fixes a missing colour, +0.5 when it enables a play. Halfling: +1 when
the commander is waiting (its coloured mana casts it uncounterably). Mulligan 1.2 / 1.0. Test: `test_birds_early_with_a_missing_colour...`.

## Lands (value differences over a plain land drop)

### Duals: Badlands, Plateau, Scrubland, Tropical Island, Tundra, Underground Sea, Volcanic Island
0.3 + 1.2 per missing colour covered (fetchable and untapped). Test: `test_dual_land_values_covering...` (parameterised over all seven).

### Command Tower
0.8 + 1 per missing identity colour; -0.5 in a mono-colour identity. Test: `test_command_tower_fixes...`.

### City of Brass / Mana Confluence
0.5 per missing colour - 0.5, minus 3 at life <= `scs_pain_life_floor` (10) and another 3 at life <= 5. Test: `test_pain_lands_are_fine...`.

### Exotic Orchard
-4 when no opposing land makes coloured mana; otherwise -0.5 + 1 per colour fixed. Test: `test_exotic_orchard_is_dead...`.

### Ancient Tomb
Colourless penalty, -3 at life <= 10, +3 on an early turn with <= 2 lands and a hand card of cost 2 to 3 + lands. Test: `test_ancient_tomb_turn_one...`.

### City of Traitors
Play last: -8 with another land in hand (the next land sacrifices it), +2 with none, +1 on a live-line burst turn. `modify`: -3 on a land play
while an untapped City is still needed for a spell this turn (tap it first). Tests: `test_city_of_traitors_waits...`, `test_city_of_traitors_with_no_other_land...`.

### Mishra's Workshop
{C}{C}{C} for artifacts only: +2.5 plus 0.5 per artifact in hand, -2 with no artifacts anywhere. Opposing Workshop: `threat` useful 4.0 with
three artifacts, else powerful 2.5. Test: `test_mishras_workshop_with_artifacts...`.

### Gaea's Cradle / Serra's Sanctum
Count lands: -6 with none, -3 with one, 0 with two, 2+ with three or more; -1 if a real land is available. Cradle `modify`: +1.5 for casting a
cheap (MV <= 3) creature before tapping it. Opposing: useful 5.0 at four or more, powerful 3.0 otherwise. Mulligan +0.3 with three creatures
(Cradle), else -0.7/-0.3. Tests: `test_gaeas_cradle_needs_creatures...`, `test_serras_sanctum_counts_enchantments...`.

### Field of the Dead
Enters tapped: -2 with a castable spell; +1.5 at five and +4 at seven differently named lands. Test: `test_field_of_the_dead_is_tapped...`.

### Cavern of Souls
Land drop 0.5. `target` (type prompt): commander's types 6, creature cards in hand 3 (+3 for line pieces), deck creatures 0.3 each.
Test: `test_cavern_of_souls_names_the_commanders_type...`.

### Gemstone Caverns
Opening `ask`: yes (exile the most expendable card, a free land) only when a candidate has positive expendability, else no; `target` ranks the
exile choice. Test: `test_gemstone_caverns_exiles_an_expendable_card...`.

### Starting Town
+1 on turns 1-3; afterwards -3 with a castable spell (enters tapped), -0.5 otherwise. Test: `test_starting_town_is_untapped_early...`.

### Talon Gates of Madara
Land 0.3. `activate` ({4} put a land): hold with land cards in hand, 1.5 with spare mana and nothing else to do. ETB phase-out `target`: our
creature 5 (+2 commander) when an opposing object is on the stack, otherwise -3; opposing creatures -2. Test: `test_talon_gates_activation_and_phase_out_target`.

### Emergence Zone
Colourless utility land. Sacrifice for flash: 6 with a ready line, 3 at an opponent's end of turn to flash a sorcery for a live line, else -8.
Test: `test_emergence_zone_is_sacrificed_only_for_a_flash_payoff`.

### Fetch lands: Arid Mesa, Bloodstained Mire, Flooded Strand, Marsh Flats, Misty Rainforest, Polluted Delta, Scalding Tarn, Verdant Catacombs, Windswept Heath, Wooded Foothills
Parameter `types` is the pair of basic land types fetched. Land drop: 0.8 + 0.8 per missing colour fetchable, -6 with no target left. `activate`
(crack): 5.5 when a fetchable land makes a colour our hand needs, 3.5 early, +2.5 if a top-of-library tutor is in hand (crack before it), -6 at low
life (<= 8) with no colour missing, -12 at life <= 2, -10 with no target. While a tutored card sits on top (`top_card_pending`: the tutor's recorded
target or a top tutor in our graveyard) it holds at -12, or -4 on our own turn when a missing colour justifies the shuffle. `target` ranks
lands by missing colours (+3 each), fixable owned colours, distinct names, penalising tapped lands. Mulligan 0.2. Tests: `test_fetch_land_*`.

### Boseiju, Who Endures / Otawara, Soaring City
Instant-speed removal from hand: Boseiju destroys an artifact, enchantment or nonbasic land (cost {1}{G}), Otawara bounces an artifact, creature,
enchantment or planeswalker (cost {3}{U}); each costs {1} / {1} less per legendary creature we control (Boseiju generic 1, Otawara 3). `activate`
(channel): cannot pay -10; best opposing target below `scs_channel_threshold` (5) -10 (keep the land); otherwise 4 + 1.2 per danger above it, and
a `remove_now` target moves to the victory band at 30. The land drop is held (-3) when a worthwhile target exists and a spare land is available. `target`
never picks our own permanent (-20), otherwise scores the opposing permanent's danger. Tests: `test_channel_land_*`, `test_boseiju_channels_a_remove_now_engine...`,
`test_otawara_channel_cost_drops...`.

## Treasure engines

### Smothering Tithe
Deploy early (`scs_treasure_early` 5), more against draw engines on opposing battlefields (+1.5 each up to three, +0.5 per opponent with four or
more cards), late 2. `ask` (opposing Tithe tax {2}): pay only with idle mana. Opposing Tithe: `threat` powerful 5.0 (useful when opposing hands hold
6+ cards) restricting `draw`. Tests: `test_smothering_tithe_*`, `test_treasure_engine_threat_restricts...`.

### Lotho, Corrupt Shirriff
Treasure for second spells each turn, costing 1 life each: -3 at life <= `scs_lotho_life_floor` (12), -0.5 early. Opposing: restricts `second_spell`,
danger 4. Test: `test_lotho_costs_life...`.

### Gleaming Splendor
Treasure on an opponent's second draw. Its {2}{W} draw ability only at the end of an opponent's turn (2.5), otherwise -5. Opposing: restricts
`extra_draw`. Test: `test_gleaming_splendor_draw_ability_only_at_the_end...`.

### Tataru Taru
Draws on entering (+1) and Treasure on off-turn draws. Its optional-draw `target` prompt gives the draw to the least threatening opponent. Opposing:
restricts `draw`. Test: `test_tataru_taru_draws_on_entering...`.

## Mulligan hooks and the full agent

The specialist adds each hand card's `mulligan` value (clamped to the card band) as advice on "keep": `test_mulligan_choice_through_the_specialist...`,
`test_every_mana_card_with_a_mulligan_hook_returns_a_bounded_value` (all 59), and the family tests listed above. Full-agent evidence that SCS changes the
action versus the generalists: `test_decide_scs_holds_mox_diamond_without_a_spare_land...`, `test_decide_scs_holds_chrome_mox_and_basalt_monolith...`.
