# Iteration 05 - Kinnan goldfish: Finale held at X=11 with lethal on board, then decked by its own draw engines

Game: `runs/iter-05-goldfish-kinnan/20261215-074733-g01-1ec1/` (seat 1 Kinnan vs three inert seats). Kinnan LOST.
Row numbers are 0-based indexes in `decisions/seat1.jsonl`; "T" is Kinnan's own turn counter (round N). Line numbers are
under `commander_lab/agents/` as read. 646 decisions; latency mean 2.2 ms, p95 about 4.4 ms, max 11.6 ms.

## 1. How and when Kinnan died

Kinnan decked. In BlueFarm's round-17 draw step (`privileged/game_events.jsonl` lines 1725-1735): BlueFarm drew, two
Consecrated Sphinx triggers fired (a second Sphinx came from Phyrexian Metamorph copying the first at row 577), Kinnan
drew "two cards", then "a card", then "Kinnan lost the game due draw from empty library" (line 1734).
Opponents dealt no damage at any point; Kinnan finished at 11 life.

Library at the end of each own turn: 71 (R10), 60 (R11), 51 (R12), 49 (R13), 42 (R14), 16 (R15), 1 (R16). R15 alone
drew 14 cards (8 single, 6 double); R16 drew 9. Kinnan discarded 17 cards at R15 cleanup (rows 520-536) and 10 at R16
cleanup (rows 632-641), so about 27 cards drawn into the discard pile.

Life at end of each of Kinnan's turns (decisions observation / timeline): 40 through R5; 39 (R6); 36 (R7); 33 (R8); 31
(R9); 29 (R10); 24 (R11); 22 (R12); 19 (R13); 17 (R14); 14 (R15); 11 (R16). Total lost 29, all self-inflicted
("loses N life from" messages in `game_events.jsonl`): Ancient Tomb 10, Talisman of Curiosity 7, City of Brass 3,
Breeding Pool 2, Mana Vault upkeep 2, Phyrexian Metamorph 2, fetches 3 (Polluted Delta, Verdant Catacombs, Scalding
Tarn). Never close to lethal. The iteration-04 failure (Thrasios draws paid from pain lands) did not recur: Thrasios
was activated only a handful of times (rows 99, 131, 163, 188, 247-250, 394-401) and paid from the pool.

## 2. Plan, casts, tutors, loop

Plan field (`plan.plan.line`) was `kinnan_basalt` the whole game: dormant R1-R6, "tutor" R7, "develop" R8-R16 (never
"ready"). Side lines `hullbreaker_*` and `nyxbloom_grim` appeared from R10/R11 but never reached "ready".

- R1: Mox Amber (row 3). R3: Mox Opal. R5: Island, Talisman of Curiosity, Elvish Mystic. Nothing cast R2/R4 (no plays).
- R6: Thrasios, Rhystic Study. R7: Ancient Tomb, Drift of Phantasms, Kinnan (commander, row 97).
- R8: Fellwar Stone, Transmute Artifact (sacrificed Mox Amber, row 123), Clever Impersonator (copied Kinnan), Mox Diamond.
- R9: Mirrormade (copied Rhystic Study), Imposter Mech. R10: Consecrated Sphinx, Treasure Vault, Moonsilver Key
  (fetched Grim Monolith, row 221).
- R11: Arcane Signet, Grim Monolith, Invasion of Ikoria X=7, Mana Vault, Mirage Mirror, Hullbreaker Horror (fetched).
- R12-R13 (many cast in upkeep via Hullbreaker flash): Valley Floodcaller, Crop Rotation (City of Brass), Tezzeret the
  Seeker, Prophet of Distortion, Nature's Rhythm X=2 (Faerie Mastermind), Green Sun's Zenith X=1 (Birds), Trophy Mage.
- R14: second Consecrated Sphinx, Endurance. R15: Badgermole Cub, Simic Signet, Mystic Remora, Springleaf Drum, Copy
  Enchantment, Reshape (Sol Ring). R16: Fabricate (The One Ring), Phyrexian Metamorph, Chrome Mox, GSZ, Colossal Skyturtle.

Was Kinnan + Basalt/Grim/Nyxbloom + an outlet ever on board? Kinnan and Thrasios yes (R7). Basalt Monolith never: it was
tutored R8 and went straight to the graveyard (game_events line 442). Grim Monolith was on board from R11 but Nyxbloom
Ancient never was (it was milled by a surveil at R12, line 909). So the Kinnan loop never ran: no rationale contains
"kinnan_basalt: tap/untap ... pool". Nothing to confirm or deny about the new loop code; this game never reached it.

Finale of Devastation: first in hand at R15 (row 539, drawn post-combat), still in hand at death. At R16 it was a legal
play (`{X}{G}{G}`, rows 566, 570, 578, 585) and was never cast. Reason in 4: the adviser held it.

## 3. First round it could plausibly have won

R16, own precombat main (row 566 onward). Board: 11 creatures including Kinnan, Thrasios, Hullbreaker Horror, Valley
Floodcaller, Sphinx; the plan's `mana` field said 13 available at main (26 at upkeep, row 547, before upkeep spells).
RogThras had 30, BlueFarm 10, nobody had blockers. Finale at X>=10 gives every creature +X/+X and haste: 11 attackers
at +10 or more kills both opponents at once (even without Finale, the 11-creature attack already did 30 to RogThras).
Instead Kinnan killed only RogThras and sat at BlueFarm 10. Earlier rounds: Finale was not in hand before R15 post-combat,
and no loop line existed, so I see no earlier realistic win. (Sisay died R14 and the table was slow, so a faster
Finale/Kinnan line was not in this draw.)

## 4. Biggest mistakes, ranked

1. Finale held with lethal available (R16, rows 566-590). `CardAdviserSpecialist._finale`,
   `competitive/specialists.py:521-540`: it casts only if `x >= max(10, max(lives))` (line 531). X was about 11, highest
   life 30, so the fallback returned -15 "hold Finale for the finish" (line 540). The threshold treats X as damage to one
   player, but Finale is a team pump: lethal is "attackers x (power + X) split across all opponents". Fix: replace the
   gate with a damage check, X >= 10 and (sum of attackers' power + X per attacker) covers every opponent's life
   with a feasible split (greedy), and no untapped opposing blockers; cast it precombat main. The same wrong gate sits in
   `LoopExecutionSpecialist._goal` (line 1101-1105), which sets the pool goal to `max(10, highest life)`; that should use the
   same lethal test (it can aim at X=10 when the board is wide).

2. Draw engines emptied the library (R14-R17). Consecrated Sphinx's "you may draw two cards" (rows 202, 207, ...,
   always "yes") is answered by the generic fallback `generalist/specialists.py:1217` ("accept optional beneficial
   effect"); the activated draws (Faerie Mastermind, Prophet, Mystic Remora, One Ring) score 2.0 in
   `generalist/specialists.py:981` ("draw with spare mana") with no library floor. Only Thrasios has one
   (`competitive/specialists.py:610`, floor 20), and its guard also stops at `hand >= 8`. Fix: add one shared guard
   (library floor around 15; decline "may draw" triggers and skip draw activations below it, and count opponents' draws
   times the number of Sphinxes when deciding), and discard-only-draws at hand >= 7 post-combat (R15 drew to 24 cards and
   threw away 17). Put it in `CedhAskSpecialist` (`competitive/specialists.py:841`) for the "may draw" asks and in the
   activation scorer for the activated draws.

3. Basalt Monolith thrown away by Transmute Artifact (R8, row 125). The prompt "Do you want to pay {X} to put it onto
   the battlefield?" got "no" with rationale "sequencing: decline costs that hurt us", which is the generic `_ask`
   (`generalist/specialists.py:1196/1214`: any message containing "pay " defaults to no). X was 3 and the plan showed 9
   mana (row 122). Declining puts the tutored Basalt in the graveyard, killing the `kinnan_basalt` line for the whole game.
   Fix: in `CedhAskSpecialist` (line 841) add a rule for "pay {X} to put it onto the battlefield": yes when affordable,
   scored above the generic rule, and prefer a tutor target whose pay-difference we can afford (or keep Mox Amber and
   choose a cheaper sacrifice/target). Secondary, same family: row 231 announced X=7 "for Nyxbloom Ancient" then
   picked Hullbreaker Horror (`competitive/specialists.py:798` scores any `want_pieces` entry 25 minus rank; the
   X announcer and the picker disagree on the piece), and the R12 surveil (row 297) put Nyxbloom Ancient into the
   graveyard because the generic target scorer treats "put into graveyard" as recursion (`generalist/specialists.py:739,759`).
   A minor loop: Trophy Mage prompt repeated Sol Ring (MV 1, illegal for "mana value 3") 8 times (rows 355-362) until the
   repeat guard flipped it.

## 5. Did the iteration-04 fixes work?

Yes for what they target. Thrasios draws are not stacked on pain lands (lost only 29 life over 16 rounds, 3 from fetches),
the loop did not run on opponents' turns, and colour prompts for commander/spell casts paid correctly (rows 77, 627:
"the cost still needs G/U"). None of the new loop or pool-goal code was exercised, because the loop never became ready
(Basalt gone R8, Nyxbloom milled R12). Mana Vault untap was paid from R14 (rows 383, 424, 565, 4 mana, 2 life total).

Decision count 646, latency mean 2.2 ms, p95 about 4.4 ms (nulls excluded).
