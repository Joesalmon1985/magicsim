# Manual acceptance test: you against three Claude opponents

This is the hands-on check for criteria A3, A4 and A5 (one human plus three independent LLM opponents, a graphical client, legal strategic play). It needs you at the keyboard, so it is not part of the automated tests.

Expect 1–3 hours for a full game. You can stop at any point with Ctrl+C. It uses your Claude subscription (Haiku by default). Typically that is a few hundred short requests across the three opponents for one game. If you hit a usage limit, the game pauses and retries every 15 minutes. It never switches to a paid API.

## Before you start

1. Setup has been run once: `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1`.
2. Claude Code is logged in to your subscription. In PowerShell, run `claude`, type `/login` if asked, then `/exit`.
   Then run:
   ```powershell
   .\lab.cmd doctor
   ```
   It should list java, the engine and claude.
3. Optional: pick your deck. Edit `configs\human-vs-3-claude.toml`:
   - Change your seat's `name` (3–14 letters, digits or `_`) and its `deck`.
   - First check a decklist of your own with `.\lab.cmd deck check path\to\deck.txt`.

## Run it

```powershell
.\lab.cmd play
```

1. The server starts. The first ever start builds the card database, which takes a few minutes.
2. The XMage client opens and connects as your seat's name automatically.
3. The console prints "Your table is ready" once the three Claude seats have joined (about a minute).
4. In the client's lobby, find the table **AI Puppeteer** (Commander Free For All). Click **Join** and choose the deck file the console printed.
5. Play. The Claude opponents act on their own. Each one decides from what its seat can see.

## What to check

| # | Check | Pass if |
|---|---|---|
| 1 | The table shows four seats: you and three Claude seats | All four are in the game |
| 2 | You can play lands and spells, attack, block and respond through the client | The game accepts your actions |
| 3 | Each Claude opponent plays lands, casts spells, attacks and blocks | Plays look legal and purposeful, not random |
| 4 | Opponents do not react to cards in your hand that they cannot know about | No sign of hidden-information use |
| 5 | The game ends normally, or you stop it with Ctrl+C | The console prints the result and the recording folder |
| 6 | A recording exists under `runs\play-…\<game id>\` | It has `game.json`, `decisions\seat1..3.jsonl` and `llm\seat1..3.jsonl` |
| 7 | `.\lab.cmd review runs\play-…\<game id>` | It prints the summary, winner and decision counts |

Ways to look deeper:

- The `llm\seatN.jsonl` files hold every prompt each opponent was shown and its reply. You can confirm that none mentions your hidden cards.
- The automated audit does that check against the engine's own record of every hand:
  ```powershell
  .\.venv\Scripts\python -c "from commander_lab.audit import audit_hidden_info as a; print(a(r'runs\play-...\GAMEID'))"
  ```

## Known limits in the MVP

- Your own decisions are not recorded as training rows. The engine's GUI drives your seat directly. The game log and the outcome are recorded.
- Claude opponents are slower than the native AI. Each decision that needs judgement is one `claude -p` call (several seconds). Simple passes are handled without a call.
- Decisions made by Claude are recorded but excluded from training exports unless you pass `--include-restricted`. The reason is in `docs/ARCHITECTURE.md`.

## Result

Record the outcome here when you have run it. Include the date, the decks, the winner and anything odd.

| Date | Your deck | Result | Notes |
|---|---|---|---|
| | | | |
