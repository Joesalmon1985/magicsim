# Fast infrastructure first, then specialist parity for D (brief of 1 January 2027, evening)

GOVERNING since then. In the order given:

1. Complete and validate the faster headless simulation: the outstanding reproducibility issues, the benchmarks, the missing d-11 held-out games.
2. Once it is reliable it is the default for automated simulations; the previous implementation stays as reference and fallback.
3. Then the Pilot D Specialist Parity Programme below. Further decks and neural network training wait until parity is shown.

Work on one branch, few subagents, automated computation first, few tokens, commit verified progress regularly, no merge into main.

## Pilot D Specialist Parity Programme

**Aim.** D matches or exceeds each of the six original cEDH specialists (Blue Farm, RogSi, Hashaton, Kinnan, Sisay, RogThras), each on its own, in win rate, win speed and
combination execution, without losing its wider generalist capability.

1. **Benchmarks.** Freeze the strongest specialist for each deck and the present D as the baseline; keep every frozen build (d-7 and later). Matched comparisons change the focal pilot
   only: same lists, opponents and their versions, seats, library orders, opening deals, seeds, settings and limits. Not the old two-against-two swap. First 48 deals a deck: 12 each of
   seen interactive, unseen interactive, seen goldfish, unseen goldfish: 288 comparisons, 576 games.
2. **Report for each deck:** win rate, winning turns, win attempts and their conversion, missed wins, combination execution and variety, interaction and protection, resource development,
   mechanical and interface errors, decision time and cost. Include games nobody wins, crashes, draws and timeouts. Do not judge speed only by games both win.
3. **Learn from better decisions.** Where the specialist wins and D loses, wins earlier or plays better: find D's earliest demonstrably worse decision, not only the last turn. Take the state,
   legal actions, resources, candidate plans and consequences; where possible show by counterfactual simulation that the other decision is better. Classes: card knowledge, combination or synergy
   knowledge, tactical discovery, planning or sequencing, resource evaluation, strategic priority, execution, interface, computation. The specialist is not right merely because it won.
4. **Tests.** For each deficiency: a reproducible decision state; a failing test; the required outcome or the acceptable ones; a generalised repair; proof that D reproduces or improves the
   result; negative cases and variations with other cards and decks; the test stays for good. Tests check outcome, legality and resources, not one exact sequence. Never give D hidden
   information that the specialist could not see.
5. **Modular repairs.** Nothing written for one deck, seed or position: combinations into shared knowledge with an executable test, removal into removal evaluation, sacrifice costs and death
   payoffs, tutors, payment, protection, sequencing into the shared modules. Strategic preferences stay configurable. No architectural rewrite.
6. **Combination parity.** Audit every win and meaningful other route of the six specialists: assembling, tutors, infinite resources and their conversion, outlets, loops, protection, answers to
   disruption, other wins. Proven in XMage, not only in D's own simulation.
7. **Repeat.** Freeze each meaningful generation; compare, diagnose, test, repair, verify, compare. When development results indicate parity: larger evaluations on untouched deals. Never tune on a
   validation set and then call it unseen.
8. **Wider regression.** After each substantial group of repairs, and always before parity is accepted: the exact 159 matched deals of tr-w01 (with corrected replays), against the frozen D from
   before this programme and the strongest earlier D, reported for B2, B3, B4, B5 and cEDH; investigate regressions in combat, removal, commander synergy, ramp, non-combination wins, long games,
   decision time, reliability. Run the laws, combination and pilot suites. Then untouched held-out gauntlet deals.
9. **Done when:** every documented specialist combination shown in XMage; D matches or exceeds the specialist within reasonable uncertainty for each deck (first proposal: non-inferiority margin of
   five percentage points, with enough independent evidence); comparable speed and conversion; permanent tests for the deficiencies found; no meaningful regression in the gauntlets; acceptable
   cost. Until then no substantial expansion of the generalist.
10. **Operation.** Autonomous, automation before discussion and reading logs; playable pilots and frozen builds untouched; concise restart notes; multi-turn planning only where the evidence shows
    that a deficiency needs it.
