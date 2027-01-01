# Mono-colour EDH battle box — 10 decks

Two 100-card lists per Magic colour. The five upper lists retain the exact card choices previously agreed, except that double-faced card names are expressed by their front face for the XMage resolver. The five lower lists use different commanders and game plans.

| Colour | Upper B2 | Lower B2 |
|---|---|---|
| W | Giada, Font of Hope — Angels and lifegain | Danitha, Benalia's Hope — Equipment and Voltron |
| U | The Mindskinner — Multiplayer mill | Muzzio, Visionary Architect — Artifact midrange and toolbox |
| B | Tinybones, Trinket Thief — Discard control | Chainer, Dementia Master — Reanimation and graveyard toolbox |
| R | Imodane, the Pyrohammer — Spellslinger and burn | Etali, Primal Storm — Impulse draw and opponent-card theft |
| G | Nissa, Resurgent Animist — Landfall and ramp | Renata, Called to the Hunt — +1/+1 counters and combat |

## Integration with magicsim

Extract the archive into the repository root (the paths are namespaced and do not replace existing deck or config files unless an older copy of this same pack already exists).

- `decks/benchmark/mono-b2-battle-box/upper/` and `lower/` hold the ten canonical **Commander / Deck** .txt files accepted by `commander_lab.decks.parse_decklist`.
- `xmage_dck/mono-b2-battle-box/` holds the same ten decks in the native XMage format produced by the project's own `to_dck` converter. The `[XXX:0]` printing tag is the repository's defined placeholder; its engine importer resolves by card name. Use the .txt files for magicsim's normal conversion pipeline. The two folders are duplicate representations, **not 20 distinct decks**.
- `mono-b2-battle-box-manifest.json` enumerates the ten canonical decks, their intended tier, file paths, commanders, and balanced 4-player pods. This is a stand-alone manifest, not an existing magicsim configuration schema.
- `configs/mono-b2-battle-box/` holds 20 optional TOML benchmark configs using the documented repository format and its generalist pilot. Replace pilot type/config with the actual deck-specific pilot as needed.
- `mono-b2-battle-box-validation.json` contains local parser/check results and file hashes for both formats.

### Validate using your installed XMage rules engine

From the repo root (PowerShell):

```powershell
$decks = Get-ChildItem .\decks\benchmark\mono-b2-battle-box -Recurse -Filter '*.txt'
foreach ($deck in $decks) {
    & .\lab.cmd deck check $deck.FullName
    if ($LASTEXITCODE -ne 0) { throw "Deck validation failed: $($deck.FullName)" }
}
```

Then, for example:

```powershell
.\lab.cmd sim --config configs\mono-b2-battle-box\upper-omit-g.toml --games 24 --concurrency 3 --seed 20261228
.\lab.cmd sim --config configs\mono-b2-battle-box\lower-omit-g.toml --games 24 --concurrency 3 --seed 20261228
.\lab.cmd sim --config configs\mono-b2-battle-box\mixed-omit-g-a.toml --games 24 --concurrency 3 --seed 20261228
```

Use all five configs within each homogeneous tier for balanced coverage (each deck appears in four pods and each pair in three). All ten mixed configs give each deck four appearances, with two upper and two lower seats per pod. The baseline config uses generalist pilots, a 60-minute runtime limit, 10-minute stall limit, one game and seed 1; override game count/seed from the CLI. No LLM seats are configured.

## Power tuning and validation limits

- Upper B2: the original high-synergy builds, aiming for approximately turn 8–10 wins.
- Lower B2: deliberately slower threats, fewer efficient ramp/selection engines, no Sol Ring, fewer redundant explosive payoffs, and a rough turn 10–13 design target. These are not measured win turns.
- All 10 have exactly one commander and 99 main-deck cards. Each passed the actual repo's local parser and singleton/count checks in both formats. All 20 TOML configs were parsed and their referenced files checked.
- Zero Game Changers on the [December 14, 2026 list](https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026). No intended two-card or infinite combos, repeated extra turns, or mass land denial. This is a design review, not proof of every possible interaction.
- The XMage engine is not installed in the preparation environment. Engine card implementation, current Commander legality, color identity, actual matchup balance and pilot performance must be checked on your installed sim before training. Exact printing IDs and normal-frame/Universes Within preferences were not enforced because the card name resolver chooses the supported printing; a few crossover cards are retained.
- If you discover a deck regularly wins much earlier than its target, tune it down rather than treating absence of Game Changers as proof of a B2 power level.
