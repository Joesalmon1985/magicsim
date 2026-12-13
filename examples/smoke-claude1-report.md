# Commander Lab report

> Caution: small samples prove nothing. Rates marked 'small sample' rest on fewer than 30 appearances, and the intervals are wide. Do not call one AI or deck better on this evidence.

## Games

| total | completed | failed | incomplete | paused |
|---|---|---|---|---|
| 1 | 1 | 0 | 0 | 0 |

By status: completed 1

## Win rates

Basis: completed games with a winner; each seat appearance counts once. A fair four-seat table gives 25% per seat.

### By commander

| commander | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| Eshki, Temur's Roar | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| Felothar the Steadfast | 1 | 1 | 100.0% | 20.7% to 100.0% | small sample |
| Shiko and Narset, Unified | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| Zurgo Stormrender | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |

### By player type

| type | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| llm | 1 | 1 | 100.0% | 20.7% to 100.0% | small sample |
| native | 3 | 0 | 0.0% | 0.0% to 56.1% | small sample |

### By seat position

| seat | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| 0 | 1 | 1 | 100.0% | 20.7% to 100.0% | small sample |
| 1 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| 2 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| 3 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |

## Game length

Basis: completed games.

| metric | n | mean |
|---|---|---|
| turns | 1 | 44.0 |
| duration (s) | 1 | 1211.7 |

## Decision latency (ms)

| source | decisions | with latency | mean | median | p95 |
|---|---|---|---|---|---|
| all | 377 | 78 | 12488.0 | 9852.2 | 25811.2 |
| deterministic | 299 | 0 | n/a | n/a | n/a |
| fallback | 1 | 1 | 12397.5 | 12397.5 | 12397.5 |
| llm | 77 | 77 | 12489.2 | 9805.4 | 25889.0 |

## LLM usage

Games with LLM seats: 1

| metric | total | per game | games with data |
|---|---|---|---|
| requests | 78 | 78.0 | 1 |
| input_tokens | 11173 | 11173.0 | 1 |
| output_tokens | 73963 | 73963.0 | 1 |
| cache_read_tokens | 2307888 | 2307888.0 | 1 |

## Efficiency and reliability

| metric | value |
|---|---|
| decisions resolved without LLM inference | 79.6% (300 of 377) |
| bridge auto-passes (telemetry, separate) | n/a (games with data: 0) |
| invalid decision attempts | 1 |
| timeouts | 0 |
| engine errors | 0 |
| paused games | 0 |

## Missing (not reported by the games, shown as n/a above)

- latency_ms.by_source.deterministic: no decision from this source recorded a latency
- bridge_auto_passes: no game telemetry reports bridge_auto_passes
