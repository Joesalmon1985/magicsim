# Independent win audit: summary

Correction, 21 Dec 2026: with Hedge Maze entering tapped (data/combos/kinnan.json) Kinnan's certain wins are 4 of 14, not 4 of 15; the table below
is as first measured.

Games read: 24. Run time 13 s. Source: runs\tr-r09m4.
This file holds counts only (no hands, libraries or per-deal lines). The positions are in the SPOILERS file next to it.

Unit: one (seat, round). A win is *taken* when that seat wins the game in that round. *Certain*: the catalogue line uses only deterministic
rules. *Likely*: it relies on a gamble. *Strong*: the line leaves at least one finite mana unspent, so the finite-mana approximation (each source
once, no Signet filtering, no life payments) is not what decides it.

## Conversion of certain wins

| deck | seats | own turns | certain available | taken | conversion | strong available | taken | strong conversion | likely available | taken |
|---|---|---|---|---|---|---|---|---|---|---|
| kinnan | 24 | 114 | 15 | 4 | 27% | 15 | 4 | 27% | 0 | 0 |
| sisay | 24 | 111 | 10 | 6 | 60% | 10 | 6 | 60% | 0 | 0 |
| bluefarm | 24 | 114 | 14 | 9 | 64% | 13 | 9 | 69% | 1 | 1 |
| rogthras | 24 | 111 | 11 | 4 | 36% | 11 | 4 | 36% | 0 | 0 |
| all | 96 | 450 | 50 | 23 | 46% | 49 | 23 | 47% | 1 | 1 |

## Wins available and not taken, by failure type

Recognition: the pilot never planned a win. Execution: it planned one (or ran the engine) and did not finish. Engine: an action was accepted and did nothing, was not offered, or the game errored.

| deck | recognition (certain / likely) | execution (certain / likely) | of which planned a verified win / engine only | engine (certain / likely) | certain misses where the seat won a later round |
|---|---|---|---|---|---|
| kinnan | 9 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 |
| sisay | 1 / 0 | 3 / 0 | 1 / 2 | 0 / 0 | 0 |
| bluefarm | 3 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 2 |
| rogthras | 2 / 0 | 0 / 0 | 0 / 0 | 5 / 0 | 4 |

## Liveness of engines and outlets (own turns)

| deck | own turns | unbounded engine live | outlet reachable | win available (any tier) | win only at instant speed on another turn |
|---|---|---|---|---|---|
| kinnan | 114 | 19 | 34 | 15 | 0 |
| sisay | 111 | 10 | 35 | 10 | 1 |
| bluefarm | 114 | 0 | 46 | 15 | 0 |
| rogthras | 111 | 11 | 42 | 11 | 0 |

## How far to trust it

| deck | wins the seat actually took that the audit did not flag | rounds with no win found but one appears with two extra mana | rounds where the search hit its limit |
|---|---|---|---|
| kinnan | 0 of 4 | 5 | 0 |
| sisay | 0 of 6 | 4 | 0 |
| bluefarm | 0 of 10 | 10 | 0 |
| rogthras | 0 of 4 | 2 | 0 |

A taken win the audit did not flag is a gap in the catalogue or the reader (the audit missed a legal win). A near miss is a weak negative.

## What the script cannot judge

- Opposing interaction: the catalogue assumes goldfish play. A win the audit calls available could have been stopped at a real table.
- Finite mana is approximate: each source once, no Signet filtering, no life payments, no hand-size or damage from painlands. A `no win` is weaker evidence than a `win`.
- Library order is never assumed: a line that needs a specific card from the library counts it as findable; gambles are marked likely.
- Only priority decisions with an empty stack are sampled, and only when the visible cards changed. A win that appears only in response to a stack object, or only after mana is made inside one set of cards, can be missed.
- Planning and execution are told apart from the pilot's own rationale text and the next decision's state. Where the text is silent the verdict falls back to recognition; the rows are quoted in the SPOILERS file for a human to overrule.
- `engine` is inferred (accepted action, nothing changed; or the pilot says it was not offered). It cannot tell an engine bug from a payment the pilot chose badly.
- A win taken in a round is credited to the seat that won; a seat that killed some opponents in the round and not all is a miss.
