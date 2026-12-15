# Blue Farm baseline (sequential-pilots brief, step 3)

- Run `gate-bf-base`: 10 goldfish games, seed 7100, `configs/agents/cca-001-scs.toml` (Staple Card Specialist on).
- Code: commit 36cc28e, the frozen reference pilot.
- Turn cap: 40 game turns, which is 10 own turns.
- Opponents: three inert seats.
- LLM requests: 0 in every game (`game.json`, `llm_requests` per seat).
- Per-game record: `python scripts/pilot_report.py gate-bf-base-bluefarm BlueFarm`.

## Result

**4 / 10 won.** Median win turn among the wins: 4.5 (own turns 3, 4, 5, 8). Every win was Thassa's Oracle +
Demonic Consultation. Six games ran out of turns.

| Game | Mulls | Kept hand (abridged) | Result | Commanders | Tutors → target | What went wrong |
|---|---|---|---|---|---|---|
| g01 | 0 | Ancient Tomb, Signet, Brain Freeze, Confluence, Delta, Silence, Starting Town (Joe's demonstration hand) | won, own turn 8 | Tymna T3, Kraum T4 | Intuition → Oracle T7, Gifts → Breach T7 | slow: no tutor until T7 |
| g02 | 0 | City of Traitors, Chrome Mox, Misty, Tithe, Floodcaller, Vampiric, Voice | timed out | Kraum T7, Tymna T8 | Vampiric → Oracle T1 | held Oracle + Breach from T3; on T5 Breach + escaped Vampiric Tutor would have found Consultation (two faults, below) |
| g03 | 0 | Diabolic Intent, Orchard, Gamble, LED, Mox Diamond, Scrubland, Vampiric | won, own turn 4 | none | Vampiric → Oracle, Intent → Consultation | none |
| g04 | 2 | City of Brass, Intent, Orchard, Final Fortune, Mox Opal, Voice | won, own turn 5 | none | Intent → Oracle | none |
| g05 | 3 | Brain Freeze, Strand, Gifts, Sol Ring, Breach (4 cards) | timed out | Kraum T7, Tymna T7 | Gifts → LED T4 | Breach + LED + Brain Freeze assembled by T4, but no executor for the line |
| g06 | 0 | Ad Nauseam, Tomb, Dark Ritual, Intent, Orchard, Flusterstorm, Gifts | timed out | both T5 | Gifts T6 → Oracle + Pact | colour screw: only {U} and colourless from Tomb, Cavern, Otawara; Orchard makes nothing against inert seats; Gamble chosen four times with no red source |
| g07 | 0 | Offer, Mire, Command Tower, Swat, Consultation, Gamble, Starting Town | won, own turn 3 | none | Gamble → Oracle | none |
| g08 | 1 | City of Traitors, Mnemonic Betrayal, Remora, Plateau, Face-Breaker, Sea, Vampiric | timed out | Kraum T5, Tymna T7 | Vampiric → Oracle T2 | no second tutor or Consultation/Pact drawn in 10 turns; Rhystic Study and Remora draw nothing against inert seats |
| g09 | 1 | Tomb, Chain of Vapor, Chrome Mox, Delney, Otawara, Swan Song, Pact | timed out | Kraum T3, Tymna T10 | Demonic → Oracle T10 | slow: first tutor on T10 |
| g10 | 0 | Brain Freeze, Cavern, City, Flood Maw, Necropotence, Face-Breaker, Rain of Filth | timed out | Tymna T3 | none | Necropotence (BBB) held eight turns; when it resolved on T9 it drew Breach, LED, Brain Freeze, Consultation and three tutors one turn before the cap |

## Principal reasons Blue Farm fails to win quickly

1. **Breach + LED + Brain Freeze had no executor.** The line was documented only. Games g05 and g10 held its
   pieces and could not play it.
   - Fixed: `commander_lab/agents/competitive/breach.py`, commits 1a8a005 and 55b5efe. Card-specific.
2. **A tutor in the graveyard was not used through Underworld Breach.** In g02 the "cast Breach so Vampiric Tutor
   escapes" plan lost to developing Voice of Victory. The card adviser's −12 hold on Breach cancelled the
   assembly's +11.
   - Fixed: d1f2284. Card-specific (Breach).
3. **The mana model missed real mana.** An imprinted Chrome Mox counted nothing (g02).
   - Fixed: 30d89f8. Universal (mana model).
4. **Colour and mana development.**
   - g06 never had {U}{U} or {B}. g10 held Necropotence for want of {B}{B}{B}.
   - Exotic Orchard and Fellwar Stone make nothing against inert goldfish seats, which have no lands. This
     goldfish artefact costs the deck two mana sources it would have in a real pod.
5. **One tutor, then nothing.**
   - g02 and g08 tutored Oracle on turns 1–2 and then drew no second piece or tutor for nine turns.
   - In goldfish, the deck's card-advantage engines (Rhystic Study, Mystic Remora, Kraum) depend on opponents
     acting and draw nothing.
6. **Commanders deployed late in the losses** (T5–T10). Tymna's draws need combat damage. The inert seats are open
   to Kraum and Tymna attacks, so early deployment is card advantage the losses never collected.
7. **Mulligans.** g05 went to four cards. Joe's demonstration hand (g01) is now kept: the gate g1 mulligan fault
   was already fixed by f40e962.

No self-inflicted losses in this run: the lowest final life was 19 (g02), and no game ended by the pilot's own
action.
