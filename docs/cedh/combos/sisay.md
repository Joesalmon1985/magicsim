# Sisay: independent combo audit (21 Dec)

> Position proofs, missed-win lines and proposed scenarios (they name real hands and libraries) are in `sisay-SPOILERS.md`. Do not read that file if you are going to play this deck.

Written from the pinned list and the card source first; pilot code was opened only after `sisay.json` was on disk. Nothing here was run in the
engine: lines are proved by card text, engine source and a mana ledger (`prove.py`).

## 1. What wins

1. **Emiel + Derevi + any mana source that gives 4 or more** is the main engine, and the same pair is the finisher: blink Derevi, untap Mount Doom,
   ping again. Six mana a point; blockers and combat are irrelevant; it works at instant speed on any turn.
2. **Your point holds: once Sisay nets mana of every colour she wins**, provided Mount Doom is in the library or in play. Her ability has no tap, so it repeats at once.
   From an otherwise empty board, Ragavan and Gran-Gran raise her power enough for Derevi, then Emiel, then Doom.
   Net mana of one colour is enough only with coloured sources Derevi can untap, or with Agatha's Soul Cauldron (creature abilities only).
3. **Gleaming Splendor is a second finisher that needs no Doom**: {2}{W} makes two opponents draw, until they are decked. With Kinnan and
   Smothering Tithe it also pays for itself. Splendor is not legendary, so Sisay cannot fetch it.

## 2. Gaps against the pilot, most frequent first

Share of random 20-card hands that hold the pieces (each real tutor stands for one missing piece; mana and speed ignored):

```
sisay   84.7%  one of Emiel, Derevi, Selvala, Cradle in hand, Sisay fetching the rest
sisay   75.3%  a haste enabler in hand (any is also a Sisay fetch)
sisay   49.7%  Gleaming Splendor
sisay   49.6%  Agatha's Soul Cauldron
sisay   49.4%  Relic of Legends
sisay   20.6%  Emiel + Derevi + Selvala, Cradle or Bloom (each may be a Sisay fetch: none counted)
sisay   20.3%  Deathrite Shaman
sisay   18.0%  Gleaming Splendor + Smothering Tithe (Kinnan fetched)
```

| # | gap | where | effect |
|---|---|---|---|
| 1 | Sisay's search is taken before Selvala is used. The simulation fetches Doom as soon as WUBRG is payable and checks only that a blink is still affordable by its own (wrong) forecast of what is left | `csi/sisay_convert.py:778-791`, `:461-491` | decision 744: the search left only W |
| 2 | Agatha's Soul Cauldron is not in the kill's payment model: a real {G} is required for Selvala, real WUBRG for Sisay. Other modules already model it (`csi/payment.py:22`, `csi/sisay_dev.py:361`) | `csi/sisay_convert.py:43-44`, `:466-491`, `:524-527` | 747 |
| 3 | Deathrite Shaman's mana is counted nowhere. It is excluded because it uses the stack, which is right for paying a cost but wrong for starting a loop | `csi/resources.py:318`; `competitive/mana.py:121`; `competitive/sisay.py:84` | 747 and 788: it was the {G} that started the win |
| 4 | Mount Doom's own {B} or {R} is ignored | `csi/sisay_convert.py:337-338` | 788, a second way to start under the Cauldron |
| 5 | The kill runs in main phases only, though every part is instant speed; the draw-step spell that spent the loop's mana was therefore never weighed against a win | `csi/sisay_convert.py:980-981`, `csi/sisay_loops.py:748` | 777: win available in the draw step |
| 6 | No outlet but Mount Doom. If Doom is discarded or exiled the loop is abandoned, even with Splendor in play; Tataru Taru (a card per {3} blink) is not used to find one | `csi/sisay_convert.py:743-747`; `csi/knowledge.py:115`, `:119`; `competitive/roles.py:129`, `:133` | winning boards read "no outlet" |
| 7 | Kinnan + Smothering Tithe + Gleaming Splendor is unknown; both enchantments are only draw or Treasure engines | `csi/knowledge.py:112`, `:115`; absent from `data/cedh/lines.toml` | a win by itself, missed |
| 8 | Ioreth + Marvin + Relic of Legends (any third legend, even summoning sick) is an unbounded engine; the pilot models the untaps as finite and only as a way to build Derevi + Emiel | `csi/modules.py:241-248`; `csi/sisay_loops.py:20-21`, `:71` (pool cap 24) | engine undervalued |
| 9 | Emiel + a haste source + Selvala or Bloom Tender without Derevi is a loop in its own right; it is "documented" for Tyvar only | `data/cedh/lines.toml` (`selvala_tyvar_emiel`); `csi/sisay_loops.py:36` (goal needs Derevi and Emiel) | Samut and Shang-Chi versions not listed |
| 10 | Sisay does not fetch power-raising legends during the loop, though each new colour can add one to Selvala | `csi/sisay_convert.py:44-45` | slower kill, never a lost one |

**Status, 21 Dec (evening): the shared committed win executor plays all of this** (`commander_lab/agents/csi/win_loops.py`; boards in
`scenarios/sisay-win/`, `scenarios/sisay/` and the sp boards, won in XMage). Gaps 1 to 5 and 7 to 10 are closed. Gap 6: Splendor is an outlet; Tataru Taru as a
way of drawing to one is not modelled (Sisay finds Doom while it is in the library). S-F3 (three Ioreth holders) is not modelled either and claims nothing.

## 4. Does the engine let any mana pay Selvala's {G} under the Cauldron?

**From the source, yes: any mana pays. The limit is in the list of playable actions, not in payment.** **Confirmed in a running
engine (21 Dec 2026, engine tests of patch 0016): with the Cauldron one {W} pays Selvala's {G} and the pool holds her mana; without the Cauldron the same activation
fails. With an untapped Plains and an empty pool Emiel's {3} was not listed before patch 0016 and is listed since. The rules were never wrong, only the list.**

The two lists of obstacles below describe the engine before patches 0016 (listing, payment) and 0017 (floating mana at priority) and are kept as the reason for them.
A creature ability under the Cauldron takes the first colour in the order B, U, G, R, W, C of the *oldest* mana in the pool, whatever colour the payer names; the executor
keeps its pool in that order (`commander_lab/agents/csi/win_loops.py`).

Payment, all under `upstream/mage-bench/Mage/src/main/java/mage/`:
- `ManaCostImpl.assignColored` calls `ManaPool.pay` for green, which asks `ContinuousEffects.asThoughMana` (615-644). The Cauldron's effect applies to abilities of creatures you control,
  and `ManaPoolItem.getFirstAvailable` (194) returns a colour that is really there. So W pays {G}.

Listing:
- `PlayerImpl.getManaAvailable` (3599) sends a mana ability that costs mana to `ManaOptions.addManaWithCost`, which tests the cost by literal colour (`ManaOptions.java:213`) and never asks the Cauldron.
  With only W, Selvala's six mana is left out of the total.
- `PlayerImpl.canPlay` (about 3796 and 3881) does respect the Cauldron, but compares against that short total: 1 mana against Emiel's {3}. So Emiel is not listed.
- Selvala herself is always listed (`ActivatedAbilityImpl.canActivate` does not check a mana cost). The **bridge** then hides her, because all her abilities make mana:
  `Mage.Client.Bridge/src/main/java/mage/client/bridge/processor/BridgePublishedQueryBuilder.java:372-376` and `BridgePassPriorityFlow.java:306-313`.

So at 747, without Deathrite, a human could click Selvala and pay with W; the pilot cannot. There are two further bridge obstacles in `BridgeDecisionFlowService.java`:
- `getPoolManaChoices` (1491-1508) offers only green for a {G} prompt, finds none and cancels. An explicit `mana_plan` pool entry `WHITE` gets through (1589-1595).
- Automatic tapping skips an ability with a coloured symbol in its cost (1655-1660).

What it would take: publish Selvala (and other mana abilities that cost mana) at priority, and accept any pool colour when the Cauldron covers the source; or fix `ManaOptions.java:213`.
At 744, 747 and 788 neither is needed.

**Smallest engine test** (Java, `Mage.Tests`). Player A: Agatha's Soul Cauldron, Selvala, Emiel the Blessed, Derevi, one Plains; nothing sick.
1. Assert that Emiel's {3} is **not** in the playable list with the Plains untapped. This shows the listing limit.
2. Tap the Plains, then activate Selvala's {G}, {T}. Assert the activation succeeds, W is gone and the pool holds 4 (Emiel's power). This shows payment.
3. Assert that Emiel's ability **is** now listed.
4. Control: the same board without the Cauldron; step 2 must fail.

Scenario sp02 is the same question through the bridge.

## 6. Not settled

- Settled: the Cauldron payment (section 4).
- Proven in XMage (21 Dec): S-F4, decking three opponents with Splendor (board sp09), and S-E5, Kinnan + Smothering Tithe + Splendor (sp06).
- **Unproven:** S-F3, Mount Doom with three Ioreth holders. It rests on card text and source only; no pilot claims it as a win.
- Measured: about 13 bridge interactions a blink. A kill at 40 life takes about 1,000 to 1,700 decisions, at 90 life about 5,300: the training pods stop a turn at 6,000
  interactions, so a slow engine against a very high life total may not finish in one turn. The executor therefore looks for legends that make each blink worth more.

## 7. Catalogue

### Engines

- **S-E1 Emiel blinks Derevi, Derevi untaps a mana source**. Needs: `abil:Emiel the Blessed; inplay_or_castable:Derevi, Empyrial Tactician; num:cycle>0`. Cost each use: {3}. Start: {3} with the source untapped. One turn of the loop: {3}: blink Derevi; its enter trigger untaps the source; tap the source. Timing: instant. Stopped by: no_creature_abilities. Source must give 4 or more: Cradle with 4 creatures, Bloom Tender with 4 colours, Selvala with power 5 ({G} back in), Mana Vault with Kinnan (4), Mana Vault or 3-mana source plus Relic tapping Derevi. No haste needed for Derevi or Emiel; the source, if a creature, must not be summoning sick. The two may already be producing INF_C yet untap any coloured source, so colour is never the limit.
- **S-E2 Emiel blinks a mana creature with haste**. Needs: `abil:Emiel the Blessed; fact:HASTE_ABIL; num:cycle>0`. Cost each use: {3}. Timing: instant. Stopped by: no_creature_abilities. Selvala needs power 5 (Kinnan: 4, which Emiel itself supplies). Bloom Tender needs 4 colours (Kinnan: 3).
- **S-E3 Emiel blinks Ioreth with haste**. Needs: `abil:Emiel the Blessed; fact:HASTE_ABIL; inplay_or_castable:Ioreth of the Healing House; num:cycle>0`. Cost each use: {3}. Timing: instant. Stopped by: no_creature_abilities. Mode 2 untaps two legendary creatures, for example Selvala and a legendary that taps through Rite.
- **S-E4 Two holders of Ioreth's untap plus a third legendary that makes mana**. Needs: `holders_ready:Ioreth of the Healing House>=2; num:cycle>0`. Start: 0. One turn of the loop: Ioreth {T}: untap Marvin and X; tap X; Marvin {T} (Ioreth's ability): untap Ioreth and X; tap X; repeat. Timing: instant. Stopped by: no_creature_abilities, no_artifact_abilities. Holders: Ioreth, Marvin while Ioreth is in play, or a creature with a +1/+1 counter with Ioreth exiled by Cauldron. Both must be legendary and able to {T}. X: Selvala (power - 1), Shang-Chi (2 for creature abilities), or ANY legendary with Relic (even summoning sick) or Rite/Vitality. Sisay herself can be X.
- **S-E5 Kinnan + Smothering Tithe + Gleaming Splendor**. Needs: `bf:Kinnan, Bonder Prodigy; inplay_or_castable:Smothering Tithe; inplay_or_castable:Gleaming Splendor`. Cost each use: {2}{W}. Timing: instant. Stopped by: no_artifact_abilities. Also draws the opponents' libraries out: a win by itself. Opponents can stop it only with mana to pay {2} per draw, or interaction.
- **S-E6 Emiel + Derevi + Magda + Relic + Kinnan**. Needs: `abil:Emiel the Blessed; inplay_or_castable:Derevi, Empyrial Tactician; bf:Magda, Brazen Outlaw; bf:Relic of Legends; bf:Kinnan, Bonder Prodigy`. Cost each use: {3}. Timing: instant. Stopped by: no_artifact_abilities, no_creature_abilities. Untapped Magda each cycle. Five Treasures also tutor any artifact into play.

### Colour converters

- **S-C1 Agatha's Soul Cauldron pays creature abilities with any mana**. Needs: `bf:Agatha's Soul Cauldron; fact:INF_C`. Timing: instant. Static, works while tapped. Covers Sisay, Emiel, Selvala's {G} and Kinnan. Does NOT cover Mount Doom, Splendor, spells or Emiel's {G/W} trigger payment.
- **S-C2 Emiel + Derevi untapping coloured sources**. Needs: `abil:Emiel the Blessed; inplay_or_castable:Derevi, Empyrial Tactician; fact:INF_C or fact:INF_ABIL or fact:INF_G; num:own_colour_sources>=5`. Timing: instant. Stopped by: no_creature_abilities. Each colour needs its own source, or one source of any colour. City of Brass and Confluence cost life each time; prefer Bloom Tender, Birds or duals.

### Haste

- **S-H1 Haste for abilities**. Needs: `bf:Samut, Hazoret's Champion or bf:Shang-Chi, Master of Kung Fu or bf:Tyvar, Jubilant Brawler`. Timing: instant. Samut gives real haste; Shang-Chi and Tyvar let creature abilities be used as though hasty. Samut and Shang-Chi are legendary mana value 2, Tyvar 3: all are Sisay targets.

### Draw outlets

- **S-D1 Emiel blinks Tataru Taru**. Needs: `abil:Emiel the Blessed; inplay_or_castable:Tataru Taru; fact:INF_C or fact:INF_ANY or fact:INF_ABIL`. Cost each use: {3}. Timing: instant. Stopped by: draw_punished, no_creature_abilities. One card per {3}; Tataru is a legendary mana value 2, so Sisay finds it.
- **S-D2 Emiel blinks the strictly largest creature under Selvala**. Needs: `abil:Emiel the Blessed; bf:Selvala, Heart of the Wilds; num:largest_is_blinkable>0; fact:INF_C or fact:INF_ANY or fact:INF_ABIL`. Cost each use: {3}. Timing: instant. Stopped by: draw_punished, no_creature_abilities. Power must exceed every other creature on the table, opponents' included (Sisay usually qualifies, being larger than Emiel).

### Tutors

- **S-T0 Sisay's ability, repeated**. Needs: `bf:Sisay, Weatherlight Captain; fact:INF_ANY or fact:INF_ABIL`. Cost each use: {W}{U}{B}{R}{G}. Timing: instant. Stopped by: search_stolen, no_creature_abilities. No tap: works the turn Sisay arrives. Power is 2 plus colours among other own legendaries. From nothing: Ragavan (R) and Gran-Gran (U) make 4, then Derevi (3) makes 6, then Emiel (4). Mount Doom, Cradle and Mox Amber are mana value 0. Relic, Rite, Splendor and Tithe are not legendary.
- **S-T1 Kinnan's dig**. Needs: `bf:Kinnan, Bonder Prodigy; fact:INF_ANY`. Cost each use: {5}{G}{U}. Timing: instant. 
- **S-T2 Chord of Calling**. Needs: `hand:Chord of Calling`. Cost each use: {X}{G}{G}{G}. Timing: instant. Stopped by: search_stolen. 
- **S-T3 Green Sun's Zenith**. Needs: `hand:Green Sun's Zenith`. Cost each use: {X}{G}. Timing: sorcery. Stopped by: search_stolen. Finds Derevi, Selvala, Bloom Tender, Shang-Chi, Kinnan, Enduring Vitality.
- **S-T4 Demonic Tutor**. Needs: `hand:Demonic Tutor`. Cost each use: {1}{B}. Timing: sorcery. Stopped by: search_stolen. 
- **S-T5 Eladamri's Call**. Needs: `hand:Eladamri's Call`. Cost each use: {G}{W}. Timing: instant. Stopped by: search_stolen. 
- **S-T6 Vampiric / Worldly / Enlightened Tutor**. Needs: `hand:Vampiric Tutor or hand:Worldly Tutor or hand:Enlightened Tutor`. Timing: instant. Stopped by: search_stolen. Library top: needs a draw this turn (Tataru, Selvala, Gran-Gran, Splendor) to count.

### Finishers

- **S-F1 Mount Doom untapped by blinking Derevi**. Needs: `abil:Emiel the Blessed; inplay_or_castable:Derevi, Empyrial Tactician; bf:Mount Doom; fact:INF_ANY`. Cost each use: {3}{1}{B}{R}. Timing: instant. Stopped by: no_creature_abilities. Each cycle: Doom {1}{B}{R},{T}: 1 damage to each opponent; Emiel {3}: blink Derevi, untap Doom. Six mana a point, at least two of it B and R. Repeat the highest opposing life total. Damage, not combat: blockers are irrelevant; works on any turn at instant speed; no summoning sickness (land; Emiel and Derevi do not tap).
- **S-F2 Mount Doom untapped by Ioreth**. Needs: `fact:HASTE_ABIL; abil:Emiel the Blessed; inplay_or_castable:Ioreth of the Healing House; bf:Mount Doom; fact:INF_ANY`. Cost each use: {3}{1}{B}{R}. Timing: instant. Stopped by: no_creature_abilities. Emiel blinks Ioreth (haste needed), Ioreth untaps Doom.
- **S-F3 Mount Doom with three Ioreth holders**. Needs: `holders_ready:Ioreth of the Healing House>=3; bf:Mount Doom; fact:INF_ANY`. Cost each use: {1}{B}{R}. Timing: instant. Two holders keep each other and the third untapped with mode 2; the third untaps Doom with mode 1. With only two holders the loop cannot spare a tap for Doom: see SN-3.
- **S-F4 Gleaming Splendor decks the table**. Needs: `inplay_or_castable:Gleaming Splendor; fact:INF_ANY or fact:INF_W`. Cost each use: {2}{W}. Timing: instant. Two target opponents draw, repeated; three libraries of about 90 need about 140 activations; spread the targets so at most one card falls to you. No Mount Doom, no untapper, no attack. Splendor is not legendary: draw or tutor for it (Demonic, Enlightened, or S-D1).

### Near misses

| id | board | looks like | why not |
|---|---|---|---|
| SN-1 | Unbounded mana with Mount Doom but no repeat untap | Doom kills | One damage a turn. Needs Emiel + Derevi, Emiel + Ioreth + haste, or three Ioreth holders. With Sisay in play the missing pieces are always fetchable. |
| SN-2 | Emiel + Derevi with a source giving 3 or less | untaps for value | Net 0 or less: Cradle with 3 creatures, Selvala with power 4, Sol Ring. Relic tapping Derevi or Kinnan can tip it. |
| SN-3 | Ioreth + Marvin + Mount Doom | untap Doom for ever | Untapping Doom costs one holder's tap and leaves the other to restore the pair: Ioreth (Doom), Marvin (Ioreth+X), Ioreth (Marvin+X), Marvin... at most one untapped holder survives each step and spending it on Doom ends the chain. |
| SN-4 | Emiel blinks Selvala without a haste source | reset Selvala | She returns summoning sick; {T} is not available. Use Derevi to untap her instead. |
| SN-5 | Shang-Chi mana for Mount Doom | unbounded mana | Restricted to abilities of creature sources. Pays Sisay and Emiel, not Doom, not spells. Convert by untapping real sources with Derevi. |
| SN-6 | Cauldron makes any mana pay any cost | colour is solved | Only abilities of creatures. Doom's {B}{R} and Emiel's {G/W} trigger still need the colours. |
| SN-7 | Selvala looks to give X | X more mana | She costs {G}: net X-1, and the first use needs a {G} (any mana under Cauldron). |
| SN-8 | Sisay with four of five colours | tutor | {W}{U}{B}{R}{G} exactly, unless Cauldron is in play. |
| SN-9 | Derevi's {1}{G}{W}{U} ability from the 99 | recast loop | Works only from the command zone; Sisay is the commander here. Marvin or Cauldron copying it gains nothing. |
| SN-10 | Ioreth copied by Mockingbird | second Ioreth | The copy keeps the legendary type and the name: legend rule. |
| SN-11 | Bloom Tender as the third creature of Ioreth + Marvin | mana each step | Mode 2 targets legendary creatures only; Bloom Tender is not one. Relic or Rite with any legendary works. |
| SN-12 | Two-mode mix up: Ioreth with only one other legendary | untap two | 'Two other target legendary creatures' needs two targets. |
| SN-13 | Cauldron with creature cards still in graveyards | copied abilities | Its exile ability is {T}: one card a turn (or one per untap), and the bearer needs a +1/+1 counter; Emiel's {G/W} trigger or Cauldron itself gives one. |
| SN-14 | Selvala, Ioreth, Marvin just put in by Sisay | engine complete | All three need {T}: they are summoning sick unless Samut, Shang-Chi or Tyvar is out. Emiel, Derevi and Doom are not affected. |

### Every card by operation

- **consumer:coloured_mana** (4): Gleaming Splendor, Kinnan, Bonder Prodigy, Mount Doom, Sisay, Weatherlight Captain
- **consumer:colourless_mana** (2): Agatha's Soul Cauldron, Emiel the Blessed
- **hate** (3): Deafening Silence, Lavinia, Azorius Renegade, Spider-Woman, Stunning Savior
- **protection** (13): An Offer You Can't Refuse, Deflecting Swat, Ertai Resurrected, Fierce Guardianship, Flusterstorm, Force of Will, Mental Misstep, Mindbreak Trap, Pact of Negation, Redirect Lightning, Silence, Swan Song, Teferi, Time Raveler
- **provider:ability_copy** (2): Agatha's Soul Cauldron, Marvin, Murderous Mimic
- **provider:blink** (1): Emiel the Blessed
- **provider:board_presence** (2): Deadpool, Trading Card, Sisay, Weatherlight Captain
- **provider:clear_blockers** (10): Abrupt Decay, Boseiju, Who Endures, Colossal Skyturtle, Cyclonic Rift, Dismember, Ertai Resurrected, Legolas's Quick Reflexes, Mount Doom, Otawara, Soaring City, Touch the Spirit Realm
- **provider:colour_conversion** (1): Agatha's Soul Cauldron
- **provider:coloured_mana** (42): Avacyn's Pilgrim, Bayou, Birds of Paradise, Bloom Tender, Boseiju, Who Endures, Chrome Mox, City of Brass, Command Tower, Cryptolith Rite, Deathrite Shaman, Elvish Spirit Guide, Enduring Vitality, Exotic Orchard, Forbidden Orchard, Gaea's Cradle, Gemstone Caverns, Ignoble Hierarch, Kinnan, Bonder Prodigy, Loki's Scepter, Lotho, Corrupt Shirriff, Lotus Petal, Magda, Brazen Outlaw, Mana Confluence, Mount Doom, Mox Amber, Mox Diamond, Noble Hierarch, Otawara, Soaring City, Plateau, Relic of Legends, Savannah, Selvala, Heart of the Wilds, Shang-Chi, Master of Kung Fu, Smothering Tithe, Starting Town, Taiga, Tarnished Citadel, The Cabbage Merchant, Tropical Island, Tundra, Underground Sea, Volcanic Island
- **provider:colourless_mana** (4): Mana Vault, Sol Ring, Starting Town, Tarnished Citadel
- **provider:copy** (2): Deadpool, Trading Card, Mockingbird
- **provider:draw** (9): Esper Sentinel, Gleaming Splendor, Gran-Gran, Mystic Remora, Rhystic Study, Selvala, Heart of the Wilds, Tataru Taru, Teferi, Time Raveler, Teferi, Who Slows the Sunset
- **provider:haste** (4): Loki's Scepter, Samut, Hazoret's Champion, Shang-Chi, Master of Kung Fu, Tyvar, Jubilant Brawler
- **provider:lethal** (3): Deathrite Shaman, Gleaming Splendor, Mount Doom
- **provider:power** (1): Deadpool, Trading Card
- **provider:spell_recursion** (2): Colossal Skyturtle, Tyvar, Jubilant Brawler
- **provider:tokens** (8): Gleaming Splendor, Lotho, Corrupt Shirriff, Magda, Brazen Outlaw, Ragavan, Nimble Pilferer, Smothering Tithe, Tataru Taru, The Cabbage Merchant, The Queen of Dale
- **provider:tutor** (18): Chord of Calling, Demonic Tutor, Eladamri's Call, Enlightened Tutor, Flooded Strand, Green Sun's Zenith, Kinnan, Bonder Prodigy, Magda, Brazen Outlaw, Marsh Flats, Misty Rainforest, Polluted Delta, Scalding Tarn, Sisay, Weatherlight Captain, Vampiric Tutor, Verdant Catacombs, Windswept Heath, Wooded Foothills, Worldly Tutor
- **provider:untap** (5): Derevi, Empyrial Tactician, Emiel the Blessed, Ioreth of the Healing House, Legolas's Quick Reflexes, Teferi, Who Slows the Sunset
