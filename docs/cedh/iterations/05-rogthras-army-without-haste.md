# Iteration 05 — RogThras goldfish (g01-17d3): a 64-Squirrel army without haste

Game: `runs/iter-05-goldfish-rogthras/20261215-074947-g01-17d3/`, seat 3, seed 3400. Code at ce7f274.

**Result:** RogThras won by combat in round 10 (36 player-turns), killing one opponent each round:
- round 8: 67 attackers, about 74 power, killed BlueFarm (row 264);
- round 9: 54 attackers, about 69 power, killed Kinnan (row 339);
- round 10: 70 attackers, about 86 power, killed Sisay (row 392).

395 decisions, latency mean 3.2 ms, p95 7.9 ms. No life lost to Thrasios, which stayed within its guard (library
always 40 or more).

## What worked (fixes from iteration 04)
- **Squirrel Girl engine:** the doubling ran in round 7's first main phase (rows 159-179), with Enduring Vitality's
  mana from the tokens. Each activation took the remaining untapped tokens: 2 → 4 → 8 → 16 → 32 → 64 Squirrels.
  The Squirrel Girl finish iteration 04 found missing (no executable doubling past the activation cap) is now
  played, through the generic activation path plus Vitality mana.
- **Green Sun's Zenith:** X=3 for Enduring Vitality (row 152). Iteration 04's X=13 overpay is gone (d57060f).
- **Chord of Calling:** X=2 (row 205).

## Biggest mistake: the army had no haste in round 7
- After the doubling (row 179), RogThras had 64 summoning-sick Squirrels: lethal against any one opponent at 40.
- Samut, Hazoret's Champion (creatures have haste) was still in the library. Precombat, the turn went on Thrasios
  draws (rows 180-190) and Flesh Duplicate copying Thrasios (row 192).
- In combat, every non-sick creature was already tapped for mana (Rograkh, Shang-Chi, Faerie Mastermind,
  Thrasios, Dryad Arbor; snapshot at row 198), so there was no attack at all.
- After combat, Faerie Mastermind's draws found Chord of Calling. Chord fetched Oboro Breezecaller (row 207),
  although Samut was among its choices, and Samut came off a later draw and was cast at row 219, after combat.
- With Samut precombat, round 7 kills one opponent and round 8 most likely ends the game: about two rounds faster.

**Fix (815689f):** HasteFinishSpecialist (combo.py).
- Applies in our first main phase, when our untapped creatures would kill an opponent if the sick ones could
  attack.
- Casts a haste enabler from hand (45), or else a tutor that can find one (40).
- That tutor's search, and an X tutor's X, then pick the haste enabler.
- In this exact game it would not have changed round 7: no tutor was castable before combat. It would have changed
  Chord's pick, had Chord been drawn earlier.

## Smaller issues
- **Mana from creatures:** Vitality mana is paid by tapping non-sick creatures first. Rograkh, Shang-Chi,
  Mastermind and Thrasios were tapped for mana before combat in rounds 7 and 8. Paying from summoning-sick tokens
  first would keep the attackers. Not fixed yet.
- **Splitting attacks:** round 8's attack (74 power) went at one opponent. A split was not lethal (40+40 > 74), so
  that was correct. SplitAttackSpecialist correctly did not fire.
- **Crop Rotation** (row 214) sacrificed Ancient Tomb for Command Tower. Harmless here.
