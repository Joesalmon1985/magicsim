# Kinnan development planner (tr-r05, branch wip/kinnan-r5)

Code: `commander_lab/agents/csi/kinnan_dev.py` (planner, prompts, guards) and `kinnan.py` (model helpers).
Tests: `tests/test_kinnan_r5.py`, replaying real rows from `tests/fixtures/tr-r05-kinnan.json`.

## Lines

- **Engine.** Kinnan + Basalt Monolith: tap for {C}{C}{C}, Kinnan adds {C}, untap for {3}, so the pool grows by one
  each cycle. Nyxbloom Ancient + Basalt or Grim works the same way. The engine makes colourless only.
- **Outlets.**
  - Thrasios draws to Finale of Devastation.
  - Finale itself: X from the engine and {G}{G} from coloured sources or a filter, giving hasty +X/+X attackers.
  - Stonework Packbeast turns the engine's colourless into colour, so Kinnan's dig ({5}{G}{U}) can repeat and find
    Thrasios.
- **Tutors.**
  - For the monolith: Reshape, Transmute Artifact, Fabricate, Trophy Mage, and Tezzeret the Seeker's -X.
  - For Thrasios: Green Sun's Zenith, Chord of Calling, Nature's Rhythm, Invasion of Ikoria.

## Planner rules

These apply on our main phase with an empty stack. The planner records `kinnan_dev`: line, missing pieces, next
step, turns to engine.

1. Cast Kinnan as soon as the model can pay for it. An engine offer alone is not enough.
2. Find a missing monolith in this order: cast it from hand; use Tezzeret's -X (activation at level 3, then prompts
   for the ability, X and the target); cast an affordable artifact tutor.
3. Find a missing outlet in this order: cast Thrasios; cast an affordable creature tutor.
4. While a step exists, speculative digs are vetoed at level 4 (Prophet of Distortion, Faerie Mastermind, Thrasios
   without the engine, Kinnan's dig). With no step, Kinnan's dig is used while a piece is missing.
   When a land drop is open, the land comes first (untapped lands before tapped ones), and then the step.
5. Every library search takes the nearest missing piece. Finale's search during the loop takes a flyer.
6. Under Deafening Silence, the turn's one noncreature spell belongs to the plan: Finale with the engine live, else
   the monolith, else its tutor. Other noncreature casts get a level-2 veto.
7. Do not untap a tapped monolith with the {G}{G} that Finale in hand needs. `kinnan.check_win` now counts the untap
   against that green.
8. Before Finale, while opponents have untapped blockers, cast the generic bodies in hand (Spellskite, Packbeast)
   from the pool.
9. A no-tap filter ('{2}: Add one mana of any color') is not a model mana source.

## What the tr-r05 records showed

- **Tezzeret.** He was cast "to tutor" and his -X was never activated (bf73, 4db9).
- **Plan abandoned for a harmless trigger.** In 4db9 the plan was dropped because Emiel's trigger targeted Sisay's
  own token. Reshape then took Arcane Signet.
- **Untap spent Finale's green.** In 892b the untap took Finale's green lands.
- **Commander cast rolled back.** In 7d1f, Kinnan was cast with three mana plus Packbeast and the cast rolled back.
- **Opponent survived the finish.** In 7a81, Finale went in with five attackers against eight blockers, with
  Spellskite still in hand, and one opponent lived.
- **Deafening Silence.** In 075f, Fellwar Stone was cast mid-loop under Silence, and Finale was never cast.
- **Engine left idle.** In d9f0 the engine sat for five turns with Kinnan's dig never used.
- **Mindbreak Trap (0da1 rows 127-128).** This was correct play, not an engine gap. Lavinia was out and Kinnan had
  two lands, so the Trap could not be cast for mana, and a free cast would have been countered.

Not proven without a live game:

- the bridge's prompt texts for Tezzeret's ability choice and X;
- payment of Kinnan's dig through Packbeast;
- whether the extra bodies win combat against real blocks.
