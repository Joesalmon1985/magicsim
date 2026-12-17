# Blind human-versus-CSI-001 goldfish benchmark (Blue Farm)

Joe plays up to 30 recorded CSI-001 goldfish games himself in the XMage client: the same engine seed, seating,
decklists and inert opponents, with only the Blue Farm pilot replaced by a human seat. Once all are played, each
human game is compared with its AI game. The AI is not changed until Joe has reviewed the findings.

## How to play

From PowerShell:

```powershell
cd C:\Users\joesa\Documents\Cursor\CommanderAILab; .\human-bench.cmd next
```

- Each game opens the XMage client, as in `lab play`. Join the table **AI Puppeteer** with the deck file the
  console prints (always the printed file: the deal depends on the deck's card order).
- The goal is the same as the AI's: win as fast as you can, within 10 of your own turns. The game ends by itself at
  the gate's 40-player-turn limit.
- **Deal check:** within a few seconds of your first mulligan question, the console prints "deal check: OK". If it
  ever prints DEAL CHECK FAILED, press Ctrl+C and tell Claude, because that game can't be compared.
- After each game the launcher asks "Play the next game now?". Answer **n** to pause. Run the same command later to
  carry on where you left off.
- **Ctrl+C** abandons the current game. It stays unplayed and comes up again next time, or use
  `.\human-bench.cmd replay H07` to replay one game.
- `.\human-bench.cmd status` shows how many are done.
- Play when the machine is quiet if you can. Your game doesn't depend on speed, but it slows any AI batch running
  at the same time.

## What is kept blind

The plan (`runs/human-bench/plan.json`) holds only neutral ids (H01–H29) in a random order, engine seeds and seat
names. The category of each game, the AI's winning turn, line and decisions, and which batch a game came from are
in `runs/human-bench/key.json`. Nothing prints it, and `runs/` is not committed. Please don't open the key or the
AI's game records until you've finished.

## The game set (29 games)

| Category | Games | Source |
|---|---|---|
| Fastest CSI-001 wins | 10 | held-out batch 9 (seed 41421, build 5263c50), the latest completed batch; ties broken by a recorded random draw |
| Slowest CSI-001 wins | 10 | the same batch |
| Self-inflicted CSI-001 losses | 9 | every distinct deal where CSI-001 lost by its own decisions, newest builds first: decking itself, and one Final Fortune that failed. Only 9 distinct deals exist, so not 10 |

- **Recorded per game in the key:** the source game, the agent version (git commit), the engine pin, the seating and
  the AI's opening seven.
- **Inert opponents:** they now choose adversarially for Gifts Ungiven and Intuition (LEL-001 step 0, 17 Dec).
  Four of the loss games are from 16 Dec, before that change, and in them the pilot cast Gifts or Intuition against
  the old inert seat, which handed over the first-listed card. Joe plays against the current inert seat. If he casts
  Gifts or Intuition in those games, his pile is harder than the AI's was. The key marks these games, and the
  analysis takes it into account.
- **Engine:** the same mage-bench pin (cbc30e40). Bridge patches 0011–0012 went in today. They affect only scenario
  starts and pool payment, not shuffles, and the deal check confirms the deal for every game.

## What is recorded

`lab play` with full recording keeps every prompt Joe answers, with his choice and the full game state
(`privileged/server_game_events.jsonl` in each `runs/play-*` game). From that, the analysis reads off:
- mulligans; land and fetch choices;
- mana made and spent each turn;
- tutor targets;
- draw engines cast and used;
- combo assembly and execution;
- the winning turn and method;
- life, resources and protection in hand at the win.

`runs/human-bench/progress.json` maps each H-id to Joe's game record.

## The analysis (after all games are played)

For each game, the human game against the AI game:
1. The first meaningful divergence in decisions, which choice was better, and an estimate of turns gained or lost.
2. A classification:
   - mulligan strategy;
   - resource development;
   - tutor selection;
   - mana efficiency;
   - combo recognition;
   - combo execution;
   - risk management;
   - random outcomes.
3. A prioritised list of heuristic improvements, each with examples from the games.
4. Reproducible AI mistakes turned into bench scenarios (`scenarios/bluefarm/`, using the scenario start from patch
   0011).

The Blue Farm AI is not changed on the strength of this benchmark until Joe has reviewed the findings.

## Files

- `scripts/human_bench.py`: the launcher (prepare, next, status, replay, verify).
- `human-bench.cmd`: the PowerShell entry point.
- `runs/human-bench/`: the plan, the hidden key, progress and generated configs (not committed).
