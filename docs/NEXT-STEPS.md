# Plan: the best next steps

Written on 1 January 2027, late evening. Results so far: [docs/results](results/README.md). How to start again: [RESTART](architecture-review/RESTART.md).
The governing brief stays [specialist parity](briefs/specialist-parity-1jan.md): D must match each of the six cEDH specialists before decks or networks are added.

## Where we stand

| Question | Answer so far | How sure |
|---|---|---|
| Is D better than the earlier pilots over all decks? | Yes: d-11 won 121 of 318 held-out games, they won 93 | Good |
| Is D as good as the six specialists? | Specialists 11, d-11 9, of 18 matched deals | Open: far too few games |
| Is D better than XMage's AI at its lowest skill? | 9 of 15 won, an equal would win 3.8 | Fair |
| Is D better than XMage's AI at its highest skill? | 0 of 2 | Open |
| Does D win the deals a person won? | Edgar lost, Baral lost (older build), Araumi unfinished, Teneb not played | To be repeated with today's repairs |

## The steps, in order

### 1. Freeze the build (under 1 hour)
d-13 has played no game yet. Point it to the newest commit whose full test suite passed, so that the repairs of 1 January count: combination pieces are kept when cards must go, and planeswalkers come with their loyalty.

*Done when* the build loads, and the suite is clean on that commit.

### 2. Specialists against d-13: round tr-p01 (3½ to 5 hours of computer time)
288 deals, each played by the specialist and by d-13: 48 a deck, half of them goldfish and half interactive.

*Why first:* it is the only step that answers the main question, and it decides what is worth repairing.
*Read for each deck:* wins, the turn of the win, wins tried and missed, errors. A total may hide a deck that is far behind; RogThras (0 of 3 against 2 of 3) is the first to look at.

### 3. Repair what the round shows
- Take the deals the specialist won and D lost, and find D's first clearly worse decision in each.
- Group them by cause. Repair the cause that costs most games first, as a general rule, never for one deck or deal.
- Each repair gets a failing test first, then counter-cases, then a permanent test.
- Play the same deals again (`--again tr-p01`), and after each larger group of repairs the 159 deals of tr-w01, to see what got worse elsewhere.

*Done when* D is within 5 points of each specialist, each deck by itself. Then, and only then, the untouched deals of seeds 1771 and 1772 decide.

### 4. The deals a person won
Edgar (own turn 7), Baral (7), Araumi (10), Teneb (5): the same deal first, then five others with the same decks. They can run beside step 3.

Known weaknesses to repair here:
- **Baral's storm turn:** play High Tide before Mystic Sanctuary, search for mana first, and do not hold counterspells back from a turn that wins.
- **Reanimation:** keep Reanimate for Protean Hulk, and let Entomb fetch the piece the loop lacks.
- **Protection:** Grand Abolisher before the winning turn when there is time.

### 5. Finish the match against XMage's AI at skill 10
The same 24 deals as at skill 1; 22 are left. It is slow and thinks against the clock, so it should not run beside step 2. Overnight suits it.

*Read it with care:* 24 games show a large difference only. If D wins fewer than 10, play a second set of 24 before saying that it is better.

### 6. After parity
The deferred work: the generic decks (tr-w03, held out tr-w04), then networks trained on recorded decisions. Planning over two turns only if step 3 shows losses that one turn of planning cannot explain.

## What would change this plan
- **D is already level in step 2:** go to the untouched deals at once, then to step 6.
- **D is far behind on one deck only:** compare the winning lines of that deck in the engine (`scripts/line_bench.py`) before any change of judgement.
- **The same mistake comes back after its repair:** stop repairing it and change the design of that part.

## Rules that stay
One branch, `arch-review`. Nothing goes to `main` without the owner's permission. Older pilots stay as they are. Held-out deals are never used for tuning. Decks outside the agreed pool stay out of the repository.
