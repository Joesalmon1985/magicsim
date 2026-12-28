# 7. Interface tests, before and after the repairs

28 December 2026. 28 scripted conversations with bridge and server, with no pilot (`tests/interface/`, `scripts/interface_test.py`). The judge is the server's own event log. All cases share one engine and take about three and a half minutes.

- **Before**: engine patches 0001 to 0025, the classes in use until now. **14 of 28 pass.**
- **After**: with patches 0026 to 0031. **28 of 28 pass** (27 in one run; case 23 was written later and run alone on both).

Seven of the 14 failures before are only a missing receipt: the play itself was right. They are marked "play right".

| Case | Before | After |
|---|---|---|
| 01 Exact sources pay | no receipts; play right | pass |
| 02 Dual land, second colour | pass | pass |
| 03 Land's second ability named | **A**: "no mana source left", {R} owed | pass |
| 04 Starting Town under a tax | **A**: "no mana source left", {B} owed | pass |
| 05 Filter with its cost named | pass | pass |
| 06 Sisay pays for herself | **B**: "no mana source left", {G} owed | pass |
| 07 X from pool and lands | pass | pass |
| 08 X that cannot be paid | no receipts; play right | pass |
| 09 Second mode | pass | pass |
| 10 Mode asked while a plan is held | pass | pass |
| 11 Two targets, then no more | pass | pass |
| 12 "No" to a required target | accepted, first target taken | pass (`required_target`) |
| 13 Convoke with named creatures | no receipts; play right | pass |
| 14 Tax after a convoke | **C**: "the mana plan did not pay the whole cost" | pass |
| 15 Pitch a card | pass | pass |
| 16 Cast from the graveyard | pass | pass |
| 17 Ability with a sacrifice | no receipts; play right | pass |
| 18 Float, then spend | no receipts; play right | pass |
| 19 Lion's Eye Diamond in response | pass | pass |
| 20 Order of two triggers | pass | pass |
| 21 "May" trigger | pass | pass |
| 22 Sixty answers in one main phase | pass | pass |
| 23 Three rounds by escape, exiled cards asked for | pass | pass |
| 24 Unknown id | pass | pass |
| 25 Late answer | taken for the next prompt | pass (`stale_prompt`) |
| 26 Countered by an opponent | no receipts; play right | pass |
| 27 Target gone | no receipts; play right | pass |
| 29 Real cost under a tax | not told | pass (`costs_now`) |

## What was repaired

| Patch | Repair | Old pilots |
|---|---|---|
| 0026 | A: the ability index of a plan reaches the server | plans with an index get the ability they name |
| 0027 | B: a permanent may pay for its own ability, if the plan names it | only plans cancelled before |
| 0028 | C: a used-up plan ends with its own payment | such a tax is paid, not cancelled |
| 0029 | prompt numbers; strict answers | nothing unless sent |
| 0030 | receipts | a new field only |
| 0031 | cost now of each offered play | nothing unless switched on |

## What the tests showed besides

- After "no" to a further optional target (Rapid Decay, two of three) the engine asks once more. One "no" is not enough.
- Auto-pay taps lands before it uses floating mana, so mana can be left in the pool. A plan with `pool` entries avoids that.
- A target that is the only legal one is chosen by the bridge and never asked.

## The old pilots on the new classes

Two seeded games of four old pilots (`pod-six-v1`, seed 20261228) were played on both sets of classes, 2,346 decisions in each set. Game 1 is identical. In game 2 every decision, board and result is the same except for the numbers of some objects: the engine asks five questions fewer, since a named ability needs no picker, so later ids are lower. So neither game met a fault whose repair changes the play. Two games are a small sample.

## Not covered

- A card that leaves and returns (28 in the plan) keeps its id: the bridge names objects by card, and no patch changes that. So there is no such case.
- Prompts replaced before their answer, and a bridge at its interaction limit, cannot be made on demand from outside.
- Costs that need a choice first (X, kicker, alternative costs) are not in `costs_now`; the receipt has them afterwards.
