# Patches to the pinned mage-bench engine

`scripts/setup.ps1` checks out mage-bench at the pinned commit and then applies every `*.patch` here in
name order (skipping any already applied), and rebuilds the bridge when a patch was newly applied.

| Patch | Why |
|---|---|
| `0001-bridge-mana-source-loop-guard.patch` | The bridge's automatic mana payment could tap the same source forever when that source's mana ability never completes (seen with Jaspera Sentinel, whose extra "tap an untapped creature" cost the bridge auto-cancels). After 3 identical taps for the same payment the source is skipped; if nothing else can pay, the spell is cancelled as the bridge already does for unpayable spells. Found in benchmark game `ccp-dev2`, which stalled and was recorded as failed. |
| `0002-client-read-only-image-fallback.patch` | Lets the lab's GUI client (`lab play`) show card images from Joe's own XMage image folder without writing to it. The client reads images from its own private folder first; if a file is missing there, it reads the same relative path under the folder named by `-Dxmage.images.readOnlyFallbackDir`. Nothing is ever written to the fallback folder (downloads, symbol files and the startup clean-up all use the private folder). Off unless the property is set. Changes `Mage.Client` (`CardImageUtils`, `ImageCache`). See `docs/performance/p1-local-xmage.md`. |
| `0003-remoting-tcp-nodelay.patch` | Adds `-Dxmage.remoting.tcpNoDelay=true`, which appends `enableTcpNoDelay=true` to the JBoss Remoting URI on the client side (bridges, spectator, GUI). JBoss Remoting leaves Nagle's algorithm on by default. Off unless the property is set; the lab sets it only when `[perf] tcp_no_delay = true`. Changes `Mage.Common` (`Connection`). Measured in `docs/performance/`. |
