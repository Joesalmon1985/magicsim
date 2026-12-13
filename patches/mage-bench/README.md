# Patches to the pinned mage-bench engine

`scripts/setup.ps1` checks out mage-bench at the pinned commit and then applies every `*.patch` here in
name order (skipping any already applied), and rebuilds the bridge when a patch was newly applied.

| Patch | Why |
|---|---|
| `0001-bridge-mana-source-loop-guard.patch` | The bridge's automatic mana payment could tap the same source forever when that source's mana ability never completes (seen with Jaspera Sentinel, whose extra "tap an untapped creature" cost the bridge auto-cancels). After 3 identical taps for the same payment the source is skipped; if nothing else can pay, the spell is cancelled as the bridge already does for unpayable spells. Found in benchmark game `ccp-dev2`, which stalled and was recorded as failed. |
