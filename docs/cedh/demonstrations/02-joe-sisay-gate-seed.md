# Demonstration 02: Joe pilots Sisay, goldfish, gate seed 703618777

A reference line played by the owner in the XMage client on 15 Dec 2026, against three inert seats, with the
same engine seed and seating as game 1 of the goldfish gate (`configs/cedh/human-goldfish-sisay.toml`).

- Run: `runs/play-20261215-092547/20261215-092713-g01-a5b8/` (not committed; `runs/` is ignored).
- Joe's decisions are in `privileged/server_game_events.jsonl` (`type: decision`, `player: Sisay`): 385 decisions
  with choices, response and state.
- Same opening hand as the CCA-001 pilot in gate game 1 (checked): Boseiju, Who Endures; Command Tower;
  Legolas's Quick Reflexes; Marsh Flats; Plateau; Tundra; Vampiric Tutor.
- **Result:** infinite coloured mana and Mount Doom online on **his own turn 6**. He pinged two opponents out
  (RogThras, then Blue Farm), then stopped because clicking every Mount Doom activation by hand is very slow.
  The recorded winner is therefore an inert seat (Kinnan); the line itself is a complete win. A pilot doing
  the same would finish all three opponents in that turn.

## The decisions that mattered

### 1. The mulligan: Joe kept, the pilot did not

Joe kept the 7 above; the CCA-001 pilot mulliganed it in gate game 1. Three lands including Command Tower and
two fetch lands, Vampiric Tutor and a protection spell is a keep for Sisay. **Lesson: the mulligan heuristic is
too strict here too.**

### 2. Turns 1–5: mana, Sisay on turn 2, Bloom Tender, and climbing Sisay's power

- T1: Command Tower, **Ignoble Hierarch**.
- T2: Tundra, **Sisay** (Tundra, Command Tower, Hierarch).
- T3: Windswept Heath → **Taiga**. At end of combat, **Vampiric Tutor for Bloom Tender**.
- T4: **Bloom Tender** (Taiga, Tundra); Marsh Flats → **Underground Sea**.
- T5: Plateau; attacked with Sisay. Post-combat, **Sisay activation (WUBRG from five lands)** with power 3:
  fetched **Kinnan, Bonder Prodigy** (mana value under 3; a new colour pair for Sisay and Bloom Tender).

Sisay's activation is paid from five different lands: Tundra, Underground Sea, Plateau, Taiga, Command Tower.
Every land choice in turns 2–4 was made so this would be possible on turn 5.

### 3. Turn 6: the Bloom Tender + Emiel + Tyvar engine, then Mount Doom

All post-combat, after attacking with Sisay:

Sisay's ability puts the fetched card onto the battlefield, so none of these are cast. The "less than N" in each
Sisay prompt shows her power at the time.

1. **Sisay** (five lands), power 5 → **Tyvar, Jubilant Brawler** (Tyvar lets our creatures activate abilities as
   though they had haste, so a blinked Bloom Tender can tap again at once).
2. **Bloom Tender** tapped for mana (one of each colour among our permanents). Joe also started Kinnan's
   {5}{G}{U} ability with it; check in the log whether that resolved or was abandoned before relying on it.
3. **Sisay** again, paid from the pool and Ignoble Hierarch, power 6 → **Samut, Hazoret's Champion**.
4. **Tyvar**'s ability, targeting Bloom Tender.
5. **Sisay** again, paid with Bloom Tender's mana, power 7 → **Emiel the Blessed**.
6. Then the loop:
   - tap **Bloom Tender** for five mana (one of each colour);
   - **Emiel ({3}): blink Bloom Tender**; it returns untapped and, thanks to Tyvar, can tap again at once;
   - each loop nets two mana. Joe chose white each time Bloom Tender asked for a colour, and paid Emiel's {3}
     with whichever colours were floating, keeping a full WUBRG available.
7. After a few loops, **Sisay** (WUBRG from the pool): power 8 → fetched **Mount Doom**.
8. Loop on: Bloom Tender + Emiel for mana, **Mount Doom's ping ({B}{R} + 1, 1 damage to each opponent)**,
   repeated until RogThras and Blue Farm were dead (about 240 Mount Doom events).

## What the pilot must be able to do (checklist for CCA-001 Sisay)

1. **Keep** a hand like this (Command Tower, fetch lands, Vampiric Tutor, protection).
2. **Ignoble Hierarch turn 1, Sisay turn 2.**
3. **Fetch duals that make Sisay's five-colour activation possible from lands alone** (Taiga, Underground Sea
   here), and **Vampiric Tutor for Bloom Tender** early.
4. **Climb Sisay's power one tier at a time with legendary permanents that add new colours**, in this order on
   this seed: Kinnan → Tyvar → Samut → Emiel → Mount Doom. Each fetch unlocks the next one.
5. **Recognise Bloom Tender + Emiel + Tyvar as an infinite mana engine** (the Derevi variant is not needed):
   Tyvar removes summoning sickness for the blinked Tender.
6. **Pay Sisay and Emiel from the floating pool without losing colours**: always keep one of each colour for the
   next Sisay activation and {B}{R} for Mount Doom.
7. **Mount Doom finish**: activate exactly as many times as the highest opposing life total needs (all
   opponents take 1 each time), then stop. No extra loops.
8. **Speed matters**: the engine must run the loop without the per-activation overhead a human has; keep agent
   time per decision in milliseconds so a 200-activation finish completes in seconds.
