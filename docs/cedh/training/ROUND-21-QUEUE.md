# Round 21: what is still to do

Written 25 December 2026, when work changed from many agents at once to one at a time.
Verdicts and findings: `CommanderAILab-perfbase/runs/tr-r20/verdicts`. Row = seat:row.

## In for round 21 (done by the lead on 25 December, each with a test and its recorded row asked again)

Birgi as a tap source (F-180), the fetch land held for a drawn card (F-186), a step of the own plan in goldfish (F-192), bargained Beseech (F-189), what is
given up for a free spell (F-190, F-065), the reserve that blocked whole turns (F-175), The One Ring before a lethal attack (F-174), RogThras's Veil and
Otawara (F-161). Compare builds with `scripts/pilot_replay.py --dump` and `--against`.

## Left out of round 21, first for round 22

- Pact of Negation for a win found by the development search (F-188): tr-r20-ia-fresh-05 s0:137-140, Into the Flood Maw at our commander.
- One graveyard land counted twice for Deathrite Shaman (F-172): ia-fresh-04 s2:116-126, a certain missed win.
- The payment leaves what the strategy holds (ia-seen-09 s1:27-34, Boseiju); Lotus Petal beside An Offer You Can't Refuse (ia-fresh-06 s1:158, 173).

## Later rounds

- Value of draw engines (`csi_engine_draws`, 1.5 cards per cycle); Necropotence with an extra turn or flash win at the end step (ia-seen-07 s3:174-245).
- Attackers whose mana the plan needs (ia-fresh-09 s1:158-168); attackers spread for Tymna (gf-fresh-03 s0:63-66); mana and land drop kept for Tymna's draw (gf-fresh-03 s0:53-57, ia-fresh-02 s2:67).
- The One Ring unused (ia-seen-08 s2:246-305); Mana Vault paid in the upkeep and cast before Sol Ring (ia-fresh-06 s2:6-8, 115-119); rituals burned for nothing (ia-seen-03 s1:14-16, ia-fresh-03 s2:40-42).
- Redirect at a mana untap in a win (ia-seen-01 s1:87); Copy Enchantment with nothing to copy (ia-fresh-08 s1:60); routes a deck does not hold (F-137, 4 lines in `context.py`).
- Opponents' clock: attempts follow 30% of looks at 1.0 to 1.25 turns and 17% at 1.25 to 1.75, so the cut at 1.0 is wrong; no price tried for holding beat today's rule. 138 of 1,175 turns tapped out with an answer in hand, 510 had no counter at all.
- Primers, measured without opponents: P-18 and P-19 no change.
- `csi/turbo_far.py` with `tests/fixtures/rogsi-round16-rows.json` (ritual into Necropotence, F-035): draft, unreviewed, not called.

## From the engine replays of 25 December (runs/branch-v9-*, commit 60f977d)

- Every fix replayed did what it promised at its moment. `p239:1,GREEN` pays Training Grounds through Talon Gates; `mana:p239:1` floated first is refused.
- **Hullbreaker Horror's trigger got no mode** when Mental Misstep stood against Kinnan's Sol Ring (branch-v9-kinnan, row 105, "no further mode"): its first mode returns a spell we do not control. RogSi then turned Kinnan's Force of Negation onto the Sol Ring. Before or with round 21 if small.
- Open: whether RogThras still wins tr-r17-gf-fresh-03 on its turn 4 (a better RogSi wins first).
