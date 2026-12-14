# CCA-001: Sisay pilot design (owner input)

Joe's design for the Sisay pilot, saved verbatim as received on 2026-12-14, alongside the main brief
[competitive-commander-agent-v1.md](competitive-commander-agent-v1.md). It is a set of proposed heuristics, not a
verified description: every card, cost and line is checked against `decks/benchmark/cedh-pod-v1/sisay.txt` and XMage
in [docs/cedh/sisay-design-check.md](../cedh/sisay-design-check.md).

Joe's accompanying direction: "I'd really like us to polish up the cEDH playing AIs on their 4 decks so they can win
games via the decks proper methods, and could even give a human player an enjoyable game. Specialisation isn't a
problem, but ideally we should be able to re use at least aspects of each AI where possible."

---

The Sisay AI should behave fundamentally differently from our existing combat-focused agents. It should treat Sisay as a repeatable tutor that can assemble an entire winning combination directly from the library.

Its primary objective isn't to build a powerful army. It's to generate enough mana of the right colors, increase Sisay's power, assemble a combination and win before anyone can stop it.

I'm basing this plan on Joseph Hynes's tournament-winning Sisay decklist and the published Weatherlight Crew primer.
1. The overall strategy
Develop mana
Lands, mana creatures and artifacts

Cast Sisay
Preferably on turn two or three

Increase Sisay's power
Play legendary permanents of different colors

Assemble a mana engine
Generate enough mana for repeated activations

Establish protection
Prevent opponents from interrupting the combination

Execute the winning combination
Generate repeatable mana and finish with Mount Doom

The AI should continually assess how close it is to achieving each of these objectives.
2. Mulligan agent
The opening-hand heuristic should look for:
- Enough mana to cast Sisay by turn two or three.
- Access to green and white mana early.
- At least one useful acceleration card.
- A route towards producing all five colors.
- Ideally, a card-advantage engine or protection spell.
It should reject hands containing lots of powerful combination pieces but no practical way to deploy them.

Having five expensive combo cards in hand is considerably worse than having the mana to activate Sisay and fetch those cards directly.
3. Sisay power agent
Sisay starts as a 2/2 and gains power for each different color among other legendary permanents we control.

She can search for legendary permanents with mana value strictly below her current power.
Select colors represented by other legendary permanentsWUBRG
Sisay's power/toughness2/2

Maximum tutor mana value1



Available tutor targets by mana value
Mount Doom / Gaea's Cradle


Marvin / Kinnan / Lotho / Shang-Chi


Derevi / Selvala / Ioreth / Tyvar


Emiel / Deadpool


Assumes no other power modifiers. Targets must also be available in the library.
The heuristic should give particularly high value to legendary permanents that introduce previously unrepresented colors and unlock useful tutor targets.

For example, Lotho contributes both white and black, taking an otherwise unmodified Sisay from 2/2 to 4/4.
4. Mana development agent
The mana agent needs to think beyond simply generating the greatest quantity of mana.

It needs to know whether it can produce:
- One white.
- One blue.
- One black.
- One red.
- One green.
That is the cost of every normal Sisay activation.
Card	Specific heuristic
Birds of Paradise	Produce the color we are currently missing
Bloom Tender	Increase the number of colors among our permanents
Kinnan	Increase mana production from nonland permanents
Selvala	Exploit the greatest creature power on the battlefield
Relic of Legends	Use legendary creatures as additional mana sources
Gaea's Cradle	Maximize creature count before tapping
Mox Amber	Develop suitable legendary permanents
Agatha's Soul Cauldron	Allow flexible mana payments for creature abilities
Lotho	Generate Treasures through second-spell triggers

The agent must distinguish unrestricted mana from mana that can only be spent on particular spells or abilities.
5. Combination agents
I would initially implement three main combination strategies.
Combination A — Derevi and Emiel










Derevi











Emiel











Bloom Tender


This is probably the first combination I would implement.

If Bloom Tender can produce five mana:
1. Tap Bloom Tender for five mana.
2. Spend three mana using Emiel to blink Derevi.
3. Derevi returns and untaps Bloom Tender.
4. Repeat, gaining two additional mana per cycle.

The agent should also recognize variants using Selvala or Gaea's Cradle instead of Bloom Tender, provided the mana output covers the repeated activation costs. 
MTG COMMAND

Combination B — Ioreth and Marvin










Ioreth











Marvin











Selvala


Marvin copies Ioreth's activated abilities.

They can repeatedly untap one another alongside another legendary creature, such as Selvala, which can then repeatedly generate mana.

The AI needs to recognize whether the creatures can currently use their tap abilities. If they have summoning sickness, Shang-Chi or Tyvar can enable immediate activation.

This provides an alternative route to effectively unlimited mana. 
Commander Spellbook+1

Combination C — The Sisay tutor chain
This is where the AI becomes particularly interesting.

A published line starts with Sisay at four power and sufficient usable mana to begin consecutive activations.
Shang-Chi
Enable immediate creature ability activation

Selvala
Generate additional mana

Ioreth
Untap mana-producing creatures

Marvin
Establish repeatable untapping

Derevi and Emiel
Establish a repeatable blink and untap engine

Mount Doom
Convert mana into lethal damage

The exact ordering should depend on which pieces are already available, the mana they can produce, and whether opposing interaction needs addressing first. It shouldn't blindly execute a fixed sequence. 
Archidekt

6. Mount Doom finishing agent










Once the AI has sufficient repeatable mana generation, it should fetch Mount Doom.

Its damage ability costs three mana, including black and red, and deals one damage to each opponent.

Emiel and Derevi can repeatedly untap the land.


The agent should calculate how many repetitions are required to eliminate every remaining opponent.

For example, if the highest opposing life total is 35, it needs 35 successful damage activations, assuming no prevention or intervening life gain.

It should never continue generating mana indefinitely once it has enough to win.
7. Tutor agent
Every time the AI gets an opportunity to search its library, it should work through the following hierarchy.
Situation	Tutor priority
Can win immediately	Missing winning combination piece
Can win but needs protection	Protection
Nearly enough mana	Mana-producing permanent
Sisay cannot fetch required card	Legendary permanent that increases her power
Opponent threatens to win	Appropriate disruption
Combination is blocked	Remove the restriction
No immediate winning route	Card advantage or resource development

This should apply to Sisay herself, Demonic Tutor, Vampiric Tutor, Worldly Tutor, Chord of Calling and the other search effects.
8. Protection and interaction agents
Sisay's AI should generally avoid attempting an exposed combination when protection is readily available.

Specific heuristics should include:
- Silence: Cast before committing to a vulnerable winning sequence when appropriate.
- Teferi, Time Raveler: Restrict opposing spellcasting during our turn.
- Force of Will: Reserve a suitable blue card when protecting an important combination.
- Deflecting Swat: Redirect disruption away from critical permanents.
- Fierce Guardianship: Preserve for dangerous spells and combination protection.
- Legolas's Quick Reflexes: Protect and untap important creatures.
- Pact of Negation: Avoid using it if we cannot win or pay its subsequent upkeep cost.
- Ertai Resurrected: Recognize that opposing abilities, not just spells, may require countering.
The AI should also recognize that Sisay's activated ability can be used at instant speed and is not stopped by ordinary spell-only counterspells.
9. Opponent threat assessment
The Sisay AI needs to identify combinations rather than simply rank opposing permanents by mana value.
Opponent	Particularly important threats
Blue Farm	Thassa's Oracle, Underworld Breach, tutor chains
Kinnan	Basalt Monolith, mana outlets and repeatable mana engines
RogThras	Untap engines, repeatable mana generation and Thrasios
Bracket 2 decks	Lethal combat damage and removal threatening our engines

An inexpensive combo piece could be substantially more dangerous than an eight-mana creature.

The heuristic should also determine whether another opponent has already responded to a threat, rather than wasting multiple counterspells on the same problem.
10. What the AI should do every time it receives priority
This would be my initial decision hierarchy:
1. Can I win the game now?
2. Is an opponent attempting to win?
3. Can I protect or complete my current winning combination?
4. Can I tutor for a missing combination piece?
5. Can I improve my mana production?
6. Can I increase Sisay's power?
7. Can I establish useful card advantage?
8. Can I safely generate value through combat?
9. Should I retain my resources and pass priority?
11. The specialist agents to build
I'd give Sisay the following dedicated strategic modules, alongside our existing generalist agents.
Agent	Purpose
Sisay power agent	Unlock higher-value tutors
Five-color mana agent	Fund repeated activations
Legendary tutor agent	Choose the correct legendary permanent
Tutor-chain planner	Plan several activations ahead
Summoning sickness agent	Enable immediate combo execution
Untap agent	Optimize reusable permanents
Blink agent	Exploit repeated ETB triggers
Infinite mana agent	Identify productive loops
Mount Doom agent	Execute the primary finishing line
Deadpool agent	Support an alternative library-depletion win
Protection agent	Establish safe winning windows
Recovery agent	Find alternative routes after disruption

12. How I would test it
Before putting Sisay into a competitive game, I'd give it a series of increasingly difficult challenges.
Test	Expected behavior
Opening hand	Mulligan towards fast development
Sufficient mana	Cast Sisay early
Missing legendary color	Increase Sisay's power
Emiel combination available	Generate repeatable mana
Ioreth combination available	Execute the untap engine
Missing combo piece	Find it with a tutor
Opponent has interaction	Consider protection
Combo piece destroyed	Replan
Sufficient mana generated	Finish with Mount Doom
Normal multiplayer game	Assemble and execute a genuine win

These are proposed heuristics, not a verified description of the current implementation. The precise combination prerequisites and sequences must be tested against XMage.

The central principle is that Sisay's AI should have a plan, not merely a collection of preferences. At any moment, it should be able to explain which combination it is pursuing, which pieces it has, which pieces it needs, and what it intends to do next.

That strategic planning capability will probably be the most valuable reusable development to emerge from implementing Sisay.
