# Goldfish gate g1, RogThras: why 4 of 5 games failed

Run: `runs/gate-g1-rogthras` (5 games, pilot seat in `game.json`: g01 seat 3, g02 seat 2, g03 seat 1, g04 seat 0, g05 seat 3).
A pass needs all three inert opponents dead by own turn 10, so about 120 life has to go. Only a combo or a hasty overrun does that. Plain combat damage does not.
Row numbers are 0-based lines in `decisions/seat<N>.jsonl`. "R" is the `turn` field (round, one pilot turn each).

## Per-game timeline

| Game | Mulligans (final hand) | Line pieces | Mana (plan.mana, R5 / R8 / R10) | What actually happened | Result |
|---|---|---|---|---|---|
| g01 | 3 (4 cards). Rows 0, 1, 3 mulligan a 4-land hand twice | None ever drawn or tutored. Line "dormant" until R10, when Enduring Vitality was cast (row 311); no Squirrel Girl | 7 / 7 / 7 | Formidable Speaker discard-tutor declined (R3 row 78). Mycospawn cast attempts fail with kicker (R5 rows 136-138, R6 171-173). R7 kicked Mycospawn exiled the pilot's own Gaea's Cradle (rows 206-207, events turn 28). Veil of Summer and Cloud of Faeries burned as "card advantage". Mana never grew past 7. | FAIL, opps 35 / 26 / 22 / 28 |
| g02 | 3 (4 cards). Rows 0, 1, 3 | Squirrel Girl only. GSZ X=4 on R8 (rows 219-223) put her on the battlefield; Earthcraft, Vitality, Shang-Chi, Rite never seen | 5 / 7 / 7 | One Squirrel activation per turn (4 mana of 7) R9-R11. 9 to 10 tokens by R11. R10 attack killed BlueFarm only (row 281, 14 attackers). Kinnan 31 and Sisay 28 untouched. Line stays "develop" (needs one more piece) | FAIL, 1 of 3 dead |
| g03 | 3 (4 cards). Rows 0, 1, 3 | Enduring Vitality (Kinnan dig R7). No Squirrel Girl, no Shang-Chi. Finale of Devastation in hand from R6 | 4 / 23 / 35 | **Finale of Devastation was chosen five times (R6 to R10) and the cast failed every time, one mana short** (see mistake 1). Planner said X=21 with 8 hasty attackers (R8), X=28 (R9), X=33 (R10). With nothing blocking, any of those wins on the spot. Spent the rest of the mana on Kinnan digs (9 activations) and Thrasios | FAIL, would have won R8 |
| g04 | 2 (5 cards, kept 0 lands, row 4) | Chord of Calling in hand from R6 (row 101), cast R11 (row 288) | 4 / 4 / 6 | Only 4 land drops in 11 turns. Vibrance evoke cast attempted every turn R6-R10 and fails every time (mistake 4). Mox Diamond cast into the graveyard (R10 row 244). Pia discard-tutor declined (R4 row 56) | FAIL, 31 / 24 / 29 |
| g05 | 2 (5 cards, row 3 keep) | Squirrel Girl by Gamble on R7 (rows 172-175). No Earthcraft, Vitality or Rite. Gaea's Cradle fetched by kicked Mycospawn (R6 row 137) | 4 / 18 / 84 | Cradle plus Squirrel doubling (4 activations in R8, rows 206-215) gave m47 on R9. R9 attack 37 for 42 killed Sisay (row 270). R10 split attack killed the last two (row 311) | PASS on own turn 10, by combat |

Observation across games: the line never completed. Earthcraft, Rite and Vitality were never in hand, because the deck has no enchantment tutor except Pia's discard trigger, which the pilot always declines. g05 won by raw mana (Cradle) and an overrun, not by the line.

## Ranked mistakes (fixable decision errors)

### 1. Finale of Devastation X is one too high, so the lethal cast fails (g03, rows 146-148, 181-183, 218-220, 255-257, 304-306)
- What happened: `plan.mana` counted 6, 7, 23, 30, 35 mana. The pilot announced X = mana - 2 (rows 147, 182, 219, 256, 305), the engine asked for {G}{G}{X} and the last `{1}` could not be paid. The cast is cancelled (server log, seq 656-661 and 969-983 in g03: final PLAY_MANA answered False), the card returns to hand, the pilot moves on and picks Finale again next turn at the same error. Five turns lost, including R8 where the +21/+21 haste overrun is lethal against three inert players.
- Cause: `view.py:196` sets `is_land = ... and raw.get("power") is None`. Dryad Arbor is a land creature with a power, so it is classed as a nonland creature. `mana.build_plan` (`mana.py:236, 312`) then gives it Kinnan's extra mana unit. One phantom mana, in every one of the 5 attempts (Dryad Arbor on battlefield each time).
- Should have: X one lower (or the Arbor counted as a land). X=20 at R8 is still lethal.
- Fix: (a) `generalist/view.py:196`, drop the `and raw.get("power") is None` clause when the catalogue says Land (use `card.types` first). (b) Safety net in `competitive/specialists.py:1062-1065` and `:550`: if a Finale cast for this card was already cancelled this turn, announce X-1; more generally keep a per-turn "failed X" counter so the same X is never retried.

### 2. Mulligan logic throws away 7-card hands: every game started with 4 or 5 cards (g01 0,1,3; g02 0,1,3; g03 0,1,3; g04 1,2; g05 0,1)
- What happened: 4-land hands with interaction (g01 rows 0 and 1, score 3.0 and 0.0 vs thresholds 5.0 and 4.0) and 3-land plus 1 fast-mana hands (g02 row 1, 2.0 vs 4.0) were sent back. After 2 to 3 mulligans the pilot keeps a 4 or 5-card hand, and in g04 a hand with 0 lands (row 4, "keep: 0 lands", score 4.0 vs 1.0 because the threshold collapses by 8 at 5 cards). g04 then made 4 land drops in 11 turns.
- Cause: `competitive/specialists.py:253-300` (`CedhMulliganSpecialist`). A 7-card hand needs score >= 4 (+1 on the free mulligan), and the score only rewards tutors, interaction, engines and 2+ line pieces. Lands themselves add nothing; "pieces of one line" needs 2. The threshold for 5 cards (4 - 8) keeps anything, including 0 lands. Interaction and engines are almost worthless in a goldfish against inert seats.
- Should have: keep any 7 with 2 to 4 lands (or 2 lands plus 2 mana rocks/dorks). Never keep a 0-land hand while mulligans are still possible; at 5 cards still require a land or fast mana.
- Fix: in `evaluate`, add +1.5 per land up to 3, make "no land" a hard mulligan at any size, and lower `cedh_mull_aggression` from 4.0 to about 1.0 (it is an evolvable parameter; check the parameter file too).

### 3. "Discard a card, then search" triggers are always declined (5 of 5 chances: g01 row 78, g03 row 238, g04 row 56, g05 rows 46 and 265)
- What happened: Formidable Speaker (creature tutor) and Pia, Aether Ascetic (enchantment tutor, the only way to reach Earthcraft or Cryptolith Rite) ask "Discard a card and search your library ...?". The answer was "no" every time, with rationale "decline costs that hurt us". Hands held dead cards each time (Force of Will, Swan Song, Mental Misstep, Louisoix's Sacrifice). In g03 R8 the tutor would have fetched a line piece with 23 mana open.
- Cause: `generalist/specialists.py:1213-1214`: the word "discard" is in `no_words`, so any optional discard question is a cost to refuse. The cEDH ask handler (`competitive/specialists.py:~893-960`, `CedhAskSpecialist`) has no override.
- Should have: yes whenever the hand has any card that is not a line piece, and a tutor target exists (Squirrel Girl, Shang-Chi, Vitality, Earthcraft, Rite, Snap, Eternal Witness).
- Fix: add a rule in the cEDH ask handler: message contains "discard a card" and "search your library" and not hand_is_only_pieces -> yes (score 25), and let `_tutor_target` (`specialists.py:814`) choose the card.

### 4. Colour prompts during a cast pick the colour the hand wants, not the colour the pending cost needs (g04 rows 101-106, 136-138, 170-173, 206-209, 247-250; also g03 rows 283-285)
- What happened: Vibrance evoke ({R/G}{R/G}) is attempted every turn R6-R10. Mana-colour prompts (Command Tower, Springleaf Drum, Shang-Chi) were answered "Blue" ("produce the colour our hand needs", Borne Upon a Wind and Snap in hand). The payment fails (server seq 505-513), the spell is cancelled, and 5 to 6 decisions per turn are wasted. Vibrance was never cast (it was finally exiled to Chrome Mox).
- Cause: `generalist/specialists.py:360-367`, colour ranking ignores the spell currently being paid (the prompt text lists it: "Pay {R/G}{R/G} Vibrance").
- Fix: when a PLAY_MANA or colour prompt follows a cast, parse the outstanding cost from the previous message (`ctx.req` / stack top) and rank those colours first.

### 5. Optional kicker is always paid, and with no opposing land the kicker exiles our own land (g01 rows 136-138, 171-173, 200-207; g05 rows 131-134)
- What happened: Sowing Mycospawn asks "Pay Kicker {1}{C}?". Answer yes by default. R5 and R6 in g01: the total cost (6 mana) was not available, the cast cancelled, twice in a row, losing the Mycospawn land ramp for two turns (without kicker it was castable at m4 on R6). At R7 it was affordable and the kicker's "exile target land" had only our own lands to choose: the pilot exiled Gaea's Cradle (row 207), its main mana engine, in g01. g05 row 134 exiled its own Forest.
- Cause: `generalist/specialists.py:1205-1206` pays any kicker; the competitive handler only stops repeated kicker questions (`competitive/specialists.py:956`). Target choice `generalist/specialists.py:748` ("harmful_opposing_permanent") scores own lands -5 - value but a choice is mandatory.
- Fix: a kicker rule: pay only if total mana covers cost + kicker AND (for exile-land kickers) an opponent controls a land. Otherwise decline.

### 6. Lower impact
- Squirrel Girl: only one activation per turn in g02 (m7) is mana limited, but the pilot also cast Delighted Halfling and kept low-value plays ahead of ramp. No decision error, just no mana: lands stuck at 8 in g02 and 4 in g04 because of mistake 2.
- Free-looking cards burned: Mox Diamond cast with no land in hand went to the graveyard (g04 row 244); Veil of Summer cast as "draw" with no trigger (g01 row 101). Fix in `CardAdviser` (`specialists.py:~520`): require a land in hand for Mox Diamond, no Veil without a blue or black opposing spell.
- Thrasios scry: bottom choices (`sacrifice` specialist, e.g. g01 row 318 Windswept Heath, g02 row 189 City of Brass) throw away lands that Thrasios would put onto the battlefield for free. Low impact.
- Chord of Calling held in hand from R6 to R11 in g04 (row 101 to row 288) because the cast needs {X}{G}{G}{G} with X=4 (7 mana); Thrasios activations took the mana at R8-R10 (rows 174, 210, 251). Reserve mana for a tutor that finds a line piece before spending on Thrasios draws.
- Attack code is not the problem: attackers were declared whenever they could attack, and the lethal check worked (g02 row 281, g05 rows 270 and 311). Opponents are inert, so total damage is what is missing.
