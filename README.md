# Commander AI Laboratory (magicsim)

Play four-player Magic: The Gathering Commander against three independent Claude opponents on a real rules engine (XMage). Every decision an AI seat makes is recorded as structured data for later machine learning. Games can also run headless, in batches, with any mix of Claude, native XMage AI, heuristic and random players.

- The rules engine is the authority. It decides what is legal and what happens; an AI seat only chooses among the options the engine offers it.
- Each AI seat sees only what that seat could see at the table. Opponents' hands and libraries never reach it.
- Claude runs through Claude Code (`claude -p`) on your own subscription, Haiku by default. On a usage limit the game pauses; it never switches to a paid API.

Status: MVP 1. See [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) for what is verified and what is not, and [docs/MVP_REPORT.md](docs/MVP_REPORT.md) for the evaluation.

## Install (Windows)

You need Git, Python 3.11+ and about 3 GB of disk. In PowerShell, from the repository folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

The script:

- installs JDK 21 (winget) and Maven if missing
- fetches the pinned [mage-bench](https://github.com/GregorStocks/mage-bench) fork of XMage (both MIT-licensed, not vendored here)
- builds it, which takes about 10 minutes the first time
- creates `.venv`
- runs `lab doctor`

For Claude opponents, also log in to Claude Code once: run `claude` and use `/login`.

## Use

All commands go through `lab.cmd` in the repository root.

| Command | What it does |
|---|---|
| `.\lab.cmd doctor` | Checks java, the engine build and the Claude CLI |
| `.\lab.cmd play` | You (XMage client) against three Claude opponents: see [docs/MANUAL_ACCEPTANCE.md](docs/MANUAL_ACCEPTANCE.md) |
| `.\lab.cmd deck check my-deck.txt` | Imports a decklist and validates it with XMage's own Commander rules |
| `.\lab.cmd sim --config configs\native-4.toml --games 20 --concurrency 3` | Headless batch of games |
| `.\lab.cmd report runs\<run>` | Win rates, game length, decision and LLM statistics |
| `.\lab.cmd export runs --out datasets\v1` | Training dataset (JSONL) from recorded games |
| `.\lab.cmd review runs\<run>\<game>` | One game's summary |

Batches that include Claude seats need `--yes-llm`, so a subscription-using run never starts by accident.

### Play against the AI pilots (precons and cEDH)

Double-click **`Play Commander.exe`** in the repository folder, type your name, pick your deck and tick three
opponents from the four Bracket 2 precons and the four cEDH tournament lists (Blue Farm, Kinnan, Sisay,
RogThras). "Opponent AI" chooses the pilots. The default seats **CCA-001**, the competitive cEDH agent, on the
cEDH decks and **GCA-001**, the Generalist, on the precons. Neither uses Claude or any tokens. A console window
starts the XMage server and opens the client. Join the table it names, using the deck file it prints. CCA-001
knows each cEDH deck's win lines, tutors and interaction (see [docs/cedh/playing-against-cedh.md](docs/cedh/playing-against-cedh.md)).
From PowerShell:

```powershell
.\lab.cmd play --deck eowyn --opponents bluefarm,kinnan,rogthras --name Joe        # CCA-001 pilots the cEDH decks
.\lab.cmd play --deck kinnan --opponents bluefarm,sisay,rogthras --name Joe        # a full cEDH pod
.\lab.cmd play --deck kinnan --opponents bluefarm,pantlaza,eowyn --opponent-agent generalist --name Joe
.\lab.cmd play --deck eowyn --name Joe      # one precon against the other three
```

`scripts\setup.ps1` builds the exe; to rebuild it alone run `launcher\build.cmd`.

### Configs

A config file is TOML with four `[[seats]]` and optional `[game]`, `[llm]` and `[sim]` sections. Examples are in [configs/](configs/):

| Config | Seats |
|---|---|
| `human-vs-3-claude.toml` | You plus three Claude opponents |
| `human-vs-3-generalist.toml` | You plus three Generalist Combat Agent opponents (no inference): `.\lab.cmd play --config configs\human-vs-3-generalist.toml` |
| `four-claude.toml` | Four independent Claude seats |
| `one-claude-three-native.toml` | One Claude seat against XMage's AI |
| `native-4.toml` | Four XMage AI seats (fast, no inference) |
| `bridge-4.toml` | Heuristic and random-legal seats (exercises the full decision pipeline, no inference) |
| `core-combat-pod-v1.toml` | Benchmark pod: four unmodified precons, each piloted by the Generalist Combat Agent (no inference) |
| `cedh/cedh-pod-v1.toml` | Benchmark pod: the four cEDH tournament lists, each piloted by CCA-001 (no inference); more in `configs/cedh/` |
| `mock-llm-4.toml` | Four LLM-pipeline seats with a mock model (no inference) |

Seat `type` is one of `human`, `llm`, `native`, `generalist`, `competitive`, `inert`, `heuristic` or `random`. A `generalist` seat may set
`agent_config` (default `configs/agents/generalist-v1.toml`); a `competitive` seat (CCA-001) defaults to `configs/agents/cca-001.toml`.
An `inert` seat never casts, attacks or blocks (goldfish opponents). `model` (for example `haiku` or `sonnet`) can be set per seat or in `[llm]`.

### Your own decks

Text exports from Moxfield, Archidekt and similar sites work: `1 Sol Ring`, an optional set code, and a `Commander` section or `*CMDR*` marker. XMage `.dck` files also work. `lab deck check` reports:

- unknown cards
- deck size
- commander legality
- colour identity
- singleton violations
- banned cards

It reports these using the engine's own validator. A deck that passes is converted to the engine's format automatically when a game starts.

## What gets recorded

Each game is a folder under `runs/<run id>/<game id>/`:

| Path | Contents |
|---|---|
| `game.json` | Seats, decks, models, seed, versions, result, elimination order, telemetry |
| `decisions/seatN.jsonl` | One row per decision by an AI seat: its seat-visible observation, the legal options, the chosen action, the source (LLM, deterministic rule, fallback, heuristic…), latency, tokens and the next observation |
| `llm/seatN.jsonl` | Every prompt an LLM seat was shown, with its reply (audit trail) |
| `events.jsonl` | Pauses, rejections, errors, timeouts |
| `privileged/` | The engine's all-hands game log. It is used only for outcome parsing and the hidden-information audit, and never shown to players or included in training rows |

The full schema is in [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md).

Decisions made by Claude are recorded, but `lab export` leaves them out unless you pass `--include-restricted`. Anthropic's consumer terms restrict using model outputs to train other models, so including them is your call. The reasons are in [docs/research/claude-auth.md](docs/research/claude-auth.md).

### Generalist Combat Agent benchmark

```powershell
.\lab.cmd sim --config configs\core-combat-pod-v1.toml --games 20 --concurrency 3 --seed 2026 --run-id ccp-bench20
.\.venv\Scripts\python scripts\benchmark_report.py runs\ccp-bench20 --out runs\ccp-bench20\benchmark.md --json runs\ccp-bench20\benchmark.json
.\.venv\Scripts\python scripts\benchmark_deck_stats.py data\catalogue\core-combat-pod-v1.json
.\.venv\Scripts\python -m commander_lab.catalogue build --name core-combat-pod-v1 decks\benchmark\core-combat-pod-v1\pantlaza.txt decks\benchmark\core-combat-pod-v1\lathril.txt decks\benchmark\core-combat-pod-v1\wilhelt.txt decks\benchmark\core-combat-pod-v1\eowyn.txt
```

See [docs/agents/generalist-v1.md](docs/agents/generalist-v1.md), [the per-deck guide](docs/agents/generalist-v1-decks.md) and [docs/benchmarks/core-combat-pod-v1.md](docs/benchmarks/core-combat-pod-v1.md).

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q             # unit and mocked tests (no engine, no inference)
.\.venv\Scripts\python -m pytest -q -m engine   # deck validation against the built engine
```

## Documents

- [Specification](docs/SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Requirements checklist](docs/REQUIREMENTS.md)
- [Plan](docs/PLAN.md)
- [Data schema](docs/DATA_SCHEMA.md)
- [Manual acceptance test](docs/MANUAL_ACCEPTANCE.md)
- [MVP report](docs/MVP_REPORT.md)
- [Generalist Combat Agent v1](docs/agents/generalist-v1.md)
- [How the Generalist agent plays each deck](docs/agents/generalist-v1-decks.md)
- [Benchmark core-combat-pod-v1](docs/benchmarks/core-combat-pod-v1.md)
