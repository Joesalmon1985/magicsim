# Data schema

There are three schemas. Each is versioned by its `schema` field.

| Schema | File |
|---|---|
| `commander-lab/game/v1` | `game.json`, one per game |
| `commander-lab/decision/v1` | `decisions/seat<N>.jsonl`, one line per decision |
| `commander-lab/train/v1` | training export rows (see Export) |

A breaking change gets a new version, such as `decision/v2`. Readers must check `schema`.

## Game directory

```
runs/<run_id>/<game_id>/
  game.json               metadata and outcome (rewritten when the game ends)
  decisions/seat<N>.jsonl seat-visible decision records
  llm/seat<N>.jsonl       LLM seats only: every prompt shown to the model and its reply (seat-visible)
  events.jsonl            runner events (pause, error, timeout, elimination, invalid_attempt)
  summary.md              human-readable summary
  privileged/             spectator log (ALL hands visible), server, bridge and claude logs
```

**Privileged data rule:** nothing under `privileged/` is ever used to build a player's observation or a training row. The spectator's `game_events.jsonl` (state snapshots with every hand) and `server_game_events.jsonl` are there for outcome parsing, audit and analysis only. `lab audit` uses them to check that no opponent's hidden card appeared in any LLM prompt or recorded observation.

### LLM transcript (`llm/seat<N>.jsonl`)

One line per model call: `game_id`, `seat`, `seq` (decision number), `game_seq`, `session_key`, `session_id`, `system_prompt_chars`, `prompt` (the exact text sent), `kind` (`ok`, `rate_limited`, `auth`, `timeout`, `invalid`, `error`), `reply` (parsed structured output), `text` (raw, truncated), `usage`, `latency_ms`, `model`. A retry after an invalid answer is a second line with the same `seq`.

## `game.json` (`commander-lab/game/v1`)

| Field | Type | Notes |
|---|---|---|
| `schema` | str | `commander-lab/game/v1` |
| `game_id` | str | unique, such as `20261213-091500-g01` |
| `run_id` | str | batch identifier |
| `app_version` | str | commander-lab version plus git commit of this repo |
| `engine` | object | `{engine, engine_commit, xmage_version}` |
| `game_type`, `deck_type` | str | XMage names, such as `Commander Free For All` and `Variant Magic - Commander` |
| `run_seed`, `game_seed` | int or null | drive seating rotation and random players. Engine shuffles are **not** seeded (see Limitations). |
| `seats` | list | one object per seat, in seating order (below) |
| `started_at`, `finished_at` | ISO-8601 UTC | |
| `duration_s` | float | |
| `status` | str | `completed`, `failed`, `timeout`, `interrupted`, `paused` |
| `termination_reason` | str | such as `winner`, `draw`, `max_runtime`, `engine_error`, `usage_limit`, `auth_error`, `user_interrupt` |
| `winner` | str or null | player name |
| `winner_seat` | int or null | |
| `elimination_order` | list of str | first eliminated first, when known |
| `turns` | int or null | last turn number seen |
| `errors` | list of objects | `{ts, where, message}` |
| `telemetry` | object | see below. Missing values are `null`, never invented. |

**Seat object:**

| Field | Type | Notes |
|---|---|---|
| `seat` | int | 0-based seating order |
| `name` | str | player name used on the server |
| `type` | str | `llm`, `random`, `heuristic`, `native`, `human` |
| `commander` | str | commander name or names, ` + `-joined |
| `deck_name` | str | |
| `deck_path` | str | |
| `decklist` | list of str | `"1 Card Name"` lines, commander included and marked |
| `model` | str or null | LLM seats |
| `provider` | str or null | `claude-code`, `mock` and so on |
| `provider_config` | object or null | no secrets, ever |

**`telemetry` per seat** (keyed by seat index as a string): `decisions`, `deterministic`, `llm_requests`, `llm_input_tokens`, `llm_output_tokens`, `llm_cache_read_tokens`, `invalid_attempts`, `fallbacks`, `timeouts`, `latency_ms_p50`, `latency_ms_p95`, `bridge_auto_passes` (or null when unknown).

## Decision record (`commander-lab/decision/v1`)

| Field | Type | Notes |
|---|---|---|
| `schema` | str | `commander-lab/decision/v1` |
| `game_id` | str | |
| `decision_id` | str | `<game_id>:s<seat>:<nnnnn>` |
| `ts` | ISO-8601 UTC | |
| `seat`, `player`, `player_type`, `commander` | | |
| `turn` | int or null | parsed from `context` |
| `step` | str or null | XMage step, such as `PRECOMBAT_MAIN`, `DECLARE_ATTACKERS` or `PREGAME` |
| `active_player` | str or null | |
| `context` | str | raw, such as `T3 PRECOMBAT_MAIN (Alice) YOUR_MAIN` |
| `game_seq` | int or null | engine sequence number at decision time |
| `decision_type` | str | XMage callback: `GAME_SELECT`, `GAME_ASK`, `GAME_TARGET`, `GAME_CHOOSE_ABILITY`, `GAME_PLAY_MANA`, `GAME_GET_AMOUNT`, `GAME_GET_MULTI_AMOUNT`, `GAME_CHOOSE_PILE`, `GAME_CHOOSE_CHOICE` and so on |
| `message` | str | engine prompt |
| `observation` | object | **seat-visible only**: `board` (players: life, library_size, hand_size, battlefield, graveyard, exile, commander info; the seat's own `hand` only), `your_hand`, `stack`, `combat`, `incoming_attackers`, `untapped_lands`, `land_drops_used`, `recent_chat` |
| `legal` | object | `response_type` (`select`, `boolean`, `index`, `amount`, `pile`, `multi_amount`), `choices[]` (each with `index`, optional `id` such as `p3`, `name`, `action`, `mana_cost`), `min`, `max`, `total_min`, `total_max`, `items`, `required`, `can_cancel`, `combat_phase`, `respond_with`, `pile1`, `pile2` |
| `decision` | object | structured answer with the bridge's `choose_action` parameters: `choice`, `amount`, `amounts`, `pile`, `text`, `attackers`, `blockers`, `mana_plan`, `auto_tap`. A pass is `{"choice":"no"}`. |
| `is_pass` | bool | |
| `source` | str | `deterministic`, `random`, `heuristic`, `llm:<model>` (such as `llm:claude-haiku`), `fallback`, `nn:<id>`, `mock` |
| `model` | str or null | |
| `rationale` | str or null | short reason from the player (LLM's own words for LLM seats) |
| `plan` | str or null | standing plan the LLM set, if any |
| `latency_ms` | float or null | wall time to decide (excludes engine time) |
| `usage` | object or null | `{input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens, cost_usd_reported}` as reported by the provider. Null when not reported. |
| `invalid_attempts` | list | `{params, reason}` for answers rejected before this one |
| `accepted` | bool | whether the engine accepted the decision |
| `engine_error` | str or null | |
| `restricted` | bool | **true for Claude-made decisions.** Excluded from training export by default (owner's decision, 13 Dec 2026). |
| `next_observation` | object or null | the seat's next observable state returned by the engine after the decision (`action_pending`, `context`, `board` and so on), or `game_over` |

Decisions taken by XMage's own AI (native seats) or in the Swing client (human seat) are not visible as decision points in the MVP. Their actions appear in the game log under `privileged/`.

## Events (`events.jsonl`)

Each event is `{ts, game_id, kind, ...}`. The kinds are:

- `game_start` (`seats`)
- `seat_ready` (`seat`, `mcp_port`)
- `seat_finished` (`seat`, `reason`)
- `pause` (`seat`, `reason`, `message`)
- `resume_attempt` (`seat`)
- `budget_exhausted` (`seat`, `requests`)
- `invalid_attempt` (`seat`, `reason`, `source`)
- `bridge_error` (`seat`, `error`)
- `timeout` (`seat`, `reason`)
- `engine_error` (`seat`, `where`, `message`)

Eliminations, the winner and the turn count are parsed from the spectator log into `game.json`.

## Export (`commander-lab/train/v1`)

`lab export` writes one JSONL row per accepted decision from seat-visible records:

```json
{"schema":"commander-lab/train/v1","decision_id":"...","game_id":"...","seat":1,"commander":"...",
 "turn":3,"step":"PRECOMBAT_MAIN","decision_type":"GAME_SELECT",
 "observation":{...},"legal":{...},"decision":{...},"source":"heuristic",
 "outcome":{"won":false,"winner_seat":2,"placement":3,"game_status":"completed","turns":14}}
```

- `restricted` rows are dropped unless `--include-restricted` is given.
- `deterministic` rows are dropped unless `--include-deterministic` is given.
- Games that did not complete are dropped unless `--include-incomplete` is given.
- Rows never contain anything from `privileged/`.
- A `manifest.json` records the filters, counts and source games.
