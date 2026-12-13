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
| Eshki, Temur's Roar | 1 | 1 | 100.0% | 20.7% to 100.0% | small sample |
| Felothar the Steadfast | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| Shiko and Narset, Unified | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| Zurgo Stormrender | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |

### By player type

| type | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| llm | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| native | 3 | 1 | 33.3% | 6.1% to 79.2% | small sample |

### By seat position

| seat | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| 0 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| 1 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| 2 | 1 | 0 | 0.0% | 0.0% to 79.3% | small sample |
| 3 | 1 | 1 | 100.0% | 20.7% to 100.0% | small sample |

## Game length

Basis: completed games.

| metric | n | mean |
|---|---|---|
| turns | 1 | 40.0 |
| duration (s) | 1 | 1560.1 |

## Decision latency (ms)

| source | decisions | with latency | mean | median | p95 |
|---|---|---|---|---|---|
| all | 321 | 151 | 7943.4 | 7482.2 | 12216.2 |
| deterministic | 168 | 0 | n/a | n/a | n/a |
| fallback | 2 | 2 | 11813.5 | 11813.5 | 12678.8 |
| llm | 149 | 149 | 7891.4 | 7429.6 | 11729.7 |
| plan | 2 | 0 | n/a | n/a | n/a |

## LLM usage

Games with LLM seats: 1

| metric | total | per game | games with data |
|---|---|---|---|
| requests | 151 | 151.0 | 1 |
| input_tokens | 21958 | 21958.0 | 1 |
| output_tokens | 41219 | 41219.0 | 1 |
| cache_read_tokens | 3367344 | 3367344.0 | 1 |

## Efficiency and reliability

| metric | value |
|---|---|
| decisions resolved without LLM inference | 53.6% (172 of 321) |
| bridge auto-passes (telemetry, separate) | n/a (games with data: 0) |
| invalid decision attempts | 2 |
| timeouts | 0 |
| engine errors | 0 |
| paused games | 0 |

## Missing (not reported by the games, shown as n/a above)

- latency_ms.by_source.deterministic: no decision from this source recorded a latency
- latency_ms.by_source.plan: no decision from this source recorded a latency
- bridge_auto_passes: no game telemetry reports bridge_auto_passes
