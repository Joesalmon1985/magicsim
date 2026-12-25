# Round 21: what was done before it

Written 25 December 2026, when work changed from many agents at once to one at a time.
Verdicts and findings: `CommanderAILab-perfbase/runs/tr-r20/verdicts`. Row = seat:row.

## In for round 21 (done by the lead on 25 December, each with a test and its recorded row asked again)

Birgi as a tap source (F-180), the fetch land held for a drawn card (F-186), a step of the own plan in goldfish (F-192), bargained Beseech (F-189), what is
given up for a free spell (F-190, F-065), the reserve that blocked whole turns (F-175), The One Ring before a lethal attack (F-174), RogThras's Veil and
Otawara (F-161). Compare builds with `scripts/pilot_replay.py --dump` and `--against`.

## Settled before round 21 (25 December, evening)

The owner asked that no round starts before the mistakes of all earlier rounds are dealt with. All 199 entries of `FAILURES.md` are closed: 187 fixed, 11 shown to be no
mistake, 1 limit accepted. The points this page once put off are among them; the four without a number were asked again: the attack-step ritual, Mana Vault before
Sol Ring and the first-turn Rite of Flame are played right today, and Faerie Mastermind now waits for the end step (F-074).

Known limits, not mistakes on record: holding a whole turn's mana against a win 1.0 to 1.75 turns away has not paid at any price tried; the value of draw engines
(`csi_engine_draws`) is one figure for all; `csi/turbo_far.py` is a draft that nothing calls; the Breach line in our end step (F-146) has not been played in the engine.

## From the engine replays of 25 December (runs/branch-v9-*, commit 60f977d)

- Every fix replayed did what it promised at its moment. `p239:1,GREEN` pays Training Grounds through Talon Gates; `mana:p239:1` floated first is refused.
- **Hullbreaker Horror's trigger got no mode** when Mental Misstep stood against Kinnan's Sol Ring (branch-v9-kinnan, row 105, "no further mode"): its first mode returns a spell we do not control. RogSi then turned Kinnan's Force of Negation onto the Sol Ring. Before or with round 21 if small.
- Open: whether RogThras still wins tr-r17-gf-fresh-03 on its turn 4 (a better RogSi wins first).
