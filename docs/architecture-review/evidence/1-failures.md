# What failed, and what keeps returning

Data: `failure-types.jsonl`, 567 lines: 411 register entries and 156 findings of round 24. All were read and judged by hand. Counts come from its fields unless another source is named. A finding may repeat an entry, so totals are records, not distinct faults.

## How the types were drawn

- **Interface**: the present position, stack or mana was misread; objects were confused; a later prompt was answered by something other than the plan; the engine or bridge did not offer, ask or report; an undone cast went unnoticed.
- **Tactical**: the position was read rightly, but the tactic was not found, was modelled wrongly, or was stopped by another part of the pilot.
- **Strategic**: both ways were open.
- **Uncertain**: the text does not decide it, or the finding was wrong.

## Failures by type

| | tactical | interface | strategic | uncertain | all |
|---|---|---|---|---|---|
| Register | 306 | 70 | 28 | 7 | 411 |
| Round 24 | 105 | 25 | 22 | 4 | 156 |
| **Both** | **411 (72%)** | **95 (17%)** | **50 (9%)** | **11 (2%)** | 567 |
| of these, no fault after all | 0 | 0 | 13 | 8 | 21 |

The interface share depends on the border. Without `position_misread` it is 69; with the 32 tactical records that have interface as secondary cause it is 127. So: 12% to 22%.

By deck, no-fault records left out (an entry counts for each of its decks): RogSi 187, Blue Farm 134, Hashaton, Kinnan and RogThras 105 each, Sisay 86. The interface share is 14% to 22% in every deck.

## Recurring failures

`after_repair` means: seen in a round whose build already held a commit listed for the entry, or marked "same" by a round 24 reviewer. The commit may have been a partial repair.

| | tactical | interface | strategic | uncertain | all |
|---|---|---|---|---|---|
| Register entries back after a repair | 90 | 15 | 9 | 1 | **115 of 411 (28%)** |
| Round 24 findings, same cause | 35 | 4 | 4 | 2 | **45 of 156 (29%)** |

27 entries came back in three rounds or more. F-001 (target does not follow the reason), F-011 (unpayable casts) and F-074 (mana of a held answer) came back in eight each, F-091 (ritual without use) in seven.

## Structural causes

Tactical and interface records only.

| cause | register | round 24 | after repair |
|---|---|---|---|
| valued wrongly | 101 | 13 | 36 |
| not proposed or searched | 61 | 19 | 20 |
| card knowledge missing | 44 | 9 | 15 |
| payment choice | 42 | 8 | 17 |
| **rule in one of several paths** | 16 | **27** | **22** |
| overridden or vetoed | 22 | 16 | 7 |
| prompt answered apart from the plan | 26 | 10 | 6 |
| planning model wrong | 17 | 13 | 7 |
| position misread | 21 | 5 | 7 |
| stale or lost note | 11 | 5 | 3 |
| engine or bridge gap | 10 | 2 | 4 |
| object identity | 5 | 3 | 0 |

**The two columns differ for a reason.** The register mostly records symptoms; round 24 also records the cause found in the code. Where the code was read, "rule in one path" leads. It explains 15 of the 45 findings that returned: a check existed but was not asked in goldfish mode, below a priority level, with a non-empty stack, for abilities, for a commander (offered as "activate"), or for another deck. "Valued wrongly" in the register probably hides more of these.

## Repairs

- **Closed wrongly:** 55 closures were checked again: 36 hold, 14 were too narrow, 5 repaired nothing. That is 19 of 55 (35%). Of the interface closures 6 of 16 failed. 356 entries were never audited.
- **Repairs that damaged repairs:** at least 16 commits since 23 December say they restore something a recent change broke or undid: 6e594800, 6b6293b2, 0ab367fa, 8f19e679, 4b46fd78, cccc25dc, 220e698d, 4386d9d0, 057b20c6, 8d872ea0, 55a00df7, 2e406afb, 59eb11f7, aa2c05f2, c88f9a20, 65a05662. Ten are from 27 December. A minimum, from commit messages; some are merge accidents.
- R24-021 was caused by the repair of F-373.

## A fault in our own record

All 129,132 decisions of round 24 are stored with `accepted: true` and no `engine_error`. Yet the statistics of the same round count 11 undone casts, found by a script afterwards. Two examples:

- `ia-seen-22` seat 3: Chord of Calling at row 63 is taken back; row 73 sends the identical payment and it is taken back again.
- `ia-seen-15` seat 3: Necropotence at row 268 is gone from the stack and the list at row 269.

`seat.py` sets `accepted` when the call raised no error, not when the action took effect. A rejected action is therefore recorded as successful, which the brief names as something that must be impossible.

## What the numbers cannot show

- Reviewers were asked for tactical errors. An interface fault is seen only where it cost something visible. Bridge patches 0001 to 0021 repaired engine and bridge matters, and most have no register entry.
- Rounds had 24 to 96 games, and strategy was drawn from the seed only in round 24. Counts per round are no trend.
- An entry is a broad title with 1 to 44 sightings. Broad titles return more easily.
- "Kin" (59 findings) is a reviewer's judgement; the true share of returning causes lies between 29% and 67%.
- Confidence is high for 262 of 411 tactical and 74 of 95 interface records. For most register entries I read the text, not the code.

**Second reading.** `random.Random(11)` drew 20 records. A separate agent judged them from the text without seeing my answers: type 20 of 20 the same, structural cause 13 of 20. Three of the seven differences only concern the label of a strategic record. So the types are usable and the structural counts are rough. Both readers are language models with the same definitions, so the agreement may flatter.

## Properties that would have prevented the most

Field `property`; tactical and interface records only. One property per record, by its main cause; an upper bound that assumes full enforcement.

| | property | records | returned | examples |
|---|---|---|---|---|
| P1 | No turn ends while a bounded search finds a win or a clearly better use of the idle mana | 80 | 20 | F-035, F-383, R24-078 |
| P3 | Each card in the decks has a tested description of cost, modes, conditions and effect | 53 | 15 | F-075, F-063, R24-143 |
| P5 | An answer is cast only if the opponent's win is really later in the position after it | 51 | 12 | F-069, F-316, R24-043 |
| P2 | A payment is legal, uses no source twice, and leaves later steps and held answers payable if any payment can | 50 | 17 | F-016, F-362, R24-142 |
| P4 | The same question gets the same answer in every mode, deck, priority level and kind of action | 43 | 22 | F-080, F-091, R24-113 |
| P6 | No step of a chosen plan is vetoed or replaced without a recorded reason and a new plan | 38 | 7 | F-003, R24-038, R24-053 |
| P7 | Every prompt after a decision is answered from that decision | 36 | 6 | F-001, F-350, R24-123 |
| P12 | A development play is not worse than another on offer by the pilot's own measure | 34 | 15 | F-111, F-112 |
| P9 | The planner's position after a step equals the engine's | 30 | 7 | F-293, R24-114, R24-128 |
| P10 | Locks, taxes, tapped state and the whole stack are read once and used by all | 26 | 7 | F-178, F-242, R24-018 |
| P8 | A dead card is given up before a live one | 19 | 8 | F-103, F-130, R24-134 |
| P13 | A note ends with its plan, and public knowledge is kept | 16 | 3 | F-305, R24-109 |
| P14 | What our own rules call payable is offered by the engine, or the gap is reported | 12 | 4 | F-325, R24-030 |
| P11 | A tutor takes a card that can be used in time | 10 | 1 | F-338, R24-104 |
| P15 | Objects are named by id, never by name or text | 8 | 0 | F-385, F-406, R24-019 |

P2, P4, P6, P7, P9, P10, P13, P14 and P15 can be checked by a machine on positions or records: **259 of 506** tactical and interface records. P3 can be checked in part. P1, P5, P8, P11 and P12 need a judge of value, so a new architecture alone will not remove them.

## Candidates for the prototype

Records: `runs/tr-r24-<cell>/` in the CommanderAILab-perfbase checkout; rows are lines of `decisions/seatN.jsonl`.

| | case | why |
|---|---|---|
| Tactical 1 | R24-078 (F-403), RogSi, `ia-seen-23` seat 3, rows 48, 53 | Ritual, search and big draw must be paid as one plan; returned after repair |
| Tactical 2 | R24-038 (F-196), Sisay, `gf-fresh-11` seat 1, rows 56 to 75 | Another part plays the land that a verified win needs later |
| Tactical 3 | R24-136 (F-049), Blue Farm, `ia-fresh-18` seat 3, rows 134 to 142 | A payable shield is left out of a win; returned after repair |
| Interface 1 | R24-077 (F-012), Kinnan, `ia-seen-22` seat 3, rows 63 to 75 | The same refused payment is sent twice and recorded as accepted |
| Interface 2 | R24-052 (F-011), Hashaton, `ia-seen-15` seat 3, rows 268, 269 | A payable spell is undone; the unfinished cast taxed itself |
| Interface 3 | R24-019 (F-385), RogThras, `ia-seen-07` seat 3, rows 223, 224 | The target is read from words in the reason; an opponent's land is untapped |

First choice: Tactical 1 and Interface 1. Today's branch reports all six repaired, so the prototype must be compared with the round's build (dbbcc737) as well as with today's.
