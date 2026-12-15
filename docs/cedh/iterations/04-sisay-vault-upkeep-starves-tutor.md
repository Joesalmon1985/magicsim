# Iteration 04 - Sisay goldfish: won by plain combat on her 12th turn while paying Mana Vault's upkeep killed her tutor

Game: `runs/iter-04-goldfish-sisay/20261215-073153-g01-25eb/` (Sisay vs three inert seats). Read only analysis.
Sources: `decisions/seat2.jsonl` (391 rows), `privileged/game_events.jsonl`, `events.jsonl`, `summary.md`.
"Turn N" below is Sisay's own turn count (the `turn` field of her decision rows). The log's game turn is 4 per round, minus dead seats: Sisay's 12th turn is "TURN 40".

## 1. How she won, and the plan

- Won by creature combat damage only. No Mount Doom, no combo, no Deadpool, no life-total tricks. Zero rows with rationale `sisay_engine`.
- Kill order: Kinnan (Sisay turns 7-10, from 40 to dead), BlueFarm (turn 11 onward), RogThras last. Final attack row 387, turn 12: 10 attackers into RogThras, "lethal".
- Plan field: `marvin_ioreth` selected from row 73 (turn 4) to the end. Stage went dormant (row 73) then ready (row 153 on); `derevi_emiel_vault` sat at "develop" from turn 8 and never moved. Neither line was executed.
- Life: 40, then 38 (Vampiric Tutor, row 102), 37 (Mana Vault damage, row 151), 36 (Marsh Flats, row 339). No pain-land or Confluence payments at all. Life was not an issue. Deadpool was never cast or drawn.
- Sequence: T1 Caverns (exiled Selvala), Hierarch, Savannah. T2 Gran-Gran, Samut. T3 Noble Hierarch, Sisay (row 46). T4 Spider-Woman, Demonic Tutor for Marvin. T5 Marvin, Vampiric Tutor for Ioreth. T6 Mana Vault, Ioreth. T7 Birds, Sisay's only activation, Derevi onto the battlefield. T8-T12 topdecks (Mox Diamond, Lavinia, Kinnan, a land, Teferi) and attacks.

## 2. Sisay's tutor: what she fetched

- Only ONE activation in the whole game: row 153 (turn 7), prompt "Select a legendary permanent card with mana value less than 5" at row 159. Her ability puts the card onto the battlefield. She chose Derevi, Empyrial Tactician (rationale "combination piece; raises Sisay to 6").
- Ranking check: the activation row (153) names Tyvar, Jubilant Brawler as `sisay_pick` ("power 5") but the actual pick at row 159 came from `_tutor_target` and was Derevi. The two rankers disagree; the target prompt wins. Derevi was a defensible pick (Line A piece, green/white/blue, took her to power 6).
- Better: with Ioreth + Marvin already on the battlefield and Samut giving haste, the third legendary creature with a tap-for-mana ability finishes Combination B at once. Selvala was the obvious one but she was gone (section 4, mistake 2). I did not check whether Shang-Chi (mana value 2, library) has a usable tap mana ability in XMage; if it does, it was the best fetch. Unsure.
- Her power after Derevi was 6, enough to fetch Emiel (mana value 4), Gaea's Cradle and Mount Doom (both 0) on later turns. She never did.

## 3. First round a combo plausibly won

- Combination A pieces on board: Derevi from turn 7. Emiel, Bloom Tender, Selvala (exiled) never. No Gaea's Cradle or Mount Doom either. `SisayEngineSpecialist` needs Derevi AND Emiel (`sisay.py:70-72`) so it never fired.
- Combination B: Marvin from turn 5, Ioreth from turn 6 (castable and untapping from turn 7; Samut gives haste). Both abilities were listed as playable at rows 206-207 and later. The agent has no code for B (`docs/cedh/cards/sisay.md:114`). Real win in this list: yes, per `docs/cedh/sisay-design-check.md:65-72`, but only with a third legendary creature that taps for mana. None was on board, so nothing could be executed.
- What B needs in code: (a) a line executor that taps Ioreth targeting Marvin + X, then Marvin targeting Ioreth + X, tapping X for mana in between (X must be a legendary creature with a mana ability, enough colours, and haste if new); (b) a finish: infinite mana into Mount Doom pings ({1}{B}{R}, 1 each) or into Sisay's activation chain; (c) the tutor ranking must prefer the missing X.
- Earliest plausible Combination A win: turn 8-9. At turn 8 she had Derevi, power 6, about 11 mana. Fetch Emiel (turn 8) plus Cradle (she had 8-9 creatures, Cradle taps for 8-9 mana), then Mount Doom, then the blink loop. That is two to three activations, so a kill around turn 9, versus actual turn 12. This assumes she could pay five-colour costs, which mistake 1 prevented.

## 4. Biggest mistakes, ranked

### 1. Paying {4} for Mana Vault at upkeep, every turn from turn 8 (starved Sisay's tutor)

- Rows 203 (T8), 247 (T9), 291 (T10), 335 (T11), 382 (T12): message "Pay {4} to untap Mana Vault?", decision `yes`, rationale "cedh_ask: untap Mana Vault only with mana to spare".
- Rows 203, 291, 335: Vault was tapped. Paying 4 (mostly coloured sources) to get back 3 colourless is a net loss of 1, and it uses up the colours.
- Rows 247 and 382: the observation shows Vault was already UNTAPPED. She paid 4 mana for nothing.
- Effect: Sisay's {W}{U}{B}{R}{G} was a listed play at every one of those upkeeps (rows 202, 246, 290, 334, 381) and was passed ("priority: pass priority unless something beats this"). By the main phase it was never listed again (rows 206-207 only offer Ioreth/Marvin) even though the plan field still said mana 5-11 (colourless Vault mana inflates that). On turn 7, when she did not pay, she activated at row 153. My reading, not proven line by line: the colour shortfall caused the missing activations. Result: zero tutoring on turns 8-12 with an Emiel/Cradle/Doom path open.
- Rule: `commander_lab/agents/competitive/specialists.py:861-863` (`ok = st.mana.total >= 6`). It ignores whether Vault is tapped, ignores colours, and ignores that the cost is the Vault's whole output.
- Fix: answer `no` unless Vault is tapped AND (total mana - 4) still leaves the colours of the best planned play (never when the tutor or a combo needs five colours), and never when Vault is untapped. Better: tap Vault for mana first, only pay when the net is positive and unneeded colours remain. Also let `sisay_best_fetch` (`sisay.py:199`) run at upkeep before the Vault question, so tutoring comes first.

### 2. Gemstone Caverns exiled Selvala, the best card in her opening hand for lines A and B

- Row 2 (turn 1): "Select a card" (exile a card from hand for Caverns). Choices were Demonic Tutor, Gran-Gran, Ignoble Hierarch, Samut, Savannah, Selvala. Chose Selvala, rationale "targeting: context_dependent: card Selvala".
- Selvala is the third legendary mana creature that Combination B needs, and Line A's alternative source. Gran-Gran was the correct exile (it did nothing all game except loot, which does matter little here).
- Cause: card-target branch in the generalist targeting rules scores a card by `1.0 + v * 0.2` where v favours creatures and mana value (`commander_lab/agents/generalist/specialists.py:738-744`). That is "pick the best card", which is right for fetches and wrong for a cost. No rule recognises "exile a card from your hand" as a cost.
- Fix: in `TargetingSpecialist`, when the message is an exile/discard-from-own-hand cost, invert the scoring (lowest value wins) and add a hard veto for cards in the deck's combination pieces (`roles.py` combo_piece list). Add a cedh_target rule for the Gemstone Caverns prompt.

### 3. Derevi's combat triggers wasted 60+ decisions and a free mana engine

- Rows 160-190 (T7), 214-237 (T8), 258-265, 302-310, 346-355 and so on: each Derevi trigger (one per creature that connects, 7-10 per turn) targeted Gemstone Caverns or Bayou. Then answered "Tap that permanent?" yes / "Untap that permanent?" yes alternately. Net result: Caverns tapped and untapped, zero mana.
- Targeting plan row 170: `harmful_opposing_permanent: Gemstone Caverns (ours) value 1.4`, total -6.4, source `catalogue:Derevi, Empyrial Tactician`. The catalogue classified Derevi's "tap or untap target permanent" as a harmful-to-opponent effect (`commander_lab/catalogue.py:121-125`, applied at `:410`). The generalist then scores every own permanent as -5 minus value (`generalist/specialists.py:748-749`) and picks the least valuable, which is a land it never taps.
- It should have targeted a tapped mana source and tapped it in response, to get one untap per trigger. With Kinnan (turn 10) each tap doubles. That is potentially 8-10 extra coloured mana per combat: enough for one or two Sisay activations or Mount Doom pings after combat. This is the manual version of `derevi_emiel_vault` that `SisayEngineSpecialist` only runs with Emiel.
- Fix: add a `target_intent` override for Derevi (`beneficial_friendly_permanent`) in the catalogue overrides (`catalogue.py:314`). Add a combat-damage Derevi rule: target the best own tapped mana permanent (any-colour sources first), and in response to each trigger tap it. Not obviously risky; no life payment involved.

### Smaller

- Gran-Gran loots discarded Chord of Calling (row 109, turn 5) while keeping Elvish Spirit Guide. Chord could have found Emiel or Selvala at instant speed (library target; Derevi/Emiel/Bloom Tender per `docs/cedh/cards/sisay.md:18`). Sacrifice/discard scoring rated it 2.2 ("least useful"). Low priority.
- Marvin's copy-ability prompts (rows 157, 293 etc.) fine. Pain/fetch payments fine: Vampiric Tutor 2, Vault 1, Marsh Flats 1. No Mount Doom mana ability use.

## 5. Decisions and latency

- 391 decisions for seat 2 (250 competitive, 141 deterministic/forced per `summary.md`).
- Latency: mean 1.16 ms, p95 2.3 ms, max 43.6 ms. Negligible; the 51.6 second game was engine time.
- Invalid decision attempts: 0.

## 6. Suggested next steps (in order)

1. Vault upkeep rule (`specialists.py:861`): never pay when untapped, and never when the colours are needed. Easy and safe.
2. Exile-cost inversion for Gemstone Caverns (`generalist/specialists.py:738`) plus combo-piece veto.
3. Derevi catalogue intent and combat-trigger mana loop; then make `SisayEngineSpecialist` run without Emiel when Derevi has many combat triggers.
4. Combination B executor (Ioreth + Marvin + legendary mana creature), plus a tutor ranking that targets the missing third piece. Check Shang-Chi's mana in XMage first.
