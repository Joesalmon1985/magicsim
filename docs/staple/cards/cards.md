# Card advantage, life economy and tutors (Agent C / C2)

Implemented in `commander_lab/agents/staple/categories/cards.py`; tests in `tests/test_staple_cards.py` (all MOCKED; the
`decide()` tests run the whole agent). 27 cards, every one registered with `reg.add(...)`.

Paths below are relative to `CommanderAILab/upstream/mage/` (the XMage checkout the lab runs) unless they start with `mage-bench/`.
`Sets` = `Mage.Sets/src/mage/cards/`, `Core` = `Mage/src/main/java/mage/`. "Verified" means the prompt or Oracle wording was read
in those Java sources; "Corrected" means the adviser's first guess was wrong and was changed.

## Shared machinery

* **Source routing.** A prompt reaches an adviser through the `(source: Card)` suffix the bridge appends; target and ask hooks run only
  for the registered card named there (`specialist._source`). A hook that raises is swallowed (`_call`), so every test asserts that
  recommendations exist, not just that a bad one is absent.
* **Tutor candidate valuation (`evaluate`).** Value 0-12 by purpose, in this order: immediate win (12; 11.5 for a top-of-library tutor,
  usable next turn), missing combination piece of a live CCA line or a one-piece-short deck combination (10.5 minus 0.4 per line rank, floor
  7.5), protection (10 when a win is close and opponents hold cards plus open mana, 6 when a win is close, else 3), mana (9 when short of
  `scs_mana_goal`=5 before our 7th turn, or a land when none in hand and fewer than 5 on board; else 3 or 2), removal (10-12 against an
  imminent or remove_now opposing threat, else 2.5), engine (6.5 early, 3.5 late), another tutor (2.5), anything else 1.0.
  A tutor is held (-3) when its best find is below 3.
* **CCA deferral.** `_cca_owns_tutor_target` is true when CCA-001 has a best line whose in-library missing piece this tutor can find
  (`tutor_can_find`, from `roles.py`). Then the `target` hook of every single-card tutor, Survival (search step), Natural Order, Chord of
  Calling, Nature's Rhythm and Crop Rotation returns nothing and CCA's `cedh_target` picks. With no CCA state (`s.cedh is None`) or no
  reachable plan piece our staple priorities rank the choices. `PileTutor` and `Entomb` do not defer: CCA's `cedh_target` does not model
  piles or graveyard targets (roles.py marks Intuition `pile3` and Gifts `pile4`).
* **Top-of-library memory.** Vampiric, Imperial Seal, Mystical, Worldly and Enlightened record their pick with `note_top_known`
  (common.py); another top tutor then scores -6 and fetch-land advisers hold their crack (`top_card_pending`).
* **Life floor (`life_budget`).** Base floor from a parameter, raised to `visible_power + 3` (cap 25) and +3 more when Orcish Bowmasters
  is visible. All life cards below use it, so a visible attacker or Bowmasters makes every one more conservative.
* **Opposing copies.** `threat` hooks (Rhystic, Remora, Esper Sentinel, Mastermind, Necropotence, Ad Nauseam on the stack, Citadel,
  The One Ring, Griselbrand) grade by public facts only; Agent F turns their `restricts` into advice on our choices.

## Rhystic Study / Mystic Remora / Esper Sentinel (`TaxDrawEngine`)

Why: a card per opposing spell unless the payer spends mana; cEDH tables cast constantly, so deployed early these out-draw everything.
When: cast on turns 1-3 (+7 early, +3 late, +0.5 per opponent holding cards, -2 with none); Remora only through our turn 4
(`scs_remora_last_turn`) and held after; any cast that would steal mana from a ready line is -6. Accept our own draw prompt, except
at or below `scs_bowmasters_life_floor` (8) with Bowmasters out. Opposing Study/Sentinel tax: pay when the mana is otherwise unused
(+2 when their card would matter), decline when the mana has a better use or a ready line needs it. Remora upkeep: pay while
expected draws (spell rate 0.7 x hand pressure x (1 - pay-back)) x 2.5 mana per card exceed the mana's best use; stop above
`scs_remora_max_upkeep` (4) or when a line needs the mana. Threat: powerful, `restricts` cast (+ noncreature for Remora/Sentinel).
Disrupted by: the payer paying, Bowmasters, artifact/enchantment removal.

Verified: `Sets/r/RhysticStudy.java` asks the controller `"Draw a card (Rhystic Study)"` and the opponent `"Pay {1}?"`;
`Sets/m/MysticRemora.java` the same with `"Pay {4}?"`; the Remora upkeep is `CumulativeUpkeepAbility.java`: `"Pay " + total cost + "?"`
(for example `Pay {1}{1}{1}?`); `Sets/e/EsperSentinel.java` asks `"Pay {N}?"` with N the Sentinel's power. The adviser reads the amount from the
braces and falls back to the card's `tax` parameter.
Tests: `test_rhystic_study_is_cast_early_and_less_so_late`, `test_rhystic_accepts_our_draw_but_not_under_bowmasters_at_low_life`,
`test_opposing_rhystic_tax_paid_with_idle_mana_declined_when_needed`, `test_remora_cast_early_not_late_and_upkeep_cap`,
`test_esper_sentinel_deployed_early_and_flagged_when_opposing`, `test_esper_sentinel_is_worth_less_when_no_opponent_holds_cards`.

## Faerie Mastermind

Flash 2-drop that draws when an opponent draws their second card each turn. Best at an opponent's end step (+7) or in response to
their tutor (+6); in our main phase only ~1 (hold for the end step). Its {3}{U} "each player draws" ability is -6 with two or more
opponents (feeds the table) and ~0.5 against one. Mulligan +0.4. Threat when opposing: powerful, `restricts` extra_draw and search
(we should not draw a second card on their watch).
Tests: `test_faerie_mastermind_flashes_in_at_their_end_step`, `test_faerie_mastermind_activation_feeds_the_table`.

## Necropotence (`LifeForCards`)

Why: the strongest life-for-cards engine; each 1 life is a card, delivered at OUR next end step. Cast on turns 1-3 (9 early, 7
later, -1 with Bowmasters) when life exceeds the floor by 3 (`scs_necro_life_floor`=10). Activation, in our own main phase only (-7
otherwise: nothing arrives before our end step): -30 (reservation band) when life minus `scs_life_per_card` would be below the floor;
else the card count is sized from room in the hand: `scs_desired_hand_size` (7) minus the hand left after our planned plays, minus
cards already pending from earlier activations (this turn's library-size delta, or face-down exile), capped by what next turn's mana
can use (+3 more while digging for a missing piece). No room: -7. Threat when opposing: powerful.

Verified: `Sets/n/Necropotence.java`: ability text `"Pay 1 life: Exile the top card of your library face down. Put that card into your hand at the beginning of
your next end step"` (the adviser matches `exile the top card` / `pay 1 life`); the delayed trigger is
`AtTheBeginOfNextEndStepDelayedTriggeredAbility(..., TargetController.YOU)`, confirming "our end step". Corrected understanding of
the pending-card signal: the bridge's exile entries (`mage-bench/Mage.Client.Bridge/.../BridgeGameStateBuilder.java` lines 156-172) carry only id, name and rules,
and `face_down` appears only on battlefield permanents (line 125), so the face-down exile test in `_necro_pending` rarely fires on a real
game; the library-size delta (memory keyed to the turn) is the working signal. Left in place, harmless.
Tests: `test_necropotence_pays_in_main_phase_with_room`, `test_necropotence_never_below_life_floor_and_raised_by_aggressive_board`,
`test_necropotence_not_with_a_full_hand_or_on_their_turn`, `test_necropotence_cast_early_but_not_at_low_life`,
`test_necropotence_activation_at_the_exact_life_floor` (11 pays, 10 does not), `test_necropotence_floor_rises_with_bowmasters`,
`test_decide_necropotence_pays_in_main_and_stops_at_the_floor`.

## Ad Nauseam

Why: draw the deck for a win; the risk is the life total. Cast (`scs_ad_nauseam_cast_life`=25 minimum) with spare mana and protection
(+2 when a win is close or a counterspell/protection card is in hand; -3 with fewer than 2 spare mana; -3 into untapped interaction
without protection); -8 when a CCA line is already ready (execute it instead). Each reveal prompt: STOP (reservation band, +26..30)
when a win line is assembled in hand (CCA line ready, any deck combination complete, or Thassa's Oracle with a library no larger than
devotion); when life is at or below the floor (`scs_ad_nauseam_life_floor`=8, raised by `life_budget`); when any library card could
kill us (kill risk above `scs_ad_nauseam_kill_risk`=0); when the library is nearly empty without Oracle; or when the hand reaches 14.
Otherwise continue (+8). Our stop outranks CCA's. Threat when opposing: imminent while on the stack.

Verified: `Sets/a/AdNauseam.java` prompt `"Reveal the top card of your library and put that card into your hand? You lose life equal to its mana value."`
(adviser matches `reveal` / `lose life`). The Java also breaks the loop after one reveal for a computer-controlled player
(`controller.isComputer()`): our seat is not an AI player in the bridge, so the repeat prompt is expected; if a run shows only one prompt per cast, that is why.
Tests: `test_ad_nauseam_continues_at_high_life_and_stops_at_low_life`, `test_ad_nauseam_stops_when_the_win_is_in_hand_and_overrides_cca`,
`test_ad_nauseam_stops_when_the_next_reveal_could_kill`, `test_ad_nauseam_cast_needs_life`, `test_ad_nauseam_at_the_life_floor_and_one_above_it`,
`test_ad_nauseam_floor_rises_with_visible_damage`, `test_decide_ad_nauseam_stops_at_the_life_floor_and_keeps_going_above_it`.

## Bolas's Citadel

Cast with life to fuel it (`scs_citadel_life_floor`=12; needs floor + 8). The finishing ability ("{T}, sacrifice ten nonland permanents:
each opponent loses 10 life") is scored only when we control ten nonland permanents and every living opponent is at 10 or less
(victory band 30); otherwise -10. The `modify` hook prices each play of the top card of our library: -12 when its mana value in life
would drop us below the floor, else +2 (+1 for MV 2 or less).

Corrected: the first version looked for `zone` / `from_zone` keys on the choice. The bridge has no such key: a card playable from the library is
listed as an ordinary `activate` choice (`mage-bench/.../BridgePublishedQueryBuilder.java` lines 364-399, "not in hand and not on the stack" means activate),
so `modify` never fired. It now recognises a library play by its id being none of ours (hand, battlefield, graveyard, exile, command
zone); the explicit `zone` key is still honoured. Verified wording: `Sets/b/BolassCitadel.java`: the cost is a `PayLifeCost` (an additional cost swapped
in through `setCastSourceIdWithAlternateMana`), so no yes/no life prompt exists; the `ask` hook for "pay life" is dormant and kept only as a safety net.
Limitation: advice for the top card itself (for example a Demonic Tutor on top) is carried by this modifier, not by that card's own `cast` hook.
Tests: `test_bolas_citadel_sacrifice_only_when_it_wins`, `test_citadel_cast_needs_life_to_fuel_it`,
`test_citadel_prices_a_library_play_by_life_and_leaves_hand_choices_alone`.

## The One Ring

Protection from everything until our next turn. Cast when an imminent or remove_now threat is visible (9.5, "survive"); otherwise 5.5 as a late engine, 1.0
under `scs_ring_cast_life` (14). The burden draw is refused when life minus 2 per counter (including the new one) would fall below
`scs_ring_life_floor` (12), when the library is near empty, or with Bowmasters at low life; otherwise 5.5 minus 0.4 per counter.
Threat when opposing: useful (its controller is untouchable this turn).
Verified: `Sets/t/TheOneRing.java` ability `"{T}: Put a burden counter on The One Ring, then draw a card for each burden counter"` and the upkeep life loss per counter.
Tests: `test_one_ring_burden_stops_at_the_life_floor`, `test_the_one_ring_cast_for_protection_when_threatened_not_at_low_life`.

## Griselbrand

Mostly a reanimation target (see Entomb). "Pay 7 life: draw seven" is -30 when life minus 7 is at or below the floor (`scs_griselbrand_life_floor`=7), -20
with a library of 8 or fewer, -12 with Bowmasters visible, -4 with 4 or more cards in hand; else 8 (5 with 3 or more cards). Opposing: imminent
while the controller has more than 7 life, else powerful.
Tests: `test_griselbrand_draws_seven_only_with_life_to_spare`, `test_opposing_griselbrand_is_imminent`.

## Borne Upon a Wind

Flash enabler. 20 (10 if they can interact) at their end step when it lets a ready win line execute with the mana left; 5 to flash a held line piece
in response to their spell; 3 as a plain end-step cantrip; -1 in our main phase (the flash is wasted). Mulligan +0.2.
Tests: `test_borne_upon_a_wind_wasted_in_main_phase`.

## Single-card tutors (`TutorAdviser`)

One class, per-card parameters: cost, `finds`, `dest` (hand, top, exile_cast), `speed`, `life`, `random_discard`. Cast score is the best candidate's
value times a timing multiplier; a win to hand at 0.85+ is the combo band (24). Top tutors: instant ones x1.15 at their end step or our upkeep,
x1.0 when a cantrip other than the tutor itself is in hand (it draws the card now), x0.15 in our main phase (hold, -2.5), x0.5 elsewhere; sorcery ones x0.85
in our main phase only. A second top tutor while a card is already on top: -6. Life cost (Vampiric, Imperial Seal: 2): refused at
`life - cost <= life_budget(scs_tutor_life_floor=5)`.

Corrected: `DRAW_SPELLS` listed Mystical Tutor, which made `draw_spell_in_hand` treat the tutor being cast as its own cantrip, so Mystical scored 9
in our main phase instead of holding. Mystical Tutor does not draw (`Sets/m/MysticalTutor.java` is `SearchLibraryPutOnLibraryEffect`); it is removed from the set and
`draw_spell_in_hand` also ignores the card being cast.

Verified wording (all `SearchLibraryPutOnLibraryEffect`): Demonic Tutor (`d/DemonicTutor.java`, to hand), Vampiric Tutor and Imperial Seal (`v/VampiricTutor.java`,
`i/ImperialSeal.java`: "put that card on top of it. You lose 2 life", Imperial Seal is a sorcery), Mystical (`instant or sorcery card`), Enlightened (`artifact or enchantment
card`, a creature is NOT legal), Worldly (`StaticFilters.FILTER_CARD_CREATURE`), Gamble (`g/Gamble.java`: search, put in hand, `DiscardControllerEffect(1, true)` is a RANDOM
discard, then shuffle). Search prompts are `TargetImpl.getMessage`: `"Select a card"` / `"Select up to one <name>"`, which `search_allows` already handles;
`_finds_ok` applies the type restriction from the catalogue because the engine lists the whole library.
Tests: `test_demonic_tutor_with_oracle_in_hand_is_a_winning_cast_and_cca_owns_the_pick`, `test_demonic_tutor_is_held_when_the_library_holds_nothing_worth_finding`,
`test_cca_ownership_branches`, `test_tutor_target_hook_is_silent_when_cca_owns_the_pick` (8 tutors),
`test_tutor_ranks_staple_priorities_when_there_is_no_cedh_state` (8 tutors, illegal types clamp to the -12 floor), `test_decide_vampiric_tutor_passes_in_our_main_and_casts_at_their_end_step`,
`test_decide_vampiric_tutor_refuses_at_low_life_even_at_their_end_step`, `test_vampiric_waits_for_their_end_step_and_imperial_seal_is_sorcery_speed`,
`test_vampiric_not_at_low_life`, `test_imperial_seal_not_at_low_life_but_fine_with_room`,
`test_mystical_tutor_waits_for_their_end_step_and_does_not_count_itself_as_a_cantrip`, `test_mystical_tutor_only_finds_instants_and_sorceries`,
`test_enlightened_tutor_uses_staple_priorities_when_cca_cannot_help`, `test_enlightened_tutor_end_step_cast_but_not_in_main`,
`test_worldly_tutor_end_step_cast_and_creature_only_target`, `test_gamble_avoided_with_key_cards_in_hand_ok_with_spare_lands`.

### Gamble
Score is the find's value x (1 - risk), risk = key cards (the find, line pieces, protection, castable spells, the last two lands) over hand size; refused above
`scs_gamble_risk` (0.4). Only worth it with spare lands or uncastable filler to discard.

### Beseech the Mirror
Exile-and-cast tutor: a bargained cast plays a card of mana value 4 or less free; otherwise the card goes to hand. Candidates above MV 4 are discounted x0.7
(they will be put in hand, not cast). Prompts: the bargain prompt answers yes only with a legal expendable permanent (a token, or a nonland, non-mana, non-piece artifact
or enchantment) and a cheap find worth 6 or more; the sacrifice prompt prefers a token (6) over an artifact (2), mana sources 0.5-3, never a line piece (-12); the free-cast prompt is always yes.
Corrected: the bargain filter is "an artifact, enchantment, or token". The adviser counted any spare nonland permanent, including a plain creature, so it said yes to a
bargain it could not pay; it now requires an artifact or enchantment type.
Verified: `Core/abilities/keyword/BargainAbility.java` prompt `"Bargain? (To Bargain, sacrifice an artifact, enchantment, or token)"`; sacrifice prompt is `TargetSacrifice`'s hint
`"to sacrifice"`; `Sets/b/BeseechTheMirror.java` search-exile-shuffle, then `CardUtil.castSpellWithAttributesForFree` whose prompt is `"Cast spell without paying its mana cost (<card>)?"`
(`Core/util/CardUtil.java`, adviser matches `without paying` + `cast`).
Tests: `test_beseech_bargains_with_a_spare_token_for_a_cheap_winning_card`, `test_beseech_does_not_bargain_without_a_legal_expendable_permanent`,
`test_beseech_sacrifice_prefers_a_token_and_never_a_combination_piece`, `test_beseech_free_cast_prompt_is_accepted_and_cast_scores_with_a_target`.

## Wishclaw Talisman

Three wish counters; each use hands the Talisman to an opponent (`Sets/w/WishclawTalisman.java`, activate only on our turn). Cast is 0.5 (2 with a win close);
activation is combo band 24 only when a fetched card wins this turn, otherwise -20 (reservation). The "who gets it" prompt prefers the opponent with the weakest mana and hand.
Tests: `test_wishclaw_only_when_it_wins`.

## Intuition and Gifts Ungiven (`PileTutor`)

We pick the cards; the opponent chooses what we get (Intuition: one of three goes to hand, the rest to the graveyard; Gifts: they put two of four in the graveyard). Judge by the worst case:
Intuition = the lowest of the best three, Gifts = the average of the lowest two of the best four. A chained tutor (castable with the mana left) counts at 0.85 of the best piece;
reanimation targets count at 0.6 of their value when we can reanimate (they are fine in either pile). Cast score `1 + 0.9 x worst case` (max 11), x1.0 at their end step or our
main phase, x0.8 in other phases; held (-3) when the worst case is under 4. The pick prompt ranks every offered card by that value.
Verified: `Sets/i/Intuition.java` searches `new TargetCardInLibrary(3, new FilterCard())` and `Sets/g/GiftsUngiven.java` four cards with different names, both with a "target opponent"
(`TargetOpponent`); the opponent's choice is a `PILE`/`choose` prompt on THEIR seat, not ours, so there is no adviser hook for it here.
Tests: `test_pile_guarantee_is_the_worst_case`, `test_gifts_pile_prompt_prefers_pieces_and_chained_tutors`, `test_intuition_cast_when_every_pile_card_serves_and_held_when_it_does_not`,
`test_intuition_is_less_urgent_in_our_other_phases`, `test_gifts_ungiven_cast_with_a_strong_pile_and_held_with_a_weak_one`.

## Entomb

Put the best reanimation target (Griselbrand 10, Archon of Cruelty 9, Atraxa 8.5 ...) in the graveyard only with a way to use it: 9.5 with a reanimation spell in hand (cast and
reanimate this turn), 4 with one still in the library (end of turn), otherwise -3. The target prompt scores reanimation targets (+1 with the spell in hand), flashback cards 5,
other creatures 2-3.6, the rest 0.5.
Verified: `Sets/e/Entomb.java` is `SearchLibraryPutInGraveyardEffect`, prompt `"Select a card"`.
Tests: `test_entomb_needs_a_reanimation_plan_and_picks_griselbrand`.

## Survival of the Fittest

Engine: "{G}, discard a creature card: search for a creature card" (`Sets/s/SurvivalOfTheFittest.java`: a `DiscardTargetCost(TargetCardInHand(creature))` plus
`SearchLibraryPutInHandEffect`). Cast early (6, 4 late, -3 with fewer than 6 creatures left in the library). Activation needs spare fodder (a creature not needed by a line)
and a find worth 5 or more (5 + 0.2 x value); not when the mana is needed by a ready line. The discard prompt (recognised because every choice is one of our hand
cards) keeps pieces (-12), discards a reanimation target when we hold a reanimation spell (8), else the cheapest creature (5 minus 0.3 x MV); the search prompt defers to CCA or ranks creatures only.
Tests: `test_survival_discards_a_spare_creature_but_not_with_nothing_to_discard`,
`test_survival_cast_early_and_discard_prompt_keeps_combination_pieces`, `test_survival_discards_a_fatty_when_we_can_reanimate`.

## Natural Order, Chord of Calling, Nature's Rhythm (`CreatureCheat`)

Natural Order: needs a green creature to sacrifice (-8 without), then the best green creature (`creature_value`: win or piece first, then bombs by table
Sylvan Primordial 10, Craterhoof 9.5, ...; Craterhoof 5.5 with fewer than 3 creatures). The sacrifice prompt (message contains "sacrifice") prefers tapped (4) or token (5) creatures,
never a line piece or Gaea's Cradle. Chord (X GGG, convoke, instant) and Nature's Rhythm (X GG, sorcery): the largest affordable X is `mana + untapped creatures (Chord) - coloured pips`;
no creature worth 5 within X: -4 hold; instant speed x1.15 at their end step, x0.5 in our main phase. The X prompt answers exactly the best creature's mana value (never
overpays), capped by the legal maximum. The search prompt rejects creatures above the announced X (`x_announced`).
Verified: `Core/abilities/costs/VariableCostImpl.java` X prompt `"Announce the value for {X} (<action text>)"` (adviser matches `{x}`; the `(source: ...)` suffix lets `CompetitivePlayer`
record X for the search that follows); `Sets/c/ChordOfCalling.java` uses `SearchLibraryWithLessCMCPutInPlayEffect` (`mana value X or less`, filter `FILTER_CARD_CREATURE`);
`Sets/n/NaturesRhythm.java` also has Harmonize `{X}{G}{G}{G}{G}` (not modelled; a harmonize cast arrives as a separate choice and would be priced as the normal cast);
`Sets/n/NaturalOrder.java` `SacrificeTargetCost(green creature)` and a `green creature card` search.
Tests: `test_natural_order_needs_green_creature_and_fetches_the_best_green_creature`, `test_natural_order_sacrifice_prompt_spares_line_pieces`,
`test_chord_of_calling_at_their_end_step_and_not_with_too_little_mana`, `test_chord_x_prompt_is_the_exact_mana_value_and_capped_by_available_mana`,
`test_chord_search_respects_the_announced_x`, `test_natures_rhythm_x_prompt_and_cast_need_a_worthwhile_creature_within_x`,
`test_survival_natural_order_chord_and_crop_rotation_defer_to_cca_too`.

## Crop Rotation

Instant land swap. Cast for Gaea's Cradle with three or more creatures (8), or to fix a colour our hand lacks (4.5); otherwise held (-4) as protection for Cradle. The target prompt ranks Cradle by
creature count (12, 7, 1), a missing colour 8, Ancient Tomb 4, a plain land 1.5. The sacrifice prompt never picks Cradle and keeps the only source of a needed colour
(`LAND_KEEP`). Verified: `Sets/c/CropRotation.java` sacrifices via `SacrificeTargetCost(StaticFilters.FILTER_LAND)` (prompt text contains "sacrifice") and puts a `FilterLandCard` onto the battlefield.
Tests: `test_crop_rotation_never_sacrifices_the_cradle`, `test_crop_rotation_cast_for_cradle_with_creatures_and_held_otherwise`.

## Open items

* Opponent choice prompts for Intuition/Gifts (their seat) have no adviser.
* Necropotence's face-down pending count relies on the library-size delta (see above).
* A top-of-library card offered by Bolas's Citadel shows as `activate`; per-card `cast` hooks do not see it (the modifier prices it by life only).
