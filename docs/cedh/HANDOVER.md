# CCA-001 cEDH watch-and-fix loop: hand-over (2026-12-14)

Branch `cedh-agent-v1` (never `main`). Python suite: 193 passed, 5 deselected. All work is committed and pushed.

## Where the loop stands

- Iterations 01-03 have been played: four recorded goldfish games each (one pilot against three inert seats).
  Notes are in `docs/cedh/iterations/`.
- Joe reviewed the per-card analysis (`docs/cedh/cards/<deck>.md`) and said to resume. The four fixes it called for are
  in, plus a Deadpool fix.
- **Iteration 04 has not been played.** It was started on the latest code (seed 3300) and stopped at wind-up. It was
  still on "checking deck ..." for the first game, a slow or stuck start whose cause is not known.
  Re-run it first and watch `runs/iter-04-goldfish-bluefarm.log`.

### Results so far (goldfish; "round" = game turn)

| Deck | Iter 01 | Iter 02 | Iter 03 | Decision latency (mean / p95) |
|---|---|---|---|---|
| Blue Farm | won by combat, ~round 35 | won, Oracle + Consultation, round 9 | won, Oracle + Consultation, round 5 | 4-5 ms / 2-4 ms |
| Kinnan | won by combat | won by combat | died round 18 to its own pain mana (City of Brass, Mana Vault, Ancient Tomb) | 1-1.5 ms / 3 ms |
| Sisay | died to own life payments (pain lands) | died to Mount Doom's mana ability (32 life) | won by combat | 1.7-2.4 ms / 3-4 ms |
| RogThras | seat crash (bug, fixed) | decked itself (about 77 Thrasios activations) | decked itself (before the Thrasios fix) | 2.2 ms / 4.5-5 ms |

Iterations 02 and 03 ran on code from before today's last six fixes. None of those six has been seen in a game yet.

## Fixes made today (one commit each, each with a test)

- `8438cb1`: Thrasios is bounded. Outside a loop's outlet it needs an empty stack, a library of 20 or more, fewer than 3
  activations this turn, and on our turn a hand under 8. GCA-001's per-turn cap never tripped, because it keys on the
  truncated ability text.
- `ffe2645`: a cost paid from hand never uses a combination piece. This covers Force of Will and Negation pitches,
  Chrome Mox imprint, Snapback, Misdirection, Commandeer, evoke and Gemstone Caverns. `counter_castable` fodder and
  `hand_fast_mana_units` exclude line pieces (Chrome Mox needs a spare card, Culling the Weak a creature).
- `e99eb79`: Sisay fetches by her power and tier, per Joe's design. The order is: Mount Doom once the engine runs, a
  line-completing card, colour adders (unlock the next mana-value tier), colourless picks last, never Deadpool or Ertai.
  She does not activate when nothing is worth fetching, or once the engine and Mount Doom are out.
- `3da15ff`: an engine line with no outlet (Kinnan/Nyxbloom + monolith without Thrasios or Finale) counts the outlet as
  its missing piece, so tutors fetch Thrasios.
- `1858475`: Deadpool is sacrificed before its upkeep trigger at 15 life or less (at an opponent's end step), or at once
  at 6 or less.

The earlier fixes from 14 Dec (iterations 01-02) are listed in `git log`.

## Next fixes, in order

1. **Play iteration 04** and check the five fixes above in real games: RogThras must not deck itself, Sisay should
   fetch Mount Doom and ping, and Kinnan should tutor Thrasios.
2. **Kinnan pain-mana budget.** Iteration 03 died to City of Brass, Mana Vault upkeep damage (it declined every
   "Pay {4} to untap Mana Vault?") and Ancient Tomb. Add a life budget for painful sources, shared with Sisay
   (Mana Confluence, Tarnished Citadel, Mount Doom's own mana ability). Also check why Kinnan did not win in 18 rounds.
3. **Kinnan's Finale needs {G}{G}.** It must be payable from sources outside the loop, and our own Finale should be
   defended in counter wars. Copy effects (Clever Impersonator, Phyrexian Metamorph) must not copy legends.
4. **RogThras Squirrel Girl finish.** Script Squirrel Girl + Earthcraft (or Vitality/Rite + Shang-Chi) as an executable
   line, attack with the army, never sacrifice Gaea's Cradle (Crop Rotation), don't cast Collector Ouphe over our own
   rocks, and stop treating Sowing Mycospawn as an any-card tutor.
5. **Sisay Combination B** (Marvin + Ioreth) and the Selvala lines are not executed. Haste enablers and Silence are not
   used as such.
6. **Blue Farm:**
   - Pact of Negation never protects our own win (danger is capped at 9, threshold 10);
   - Deflecting Swat and Redirect Lightning are never cast;
   - the Breach lines are documented only, yet tutors still fetch Breach and Lion's Eye Diamond.
7. Every ~10 iterations, a 20-game check counting failures and stalls. Switch to four-pilot pods
   (`--mode pod`) once goldfish wins come quickly.

Known engine/harness issues:
- Simultaneous starts race for port 17171, so the driver starts games one after another.
- The H2 card DB can race ("cardsDao is null"), so the driver retries once.
- Very large boards (40+ permanents, 200 floating mana) slow the server's view building.

## Open question for Joe

The Sisay design mentions a **Deadpool library-depletion win**. No such combination was found in this list
(`docs/cedh/sisay-design-check.md`). Until Joe says which cards it uses, Deadpool is a value piece only (sacrificed when
its upkeep loss hurts; Sisay never fetches it).

## Split with the Staple Card Specialist session (SCS-001, branch `staple-card-specialist`)

- SCS advisers (`scs_enabled = 1`, off by default) own the staple-card fixes:
  - which non-line card to pitch for Force of Will/Negation;
  - the Chrome Mox and Gemstone Caverns choice;
  - Vampiric Tutor / Imperial Seal followed by a fetch-land shuffle;
  - Deflecting Swat;
  - the Culling the Weak creature check;
  - Gamble;
  - Gifts piles;
  - stopping Ad Nauseam;
  - Flusterstorm;
  - the Breach + LED + Brain Freeze sequence.
- CCA-001 keeps two things, and SCS defers on both whenever CCA state (`ctx.cedh`) is present:
  1. never exiling, pitching or imprinting a live line piece;
  2. tutor targets whenever the tutor can reach the plan's missing piece.
- Deck-specific work stays with CCA-001: commanders, the Thrasios guard, Sisay's tiers and chains, Kinnan's outlets,
  `lines.toml`.

## Resume

```powershell
cd C:\Users\joesa\Documents\Cursor\CommanderAILab
```
```powershell
git checkout cedh-agent-v1; git pull
```
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
```powershell
.\.venv\Scripts\python.exe scripts\cedh_iterate.py --round 04 --seed 3300
```
```powershell
.\.venv\Scripts\python.exe scripts\cedh_iterate.py --round 04 --summary-only
```

Each round writes `runs/iter-NN-goldfish-<deck>/<game>/`: decisions, events, and the privileged log for
`scripts/game_timeline.py`. Analyses go to `docs/cedh/iterations/NN-<deck>-<short-name>.md`. Make one commit per fix,
with a test and a message naming the game and the mistake. Benchmarks make zero LLM requests.
