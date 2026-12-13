# Commander Lab report

> Caution: small samples prove nothing. Rates marked 'small sample' rest on fewer than 30 appearances, and the intervals are wide. Do not call one AI or deck better on this evidence.

## Games

| total | completed | failed | incomplete | paused |
|---|---|---|---|---|
| 6 | 6 | 0 | 0 | 0 |

By status: completed 6

## Win rates

Basis: completed games with a winner; each seat appearance counts once. A fair four-seat table gives 25% per seat.

### By commander

| commander | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| Eshki, Temur's Roar | 6 | 1 | 16.7% | 3.0% to 56.4% | small sample |
| Felothar the Steadfast | 6 | 3 | 50.0% | 18.8% to 81.2% | small sample |
| Shiko and Narset, Unified | 6 | 0 | 0.0% | 0.0% to 39.0% | small sample |
| Zurgo Stormrender | 6 | 2 | 33.3% | 9.7% to 70.0% | small sample |

### By player type

| type | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| heuristic | 12 | 5 | 41.7% | 19.3% to 68.0% | small sample |
| random | 12 | 1 | 8.3% | 1.5% to 35.4% | small sample |

### By seat position

| seat | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| 0 | 6 | 2 | 33.3% | 9.7% to 70.0% | small sample |
| 1 | 6 | 0 | 0.0% | 0.0% to 39.0% | small sample |
| 2 | 6 | 0 | 0.0% | 0.0% to 39.0% | small sample |
| 3 | 6 | 4 | 66.7% | 30.0% to 90.3% | small sample |

## Game length

Basis: completed games.

| metric | n | mean |
|---|---|---|
| turns | 6 | 45.5 |
| duration (s) | 6 | 158.0 |

## Decision latency (ms)

| source | decisions | with latency | mean | median | p95 |
|---|---|---|---|---|---|
| all | 7712 | 3176 | 0.0 | 0.0 | 0.0 |
| deterministic | 4536 | 0 | n/a | n/a | n/a |
| fallback | 11 | 11 | 0.0 | 0.0 | 0.0 |
| heuristic | 1971 | 1971 | 0.0 | 0.0 | 0.0 |
| random | 1194 | 1194 | 0.0 | 0.0 | 0.0 |

## LLM usage

Games with LLM seats: 0

| metric | total | per game | games with data |
|---|---|---|---|
| requests | n/a | n/a | 0 |
| input_tokens | n/a | n/a | 0 |
| output_tokens | n/a | n/a | 0 |
| cache_read_tokens | n/a | n/a | 0 |

## Efficiency and reliability

| metric | value |
|---|---|
| decisions resolved without LLM inference | 100.0% (7712 of 7712) |
| bridge auto-passes (telemetry, separate) | n/a (games with data: 0) |
| invalid decision attempts | 11 |
| timeouts | 0 |
| engine errors | 0 |
| paused games | 0 |

## Missing (not reported by the games, shown as n/a above)

- latency_ms.by_source.deterministic: no decision from this source recorded a latency
- llm.requests: no game has LLM seats
- llm.input_tokens: no game has LLM seats
- llm.output_tokens: no game has LLM seats
- llm.cache_read_tokens: no game has LLM seats
- bridge_auto_passes: no game telemetry reports bridge_auto_passes
