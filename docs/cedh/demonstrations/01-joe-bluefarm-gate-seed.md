# Demonstration 01: Joe pilots Blue Farm, goldfish, gate seed 1631701281

A reference win played by the owner in the XMage client on 15 Dec 2026, against three inert seats, with the
same engine seed and seating as game 1 of the goldfish gate (`configs/cedh/human-goldfish-bluefarm.toml`).

- Run: `runs/play-20261215-091230/20261215-091323-g01-8513/` (not committed; `runs/` is ignored).
- Joe's decisions are in `privileged/server_game_events.jsonl` (`type: decision`, `player: BlueFarm`): every
  prompt with its choices, Joe's response and the game state. 135 decisions. There is no `decisions/seat0.jsonl`,
  because the human seat plays through the client.
- Result: **won on his own turn 6** (21 player-turns, 577 s) with Underworld Breach + Lion's Eye Diamond +
  Brain Freeze, into Demonic Tutor, Thassa's Oracle and Demonic Consultation.
- Same opening hand as the CCA-001 pilot in gate game 1 (checked):
  Ancient Tomb, Arcane Signet, Brain Freeze, Mana Confluence, Polluted Delta, Silence, Starting Town.

## The decisions that mattered

### 1. The mulligan: Joe kept, the pilot did not

Joe kept the 7 above. The CCA-001 pilot mulliganed the same hand in gate game 1. The hand has fast mana
(Ancient Tomb, Arcane Signet), colour fixing (Mana Confluence, Polluted Delta, Starting Town), protection
(Silence) and a combo piece (Brain Freeze). **Lesson: a hand with two fast-mana sources, fixing and one line
piece is a keep in cEDH; the mulligan heuristic is too strict.**

### 2. Turns 1–5: develop mana, fetch what the line needs, deploy Tymna, keep the hand

- T1: Ancient Tomb, Arcane Signet paid with the Tomb.
- T2: Polluted Delta, fetched **Badlands** (red for Breach later, black for the tutors).
- T3: Starting Town.
- T4: Verdant Catacombs, fetched **Underground Sea**, cast Tymna (paid with Sea, Starting Town, Badlands, Signet).
- T5: attacked with Tymna, paid life for her card draw; discarded Mistrise Village at cleanup (a land, not a piece).

No spells were wasted on the board; the hand was kept for the turn-6 combo.

### 3. Turn 6: the Breach line, in order

1. **Borne Upon a Wind** (Underground Sea + Ancient Tomb): flash for the rest of the turn and a card.
2. **Gemstone Caverns** as the land drop.
3. **Underworld Breach** (Gemstone Caverns + Arcane Signet).
4. **Brain Freeze targeting himself** (Ancient Tomb colourless + Starting Town blue): mills his own library to
   fill the graveyard. He declined to change the target and did not order the cards.
5. **Lion's Eye Diamond with Escape** from the graveyard (exiling 3 other graveyard cards: Scalding Tarn,
   Chain of Vapor, Polluted Delta), then sacrificed it for three blue.
6. **Brain Freeze with Escape** again, targeting himself, paid with the LED mana; exiled 3 lands for Escape.
7. Repeat LED escape → sacrifice for mana → Brain Freeze escape, until the library was nearly empty. For the
   Escape costs he exiled **lands and spare cards first** (Verdant Catacombs, Mistrise Village, Exotic Orchard,
   Mana Confluence, City of Brass, Watery Grave, Plateau, Delney, Into the Flood Maw, Mox Opal, Cabal Ritual,
   Tataru Taru, Mnemonic Betrayal, Grinding Station, Flooded Strand), never a card the finish needed.
8. LED once more for **black**, then **Demonic Tutor with Escape** for **Thassa's Oracle**.
9. **Thassa's Oracle** (blue from LED); with its trigger on the stack, **Demonic Consultation with Escape**
   (black), exiling Demonic Tutor, Fierce Guardianship and Professional Face-Breaker for its Escape cost.
   Consultation exiled the rest of the library, Oracle's trigger resolved, and all three opponents lost.

## What the pilot must be able to do (checklist for CCA-001 Blue Farm)

1. **Keep** fast-mana + fixing + one-piece hands like this one.
2. **Fetch for the line**: red and black early when Breach and tutors are the plan (Badlands, Underground Sea).
3. **Hold the combo hand**: don't spend Brain Freeze or protection early in a goldfish.
4. **See the Breach line as a line**: Breach + LED + Brain Freeze on yourself is a self-mill engine and a mana engine.
5. **Target yourself with Brain Freeze** when Breach is out, and never redirect it.
6. **Sequence the LED loop**: escape LED, sacrifice it for the colour needed next, escape Brain Freeze, repeat;
   track storm count and remaining library.
7. **Choose Escape exile costs** from lands and cards the finish doesn't need; protect Oracle, Consultation,
   Demonic Tutor (until used), LED and Brain Freeze.
8. **Finish with Demonic Tutor → Thassa's Oracle → Demonic Consultation** (escaped from the graveyard), cast
   Consultation in response to Oracle's trigger.
9. **Stop looping** once the finish is available.
