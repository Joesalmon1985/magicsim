# Part D: four game reports, and whether repaired mistakes come back (round A, code 7fce167a)

## Game reports
game-ia-fresh-08-a.md, game-ia-fresh-07-b.md, game-ia-seen-01-a.md, game-ia-fresh-07-a.md (this folder).

## Short answer
- The scripts find no broad return of the old mistakes, but they cover only part of the 128 findings.
  "No hits" for a family is not proof. Most of the 128 cannot be checked from logs by script.
- Clear new-worse items: missed land drops, plans that had to be undone, unplanned discards, and one disaster turn.
- Several things are as bad or worse in the old pilot, so they do not explain the gap.

## Part 2 table (all 96 games; 120 new seats and 120 old; goldfish seats that do nothing left out)
Counts are hits after reading; "raw" is what the script printed.
| family (finding ids where known) | new | old | notes |
|---|---|---|---|
| Land drop skipped on own turn | 9 turns | 2 | new: 10-a Blue Farm 3,4; gf-fresh-02 Blue Farm 3,4; gf-seen-02 RogSi 9-12; 05-b RogSi 2. Old raw 3, one a land held on purpose |
| Channel land spent as a land, another land in hand (F-080) | 5 | 5 | raw 17/20; equal, explains nothing |
| Planned cast undone, not paid (validate/bind) | 2 casts | 0 | seen-02-a RogThras Shang-Chi; seen-12-a Sisay Mana Vault. Old raw 3 were abilities from hand |
| Plan thrown away as "not allowed" or "not paid" | 10 rows | not recorded | includes the two casts above; no matching old measure |
| Target differs from the one named (F-001, 109, 305, 350, 385) | 2 of 52 | about 7 of 174 | new: 08-a RogSi Commandeer (disaster), 08-b RogThras Flusterstorm |
| Search takes another card than planned (tutor choice) | 1 | not comparable | 11-a Blue Farm fetch took Badlands, plan Plateau, "unplanned". Old script hits compare the wrong text |
| Key hate piece sacrificed (F-103) | 1 | 0 | seen-01-a Blue Farm, Opposition Agent. Old hit was harmless (goldfish) |
| Attacker died killing nothing | 1 | 1 | the other hits were inside lethal attacks |
| Answers discarded while two lands kept (F-130) | 1 | 1 | seen-10-a RogSi new, seen-03-a old |
| Counter paid off by the tax (F-068) | 1 | 1 | seen-05-b Flusterstorm new; 08-a Flusterstorm old |
| Counter cast that countered nothing, any reason | 5 of 24 | 3 of 54 | mostly counter wars; not all mistakes; small numbers |
| Jeska's Will offered and passed over (F-383) | unclear | unclear | raw 2/9; mostly inside combo loops |
| Untapped land given to Crop Rotation (F-151) | 0 of 5 | 0 of 4 | old raw 1 was a fetch land |
| Gamble with empty hand | 0 of 11 | 0 of 8 | |
| Spirit Guide used in a quiet step | 0 of 11 | 0 of 12 | |

## Not checked
- About 89 of the 128 sit in kinds that need judgement or a mana solver: development 18, unlabelled 18,
  mana payment 14, answer choice 11, win planning 10, complete combination 5, reserve means 4,
  win protection 4, find answer 3, threat clock 2. (The land-drop check touches one part of development.)
- The remaining families were only partly matched; the scripts are not a one-to-one map of findings.

## Broken laws in r25-report.txt (the three new hits, all read)
- not-into-what-punishes (seen-01-a, row 21): FALSE ALARM. Rograkh is cast free into Lavinia on purpose,
  then recast paying tax, which resolves. The plan shows both casts.
- payment-leaves-later-steps (gf-seen-02-new, row 201): FALSE ALARM in my reading. The other payment
  offered was Lion's Eye Diamond, which discards the hand, including the Mnemonic Betrayal it "keeps payable".
- payment-without-waste (08-b, row 182): HARMLESS in the game. The plan listed Ancient Tomb in Marwyn's
  payment; the log shows Tomb stayed untapped and life did not change. A planning flaw at most.

## Causes
### 1. A dying pilot throws cards, even its library (08-a row 415-418)
- Observed: Chain of Vapor saves; then Silence (-2.06 vs wait 0.9) and Demonic Consultation for a card that
  does not exist (-685 vs 0.9) are cast too.
- Shown by code (read, not replayed): commander_lab/pilot/tactics/defence.py:387-405 tests each card by
  applying it and resolving the whole stack, so a Chain already waiting makes any card "save"; line 405
  ignores the stack. commander_lab/pilot/strategy/choose.py:29-33: a "saves the game" plan always beats wait.
- Kind: model rule + search.  Seen: 1 game (08-a). Other games not searched for it specifically.
- Against: rare; needs a save already on the stack.

### 2. Target asked for apart from the plan (08-a row 419, 08-b row 28)
- Observed: rationale "unplanned. asked for target"; Commandeer took Chain of Vapor, not Consultation.
- Shown by code: falls to commander_lab/pilot/execute/unplanned.py:137 (from execute/pilot.py:204).
  Why reply.py did not bind the planned target was not traced.
- Kind: link.  2 games. Against: old pilot also misses its named target (about 7, many on purpose by its
  own second ranking), so this hurts by how bad one case was, not by frequency.

### 3. Land not played (9 turns, 5 games)
- Observed: land offered, plan is "wait" or a non-land step, turn ends with no land.
- Guess: plan search does not add the land drop when nothing else needs the mana (place not traced;
  land actions come from commander_lab/pilot/model/actions.py:70). Kind: search.
- Against: at most a few games can turn on it; gf-seen-02 may be deliberate (fetch kept), though nothing says so.

### 4. Discards are never planned
- Observed: all 42 new hand-limit discards are "unplanned"; new has 42 cleanups with discards, old 18
  (old discard rationales not compared card by card).
- Kind: link/design.  Guess, not shown: throwing away answers and lands this way costs games.
- Against: the one clear bad-discard check is 1 v 1.

## Games touched
08-a (causes 1, 2), 08-b (2), 10-a, gf-fresh-02-new, gf-seen-02-new, 05-b (3).
None of these four causes is large enough, on this evidence, to explain interactive wins of 14 against 34.
Part D did not look for that main cause.
