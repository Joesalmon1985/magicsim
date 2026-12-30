# Pre-mortem: it is 24 hours later and the new pilots are still weaker

30 December 2026, before any planner code. Asked for by the owner. The deliverable is better play, not a finished architecture.

## Why it failed, most likely first

| # | What went wrong | Why it is likely (evidence) | What we do instead |
|---|---|---|---|
| 1 | **We built deeper planning, and the pilots lost for another reason.** | In 36 sampled turns every way to play the turn, each followed by a look at the next, held no set-up for a win that the pilot had not found. In 34 of 39 turns seen whole it already played what its own valuation likes best | First repair what is shown to lose games: wins not recognised, answers that miss their target, valuation. Deeper search only after a test shows it finds something |
| 2 | **We measured with the pilot's own eyes.** | "Ready to win" and "its search is large enough" in round A were judged by the new planner. The old pilots see a win at the start of 28 of 43 turns the new ones won (35 with set-ups); the new planner sees one in 38 of 94 the other way round | Every measure needs an outside judge: XMage, the old pilots, or a game played from there |
| 3 | **We threw away what the old pilots know.** | They hold months of repaired cases: endless-mana lines through Sisay, digging with Kinnan, drawing on with probability | Take their wins as the answer book: positions first, code second. A rule moves over with its test |
| 4 | **The tests passed and the play did not change.** | It happened: laws and goldfish looked good before round A, while a fault on every opponent's spell stood there | A milestone counts only with decisions that changed in play, shown with position and result |
| 5 | **Green on the cases we looked at.** | 34 known cases are easily fitted | Cases are split before work: about half to work on, half closed until the end; each has an opposite case; new deals at each gate |
| 6 | **A great valuation or search that is too slow.** | Worst decision 47 s; a look at next turn for each end costs up to 6 s | A budget for each decision, counted at every gate: 95% under 0.25 s, never above 10 s |
| 7 | **The position we planned in was not the real one.** | Over 13,000 plays 464 differed, 209 of them with nobody acting (1.6%) | Good enough to build on. Count it at every gate; it may not rise |
| 8 | **Framework first.** | The roadmap lists three new modules, a ledger and assessments before a decision changes | None of them until a slice needs it. No card classification, no search for new combos |
| 9 | **Noise read as progress, or progress as noise.** | Luck alone moves 96 games by ten wins | Exact replays from one position with one seat changed; whole rounds only at a gate |

## The checks, each by itself
| Check | How | Judge |
|---|---|---|
| Discovery | Are the plays of recorded wins and of the engine's list of legal plays among those the pilot lists? | XMage, old pilots |
| Projection | Position after a play against the engine's | XMage |
| Valuation | Does the higher valued of two turns from the same position win more often? | games |
| Execution | Of plans begun and not answered by others, how many end as planned? | XMage |
| Cost | Time for a decision, median, 95%, worst | clock |

## The slice, and where we stop
**Slice 1: find and finish a win that is there.** From the plays on offer, through search, to the win carried out in XMage, for the decks we have. No new module unless this needs one.

| Gate | Must be shown | Otherwise |
|---|---|---|
| **G0** Is it the pilot? | One seat handed over as its winning turn begins: the new pilot wins clearly less often than the old one, the other way round | Finding wins is not the cause; go to preparation (handover one turn before) and valuation |
| **G1** Discovery | Of the closed half of missed wins the new planner sees at least half as many again as before; no win is claimed that XMage refuses | Stop; look at the model of plays, not at depth |
| **G2** In play | The same handover games: conversions rise by at least a third of the gap; none of the wins it had is lost beyond chance. **Set before playing:** the 50 turns on which the new pilots won 22 (44%), the old ones 69% the other way round; at least 27 of 50 are wanted | Undo it. No further building on top |
| **G3** Table | 96 games new against old on unseen deals: at least 40% of the wins (round A: 29%) | Stop, and put the choice to the owner: old pilots, or another way |

Only after G2: valuation of turns, then plans over several turns, each with its own gate. Planning over turns is begun when a test shows positions where it finds a better play; none has been shown yet.

Every report names decisions that are now better, with the position and what XMage did.

## Results so far (30 December)
G0 done. **G1 not met as written** (+27%, asked +50%). **G2 passed**: 29 of 50, asked 27, none lost. Figures and the seven turns: [root cause analysis](../rca/README.md). Next: plans that outlive harmless differences, then G3.
