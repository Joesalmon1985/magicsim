# CCA-001 per-deck strategy guides

How CCA-001 pilots each `cedh-pod-v1` list. Lists, pilots and sources: [decks/benchmark/cedh-pod-v1/README.md](../../decks/benchmark/cedh-pod-v1/README.md).
Every line referred to here is in [combination-catalogue.md](combination-catalogue.md); every card's adviser is in
[adviser-coverage.md](adviser-coverage.md). Measured behaviour: [../benchmarks/cedh-pod-v1.md](../benchmarks/cedh-pod-v1.md).

All four decks share these rules:

* **Mulligan.** A hand needs at least `cedh_mull_min_sources` (3) mana sources, counting lands, fast mana and dorks.
  Tutors, interaction, engines and pieces of a line add to its score; a hand that is slow and has no plan is shipped.
  The free first mulligan is taken more readily.
* **Interaction.** Counterspells and Silence-type effects stay in hand (their cast is scored down) until the stack
  holds an opposing object whose danger reaches `counter_threshold` (5): win attempts and payoffs 10, tutors and
  engines high, ordinary creatures low. In a counter war over our own key spell, the danger is raised to 9. The
  cheapest counter that applies and can be paid is used first; Force of Will and Pact of Negation carry a premium.
  Pact is used only against a win attempt.
* **Tutors.** Targets, in order: the last missing piece of the best line > other line pieces > protection (when a
  line is close) > mana > card advantage > answers > another tutor. Search restrictions (type, colour, land type,
  legendary, mana value, the announced X) are respected.
* **Fast mana.** Rocks and moxen are deployed early. Rituals and other temporary mana are kept for a planned
  sequence. Lion's Eye Diamond is never cracked outside a scripted line.

## Blue Farm (Kraum, Ludevic's Opus + Tymna the Weaver)

**Plan.** Win with Thassa's Oracle. With Oracle and Demonic Consultation in hand and {U}{U}{B} payable exactly, the win
planner casts Oracle in the main phase with an empty stack. With the Oracle trigger on the stack it casts Consultation,
naming one of our commanders, a card that is certainly not in the library. The library is exiled and the trigger
resolves with devotion at least the library size. Tainted Pact is the second payoff ({1}{U}{U}{B} with Oracle); Pact
prompts are answered "no" every time, so it exiles the whole library.

**Protection.** When risk is above `combo_risk_tolerance` (opponents with cards and open blue mana), the line waits
for protection. Silence or Grand Abolisher is cast first if the line is still affordable afterwards; otherwise a
counterspell in hand counts as protection.

**Recovery.** If Consultation is countered or lost, the plan moves to the Pact line. Missing pieces are tutored for
(Demonic Tutor, Vampiric Tutor, Imperial Seal and the rest).

**Engines.** Rhystic Study and Mystic Remora early. Necropotence is activated down to `necro_life_floor` (14), at most
`necro_per_turn` (6) per turn. Ad Nauseam needs `ad_nauseam_min_life` (25) and no ready line. Tymna's draw trigger is
taken above `tymna_life_floor` (20).

**Not executed.** Underworld Breach lines (with Lion's Eye Diamond or Lotus Petal and Brain Freeze, Grinding Station,
Wheel of Fortune) are recognised for interruption and tutoring, but the agent does not script the Breach loop.

## Kinnan, Bonder Prodigy

**Plan.** Kinnan + Basalt Monolith: tap Basalt for three, Kinnan adds one, untap for three, a net +1 colourless per
loop. Nyxbloom Ancient with Basalt or Grim Monolith works the same way. The loop runs only with an outlet available,
and only a bounded number of times:

* **Thrasios, Triton Hero** on the battlefield: 4 mana per activation, for `thrasios_draw_target` (12) draws, keeping
  `thrasios_keep_library` (5) cards in the library. The outlet's activations then run past the generalist's
  per-turn activation cap.
* **Finale of Devastation** in hand: enough mana for X ≥ 10.

An opposing Collector Ouphe blocks the line.

**Assembly.** Tutors (Green Sun's Zenith, Chord of Calling, Finale, Worldly Tutor and others) look for Kinnan, Basalt
and Thrasios. X tutors are cast only when X reaches the target's mana value.

**Not executed.** Hullbreaker Horror lines are recognised, not scripted.

## Sisay, Weatherlight Captain

**Plan.** Assemble legendary engines through Sisay's activation (needs all five colours) and legendary tutors:

* Derevi, Empyrial Tactician + Emiel the Blessed with Bloom Tender, Gaea's Cradle or Selvala.
* Selvala + Tyvar + Emiel.
* Marvin, Murderous Mimic + Ioreth of the Healing House.

These lines are at the **assembly** level: the agent finds, protects and deploys the pieces. The loop is then played by
ordinary priority decisions where the engine offers the activations; it is not scripted step by step.

**Deadpool, Trading Card** is a legendary body for Sisay's count; its exchange is declined.

## RogThras (Rograkh, Son of Rohgahh + Thrasios, Triton Hero)

**Plan.** Assemble:

* The Unbeatable Squirrel Girl with Earthcraft, Enduring Vitality or Cryptolith Rite, plus Shang-Chi.
* Eternal Witness + Snap + Gaea's Cradle.

These are also **assembly** lines. Thrasios turns spare mana into cards at the end of opponents' turns. Rograkh is a
free commander and an early body.

## Known strategic weaknesses

* Only Blue Farm's Oracle lines and the Kinnan/Nyxbloom loops are executed step by step. The Breach, Hullbreaker,
  Sisay and RogThras lines rely on assembly plus ordinary play.
* The persistent plan can switch between two lines of equal status from one decision to the next. Abandonments are
  counted in the agent's statistics.
* Risk uses only visible information (hand sizes, open blue sources, commanders on the battlefield). It does not
  remember which counters an opponent has shown.
* Combat, blocking and politics come from GCA-001 unchanged.
