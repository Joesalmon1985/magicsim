# Brief: Staple Card Specialist v1 (SCS-001)

The owner's brief, received 14 December 2026, kept here for the agents working on it (lightly reformatted; the
requirements are unchanged).

## 1. Project context
Continue development of https://github.com/Joesalmon1985/magicsim. Develop a new shared heuristic specialist
called **Staple Card Specialist (SCS-001)**. It should provide reusable, card-specific strategic intelligence to any
Commander AI, regardless of the deck it is piloting. It should understand every current Commander Game Changer and
the 100 most commonly played cards in competitive Commander tournament decks. The objective is to improve our
existing AIs' understanding of individual cards, without requiring bespoke deck-specific development every time we
introduce a new deck.

## 2. Parallel development
Proceed in parallel with other ongoing Magicsim development. Before beginning: review the latest repository state;
identify active development branches and workstreams; identify the most recent generalist and competitive AI
architecture; identify existing card-specific advisers that can be reused; coordinate integration points with the
lead development agent. Use a dedicated Git branch and separate worktree: `staple-card-specialist`. Do not
interrupt ongoing simulations, optimization work or cEDH agent development. Avoid modifying shared files that
other agents are actively developing; where integration changes are necessary, coordinate ownership with the lead
agent. Do not overwrite or regress improvements being made elsewhere. Develop and test the specialist
independently before integrating it with the latest competitive agents.

## 3. Card selection
Create a versioned card intelligence catalogue called `staple-knowledge-v1`. Include: (1) every card on the current
official Wizards of the Coast Commander Game Changers list; (2) the 100 most frequently included cards in recent
cEDH tournament decklists; (3) existing relevant card-specific advisers that can be incorporated without
duplication. Use authoritative and current sources: Wizards of the Coast Commander Brackets announcements,
EDHTop16, recent competitive Commander tournament data, official Oracle card text, Commander Spellbook,
established competitive Commander primers and strategy resources. For the cEDH rankings, preferably use actual
tournament deck inclusion counts over the preceding 90 days. Exclude basic lands and commanders appearing solely in
the command zone from the popularity ranking, but include strategically important nonbasic lands. Deduplicate.
Record: card name; selection source; tournament inclusion count and rank, where available; Game Changer status;
Commander legality; XMage implementation status; research sources; catalogue version; date of collection. Verify
the current Game Changers list directly rather than relying on previously recorded lists. Do not silently
substitute cards that are unsupported by XMage.

## 4. Research every card
For every selected card, establish how an experienced Commander player would use it: why the card is powerful;
when it should be played; when it should be retained in hand; what should be played before it; what should be
played after it; which targets should be selected; which modes should be selected; which alternative costs should
be paid; how its activated abilities should be used; how its optional triggered abilities should be handled; what
resources it requires; what resources it generates; important synergies; relevant winning combinations; common
strategic mistakes; how opponents can exploit or disrupt it; how its usefulness changes throughout the game.
Consider both competitive and casual Commander applications. Translate research into executable heuristics.
Natural-language documentation alone does not constitute a working adviser.

## 5. Adviser architecture
Implement a reusable card adviser framework. The specialist should inspect the player-visible game state and
identify relevant cards in: our hand; our battlefield; our graveyard; our exile zone; the command zone; the stack;
opponents' public zones; previously revealed information that remains legitimately available. It should activate
only the advisers relevant to the current decision. Do not evaluate all cards in the catalogue on every priority
decision. Each adviser should be capable of returning: recommended action; strategic score; explanation; relevant
game-state features; recommended target; recommended timing; resource requirements; resource reservations;
relevant combination identifiers; reasons to retain the card; reasons to avoid an otherwise legal action. Use the
existing recommendation and decision interfaces wherever possible. XMage must remain authoritative regarding
legality and rules resolution. The specialist must be entirely programmatic at runtime: no LLM inference, external
decision APIs or neural networks.

## 6. Reusable adviser categories
Avoid unnecessarily duplicated algorithms. Develop shared implementations for common strategic categories, with
individual card-specific overrides: permanent mana acceleration; temporary mana acceleration; mana-producing
lands; mana multiplication; cost reduction; recurring card advantage; immediate card advantage; life-based card
advantage; tutors; counterspells; free interaction; targeted removal; board wipes; protection; stax and resource
denial; graveyard recursion; copy effects; blink effects; untap effects; combo pieces; combo finishers; alternative
casting costs; modal spells; creature-based resource engines. Every selected card must have an explicitly
assigned adviser. A generic adviser is acceptable where it provides appropriate strategic behaviour. Do not claim
coverage for cards whose advisers merely assign a generic casting bonus without understanding their intended use.

## 7. Example required behaviours
* **Sol Ring**: prefer early deployment; increase the value of opening hands containing it; account for the
  additional mana it makes available; recognise opposing effects that disable artifact mana; avoid unnecessarily
  sacrificing it.
* **Mana Vault**: distinguish permanent acceleration from temporary burst mana; account for its untap cost; use it
  when the additional mana enables a meaningful action; avoid tapping it without a useful objective.
* **Dark Ritual**: identify a profitable follow-up action before casting; prioritise winning combinations and
  important resource engines; avoid generating mana that will expire unused; reserve it when required by an
  active combination plan.
* **Rhystic Study**: prioritise early deployment; accept beneficial draw triggers; recognise its presence on
  opposing battlefields; evaluate whether paying the tax is preferable to giving an opponent another card.
* **Mystic Remora**: prioritise early deployment; evaluate cumulative upkeep against expected future value; stop
  paying upkeep when the mana has a more valuable use.
* **Necropotence**: calculate an appropriate life expenditure; consider current hand size, available mana,
  opposing threats and the next opportunity to use the cards; account for its unusual draw timing; avoid suicidal
  or unnecessary activations.
* **Ad Nauseam**: evaluate life total and the deck's mana-value distribution; recognise cards already acquired
  during resolution; stop when sufficient resources have been obtained or further reveals become excessively
  dangerous.
* **Demonic Tutor**: search for an immediately winning card when available; otherwise find missing combination
  pieces, protection, necessary mana or disruption; avoid blindly tutoring for the highest-mana-value card.
* **Force of Will**: evaluate the importance of the opposing spell; select an expendable blue card for the
  alternative cost; preserve essential combination pieces; prioritise stopping opposing victories and protecting
  our own.
* **Silence**: establish a protected winning window when possible; disrupt opposing spell-based combination
  sequences; recognise that it does not stop activated abilities or spells already on the stack; avoid casting
  without a strategic purpose.
* **Thassa's Oracle**: recognise legitimate library-depletion victories; coordinate with Consultation or Tainted
  Pact where present; avoid premature casting unless there is a justified alternative use; reserve the card when
  it is required for an active winning plan.
* **Underworld Breach**: evaluate available graveyard resources; identify useful recursion and winning
  combinations; reserve necessary escape fuel; avoid consuming cards required later in the sequence.
* **Cyclonic Rift**: evaluate normal casting and overload separately; prioritise immediate threats; time
  large-scale disruption to maximise subsequent advantage.
* **Gaea's Cradle**: calculate actual mana production; consider whether developing additional creatures first
  increases available mana; account for land-drop timing, untap effects and potential winning sequences.
* **Collector Ouphe**: evaluate its impact on every player's mana production and strategy; avoid disabling our own
  critical winning line without justification; prioritise it when opponents depend heavily on artifacts.

These examples illustrate the expected depth. Extend equivalent research and executable logic to the complete
selected card list.

## 8. Retaining cards and reserving resources
One of the most important capabilities is recognising when a playable card should not be played. A generic
creature specialist might recommend casting Thassa's Oracle because it is affordable; the Staple Card Specialist
should recognise that doing so could destroy a future winning opportunity. Support: card reservations; mana
reservations; protection reservations; graveyard resource reservations; temporary mana sequencing;
expendable-card selection; conditional recommendations against casting. Distinguish hard strategic constraints
from ordinary preferences. Reservations should have clear prerequisites, expiration conditions and reasons for
release. Do not allow the specialist to retain cards indefinitely when their intended combination is no longer
viable. An immediate winning sequence or the need to prevent an opponent winning may override an existing
reservation.

## 9. Opponent card recognition
Improve how our AIs respond to opposing cards, e.g.: Thassa's Oracle as a potential immediate victory; Underworld
Breach as a potential combination engine; Opposition Agent before attempting vulnerable searches; Orcish
Bowmasters before unnecessary additional draws; Drannith Magistrate as a restriction on commander casting; Grand
Abolisher as potential preparation for a protected win; Basalt Monolith when paired with relevant mana
multipliers. Distinguish between: a powerful card; a powerful card that is currently useful; a card enabling an
imminent combination; a card that must be removed immediately. Do not automatically counter or destroy every Game
Changer. Threat assessment must depend on the actual game state. Do not assume opponents possess unseen
combination pieces.

## 10. Cooperation with existing specialists
Work alongside: Generalist Combat Agent; Competitive Commander Agent; commander-specific advisers; combination
planners; tutor specialists; exact mana planners; resource reservation specialists; stack interaction
specialists; threat assessment specialists; existing decision arbiter. Supplement rather than duplicate. Where an
existing adviser already understands a card, consolidate or reuse that functionality. Avoid double-counting the
same strategic benefit (Sol Ring should not receive several independent acceleration bonuses). Establish a clear
precedence and conflict-resolution policy, broadly: (1) legal and mandatory decisions; (2) immediate victory or
prevention of an opposing victory; (3) valid active combination plans; (4) resource reservations and protection;
(5) card-specific strategic intelligence; (6) general strategic preferences; (7) passing priority. Configurable
where appropriate, without weakening legality or hidden-information boundaries.

## 11. Card Intelligence Laboratory
Automated test scenarios for every selected card, demonstrating at minimum: appropriate use; inappropriate use;
conditions under which the card should be retained; correct targeting, where relevant; correct cost decisions,
where relevant; appropriate interaction with the existing generalist or competitive agent. For important
combination cards also test: combination available; incomplete; insufficient mana; incorrect mana colours;
opposing disruption; required protection; recovery after disruption. Test cooperation between advisers: Dark
Ritual and Demonic Tutor; Thassa's Oracle and Demonic Consultation; Underworld Breach and Lion's Eye Diamond;
Kinnan and Basalt Monolith; Silence and an imminent winning attempt; Rhystic Study and opposing spell sequencing.
Use genuine XMage scenarios where practical. Distinguish mocked tests from engine-verified behaviour.

## 12. Performance requirements
Must not materially undermine ongoing XMage performance optimisation. Use indexed adviser lookup, cached immutable
card metadata, relevant-card filtering, bounded strategic searches, efficient feature extraction, reuse of
existing combination planning results. Measure: additional decision latency; additional CPU; memory overhead;
adviser activation frequency; number of recommendations; overall games-per-hour impact. No expensive searches when
the relevant card is absent.

## 13. Integration with the latest competitive AIs
Once independently implemented and tested, coordinate with the lead development agent. Identify the most recent
versions of the four competitive pilots (Blue Farm: Tymna and Kraum; Kinnan, Bonder Prodigy; Sisay, Weatherlight
Captain; Rograkh and Thrasios). Use the latest compatible, tested versions, including recent improvements by other
agents; do not revert them. Record the exact agent versions, configuration hashes and Git commits used. Enable
SCS for all four pilots through a configuration option; it must be possible to disable it without removing its
implementation. Preserve the existing reference agents and benchmark results.

## 14. Run a single diagnostic cEDH round
No large benchmark or evolutionary training. One diagnostic round with the established cEDH pod (Blue Farm,
Kinnan, Sisay, RogThras): one round of the existing tournament framework, or four games rotating seats so each
pilot occupies each seat once. All four on their latest competitive implementation with SCS-001 enabled, on the
latest stable XMage execution path. Detailed recording sufficient to analyse individual card decisions. Use
recorded historical games of the same pilots without SCS-001 as comparative evidence where available; no large
control batch. If no comparable baseline exists, state that the round is diagnostic, not a controlled
measurement.

## 15. Detailed post-game feedback
Review every strategically significant decision involving the specialist: cards played correctly because of it;
cards correctly retained; improved mana sequencing; tutor selection; protection decisions; combo execution;
opposing threats recognised; opposing combinations disrupted; missed opportunities; incorrect recommendations;
conflicts between specialists; unnecessary reservations; wasted mana; premature interaction; excessively
conservative or aggressive decisions; cards needing more sophisticated logic. For each significant example: game
and turn; player and card; relevant state; specialist recommendation; other agents' recommendations; final action;
why; actual outcome; whether strategically sound; recommended improvement. Include disagreements with existing
specialists even when SCS's recommendation was not selected.

## 16. Feedback for each competitive pilot
Blue Farm (card advantage, life management, tutor selection, combo preservation, stack interaction); Kinnan (mana
development, multiplication, reservation, converting mana into wins); Sisay (five-colour mana, legendary tutor
priorities, combo assembly, protection); RogThras (early acceleration, creature mana engines, Thrasios
activations, combo timing). Identify which improvements are deck-independent and which reveal missing
commander-specific intelligence.

## 17. Record experimental results
Games attempted and completed; winners; winning turns and mechanisms; game duration; decisions per game; SCS
activations; recommendations accepted and rejected; decisions materially changed; correct and incorrect
reservations; opposing threats recognised; successful interruptions; failed or missed combo opportunities; invalid
decisions; unsupported cards and decision types; mean additional decision latency; hidden-information audit; LLM
requests: zero. No statistical win-rate claims from one round.

## 18. Evolutionary compatibility
Expose adviser parameters to the genome system (desired hand size, life thresholds, counterspell risk tolerance,
tutor priorities, mana reservation thresholds, protection requirements, stax valuation, temporary mana
preferences, card advantage valuation, combo risk tolerance). Do not implement training. Preserve immutable rules,
legal-action requirements and essential combo prerequisites.

## 19. Development organisation
Parallel subagents: lead (architecture, integration, coordination); A catalogue research; B mana, lands and
resource engines; C card advantage, tutors and life; D counterspells, protection, removal, stax; E combo pieces,
recursion, copy, finishers; F opponent recognition and threat assessment; G laboratory and regression tests;
H integration, diagnostic round and analysis. Clear file ownership; no independent re-implementation of work other
Magicsim agents are doing.

## 20. Final deliverables
Commit and push. Provide: branch and final commit; frozen catalogue; sources and methodology; adviser coverage
matrix; card-specific strategic documentation; reusable adviser implementations; automated test results;
engine-verified scenario results; performance measurements; exact competitive agent versions; diagnostic round
results; representative game timelines; examples of improved and incorrect decisions; per-pilot feedback; a
prioritised backlog; exact commands to enable, disable and test the specialist. Coordinate final integration with
the lead agent; do not automatically merge conflicting or unverified changes into main. Do not stop at research or
documentation.
