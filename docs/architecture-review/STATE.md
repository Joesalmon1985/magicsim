# New pilot: where it stands (28 December 2026, 19:30)

First aim of the owner: **a repaired error must not return** (DESIGN 9a, binding). Then: two rounds of 96 games of new against old (ROUNDS.md); if errors stay repaired, go on with the new pilots alone. Branch `arch-review`, folder `CommanderAILab-v11`. Replacing the old pilots in main or the playable copy needs the owner's word.

| Part | State |
|---|---|
| Link to XMage | done, 28 scripted tests; classes `CommanderAILab-engine-classes/eng26` |
| Six decks | all described and with recipes. Over the bridge: Sisay's loop and one goldfish game won, Blue Farm's Breach 4 of 4, Kinnan's five lost deals now won, RogSi 8 of 12 (before the last repairs). RogThras's engines proved at the desk only. Hashaton not yet played |
| Laws | `tests/laws`: 40 families, cases, pairs, a quarter held back. Gate `tests/laws/gate.py OLD NEW`. Its author is the judge of disputed cases and never repairs; a repairer may not call a case too strict |
| Combined gates | eed51b01 to 9b324896 and 6eed5049 to ccf2b574: 0 newly wrong, 21 newly right, no law newly broken |
| Weights | first guesses; two fits did not beat them (`learn/fit.py`) |
| Rounds | runner `scripts/train_round.py --layout duel96`, report `scripts/duel_report.py`; seeds 1746 (A, tr-r25) and 1747 (B, tr-r26); clean folder `CommanderAILab-rounds` (detached, move it to the round's commit; it holds junctions: never delete it recursively). Old pilots: tag `v11-round24-stop` |

In work: Vault, acting on our own stack, life as a fact, creatures that search on entering (then RogSi's twelve deals again); threats by known combinations and the Rograkh case; chance in the model (Gamble, Consultation); a proven win first, engines in `ahead` (must stay cheap), RogThras over the bridge.

**Wins found stay found:** `tests/laws/wins.jsonl` (only grows); the gate fails on a lost certain win. Four debts since 6a1d1638 (r24:gf-fresh-08:1:62, :64; r24:ia-fresh-14:3:285, :286); no round starts while a debt is open.

**Landing order (one at a time, suite and gate on the merged tree):** proven win first and RogThras's engines; card names; link faults of Hashaton, Blue Farm, RogThras; the search.

**Round A starts when** these have landed with a clean combined gate, RogSi and Kinnan have played their twelve deals on one commit, every deck has won a whole game over the bridge, and no question can be answered into our own death.

The gate guards known errors, not strength: strength is measured by the same goldfish deals on two versions, with the standard error.
