# Game analysis — core-combat-pod-v1, benchmark game g02 (Pantlaza wins, round 10)

Run `ccp-bench20`, game `20261213-221522-g02-4269`. Agent: Generalist Combat Agent v1 at commit `1c66786`,
before the two fixes this game motivated (commit `123dd5c`). Every seat is the same agent code with its
deck profile; no LLM was called. Full round-by-round log: [ccp-bench20-g02-timeline.md](ccp-bench20-g02-timeline.md).
Everything below is read from the engine's own game log and the recorded decision rows; nothing is reconstructed
from hidden information.

**Turn order** (die roll): Pantlaza, Éowyn, Lathril, Wilhelt.
**Result**: Lathril out R8 (Éowyn commander damage), Wilhelt out R9 (Éowyn commander damage), Éowyn out R10
(Pantlaza's Dinosaurs after Wakening Sun's Avatar). 10 rounds, 34 player-turns, about 2.5 minutes of wall time.

## Openings

| Seat | Mulligan decisions | Kept | What followed |
|---|---|---|---|
| Pantlaza | kept 7 | 3 lands + Rampant Growth | land every turn to R6, ramp on 3 |
| Éowyn | kept 7 | lands + Thought Vessel, Erkenbrand | on curve: 2-drop rock, 3-drop, saga, 5-drop pair |
| Lathril | kept 7 | Path of Ancestry, Swamp, Forests, Farhaven Elf | on curve, Elves every turn |
| Wilhelt | free mulligan (7 lands, correct) → **mulligan** (5 lands + Feed the Swarm, Dread Summons) → kept 6 with 2 lands | stuck on 2 Swamps rounds 2–5 | |

Wilhelt's second decision was the first real mistake of the game. The profile allows 2–4 lands. The rule treated
a seven-card hand with five lands as "too many", even though the alternative was going down to six random cards.
The six it kept had two lands and five three-drops. Wilhelt missed land drops in rounds 3, 4 and 5, and
its only play before round 6 was a well-judged instant: Go for the Throat on Erkenbrand during Éowyn's turn 3.
**Fixed in `123dd5c`**: when a paid mulligan is next, the agent accepts one land over the profile maximum, and it
counts surplus lands that London-mulligan bottoming would remove.

## Development (rounds 2–6)

- **Éowyn** played the cleanest curve at the table. Thought Vessel (R2), Erkenbrand (R3, removed), then Oath of
  Eorl (R4), which made two Human Soldier tokens and later became the most important card of the midgame (below).
  Round 5 brought Théoden, King of Rohan and Bastion Protector, and the tokens attacked the open player. In round 6
  it cast Crown of Gondor, equipped three times, and attacked Lathril for 7. The attack specialist chose Lathril,
  the player with the weakest untapped blockers.
- **Lathril** chose its one-sided wipe exactly when the arithmetic said to. Eyeblight Massacre in round 5:
  the board-wipe specialist valued "theirs 37.8 vs ours 0.0" (−2/−2 to non-Elves only), and it killed Éowyn's
  Human tokens. Lathril then foretold Poison the Cup and kept developing Elves.
- **Pantlaza** ramped (Rampant Growth R3), drew with Lifecrafter's Bestiary, and from round 4 put a Dinosaur down
  every turn: Kinjalli's Sunwing, Earthshaker Dreadmaw, Quartzwood Crasher. It attacked only with what was safe,
  for 2 a turn until round 8.

## The wasted removal (round 6)

Lathril cast **Putrefy targeting Théoden, King of Rohan**. The engine log shows that Oath of Eorl's chapter III had
already put an **indestructible counter** on Théoden. The observation the agent received said so too
(`"counters": {"indestructible": 1}` and the rules line "Indestructible"), so this was a reasoning failure, not
hidden information. Putrefy resolved and did nothing; Théoden kept attacking for the rest of the game. The removal
and targeting specialists ranked targets by value, and indestructibility *raised* Théoden's value.
**Fixed in `123dd5c`**: an effect that only destroys or deals damage now skips indestructible permanents, both when
deciding whether removal has a worthwhile target and when choosing the target.

## Commander damage (rounds 7–9)

Éowyn cast its commander in round 7. It was the only commander cast in the whole game, so the
"commanders arrive late" limitation clearly still applies. From round 8 Éowyn, Shieldmaiden attacked with double strike
and the Crown's bonus:

- R8: attacked Lathril with three creatures. The attack specialist marked it lethal ("~35"), and Éowyn alone dealt
  14 + 14 commander damage. Lathril went from 29 to −4.
- R9: attacked Wilhelt with seven creatures, again marked lethal, with 18 + 18 commander damage. Wilhelt went from 28 to −22.

Both attacks are what a strong player would do. The combat simulator saw the double-strike commander, knew that
21 commander damage is lethal regardless of life total, and committed everything once the kill was certain.

## The swing (rounds 9–10)

Éowyn's round-9 all-in attack left it at 4 life with no untapped blockers. Pantlaza had just hit it for 25 with
six creatures. On its own turn 10 Pantlaza cast **Wakening Sun's Avatar**. The board-wipe specialist valued it
"theirs 109.0 vs ours 0.0": it destroys every non-Dinosaur creature, and Pantlaza's board was all Dinosaurs.
Ten Éowyn creatures died. Pantlaza's eight attackers then dealt 36, Éowyn was eliminated, and Pantlaza won.

Was the all-in attack a mistake? Not here: the Avatar would have destroyed any blockers Éowyn held back. In
general, though, the agent judges an attack that eliminates one opponent without weighing crack-back from a
*different* opponent once the kill is certain. That is a known simplification (one turn of look-ahead, one
defender model).

## What this game shows about the agent

Worked as designed:
- Mulligan away a seven-land hand.
- Instant-speed removal on the opponent's turn.
- One-sided wipes cast only when they are one-sided: two in this game, both correct.
- Attacks routed to the weakest defender.
- Lethal and commander-lethal detection.
- Equipment use, token makers and haste ordering.
- A decision latency of about 1–2 ms.

Failed:
- The paid-mulligan rule (fixed).
- Removal aimed at an indestructible creature (fixed).
- Commanders still arrive late: only Éowyn's was cast, in round 7.

Barely exercised here: blocking under pressure (most attacks went unblocked) and counter-magic (none in these decks).
