# Blue Farm: winning lines and line-enabling engines (LEL-001, step 1)

From the pinned list `decks/benchmark/cedh-pod-v1/bluefarm.txt` (Kraum, Ludevic's Opus + Tymna the Weaver; 98 others),
17 Dec 2026. Each line gives its cards, the exact steps, mana and colours, timing, what substitutes, and what XMage
needs. **Status** says whether CSI-001 can find and play it today:

- **supported**: in the win search (`commander_lab/agents/csi/model.py`) and executed by the turn plan;
- **partly**: executed by an older layer (the reference loop executor or a staple adviser) but not in the win search,
  or found but with a known execution gap;
- **needs agent fix**: XMage allows it, the pilot cannot find or play it;
- **not a line here**: no win against three inert seats, or not possible in XMage, with the reason.

The scenario ids (`scenarios/bluefarm/<id>.toml`) and their results are in `line-coverage.md`. Level numbers are the
brief's: 1 everything ready, 2 exact mana, 3 a piece tutorable, 4 two turns, 5 temporary mana, 6 a piece in the
graveyard, 7 recover after a failed first attempt.

Notation: {U} blue, {B} black, {R} red, {W} white, {C} colourless. "Trigger" is Thassa's Oracle's enter trigger:
"look at the top X cards (X = devotion to blue); if X is at least the number of cards in your library, you win."

## A. Thassa's Oracle lines (the deck's main win)

### A1. Oracle + Demonic Consultation, protected order. Status: supported

| Step | Action | Mana | Timing |
|---|---|---|---|
| 1 | Cast Thassa's Oracle | {U}{U} | sorcery speed (or with flash: Borne Upon a Wind, Valley Floodcaller) |
| 2 | Oracle resolves; trigger goes on the stack | - | - |
| 3 | In response, cast Demonic Consultation naming a card not in the library (a commander) | {B} | instant |
| 4 | Consultation exiles the whole library; trigger resolves with 0 cards: win | - | - |

Total {U}{U}{B}. If Consultation is countered the trigger resolves harmlessly and the library is intact. XMage: fine
(won on own turn 1 in bench `s0b`).

### A2. Consultation first, then Oracle. Status: supported (with a small modelled risk)

Cast Consultation ({B}) naming a card not in the library; the library is exiled; cast Oracle ({U}{U}); the trigger
wins. Against no interaction it is as safe as A1, and it is the only order when the mana arrives in that order (for
example a {B} floating from Dark Ritual before the {U}{U} lands are found, held-out g46). Both halves must be on the
same turn only in that the library must be gone when the trigger resolves. The model counts a 3% risk (a counter on Oracle would leave us with no library), so A1 is preferred when both orders fit.

### A3. Oracle + Tainted Pact. Status: supported

As A1 with Tainted Pact ({1}{B}) in response: "exile the top card until you choose to put one into your hand or
exile a card with the same name as one exiled this way". The deck is singleton, so declining every card exiles the
library. Total {U}{U}{1}{B}. Pact first, then Oracle, works too (A2's risk). When Oracle is known on top (Vampiric
Tutor, Imperial Seal), Pact takes it to hand at once.

### A4. Oracle via Flash Photography. Status: supported

Flash Photography ({2}{U}{U}; flash if it targets our own permanent; flashback {4}{U}{U}) creates a token copy of
Thassa's Oracle on the battlefield: a new enter trigger. Once the library is exiled (A2/A3's first half, or Oracle
resolved earlier without a win), the copy's trigger wins. Oracle is not legendary, so both stay. Copying our own
Tymna is useless (legend rule).

### Tutors for the missing Oracle piece (any of A1-A3)

| Tutor | Cost | Finds | Notes |
|---|---|---|---|
| Demonic Tutor | {1}{B} | any card to hand | |
| Vampiric Tutor | {B}, 2 life | any card to top | draw it the same turn: Borne Upon a Wind, Tymna's combat draw, Tataru Taru; else next turn |
| Imperial Seal | {B}, 2 life | any card to top | as Vampiric; sorcery |
| Diabolic Intent | {1}{B} + sacrifice a creature | any card to hand | needs a creature (Tymna, Kraum, Ranger-Captain, a Fish, an Orc Army token) |
| Gamble | {R} | any card to hand, then discard a random card | the random discard may hit the find (1 in hand size); with Breach in play the discarded card is escapable |
| Beseech the Mirror | {1}{B}{B}{B} | any card to hand; bargained, cast it free if mana value 4 or less | see B5 |
| Enlightened Tutor | {W} | artifact or enchantment to top | finds Breach, LED, Necropotence, Grinding Station, Mana Vault; not Oracle or Consultation |
| Ranger-Captain of Eos | {1}{W}{W} | creature with mana value 1 or less to hand | not Oracle (mana value 2): Simian Spirit Guide, Esper Sentinel; no line piece |
| Intuition | {2}{U} | three cards; the opponent chooses one for our hand, the rest to the graveyard | see B6 |
| Gifts Ungiven | {3}{U} | four different cards; the opponent bins two, we get two | see B6 |

## B. Underworld Breach lines

Underworld Breach ({1}{R}): "Each nonland card in your graveyard has escape. The escape cost is equal to the card's
mana cost plus exile three other cards from your graveyard. At the beginning of the end step, sacrifice Underworld
Breach." Every Breach line needs fuel: other cards in the graveyard, never the line's own pieces.

### B1. Breach + Lion's Eye Diamond + Brain Freeze, milling ourselves into an escaped Oracle. Status: supported (win search counts the loop; reference loop executor plays it in our main phase)

1. Cast Breach ({1}{R}). Cast LED ({0}).
2. Holding Brain Freeze in hand (or with it in the graveyard), crack LED (sacrifice, discard hand: {U}{U}{U}, "activate
   only as an instant": XMage needs engine patch 0010 to offer it at priority).
3. Escape Brain Freeze ({1}{U}, exile 3) targeting **ourselves**: mill 3 × storm count.
4. Escape LED ({0}, exile 3); crack it again for three mana; repeat, storm grows each cast.
5. When the library is empty: escape Thassa's Oracle ({U}{U}, exile 3) (or cast it from hand if kept): devotion 2
   or more against 0 cards wins. Alternatively mill the three opponents (they lose at their draw: slower; not used).

Mana: the first {1}{R} for Breach plus whatever the first Brain Freeze needs beyond LED. Fuel: 6+ other cards at the
start. The LED colour must be the colour of the next spell (blue for Freeze and Oracle). Never exile Oracle,
Consultation, Pact, LED or Brain Freeze as fuel.

### B2. Breach + Lotus Petal + Brain Freeze. Status: partly (Petal escape in the model; not in the reference loop executor's scripts)

As B1 with Lotus Petal ({0}, escape {0} + exile 3) giving one mana per escape instead of three. Needs more fuel per
Freeze ({1}{U} = two Petal escapes = six cards exiled), so it works only with a large graveyard or a high storm
count. Rarely complete.

### B3. Breach + LED + Wheel of Fortune (draw the deck, then win). Status: partly (the Wheel loop runs in the
executor, 27bf7b4; not in the win search)

1. Cast Breach; cast LED; crack LED for {R}{R}{R} (discarding the hand, Wheel in hand or graveyard).
2. Escape Wheel of Fortune ({2}{R}, exile 3): everyone discards and draws seven.
3. Escape LED, crack for {R}{R}{R} again (discarding the new seven), escape Wheel... each Wheel puts seven more cards
   in our graveyard (fuel) and draws seven.
4. Stop when the hand holds a finish (Oracle + Consultation and mana, or Brain Freeze for B1) and play it.

Each cycle draws seven: three cycles see most of the library. Opponents draw too (goldfish: harmless; in a pod
it refills them). XMage: legal. The executor must take red, not blue, for the Wheel.

### B4. Breach + Grinding Station + a 0-cost artifact. Status: needs agent fix (not in the model; Grinding Station has no modelled effect)

Grinding Station ({2}): "{T}, Sacrifice an artifact: target player mills three. Whenever an artifact enters, you may
untap Grinding Station."

1. Station and Breach on the battlefield, a 0-cost artifact available: Lotus Petal, LED, Chrome Mox, Mox Opal, Mox
   Diamond only with a land to discard each time (otherwise it goes to the graveyard without entering).
2. Cast the artifact (enters: untap Station). Tap Station, sacrifice the artifact: mill 3 (ourselves).
3. Escape the artifact ({0}, exile 3 of the milled cards), it enters (untap Station), sacrifice: mill 3; repeat.
4. Net: each cycle mills 3 and exiles 3, graveyard +1. Library empties; escape or cast Oracle: win.

Mana: none beyond Station {2} and Breach {1}{R}. A turn-4 win in held-out g27. Status: Station is valued as nothing
and the loop has no executor.

### B5. Breach as an escape engine. Status: supported for tutors, Oracle and its partners, LED, Brain Freeze, rituals, Petal

Escape a tutor (Demonic Tutor {1}{B}, Gamble {R}, Imperial Seal {B}, Vampiric {B}) or a missing piece (Oracle, Consultation,
Pact) from the graveyard, paying its cost and exiling three others. Breach is sacrificed at the end step, so it is
one turn. Escape fuel never includes combo pieces (model: fuel excludes Oracle, Consultation, Pact, LED, Freeze).

### B6. Mnemonic Betrayal. Status: not a line here

{1}{U}{B}: "Exile all opponents' graveyards. You may cast those cards this turn...". Inert opponents' graveyards hold
only discarded cards from cleanup; there is no line in a goldfish. In a pod it can steal a win piece.

## C. Tutor and free-cast lines

### C1. Beseech the Mirror, bargained. Status: supported

Beseech ({1}{B}{B}{B}, bargain: sacrifice an artifact, enchantment or token as it is cast): search for a card; if
bargained, cast it free if its mana value is 4 or less. Free-casts Oracle (then the Consultation in response needs
{B}), Consultation or Pact (Beseech is a sorcery, so not in answer to the trigger: Consultation or Pact first, the
library gone, then Oracle cast normally), or Necropotence. Bargain fodder: Lotus Petal, LED, Chrome Mox, Mox Diamond, Mox
Opal, Sol Ring, Mana Vault (even tapped), Arcane Signet, Fellwar Stone, a Treasure, a Fish or Orc token, Smothering
Tithe. Mana: {1}{B}{B}{B} is the hard part (Dark Ritual, Cabal Ritual, Rain of Filth, Petal).

### C2. Tutor to the top, then draw it the same turn. Status: partly

Vampiric Tutor or Imperial Seal puts the card on top; then Borne Upon a Wind ({1}{U}: flash this turn, draw a card),
Tataru Taru ({1}{W}: draws a card when it enters) or Tymna's draw ("at the beginning of each of your postcombat main
phases, you may pay X life, X = opponents dealt combat damage this turn; draw X") brings it to hand. The model draws from the known top (Borne). Tymna's same-turn draw is not in the win
search (counted only for next turn).

### C3. Gifts Ungiven / Intuition piles as Breach packages. Status: supported (proved against every split; 17 Dec)

The opponent who splits the pile is treated as adversarial (research note 1): the planner proves a pile against every
split it can choose (`planner.search_win` with `model.pile_splits`), and the plan ends at the pile; the next decision
plays the split that was chosen.
- Intuition ({2}{U}, instant): three cards, one to our hand, two binned. Package: Underworld Breach, Lion's Eye
  Diamond and Sevinne's Reclamation (with Brain Freeze and the Oracle reachable). Any card to hand leaves the loop:
  Breach is cast; or Reclamation returns the binned Breach; or LED in hand and Reclamation (flashback) for Breach.
- Gifts Ungiven ({3}{U}, instant): up to four cards, two binned, the rest to hand. Package: Breach, LED, Brain Freeze
  and Reclamation. The "LED and Brain Freeze to hand" split needs Reclamation's flashback ({4}{W}) for the binned
  Breach: about nine mana with Gifts itself (bench pkg-l3-gifts4; seven lands are not enough).
- With Breach already in play: Gifts for LED and Brain Freeze only, both binned, both escape (bench
  pkg-l3-gifts2-breach).
- With the Oracle in hand and Consultation and Pact in the library, a pile holding both partners wins on any split.

## D. Engines that set up a win

### D1. Necropotence. Status: partly (a dig in the model; Necropotence's payments by the staple layer; no setup plan)

{B}{B}{B}: "Skip your draw step. Whenever you discard a card, exile that card from your graveyard. Pay 1 life: Exile
the top card of your library face down. Put that card into your hand at the beginning of your next end step."
- BBB: Dark Ritual ({B} → {B}{B}{B}), Cabal Ritual, Rain of Filth (sacrificing lands for {B}), Lotus Petal, Chrome Mox
  imprinting a black card, Beseech's free cast (C1). Mana Vault and Sol Ring are colourless: no help with BBB.
- Sized by the end-step window (research note 6, 17 Dec): with Borne Upon a Wind or Valley Floodcaller castable at
  our end step, pay up to a hand of 25; without, at most 10 cards and a hand of 15. Necropotence exiles every
  discarded card: LED's crack and Wheel's discard lose the hand (the model exiles it).
- Joe (16 Dec): pay to a hand of about 15–20 while life stays at 10 or more. The cards arrive at our end step and
  cleanup discards to 7 (exiled by Necropotence). So the pilot should pay for enough to find the win, act at the end
  step with instants and flash (Borne Upon a Wind, Valley Floodcaller, Gifts, Intuition, Vampiric), or keep the best 7.
- Never activate with a tutored card on top that the line needs this turn (held-out g56 exiled the tutored
  Consultation).

### D2. Ad Nauseam. Status: supported in the model as a dig; casting window and stopping rule to check

{3}{B}{B}, instant: reveal the top card, put it in hand, lose life equal to its mana value; repeat as long as you
like. Joe: keep revealing above 10 life; below 10 only if a win is in hand or close, floor 3; stop once the win is
assembled. Window: the last opponent's end step with mana floating, so the cards are ours before our untap and
cleanup does not bin them; in a pinch our main phase with mana left. Mana: five, two black (rituals, Mana Vault,
Petal, Chrome Mox, Sol Ring).

### D3. Wheel of Fortune as a refill. Status: supported (as a dig)

{2}{R}, sorcery: each player discards their hand and draws seven. Cast when the hand is dead or spent; with Breach see
B3.

### D4. Final Fortune. Status: only with a proved extra-turn win (17 Dec)

{R}{R}, instant: an extra turn, and we lose at its end. CSI vetoes it (L3) unless the planner proves a win in the
extra turn from the cards already held (its draw is not counted): `specialist._extra_turn_win`. Research note 6 pairs
it with Necropotence (pay big, then the extra turn with all the cards); the cast is allowed once the proof holds.
lel-dev40h g36: the staple cast it with {U}{U} and no {B} for Consultation, and lost.

### D5. Rhystic Study, Mystic Remora, Esper Sentinel, Faerie Mastermind, Kraum's draw. Status: idle against inert seats

They trigger on opponents' spells, which inert seats never cast (rules unchanged; valued from the observed opponents,
review section 2). Tataru Taru draws one card as it enters.

### D6. Smothering Tithe. Status: supported (17 Dec)

A Treasure per opponent draw unless they pay {2}. Inert seats answer every ask "no", so they never pay: three
Treasures a round from their draw steps and twenty-one per Wheel of Fortune (research note 5). The model counts the
rate CSI has observed since Tithe entered (Treasures gained per opponent card drawn, seat-visible; 0.5 before three
draws), so in pods it follows what opponents actually do.

### D7. Sevinne's Reclamation. Status: supported (17 Dec)

{2}{W} sorcery, flashback {4}{W}: return target permanent card of mana value 3 or less from our graveyard to the
battlefield. Thassa's Oracle returned enters with its trigger, answered by Consultation or Tainted Pact (research
note 3; bench reclaim-l1-oracle, reclaim-l2-flashback). Breach returned starts the loop (C3). The Oracle reaches the
graveyard by a pile, LED's discard, Gamble or a mill.

## E. Mana enablers (they make the lines castable sooner)

| Card | What it gives | Model | Note |
|---|---|---|---|
| Dark Ritual | {B} → {B}{B}{B} | ritual | only inside the step that spends it |
| Cabal Ritual | {1}{B} → {B}{B}{B}, threshold {B}{B}{B}{B}{B} | ritual_cabal | threshold: 7 cards in our graveyard |
| Rite of Flame | {R} → {R}{R} (+1 per Rite in graveyards) | ritual | |
| Culling the Weak | {B} + sacrifice a creature → {B}{B}{B}{B} | ritual_culling | needs a creature |
| Rain of Filth | {B}: lands gain "sacrifice: add {B}" this turn | rain_of_filth | the bridge cannot name a sacrifice: bug 3 |
| Simian Spirit Guide | exile from hand: {R} | payment only | XMage never lists it as a choice; the mana plan names it |
| Lotus Petal | sacrifice: one mana of any colour | petal | |
| Chrome Mox | imprint a nonland, nonartifact card: its colours | mox_chrome | the imprint should be a card the line does not need |
| Mox Diamond | discard a land: any colour | mox_diamond | |
| Mox Opal | metalcraft (3 artifacts): any colour | mox_opal | |
| Mana Vault | {C}{C}{C}, does not untap | rock | the burst should pay the big spell, not a 1-mana tutor |
| Sol Ring, Arcane Signet, Fellwar Stone | {C}{C}; any commander colour; a colour an opponent's land could make | rock | Fellwar makes only what opponents' lands make (inert seats play none early: nothing) |
| City of Traitors | {C}{C}; sacrificed when we play another land | land | play no land after it this turn |
| Ancient Tomb | {C}{C}, 2 damage | land | |
| Gemstone Caverns | in the opening hand and not first: start on the battlefield with a luck counter, exiling a card; {C}, or any colour with the counter | land | XMage's prompt wording: bug 5 |
| Cavern of Souls | {C}, or the named creature type's colour for that type's creature spells | land | name Human for Tymna |
| LED | crack: three of one colour, discard the hand | led | |

## F. Known bug scenarios (review section 8, and the 16 Dec pod games)

| # | Bug | Scenario |
|---|---|---|
| 1 | any-colour mana pick returns nothing (Tymna cast fails) | `bug-tymna-colour` |
| 2 | Cavern of Souls named Wizard, not Human; counted as any colour | `bug-cavern-human` |
| 3 | Rain of Filth's sacrifice mana cannot be paid | `bug-rain-of-filth`, `rain-l2-necro-one-sac`; the mana plan names each sacrifice ability (fixed) |
| 4 | Kraum (5) chosen with 4 sources | `bug-kraum-afford` |
| 5 | Gemstone Caverns exile prompt read backwards | replay of held-out g76's prompt in `tests/test_csi_bench.py` (the scenario start cannot reach the opening-hand case) (fixed) |
| 6 | illegal tutor targets in dependency notes (Enlightened for Consultation; Ranger-Captain for Oracle) | replays of held-out g56 and g66 in `tests/test_csi_bench.py`; `tutor_can_find` (fixed) |
| 7 | cleanup discard keeps dead cards over the next turn's colours | replay of held-out g36's cleanup in `tests/test_csi_bench.py` (fixed: colour tie-break) |
| 8 | Valley Floodcaller trigger over our own Consultation | replay of csi-clean5 g46 in `tests/test_csi.py` (`test_our_consultation_on_the_stack_exiles_the_library_when_it_resolves`) |
| 9 | Chain of Vapor copy sacrificing a needed land (pod game 1) | replay test `tests/test_csi_pod.py` (needs an opponent seat that acts: not a goldfish scenario) |
| 10 | temporarily exiled commander moved to the command zone (pod game 1) | replay test `tests/test_csi_pod.py`; scenarios `oc-l7-consult-exiled`, `bf-l7-oracle-exiled` |
| 11 | accepting "draw the game because of infinite looping?" while winning (pod game 2) | replay test `tests/test_csi_pod.py` |
| 12 | not countering a visible combo to keep a combo piece (pod game 2) | replay test `tests/test_csi_pod.py` (needs an opponent seat that acts) |
