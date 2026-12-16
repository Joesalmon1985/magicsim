# 20261216-121457-g07-a53a: BlueFarm (csi-001)

- Run gate-csi-dev10c-bluefarm, game seed 1928647664, seat 2
- Result: winner **BlueFarm** (game_over), 11 game turns
- Source: the pilot's own decision record (seat-visible information only)

- **None** Mulligan for free, draw another 7 cards? -> **pass** (level 6)
  - why: cedh_mulligan: L6 general: [cedh_mulligan] keep: 3 lands, 0 fast mana/dorks, 1 tutors, 2 interaction, 0 engines, 1 pieces of one line, enough mana (score 8.0 vs 3.0); [staple] opening-hand staples: An Offer You Can't Refuse +0.8, Bloodstained Mire +0.2, Deflecting Swat +0.4, Demonic Consultation +0.
  - rejected {"choice": "yes"}: lower at level 6
## Own turn 1 (game turn 1)

- Life 40, library 90, hand 8
- Hand: An Offer You Can't Refuse, Bloodstained Mire, Command Tower, Deflecting Swat, Demonic Consultation, Gamble, Grand Abolisher, Starting Town
- Battlefield: -
- Graveyard: -

- **PRECOMBAT_MAIN** Play spells and abilities -> **Command Tower (land)** (level 6)
  - plan **setup**; obstacle: oracle_consultation: missing Thassa's Oracle (1 tutor(s) in hand); value 4.6, next-turn win p=0.0
  - candidates: land Bloodstained Mire -> Badlands (4.8); land Command Tower (4.8); land Starting Town (4.8); doing nothing 4.8
  - why: land: L6 general: [land] play a land; covers needed colours; [staple] Command Tower: any colour of our commander's identity, untapped; [sequencing] land before spells
  - rejected {"choice": "p12"}: lower at level 6
  - rejected {"choice": "p17"}: lower at level 6
  - routes: oracle_consultation draw_dependent (missing Thassa's Oracle); oracle_pact draw_dependent (missing Thassa's Oracle, Tainted Pact); breach_led_brainfreeze draw_dependent (missing Underworld Breach, Lion's Eye Diamond, Brain Freeze, Thassa's Oracle); breach_oracle_recursion draw_dependent (missing Underworld Breach, Thassa's Oracle)
  - dependencies: [oracle_consultation] Demonic Consultation -> needs Thassa's Oracle <- tutor Gamble | [oracle_consultation]   Thassa's Oracle -> needs U <- Bloodstained Mire, Command Tower, Starting Town | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Command Tower, Starting Town
    - An Offer You Can't Refuse: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Bloodstained Mire: hand, possession 0.55, uses: fetch Underground Sea (needed colours), fetch land (Swamp/Mountain)
    - Command Tower: hand, possession 0.55, uses: land drop, other land drops in hand: Bloodstained Mire, Starting Town
    - Deflecting Swat: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Demonic Consultation: hand, possession 1.55, reserve soft, never cast alone: it exiles our library
    - Gamble: hand, possession 1.25, uses: best target now: Thassa's Oracle (+2.2), Beseech the Mirror (+1.2), Demonic Tutor (+1.2), then a random discard: the target may be lost; best with few cards in hand
- **PRECOMBAT_MAIN** Play spells and abilities -> **Gamble (cast)** (level 5)
  - plan **setup**; obstacle: oracle_consultation: missing Thassa's Oracle (1 tutor(s) in hand); value 4.8, next-turn win p=0.0
  - candidates: cast Gamble -> Thassa's Oracle (8.61); cast Demonic Consultation (-500.0); doing nothing 4.8
  - why: csi: L5 progress: [csi] progress: cast Gamble -> Thassa's Oracle (+3.8; next-turn win p=0.03 vs 0.00); [assembly] tutor for Thassa's Oracle (oracle_consultation missing 1); [staple] Gamble: tutor for Thassa's Oracle (piece: missing combination piece)
  - rejected {"choice": "p15"}: vetoed (protection): [staple] Demonic Consultation: never card selection or a board wipe: it exiles our library
  - dependencies: [oracle_consultation] Demonic Consultation -> needs Thassa's Oracle <- tutor Gamble | [oracle_consultation]   Thassa's Oracle -> needs U <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Badlands)
    - An Offer You Can't Refuse: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Deflecting Swat: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Grand Abolisher: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
- **PRECOMBAT_MAIN** Select a card -> **Thassa's Oracle (pick)** (level 5)
  - plan **setup**; obstacle: oracle_consultation: missing Thassa's Oracle; value 3.55, next-turn win p=0.0
  - candidates: Gamble -> Thassa's Oracle (9.1); Gamble -> Beseech the Mirror (4.8); Gamble -> Demonic Tutor (4.8); Gamble -> Diabolic Intent (4.8)
  - why: csi: L5 progress: [csi] Gamble target Thassa's Oracle: best route value 9.1; [cedh_target] tutor target Thassa's Oracle: completes oracle_consultation; [targeting] context_dependent: card Thassa's Oracle
  - dependencies: [oracle_consultation] Demonic Consultation -> needs Thassa's Oracle <- draw | [oracle_consultation]   Thassa's Oracle -> needs U <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Badlands)
    - Starting Town: hand, possession 0.55, uses: land drop, other land drops in hand: Bloodstained Mire
## Own turn 2 (game turn 2)

- Life 40, library 88, hand 7
- Hand: An Offer You Can't Refuse, Bloodstained Mire, Demonic Consultation, Grand Abolisher, Smothering Tithe, Starting Town, Thassa's Oracle
- Battlefield: Command Tower
- Graveyard: Deflecting Swat, Gamble

- **PRECOMBAT_MAIN** Play spells and abilities -> **Starting Town (land)** (level 6)
  - plan **setup**; obstacle: oracle_consultation: mana: {U}{U}{B}; value 105.72, next-turn win p=1.0
  - candidates: land Starting Town (105.92); land Bloodstained Mire -> Badlands (105.92); cast Demonic Consultation (-500.0); doing nothing 105.92
  - why: land: L6 general: [land] play a land; covers needed colours; [sequencing] land before spells; [staple] Starting Town: turns 1-3: enters untapped; {T}, 1 life gives any colour
  - rejected {"choice": "p12"}: lower at level 6
  - rejected {"choice": "no"}: lower at level 6
  - rejected {"choice": "p15"}: vetoed (protection): [staple] Demonic Consultation: held for the Oracle line (cast in response to the ETB trigger)
  - routes: oracle_consultation draw_dependent; oracle_pact draw_dependent (missing Tainted Pact); breach_led_brainfreeze draw_dependent (missing Underworld Breach, Lion's Eye Diamond, Brain Freeze); breach_oracle_recursion draw_dependent (missing Underworld Breach)
  - dependencies: [oracle_consultation] Thassa's Oracle -> needs U <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Starting Town, Bloodstained Mire (finds Badlands)
    - Smothering Tithe: hand, possession 0.05, triggers on opponent draw: weak against inert seats (rules unchanged)
- **PRECOMBAT_MAIN** Play spells and abilities -> **Grand Abolisher (cast)** (level 6)
  - plan **setup**; obstacle: oracle_consultation: mana: {U}{U}{B}; value 105.92, next-turn win p=1.0
  - candidates: cast Thassa's Oracle (3.75); cast Demonic Consultation (-500.0); doing nothing 105.92
  - why: staple: L6 general: [staple] Grand Abolisher: deploy before our win turn: opponents cannot respond on our turn; [creature] develop Grand Abolisher; [sequencing] use mana efficiently
  - rejected {"choice": "no"}: lower at level 6
  - rejected {"choice": "p15"}: vetoed (protection): [staple] Demonic Consultation: held for the Oracle line (cast in response to the ETB trigger)
  - rejected {"choice": "p133"}: vetoed (protection): [staple] Thassa's Oracle: cast only as the line with Demonic Consultation (planner sequences it)
  - dependencies: [oracle_consultation] Thassa's Oracle -> needs U <- Bloodstained Mire, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Bloodstained Mire (finds Badlands)
    - Thassa's Oracle: hand, possession 2.17, reserve soft, partner in hand: Demonic Consultation
## Own turn 3 (game turn 3)

- Life 39, library 87, hand 6
- Hand: An Offer You Can't Refuse, Bloodstained Mire, Demonic Consultation, Smothering Tithe, Thassa's Oracle, Tundra
- Battlefield: Command Tower, Grand Abolisher, Starting Town
- Graveyard: Deflecting Swat, Gamble

- **PRECOMBAT_MAIN** Play spells and abilities -> **Bloodstained Mire (land)** (level 3)
  - plan **oracle_consultation**; obstacle: one preparatory action: land Bloodstained Mire -> Badlands; value 1000.0, next-turn win p=1.0
  - candidates: land Bloodstained Mire -> Badlands (1000.0); land Tundra (1000.0); cast Demonic Consultation (971.5); cast Thassa's Oracle (4.25); doing nothing 6.62
  - why: csi: L3 execution: [csi] verified win: land Bloodstained Mire -> Badlands then cast Thassa's Oracle ; cast Demonic Consultation; [land] play a land; [sequencing] land before spells
  - rejected {"choice": "p134"}: lower at level 3
  - rejected {"choice": "p15"}: lower at level 3
  - rejected {"choice": "p15"}: vetoed (protection): [staple] Demonic Consultation: held for the Oracle line (cast in response to the ETB trigger)
  - routes: oracle_consultation one_prep; oracle_pact draw_dependent (missing Tainted Pact); breach_led_brainfreeze draw_dependent (missing Underworld Breach, Lion's Eye Diamond, Brain Freeze); breach_oracle_recursion draw_dependent (missing Underworld Breach)
  - dependencies: [oracle_consultation] Thassa's Oracle -> needs U <- Bloodstained Mire, Tundra, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire, Bloodstained Mire (finds Badlands)
    - An Offer You Can't Refuse: hand, possession 0, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Bloodstained Mire: hand, possession 0, uses: fetch Underground Sea (needed colours), fetch land (Swamp/Mountain)
    - Demonic Consultation: hand, possession 995.12, reserve hard, never cast alone: it exiles our library
    - Smothering Tithe: hand, possession 0, triggers on opponent draw: weak against inert seats (rules unchanged)
    - Thassa's Oracle: hand, possession 995.75, reserve hard, partner in hand: Demonic Consultation
    - Tundra: hand, possession 0, uses: land drop, other land drops in hand: Bloodstained Mire
- **PRECOMBAT_MAIN** Play spells and abilities -> **Thassa's Oracle (cast)** (level 3)
  - plan **oracle_consultation**; obstacle: one preparatory action: fetch Bloodstained Mire -> Badlands; value 1000.0, next-turn win p=1.0
  - candidates: fetch Bloodstained Mire -> Badlands (1000.0); cast Thassa's Oracle (1000.0); cast Demonic Consultation (-500.0); doing nothing 5.88
  - why: csi: L3 execution: [csi] verified win: cast Thassa's Oracle then fetch Bloodstained Mire -> Badlands ; cast Demonic Consultation; [staple] Thassa's Oracle: reserved (Thassa's Oracle is the win with Consultation or Tainted Pact); [staple] Thassa's Oracle: cast only as the line with Demonic Consultati
  - rejected {"choice": "p12"}: lower at level 3
  - rejected {"choice": "p15"}: vetoed (protection): [staple] Demonic Consultation: held for the Oracle line (cast in response to the ETB trigger)
  - dependencies: [oracle_consultation] Thassa's Oracle -> needs U <- Tundra, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire (finds Badlands)
    - Demonic Consultation: hand, possession 995.67, reserve hard, never cast alone: it exiles our library
    - Thassa's Oracle: hand, possession 996.3, reserve hard, partner in hand: Demonic Consultation
    - Tundra: hand, possession 0, uses: land drop, adds needed colour(s) U
    - Bloodstained Mire: battlefield, possession 0, uses: fetch Underground Sea (needed colours), fetch land (Swamp/Mountain)
- **PRECOMBAT_MAIN** Play instants and activated abilities -> **Bloodstained Mire (activate)** (level 6)
  - plan **setup**; obstacle: oracle_consultation: missing Thassa's Oracle; value 4.85, next-turn win p=0.011
  - candidates: fetch Bloodstained Mire -> Badlands (5.61); doing nothing 4.85
  - why: staple: L6 general: [staple] Bloodstained Mire: thin the deck and fix; [activated] use spare mana to fetch lands
  - rejected {"choice": "no"}: lower at level 6
  - routes: oracle_consultation draw_dependent (missing Thassa's Oracle); oracle_pact draw_dependent (missing Thassa's Oracle, Tainted Pact); breach_led_brainfreeze draw_dependent (missing Underworld Breach, Lion's Eye Diamond, Brain Freeze, Thassa's Oracle); breach_oracle_recursion draw_dependent (missing Underworld Breach, Thassa's Oracle)
  - dependencies: [oracle_consultation] Demonic Consultation -> needs Thassa's Oracle <- draw | [oracle_consultation]   Thassa's Oracle -> needs U <- Tundra, Bloodstained Mire (finds Underground Sea) | [oracle_consultation] Demonic Consultation -> needs B <- Bloodstained Mire (finds Badlands)
    - An Offer You Can't Refuse: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Demonic Consultation: hand, possession 1.55, reserve soft, never cast alone: it exiles our library
    - Smothering Tithe: hand, possession 0.05, triggers on opponent draw: weak against inert seats (rules unchanged)
    - Tundra: hand, possession 0.55, uses: land drop, adds needed colour(s) U
    - Command Tower: battlefield, possession 0.75, uses: tap for U (the scarcer colour for the plan), commander colours
- **PRECOMBAT_MAIN** Select a Swamp or Mountain card -> **Badlands (pick)** (level 5)
  - plan **setup**; obstacle: oracle_consultation: missing Thassa's Oracle; value 4.85, next-turn win p=0.011
  - candidates: Bloodstained Mire -> Badlands (5.61); Bloodstained Mire -> Plateau (5.61); Bloodstained Mire -> Scrubland (5.61); Bloodstained Mire -> Underground Sea (5.61)
  - why: csi: L5 progress: [csi] Bloodstained Mire target Badlands: best route value 5.6; [cedh_target] tutor target Badlands: mana development, adds BR; [staple] Bloodstained Mire: fetch Badlands: covers no missing colour
  - dependencies: [oracle_consultation] Demonic Consultation -> needs Thassa's Oracle <- draw | [oracle_consultation]   Thassa's Oracle -> needs U <- Tundra | [oracle_consultation] Demonic Consultation -> needs B <- nothing in reach
    - Grand Abolisher: battlefield, possession 0, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
- **PRECOMBAT_MAIN** Play instants and activated abilities -> **Demonic Consultation (cast)** (level 2)
  - plan **setup**; obstacle: oracle_consultation: mana: {U}{U}{B}; value 4.45, next-turn win p=0.0
  - candidates: cast Demonic Consultation (-500.0); doing nothing 4.45
  - why: win_planner: L2 victory: [win_planner] oracle_consultation: Thassa's Oracle trigger on the stack, cast Demonic Consultation in response; [staple] Demonic Consultation: in response to our Oracle trigger: the library empties and Oracle wins; [csi] protects the plan: cast Demonic Consultation drops the
  - routes: oracle_consultation draw_dependent; oracle_pact draw_dependent (missing Tainted Pact); breach_led_brainfreeze draw_dependent (missing Underworld Breach, Lion's Eye Diamond, Brain Freeze); breach_oracle_recursion draw_dependent (missing Underworld Breach)
  - dependencies: [oracle_consultation] Thassa's Oracle -> needs U <- Tundra | [oracle_consultation] Demonic Consultation -> needs B <- nothing in reach
    - An Offer You Can't Refuse: hand, possession 0.05, uses: protect a winning attempt, or stop an opposing win, against inert seats it has nothing to answer
    - Smothering Tithe: hand, possession 0.05, triggers on opponent draw: weak against inert seats (rules unchanged)
    - Badlands: battlefield, possession 0.75, uses: tap for B (the scarcer colour for the plan), dual land (Swamp/Mountain)
- **PRECOMBAT_MAIN** Choose a card name -> **None (pick)** (level 2)
  - why: staple: L2 victory: [staple] Demonic Consultation: name Kraum, Ludevic's Opus: not in our library, so all of it is exiled; [cedh_target] name Kraum, Ludevic's Opus: not in our library

## Outcome

Winner: BlueFarm; elimination order: ['Kinnan', 'RogThras', 'Sisay']
