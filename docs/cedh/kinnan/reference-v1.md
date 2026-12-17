# Kinnan-Reference-v1: the frozen reference pilot for Kinnan

The pilot CSI is measured against on Kinnan, Bonder Prodigy. It is the same frozen code as BlueFarm-Reference-v1
(CCA-001 with the Staple Card Specialist, `commander_lab/agents/competitive`, `staple`, `generalist`), unchanged
since that freeze, playing the pinned Kinnan list. Every file it uses is listed with its SHA-256 in
`data/csi/kinnan-reference-v1-manifest.json`; `tests/test_reference_freeze.py` checks the code against the Blue Farm
manifest, and the Kinnan manifest adds the decklist and goldfish config.

| Item | Value |
|---|---|
| Commit | git tag `Kinnan-Reference-v1` on `efadd67` (branch `cedh-agent-v1`; manifest hashes taken at `400cc2d`, the frozen files identical) |
| Agent | CCA-001 + SCS-001, `configs/agents/cca-001-scs.toml` |
| Decklist | `decks/benchmark/cedh-pod-v1/kinnan.txt` (Kinnan, Bonder Prodigy; Jesse Musick, Bonfire Presents The Feast, 21 Nov 2026), pinned as published |
| Engine | mage-bench `cbc30e40` with patches 0001-0012 (hashes in the manifest) |
| Goldfish | `configs/cedh/goldfish-kinnan.toml` via `scripts/goldfish_gate.py --decks kinnan --agent-config configs/agents/cca-001-scs.toml` |
| Seeds | dev40 27200; held-out 57721 and 69314 reserved (`docs/cedh/seeds.md`) |
| LLM requests | 0 |

Baseline results are recorded in `docs/cedh/kinnan/` as they are run.
