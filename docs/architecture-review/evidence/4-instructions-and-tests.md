# Evidence 4: instructions and tests

27 December 2026, branch `arch-review`, code at `ff190aee`. Nothing was changed, no game was started and the suite was not run (only collected).
Paths are relative to `docs/` unless a folder is given. "Working rules" is `AGENT-RULES.md` in the untracked folder `runs/handover-20261226` of the training checkout.

**In short**

* 1,460 of 7,638 tests (19 %) would hold unchanged for a quite different pilot. Another 603 would after their clause about the wording of the reason is cut. Together 27 %.
* Three properties checked over 129,132 recorded decisions of round 24 gave 40 violations: 38 searches took another card than the one they were sent for, and 2 payments the engine had undone were sent again unchanged. No payment named a source it could not use.
* The most troublesome instructions are resume pages that contradict themselves, the rules on branches and checkouts, and rules given in prose that nothing checks.

## Part A. Instructions

### Inventory

There is no `AGENTS.md`, `CLAUDE.md`, skill or Cursor rule in the repository, no CI and no commit hook. What an agent must obey is therefore whatever its prompt tells it to read.
`docs/` holds 246 Markdown files with about 613,000 words. Dates are the last commit.

| text | words | last changed | purpose | still true? |
|---|---|---|---|---|
| `briefs/architecture-review-v11.md` | 2,128 | 27 Dec | the owner's brief in force | yes |
| `briefs/tactics-and-strategy-v10.md` | 2,206 | 26 Dec | competence apart from strategy | yes, but two types of failure where v11 has three |
| `briefs/pilot-architecture-v9.md` | 1,659 | 26 Dec | shared modules, 96-game rounds | partly: line 19 rules out what v11 asks to consider |
| `briefs/`, 19 older ones | about 32,400 | 13 to 24 Dec | history | no, each was replaced; few say so at the top |
| `cedh/training/METHOD.md` | 2,095 | 26 Dec | how rounds and fixes are run | mostly; paused by v11 |
| `cedh/training/RESUME.md` | 3,548 | 26 Dec | where work stands | no: one day behind, eight layers of "before that" |
| `cedh/training/PROGRAMME.md` | 2,599 | 23 Dec | "standing instruction for every agent" (line 4) | no: roles, branch and round size are old |
| `cedh/training/FIX-GUIDE.md`, `REVIEW-GUIDE.md` | 337, 794 | 25, 26 Dec | repair and review agents | yes, repeated in the working rules |
| `cedh/training/INTERACTIVE-REVIEW.md`, `INTERACTIVE-SKILLS.md` | 1,321, 1,622 | 26, 25 Dec | reviewer's questions; list of skills | first yes; second reports rounds 16 to 18 |
| `cedh/training/FAILURES.md` | 22,883 | 27 Dec | generated from the ledger | yes, a test keeps it current |
| `cedh/training/FAILURE-TYPES.md` | 3,115 | 26 Dec | types 1 and 2 | outdated: counts 324 entries, the ledger has 411 |
| `cedh/training/FINDINGS.md`, `ISSUES.md`, `REGRESSION-REGISTER.md` | 25,317, 3,331, 1,476 | 19 to 23 Dec | registers before the ledger | superseded |
| `cedh/training/SCOREBOARD.md`, `ROUND-*`, `reports/` | 26,244, about 15,000, 85,291 | to 27 Dec | results | records, not instructions |
| `cedh/architecture/TACTICS-AND-STRATEGY.md`, `STRATEGIC-RULES.md`, `POSTURE.md` | 2,605, 4,100, 1,629 | 26, 27 Dec | design of the present choice layer | yes |
| `cedh/architecture/MODULE-CATALOGUE.md` | 3,840 | 27 Dec | shared operations | line 3 says nothing is implemented; several are |
| `cedh/architecture/AUDIT.md`, `CARD-CAPABILITIES.md`, `COMBO-CATALOGUE.md` | 14,685, 21,358, 5,274 | 20 to 23 Dec | first audit, card knowledge | audit superseded by `REVIEW-2026-12.md`; card knowledge kept |
| `cedh/HANDOVER.md` | 2,428 | 17 Dec | hand-over of 17 Dec | no |
| `cedh/HUMAN-PLAY.md`, `seeds.md`, `goldfish-gate.md` | 1,318, 2,871, 2,897 | 24 to 26 Dec | owner's games, seeds, benchmark | seeds yes (read by code); the others in part |
| `ARCHITECTURE.md`, `SPEC.md`, `REQUIREMENTS.md`, `README.md` | 1,422, 2,963, 1,046, 1,093 | 13, 14 Dec | the platform | describe the platform, not the present pilots |
| Working rules, `REPAIR-R24.md`, `REVIEW-R24.md` | 777, 678, 672 | 27 Dec | what agents actually got | in force until v11; **not in version control** |
| `cedh/{cards,combos,iterations,bluefarm,pods}`, `staple/`, `performance/` | about 204,000 | 14 to 24 Dec | knowledge and history | Magic knowledge kept; the rest is history |

A repair agent that reads what the working rules point to (working rules, `REPAIR-R24`, brief v10, `TACTICS-AND-STRATEGY`, `METHOD`, `FIX-GUIDE`, `FAILURES`) loads about 31,600 words before it opens code.
Of these, 22,900 are the ledger page.

### Contradictions and stale orders

| # | where | conflict |
|---|---|---|
| 1 | `cedh/training/RESUME.md:3` and `:9` | "Brief v5 applies … goldfish-only training" above "architecture programme of brief v9" |
| 2 | `RESUME.md:11` and `:38` | "the owner's word for round 23 is given" and, in bold, "Round 23 does not start before the owner says so" |
| 3 | `RESUME.md:24` and `:38`; working rules 4 and 22 | at most four agents, at most three, seven at work, up to six reviewers |
| 4 | `PROGRAMME.md:3` and `:54`; `METHOD.md:129`; `FIX-GUIDE.md:3`; working rules 2 | branch `cedh-agent-v1` with a worktree for each fix, against one branch, one tree, no worktree |
| 5 | `briefs/pilot-architecture-v9.md:14`, v11 line 15 | "separate branch", against the same "no other branch" |
| 6 | `RESUME.md:41-48` | six agents worked in checkouts of their own while the rule of one tree was in force |
| 7 | `METHOD.md:19`, `RESUME.md:15` | no round while a mistake is open, "no open entry"; the ledger has 35 open |
| 8 | `PROGRAMME.md:26`, `METHOD.md:12` | 24-game rounds against 96 |
| 9 | `tactics-and-strategy-v10.md:143`, working rules 16 | a 50/50 draw for each choice, against one drawn from the game's seed |
| 10 | working rules 9, 22, 23 | pilot code "OPEN", then not edited, then open: three states in one file |
| 11 | v11 section 2, `tests/test_failure_types.py` | three types of failure; the test accepts 1, 2 and mixed only |
| 12 | `pilot-architecture-v9.md:19`, v11 line 6 | "do not undertake a wholesale rewrite", against considering one seriously |

**Ambiguous.** "A repair is general … small" (working rules 10) names no measure, and 45 of round 24's 156 mistakes repeat the cause of an entry marked fixed.
"Row for row as before" (17) names no set of rows. "Goldfish play must not get slower" (10) and "no deck slower without a reason written down" (`METHOD.md:101`) are two different bars.
F-numbers mean one thing in `FINDINGS.md` and another in the ledger (`REVIEW-GUIDE.md:4`).

**Repeated.** No hidden information stands in at least 19 files, no change of deck lists in about 32, and the git prohibitions in three that agents are told to read.
Repetition has not been harmless: the copies on branches and agent counts drifted apart.

**Depends on memory.** Environment variables for deterministic runs, the exploration switch when round 24 is replayed (`REPAIR-R24.md`, last line), one process at a time, committing by file name, reading a file again before editing it,
telling a drawn choice from a mistake, asking which path chose the play, and looking for siblings of a repaired card.

### Which rules a check could hold

Cost: S is up to about 40 lines, M up to about 200, L more or a change of design.

| rule | today | check | cost |
|---|---|---|---|
| frozen reference files do not change | **enforced**, `test_reference_freeze` | - | - |
| winning and developing parts do not import interaction | **enforced**, `test_interact_separate` | extend to a full table of allowed imports | S |
| deck lists do not change | **enforced**, `test_baseline` | - | - |
| ledger well formed, page current, every entry typed | **enforced**, `test_failures`, `test_failure_types` | allow type 3 | S |
| held-out seeds and the owner's games stay closed | **enforced in the tools** that call `held_out.py` | test that every script opening a run calls it | S |
| Silas Renn is never cast; life limits | **enforced**, `test_rogsi_silas`, `test_life_limit` | keep as deck data | S |
| no unreachable code, no function defined twice, no swallowed error in tests | **enforced**, `test_no_dead_code`, `conftest.py` | - | - |
| no hidden information | tested at places | a view type without those fields; test that changing hidden cards leaves the answer unchanged | M |
| nothing for one seed, turn or board | prose | lint for literal seeds, game ids and turn comparisons in pilot code | S, some false alarms |
| only one module decides payments | prose | only it may build `mana_plan`; 20 modules under `csi/` contain the word today | S for the lint, L for the change |
| reasons are for people, not for code | prose | typed aim and target; lint against reading `rationale` | M |
| a repair is asked by every path | prose, main cause of returns | one gate that every action passes, with the property tests of part B | L |
| test fails without the repair | prose | script that reverts the source part of a commit and expects its tests to fail | M |
| siblings and a near case beside each row | prose | required fields in the ledger entry | S; quality stays a judgement |
| `baseline` answers as before | by hand, `pilot_replay.py` | fixed list of rows with a hash of the answers | M |
| goldfish not slower | by hand | fixed deals and a threshold | M |
| deterministic environment, one process, low priority | memory | one launcher that sets them and holds a lock | S |
| commit by file name, no stash, reset or push to `main` | memory | a worktree for each agent makes most of it needless; hook for `main` | S |
| no `setup.ps1` or Maven while a game runs | memory | the script itself looks for running games and refuses | S |
| no personal names in the public repository | prose, **already broken in 104 tracked files** | word-list test | S; cleaning up is separate |
| tactic or strategy; is this finding right | judgement | none: stays prose | - |

### Delete, merge, keep

* **Keep** v11 and the verbatim briefs as history, card and combo knowledge, `seeds.md`, `TACTICS-AND-STRATEGY.md`, `STRATEGIC-RULES.md`, and the reviewers' questions.
* **Merge** the working rules, `FIX-GUIDE`, `METHOD` sections 4, 6 and 8, and the live part of `PROGRAMME` into one versioned `AGENTS.md` of at most 600 words: what no check can hold, and the command that runs all checks.
* **Replace** `RESUME.md` with one page of present state, overwritten and never stacked. Git keeps the old ones.
* **Archive** (`docs/history/`, not to be read by agents): `PROGRAMME`, `HANDOVER`, `AUDIT`, `FINDINGS`, `ISSUES`, `REGRESSION-REGISTER`, round pages, reports, iterations, and briefs before v9 with one line naming their successor.
* **Do not hand out** `FAILURES.md` whole. A query by capability (`failures.py`) gives an agent the twenty entries it needs.

### A controlled experiment (designed, not run)

**Question.** Does shorter, checked guidance give as good a repair with less context?

| variant | what the agent gets |
|---|---|
| A, today | the seven texts above, about 31,600 words |
| B, short | one `AGENTS.md` (600 words) and the ledger entries of the capability |
| C, short and checked | B, with the rules also in one command that names the broken rule |
| D, control | task and code only |

**Tasks**, each on a fixed commit before the known repair, in its own checkout, with hidden tests taken from the real repair and its later returns:

1. A payment that takes a one-use source while a lasting one is unused, where the first repair missed abilities (F-225).
2. A target that does not follow its reason (F-001), which had 39 sightings.
3. A feature that tempts the agent to import interaction into a planner.
4. A finding that is strategy and must be left alone.
5. A review of one recorded seat with known mistakes and one false lead.

**Measures.** Hidden siblings passed; near cases kept; other tests broken; rules violated; task 4 left alone; tokens read and written; time to finish. Grading is by script, and by a reader who does not know the variant for tasks 4 and 5.

**Runs.** 5 tasks × 4 variants × 3 repeats = 60 agent runs with one model, in random order. Start with a pilot of 8 (tasks 1 and 4, all variants), which also measures the cost of a run.
Stop there if A and C differ by less than the repeats do. If only 24 runs can be afforded: tasks 1, 2 and 4, variants A and C, four repeats.
At three repeats only large differences show; the result is a direction and not a proof. The input for guidance alone is roughly 42,000 tokens a run in A and 1,000 to 3,000 in B (estimated at 1.33 tokens a word).
The total cost is unknown until the pilot has run.

## Part B. Tests as specifications

### What the suite is made of

7,638 tests are collected from 427 files (5 more need an engine or a live model). They come from 5,177 functions.
A script read each function with every helper and fixture it reaches, and sorted it. The first column counts tests, so a function with 24 parameters counts 24 times.

| what the test asks | tests | remark |
|---|---|---|
| a synthetic position | 2,840 | 2,475 of them ask an inner function, not the pilot |
| one recorded row | 2,277 | |
| a recorded row that the test edits (sibling or near case) | 1,015 | |
| tools, bridge, recorder, reports | 873 | not about how a pilot plays |
| a sequence | 424 | in a sample of 16, nine feed several prompts to one pilot; the others ask separate boards |
| a property | 209 | in a sample of 16, about five are real (random or whole domain); the rest only loop |

* **1,360 tests** in 264 files compare the words of a reason (1,297 without the tools).
* **4,285 tests** in 348 files depend on an inner module, function, or memory field of the pilot. 596 of them name something private (leading underscore), and 778 inner tests replace something by monkeypatch.
  This is why `firm`, `kin_named`, `sisay_r11_ahead`, `pace` and `new_hand` broke in this evening's refactoring.
* **Fixtures** hold about 2,430 recorded cases; 254 of them give more than one prompt.

**Slowest files** (last kept timings, seconds in one process; the sum is 8,385 s):

| file | s | file | s |
|---|---|---|---|
| `test_r21_older_turbo` | 388 | `test_r24_given_up` | 211 |
| `test_r24_wins` | 307 | `test_r22_settled` | 207 |
| `test_regression_scenarios` | 276 | `test_r22_lines` | 190 |
| `test_r21_lines` | 253 | `test_r24_interact` | 175 |
| `test_r21_develop` | 248 | `test_r21_planning` | 152 |
| `test_csi` | 228 | `test_r24_payment` | 150 |

These 12 files take a third of the time, 25 files half. Most of them ask the whole pilot, so their time is the pilot's.

### Which tests carry over to a different pilot

| class | functions | tests | for a new pilot |
|---|---|---|---|
| position in, answer out | 1,124 | **1,460** | unchanged |
| the same, but also reads the reason | 598 | 787 | 603 after that clause is cut; 184 check nothing else |
| whole pilot, but looks inside or sets an inner switch | 1,034 | 1,358 | position kept, assertion rewritten |
| forced tactics and pace | 22 | 274 | positions kept (data files); the judge reads inner state |
| inner function | 1,847 | 2,886 | lost, unless that function is taken along |
| tools | 552 | 873 | independent of the pilot |

**Error of the script.** On the random sample of 40 (`random.Random(11)`), the first version put 37 of 40 in the right class.
It called six functions "position in, answer out", and two of those were wrong because they set an old switch. It missed none among the other 34.
After that was repaired, a second sample of 20 from this class had 2 wrong. After that repair, a third sample of 20 had none that would not carry over, though one asks a stand-in opponent and not a pilot.
None wrong in 20 still allows about 14 % too many, and none missed in 34 allows some hundreds too few. The order of size, a fifth of the suite, is safe.

**Limits of the number**

* 161 of the 1,460 test older pilots, not the current six.
* "Unchanged" means it can be run, not that a good new pilot must pass. Many name one play, and some of those are judgements. Each needs a mark: rule, tactic or strategy.
* In cases with several prompts, the earlier prompts follow the old pilot's own answers. A new pilot may have answered otherwise.

**Consequence.** The experience lies mainly in the 2,430 recorded positions, the 411 ledger entries and the edited siblings, less in the assertions. A new implementation should first get one harness, `answer(position) -> action`, and these positions in it.

### Properties

"Now" means it can be checked on today's records. "Plan" means it needs a structured plan, which today is mostly text.

| # | property, stated precisely | data | now? | entries it covers (examples) |
|---|---|---|---|---|
| 1 | each ability of a source is used once in a payment; the source is ours and usable | position, payment | **yes, written** | F-172, F-222, F-307, F-407, each in part |
| 2 | a search takes a card that is eligible and is the one it was sent for, or states what changed | announcement, prompt | **yes, written**, from text | F-240, F-281, F-294, F-305 |
| 3 | an answer that was refused is not repeated while its cause stands | consecutive rows | **yes, written** | F-011, F-013, F-294, F-399 |
| 4 | after each step, the rest of the plan can still be paid, or the plan names the replacement | plan with costs | plan | F-003, F-016, F-017, F-018, F-042, F-381, F-410 |
| 5 | no step uses an ability that a permanent in play forbids | plan, card facts | in part | F-010, F-178, F-229, F-242, F-248 |
| 6 | target, mode and X at the prompt equal those of the decision unless the board changed | typed decision | in part | F-001, F-002, F-290, F-348, F-350, F-385, F-389 |
| 7 | a cast counts as done only when the stack or a zone shows it | rows, engine log | yes | F-011, F-399 |
| 8 | a finished plan has reached its objective in the game | plan, record | plan | F-233, F-237, F-293, F-315, F-402 |
| 9 | a plan ends as done, replanned or given up with a cause from a fixed list | plan life | plan | F-007, F-009, F-233, F-391, F-401 |
| 10 | a change in hidden cards does not change the answer | position, two runs | with the pilot | guard; no entry read |
| 11 | strategy settings change which plan is chosen, never the legality or steps of a given plan | plan, settings | with the pilot | guard |
| 12 | among payments with the same effect, no one-use source is spent while a lasting one that would do stays unused | position, payment, needs | in part | F-014, F-225, F-273, F-360, F-362 |
| 13 | mana made has a use before it empties | rows | yes, some false alarms | F-015, F-091, F-101, F-245 |
| 14 | a cast has an effect: a target, a card to imprint, a mode that works | position, card facts | in part | F-090, F-094, F-095, F-192, F-340, F-382 |
| 15 | an answer can stop what it is aimed at, and is not aimed at our own spell | stack, card facts | in part | F-048, F-064, F-068, F-263, F-316 |
| 16 | a card needed by the plan is not given up as a cost or discard | plan, prompt | plan | F-051, F-052, F-104, F-106, F-241 |
| 17 | permanents with the same name are told apart by id throughout | typed target | in part | F-290, F-385, F-406 |
| 18 | a loop shows a net gain each round and stops at its goal | plan, record | plan | F-147, F-201, F-378 |

Properties 1, 3, 7 and 10 to 12 do not depend on the deck. Entries of threat reading, development and choice of answer (118 of 411 by capability) are mostly comparisons of value; they stay as single positions or are strategy.

### The checker over round 24

`check_properties.py` in this folder imports nothing of the pilot. It read all 384 seats (129,132 decisions, 4.7 GB) in 12 seconds with the files already in memory.

| property | checked | violations |
|---|---|---|
| 1, payment | 11,859 plays with a payment plan | **0** |
| 2, search | 472 searches announced with a card | **38** (8 %) |
| 3, refusal | 11 plays the engine undid, 16,241 picks | **2** plays, 0 picks |

**Payment.** The first drafts reported about 300 cases. Those looked at were false alarms of three kinds: lands that Rain of Filth lets us sacrifice as well, Stonework Packbeast's repeatable filter, and floating mana "named" while tapping for mana.
With the rule stated by ability and not by source, and mana taps left out, none remain. As a test of the checker, a source was named a second time in 45 recorded payments; it caught 44.
So the pilots' remaining payment faults are bad choices (12), not impossible ones. The property does not check that the amount and the colours suffice.

**Search.** In 29 of 38 cases no card changed place between the decision and the prompt, apart from the searching card itself. The cast and the pick are decided by separate evaluations that disagree.
Nine of the announcements belonged to a committed or verified win, or to a next-turn win rated at 1.00. In two cases (`ia-seen-24` s3 row 39 is one) a committed win's search was answered by the general target rule.

**Refusal.** `ia-fresh-02` s0 rows 836 and 842 (Samut) and `ia-seen-22` s3 rows 63 and 73 (Chord of Calling, a committed win) sent the same payment again in the same turn.

**Ten checked by hand** (both refusals and eight searches drawn with `random.Random(11)`): all ten are true by the property's wording. How much they matter differs:

| case | reading |
|---|---|
| `ia-seen-10` s2 row 59 | sent for Watery Grave with a next-turn win rated 1.00, took Scrubland at a lower value: serious |
| `ia-seen-24` s3 row 39 | committed win's land replaced by a general rule |
| `ia-fresh-02` s0 row 842, `ia-seen-22` s3 row 73 | refused payment repeated |
| `ia-seen-01` s0 row 90, `ia-seen-13` s0 row 142 | sent for a piece, took Gilded Drake against a win by Sisay: the pick may be right, but the threat was already there at the cast |
| `ia-seen-05` s3 row 48, `gf-fresh-22` s1 row 10 | another dual land, small difference |
| `gf-fresh-22` s1 row 82 | both lands rated as winning: harmless |
| `ia-seen-20` s2 row 390 | Finale's named creature was not on offer: harmless, the aim was wrong |

**Not covered.** Property 2 sees only announcements of the form "card -> aim", and has to read them from the reason. That is itself a finding: the aim of a search is not a field of the record.

## What this suggests for the review

1. Make the plan's aim, targets, payment and end state typed fields. Eleven of the 18 properties wait for that or are only partly checkable without it.
2. Run the checker after each round: it takes seconds and needs no reviewer.
3. Build the `answer(position)` harness and move the 1,460 tests and the recorded positions into it before any new pilot is judged.
4. Mark each carried test as rule, tactic or strategy, so that a new pilot is not trained to copy the old one.
