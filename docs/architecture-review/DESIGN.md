# The new pilot: design (28 December 2026)

Built beside the old pilots, in `commander_lab/pilot/`, on branch `arch-review`. The old ones stay as they are and are the measure (`v11-reference`).
The brief is `docs/briefs/architecture-review-v11.md`; the evidence behind each choice is in `evidence/`.

## 1. The idea in one paragraph

The old pilot chooses a play as a choice plus a sentence, and decides target, mode, search and payment again afterwards, in other code. The new one has **one object, the Action, which holds all of that from the start**, and **one model of the game, from which every fact is read**. A planner searches that model and returns a few whole plans, each for another aim. Strategy picks one plan and nothing else. The executor carries it out step by step, answers every later prompt from the Action, and compares the board after each step with what the plan foresaw. On a difference it throws the plan away and asks for new ones.

## 2. Where this departs from the brief, and why

- **Not every plan is long and exact.** Opponents act and cards are drawn, so an exact plan is worth having only as far as the model can see. A plan ends at its first unknown (a draw, an opponent's choice). A win plan is complete; a development plan covers this turn. This removes most "recovery options": recovery is planning again from the real position, which must therefore be cheap.
- **No rich web of state machines.** Two are explicit: the conversation about one Action, and the plan in progress. All else is a pure function of the position.
- **No vetoes.** A bad play is not proposed and then forbidden. It is illegal in the model, or its plan is worth less.
- **Tactics needs a sense of value too.** "Which rock first" is not strategy. The value of a position (mana next turn, cards, distance to a win, answers held) is one function in tactics; strategy only weighs aims against each other.

## 3. Modules and the direction of imports

| Package | Owns | May import |
|---|---|---|
| `wire/` | prompts and answers as types; the only code that reads engine text; receipts | nothing of ours |
| `cards/` | one description per card (cost, types, abilities, effects); generic reader for unknown cards | nothing |
| `model/` | `State` (immutable), `read(request) -> State`, `actions(State)`, `pay`, `apply(State, Action) -> State` | cards |
| `tactics/` | the search, plans, value of a position, answers on the stack, combat, prompts without a plan | model, cards |
| `decks/` | per deck: win recipes, card priorities, what a good opening hand has. **Data, no logic about payment or targets** | cards |
| `strategy/` | features of plans -> choice; attributes; seeded draw; later the network | plan types only |
| `execute/` | the plan in progress, the action in progress, discrepancy -> replan | wire, model, tactics, strategy |
| `learn/` | records of offered plans, choice, result | all types |

Enforced by `tests/pilot/test_boundaries.py`, not by prose: import direction; no card name in a string outside `cards/` and `decks/`; no module over 700 lines; no use of a reason text in a condition; every type in `model` and `tactics.plan` frozen; no module-level mutable state except declared caches; no import from the old agents (tests and tools may compare).

## 4. The types

```python
@dataclass(frozen=True)
class Ref: id: str; name: str                      # always by id; the name is for people
@dataclass(frozen=True)
class Tap: source: Ref; ability: int; makes: str    # one entry of a payment
@dataclass(frozen=True)
class Action:
    kind: Kind                    # LAND CAST ACTIVATE MANA PASS ATTACK BLOCK KEEP ANSWER
    source: Ref | None
    ability: str = ""             # key in the card's description: "cast", "flashback", "escape", "draw" ...
    mode: tuple[int, ...] = (); x: int = 0
    targets: tuple[Ref, ...] = ()
    payment: Payment | None = None      # taps, floating mana used, life, cards exiled, sacrificed or discarded
    picks: tuple[Pick, ...] = ()        # answers to prompts that follow: what is searched for, given up, named, chosen
@dataclass(frozen=True)
class Plan:
    aim: Aim                      # WIN DRAW DEVELOP PROTECT ANSWER REMOVE ATTACK HOLD
    steps: tuple[Action, ...]
    after: State                  # the position expected at the end
    certain: bool                 # every step is known to the model
    chance: float                 # of a win this turn, if it is a win or a draw towards one
    beaten_by: tuple[str, ...]    # kinds of answer that stop it (counterspell, artifact removal ...)
    keeps: Resources              # mana, answers, life and cards left
    features: Features            # numbers only; the sole input of strategy
```

`State` holds: whose turn (round AND player), phase, priority, land drops; for us hand, battlefield, graveyard, exile, library as a multiset of the unknown rest plus known top cards, pool with restrictions, life; for each opponent the public board, open mana, hand size, known cards; the stack in full; the statics in force (locks, taxes), derived once. Memory between prompts is one typed `Knowledge` (cards seen, casts this turn by receipt) with an end for each field.

**Hidden information:** `State` is built from the seat's own request only. The library is a multiset, never an order; drawing an unknown card is an unknown.

## 5. Cards as data

One file per group in `cards/`, written in a small vocabulary of effects:

```python
card("Dark Ritual", "{B}", INSTANT, cast=[AddMana("BBB")])
card("Diabolic Intent", "{1}{B}", SORCERY, extra=[Sacrifice(CREATURE)], cast=[Search(ANY, to=HAND)])
card("Drannith Magistrate", "{1}{W}", CREATURE, static=[Forbid(CAST_FROM_ELSEWHERE, who=OPPONENTS)])
```

The mana it makes, whether it is an answer and to what, what a search may take, what a lock forbids, who can be a victim: all are **derived** from the description. There is no second list. The six decks hold 306 different cards. The vocabulary grows only when a card cannot be said otherwise; a few cards may carry a function (`Custom`), counted and listed by a test. Each card has a test against the engine's own rules text (cost, types, number of abilities) and at least one worked example of its effect. Opponents' cards outside the table are read from their rules text by one generic reader that returns the same vocabulary or `Unknown`.

## 6. Planning

One search over `State`, for all decks and modes:

1. **Win first.** Each deck lists its recipes: needed pieces and zones, the loop, the finish. The search works backwards from a recipe to what is missing and forwards with real `apply` steps. A loop is proved by applying it twice and comparing states, then shortened. Only a sequence that the model applied to the end counts as a certain win.
2. **Then the turn.** Best-first over our own actions, with a table of visited states (order of equal plays does not matter), a node limit rather than a clock, and the value function at the leaves. The best plan per aim is kept, including HOLD: pass with these answers payable.
3. **On the stack** the same: each item is applied in the model with and without our answer. An answer is worth its cost only if the position after it is really better (the opponent's win gone, not merely delayed by a payable tax).

Search work is limited by counted nodes, so a run is reproducible. A committed plan is not searched again while the board is as foreseen: only the comparison runs.

`pay(state, cost, reserve)` is the single payer. It solves for a payment that leaves the later steps and the held answers payable, and returns the exact taps.

## 7. Strategy

`choose(plans, features, attributes, draw) -> index`. It sees numbers, never cards. Attributes (aggression, daring, patience, readiness to answer, commitment) are weights on features. Until training, the draw from the game's seed decides between plans of nearly equal worth, and a forced aim can be set for tests. Never left to it: a certain win nobody can answer; the only answer to an opponent's win; survival. The network later replaces this one function.

## 8. Execution

```
Plan:    NONE -> ACTIVE -> DONE | BROKEN(reason) -> NONE
Action:  SENT -> ASKED* -> PAID -> ON_STACK -> RESOLVED | COUNTERED | UNDONE | REFUSED
```

Every prompt during an Action is answered from its fields. A prompt it does not cover goes to one pure function in tactics and is counted as `unplanned`: that number is a measure of quality and should fall to near zero. After UNDONE or REFUSED the same Action may not be sent again from the same position. BROKEN always has a recorded reason. The record of each decision is the plan offered, the plan chosen and the receipt, as data; the sentence for people is made from it and never read.

## 9. The link to XMage

Used by both pilots, so it is improved without changing what the old one sees unless switched on: an answer carries the number of its prompt; a play gets a receipt from the server's own events; a plan of payment is carried out exactly or refused with a reason; no silent replacement; the engine reports the real cost. The faults A, B and C of `evidence/3-interface.md` are repaired there and held by scripted tests with no pilot in them.

## 9a. A repaired error stays repaired (binding; the owner's first aim, 28 December 2026)

In the old pilot an error came back for two reasons: the repair held only for the case that showed it, or a later repair undid it. Each has its own remedy.

**A repair may be made in five places only:** a card's description, a rule of the model, the search, the features or weights of the value function, the link. Never as a condition for a card, deck, turn, mode or board in the decision path. If an error fits none of the five, the design is wrong: stop and change the design, do not add an exception.

**An error is recorded as a law, not as a position.** A law says what must hold ("a payment leaves the later steps payable", "a search takes a card that can be used in time"). The position that showed it is one witness.

**A law is tested on variations made by a machine.** From each witness: rename and reorder objects, another seat, goldfish or full table, permute colours, add things that do not matter (the answer must not change), take away or add things that do (the answer must change as the law says). A quarter of the variations are held back: whoever repairs does not see them, and they decide whether the repair is general.

**Judgement is fitted, never adjusted by hand.** Whether a position is better than another cannot be a law. Such an error is recorded as a pair: this plan is better than that one, here. The weights are fitted to all pairs together, so a new lesson cannot silently overrule an old one. If no weights satisfy a pair with the others, a feature is missing: that is the finding. Pairs on which sound players differ are strategy and stay out.

**Every change is measured against everything.** With decisions of about 10 ms all 129,000 recorded decisions of a round can be asked again in minutes. A change is accepted only with all laws and pairs green, and with a list of every decision it altered. An altered decision outside the purpose of the change must be explained.

**Returning errors are counted by family,** by reviewers who know the list of families. One return of a repaired family is a fault of the design or of the law and is treated before any new error. Gate: after two rounds no family returns twice; the old pilots stood at 45 of 156 findings.

What this cannot promise: new kinds of error will appear, the held-back variations are of our own making, and laws bind only what they say. It makes a return visible at once, and rare.

## 10. Three approaches compared

Judgements are marked J; the rest rests on the evidence files.

| | A: improve | B: refactor | C: new, beside the old |
|---|---|---|---|
| Causes of returning faults (no action in progress; facts without one owner; correction by addition) | stay | first gone, second only after replacing about 50,000 lines | all three gone by construction |
| Faults a machine can rule out | few | about half of the 259 (J) | up to 259 of 506; the rest needs value and search in any design |
| Interface | same repairs in all three | | |
| Risk of losing what works | low per step, yet 27 tests broke in one evening | high: 4,285 tests hang on the inside | high at first, visible: the old pilot is the opponent and the yardstick |
| Size | grows | 13% to 33% less | aim: under 15,000 lines and the card table |
| Speed | small gains | some | aim 10x: one search instead of many advisers |
| Tests kept | all | about a fifth to a quarter unchanged | the same; about 2,430 recorded positions for all |
| A seventh or hundredth deck | about 5,000 lines each today | less | cards and recipes as data |
| Training | strategy sits in scores and vetoes | partly free | one function with numbers in, choice out |
| Cost | endless | largest (J) | large, in stages that can be stopped |

**Recommendation: C**, with the old pilots kept, played against, and not replaced until the criteria below are met. Its real dangers: a model of the rules that is wrong in small ways, and the slow loss of lessons nobody wrote down. Both are met by comparing the model with the engine after every step of every game, and by the recorded positions.

## 11. What must be true

| Gate | Measure |
|---|---|
| Prototype | R24-078 played as one plan (Ritual, Intent, Ad Nauseam); R24-077 sent as a payment the engine accepts; an undone play not repeated; each step's model equals the recorded next position |
| Model | after each of our actions the foreseen position equals the engine's in 99% of steps with known cards; each difference is a listed fault |
| Prompts | under 1% unplanned; no search takes another card than planned without a broken plan recorded |
| Speed | median decision under 10 ms, 99% under 0.5 s, none over 3 s; pilots' time per game a tenth of the old (111 s in round 24) |
| Goldfish | mean winning turn not later than the old pilot's on the same deals, per deck, within noise |
| Against the old | mixed tables, same deals and seats exchanged: not worse overall in 192 games, then better |
| Size | under 15,000 lines without cards and tests; boundaries test green |
| Returning errors | no repaired family returns twice; the first return stops other repairs (section 9a) |
| Interface | the scripted tests pass on every build of the bridge |

If the prototype fails its gate, or after two full rounds the new pilots are clearly worse with no falling list of faults, C is stopped and B is taken from what was learned.

## 12. Order of work

1. Core with a RogSi slice (prototype), and in parallel the link and its scripted tests.
2. Card table for the 306 cards, in groups, with the model's effects.
3. Recipes and priorities for the six decks; goldfish until each deck wins at the old speed.
4. Answers, protection, combat, politics of the table; mixed tables against the old pilots.
5. Rounds of 96 games: goldfish on equal deals for both, then two new against two old with seats exchanged. Review by the discrepancy list first, then by reading games.
