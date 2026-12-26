# Training method v8: decision quality first

Carries out the owner's brief `docs/briefs/training-methodology-v8.md` (24 Dec 2026). Where this page and `PROGRAMME.md` differ, this page holds.
**Since 26 Dec 2026 the brief `docs/briefs/pilot-architecture-v9.md` leads**: architecture before single misplays, rounds of 96, validations of 192. Where it
and this page differ, the brief holds. Written review and roadmap: `docs/cedh/architecture/REVIEW-2026-12.md`.
Aim: pilots that are demonstrably better at playing Magic, not only winners of more simulated games. Six decks, lists unchanged, no new decks.

## 1. What is played

| | when | games | command |
|---|---|---|---|
| Development round | rounds 19 to 28 (ten) | rounds 19 and 20: 24, 6 goldfish and 18 interactive; rounds 21 and 22: 48, 12 goldfish and 36 interactive; **from round 23: 96**, 24 each of goldfish seen, goldfish unseen, interactive seen, interactive unseen (owner, 26 Dec 2026) | `train_round.py --layout dev96` (before: `dev24`, `dev48`) |
| Validation | once the main architectural changes are stable | 192, the same four groups of 48; the unseen half is held out | `train_round.py --layout val192` |
| Tournament (evaluation) | after rounds 23 and 28 | 60 interactive: all 15 sets of four decks, four games each, every deck once in every seat | `train_round.py --layout eval60` |
| Same deals, older pilots | with each tournament | the tournament's deals with frozen builds (section 5) | see section 5 |
| Scenario library | before every round and before a fix is accepted | positions and recorded moments, no full games | `scenario_suite.py` |
| Goldfish benchmark | before `main` moves, when pilot code changed | each deck alone on its 12 fixed deals | `goldfish_gate.py --benchmark` |

**From round 21 no round starts while a recorded mistake is open.** Each one is fixed with a test, or shown with numbers to be no mistake; "later" is no state. Every game of
a round is examined. A fix is checked on every row in the entry's `seen`, not only the newest.

Balance of `dev24` (`dev48` is two such blocks): 18 interactive games are 72 seats, 12 a deck, 3 in each seat. 6 goldfish games are 24 seats, 4 a deck, one in each seat. Pods are
chosen so that pairs of decks meet evenly in a round and over the rounds. Seen deals are the previous round's fresh ones with their own pods.

Balance of `dev96`: in each mode every deck plays 32 of the 48 games, 8 in each seat, so goldfish and interactive figures now rest on equally many games. Seen
deals are the previous round's unseen ones, filled up from earlier rounds. `val192` doubles every count.

Seeds: validations use 1763 and 1764, closed like the tournaments' until spent. Development rounds 19 to 28 use 1736 to 1745. Tournaments use 1761 and 1762, each once. **Tournament deals are held out:** no development round,
replay, scenario or fix may use them, the tools refuse them, and once a tournament is analysed its seed is spent and its deals may become seen deals.
A figure from a spent seed is never compared as if it were unseen. Reserved human benchmark games stay closed (`runs/human-*`).

## 2. What is measured

Win rate is reported, never used alone. Each deck gets the figures of brief section 2. Every figure is `n of N` with its own denominator and is either
**confirmed** (proved from the records or in the engine) or **suspected** (an automatic reading that can be wrong); the two are never added together.
What the tool cannot see is written beside it. A loss with reasonable decisions is not a fault: reviews may and should answer "nothing to improve".

- `runs/<round>/stats/quality.jsonl`: one line per item, `{cell, seat, deck, mode, metric, turn, rows, sure: "confirmed"|"suspected", note}`.
- `runs/<round>/stats/summary.json`, key `quality`: by mode and deck, for each metric `{n, of, confirmed, suspected}`.

Metrics: `win_available`, `win_recognised`, `win_attempted` (each the earliest own turn and table round), `win_done`, `win_disrupted`, `win_abandoned`,
`win_missed`, `win_misverified`, `attempt_protected`, `protection` (taken, missed), `disruption` (taken, missed), `recovery`, `unforced_loss`,
`payment_failed`, `wrong_target_or_mode`, `wasted_action`, `resources` (mana and cards left unused), `alternative_win`.

**The scorecard of brief v9** (`scripts/scorecard_v9.py`, printed by `round_stats.py`): one table a mode with a column a deck, in `summary.md` and under the key
`v9` of `summary.json`; the definition of each row stands below the tables. It keeps **execution** errors (the pilot did not do what it had decided, or missed what
the rules prove) apart from **judgement**, and what only hindsight shows in a row of its own. A *relevant decision* has at least two different legal answers, was
not answered by the harness and is not a step of a committed plan. "not measured" is never a zero. A target other than the first one named is only suspected.

- `runs/<round>/scorecard.jsonl`: every place behind a figure (cell, seat, turn, rows), to open the game there.
- `runs/<round>/rules.csv`: how often each rule decided, supported or vetoed, by deck, with the rules of the build's source that never fired. A rule whose text is
  put together at run time can be missing or listed as never fired by mistake: look at the code before one is removed.
- `--against <round>`: for each deck and figure better, worse or same. `yes` (p at most 0.01) or `hint` (0.05) by shuffling whole games between the rounds; `no` means
  these games cannot carry the conclusion, with the number of games it would take. Many figures are tested at once, so one `hint` alone proves nothing.
- `--out DIR` writes all files into another folder and leaves the round's own alone.

## 3. Incidents and the ledger of failures

`scripts/incidents.py <round>` reads every interactive game and lists incidents of the kinds in brief section 6: `runs/<round>/incidents.jsonl`,
`{id, cell, seat, deck, kind, turn, rows, sure, signature, failure}`. A `signature` names the behaviour (prompt kind, card, reason), never the deal.

`data/training/failures.json` is the ledger: one entry for each **distinct underlying failure**, `{id: "F-001", title, class, capability, decks, first_seen, seen: [..],
status: open|in_work|fixed|accepted_limit|no_mistake, commits, scenarios, note}`. Incidents with a known signature are only counted against their entry; time goes to new
ones. A fixed entry seen again is reopened. `docs/cedh/training/FAILURES.md` is generated from it.

`cause` says where the repair belongs, by the brief's eight causes: `knowledge`, `state`, `accounting`, `evaluation`, `strategy`, `planning`, `execution`,
`conflict` (two components that disagree). Every open entry has one. The repair goes to the cause, for every card and deck it covers; a new exception for one
card is not a repair.

`class` is one of: `engine`, `game_state`, `card_specialist`, `deck_planner`, `shared_planner`, `execution`, `threat_assessment`, `resources`.

Four turn-by-turn reports a round go on as before (`RESUME.md`, "Every round"), drawn before the start with `random.Random(<seed>).sample` over the sorted
interactive cells. Every losing seat is still judged by the five questions of `INTERACTIVE-REVIEW.md`, on what the pilot could see; hidden cards may be used
afterwards to ask what would have happened, never to blame the pilot and never in its decisions.

## 4. From a mistake to a fix

For every significant distinct failure:

1. What could the pilot reasonably know?  2. What was the right action or sequence?  3. A general improvement, never a deal, seed, turn or board.
4. Play the moment again in XMage.  5. Check what happened in the game, not what the pilot said.  6. Variations: fewer resources, an opponent's answer, a missing
piece, other legal targets.  7. The scenario stays in the library.

Two ways to play a moment again: `scripts/branch_replay.py` (the recorded game played again from its seed up to a decision, then the pilots take over, or one
answer is changed first) and a position (`scripts/line_bench.py`, engine patch 0011). A recorded prompt put to the pilot without an engine is the quick check,
marked `row`; it never counts as step 5.

Library: `scenarios/regression/*.toml`, format in `scenarios/regression/README.md`. `scripts/scenario_suite.py` runs all of it, one deck, or one capability.
Its rows run in the test suite; its engine positions run before each round. The older board sets (`scenarios/<deck>/`) belong to it.

## 5. Frozen builds

`data/training/frozen-builds.json` names them by commit: round 16's build (`762fc89`), round 18's (`363928f`) and one per tournament from then on. A frozen
pilot runs from an export of its commit in its own process, so old and new pilots can sit at one table (`commander_lab/agents/frozen.py`). With each tournament:
the same deals with the frozen build in all four seats, and mixed tables in which one seat is the new pilot and three are old, and the other way round. A pilot that
gains only against itself has not improved.

## 6. Before a fix counts

1. Tests of its own, near misses included.  2. Its scenarios pass, in the engine where the moment can be played.  3. Goldfish: recorded goldfish decisions compared;
every change explained; no deck slower without a reason written down.  4. The full suite on a clean export.  5. One commit per improvement, saying what stays open.
6. `main` moves by fast-forward only.

## 7. Shared capabilities being built (brief sections 4 and 5)

| capability | module | in short |
|---|---|---|
| A decision binds its execution | `csi/intent.py` | the mode, target, payment and order chosen for a purpose hold through the prompts that follow |
| Actions are checked | `csi/validate.py` | our own spells countered, a second equip, an unaffordable repeat, a mode or target against the reason, a spell that cannot do its job; exceptions by stated reason |
| A completed combination is seen | `scripts/win_audit.py`, after each round | not asked during play: tried and measured, see below the table |
| Later steps keep their means | `csi/reserve.py` | mana and colours, untapped permanents, cards on top, sacrifices, tutor targets, cards for other costs, shields, graveyard, limits and taxes |
| Interactive judgement | `csi/interact/` | main and second lines of opponents, the moment to act, who else can act, lethal combat, what is released when a player or a lock leaves |

**Completed combinations stay out of the pilots (25 Dec 2026).** A module that asked `data/combos/*.json` once for each board of our main phase was built, tried on
288 recorded seats (rounds 16 to 18, all six decks) and not committed:
- It found no win that the pilots of that day miss and that they lack a fix for in work. On Kinnan's 34 boards with endless mana and neither a win nor a set-up chosen,
  the proof search has no positions left after 1 to 17; eight times its bound gives the same answers.
- Its other use, no more mana once an engine stands, is what the set-up search does already. Blue Farm, RogSi and Hashaton never have endless mana on the board.
- It cost 0.4 % (RogSi) to 16 % (RogThras) of the thinking time; the aim was 1 %.

The offline audit asks the same catalogue after every round. A certain win it reports as not taken goes into `win_search.py` or the deck's own search as a missing
shape, or is a fault of the reader (two were).

Interactive rules stay in their own modules and the master controller chooses between winning, developing and interacting (`tests/test_interact_separate.py`).
Frozen reference files do not change (`tests/test_reference_freeze.py`).

## 8. Who owns which files

One branch, `wip/arch-mig`, one work tree. An agent changes only its own files and asks the owner for a hunk elsewhere. Never `git add -A`, `git stash`, `git reset`,
`git checkout` of files or a new branch; commit by named path, or by a patch applied to the index when another agent has edits in the same file.

| part | files |
|---|---|
| Rounds, tournament, frozen builds | `scripts/train_round.py`, `scripts/tournament.py`, `commander_lab/agents/frozen.py`, `data/training/frozen-builds.json`, `docs/cedh/seeds.md` |
| Quality figures | `scripts/scorecard.py`, `scripts/scorecard_v9.py`, `scripts/round_stats.py`, `scripts/quality.py`, `scripts/win_audit.py`, `scripts/{kept_promises,undone_casts,self_losses}.py` |
| Incidents, ledger, review guides | `scripts/incidents.py`, `data/training/failures.json`, `FAILURES.md`, `INTERACTIVE-REVIEW.md`, `REVIEW-GUIDE.md` |
| Goldfish benchmark | `scripts/goldfish_gate.py`, `scripts/gate_compare.py`, `docs/cedh/goldfish-gate.md` |
| Playing a moment again | `scripts/branch_replay.py`, `commander_lab/agents/scripted.py` |
| Scenario library | `scripts/scenario_suite.py`, `scripts/line_bench.py`, `scenarios/regression/` |
| Shared capabilities | the modules of section 7; call points in `player.py` and `specialist.py` by agreement |
| Overall plan, round pages, reports index, `main` | the coordinating session |

The machine is shared with the owner's own programs, which are left alone. At most one light process an agent, below normal priority, checked, stopped by recorded
PID only. Engine games only when the coordinating session gives the slot, never while a round runs, and never while the owner plays unless they ask for it.
No engine rebuild, `setup.ps1` or `mvn` while a `commander_lab play` or `race.py` process exists.
