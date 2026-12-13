# Commander Lab report

> Caution: small samples prove nothing. Rates marked 'small sample' rest on fewer than 30 appearances, and the intervals are wide. Do not call one AI or deck better on this evidence.

## Games

| total | completed | failed | incomplete | paused |
|---|---|---|---|---|
| 10 | 9 | 1 | 0 | 0 |

By status: completed 9, failed 1

## Win rates

Basis: completed games with a winner; each seat appearance counts once. A fair four-seat table gives 25% per seat.

### By commander

| commander | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| High Perfect Morcant | 9 | 0 | 0.0% | 0.0% to 29.9% | small sample |
| Licia, Sanguine Tribune | 9 | 3 | 33.3% | 12.1% to 64.6% | small sample |
| Oloro, Ageless Ascetic | 9 | 3 | 33.3% | 12.1% to 64.6% | small sample |
| The Ur-Dragon | 9 | 3 | 33.3% | 12.1% to 64.6% | small sample |

### By player type

| type | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| native | 36 | 9 | 25.0% | 13.8% to 41.1% |  |

### By seat position

| seat | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| 0 | 9 | 3 | 33.3% | 12.1% to 64.6% | small sample |
| 1 | 9 | 1 | 11.1% | 2.0% to 43.5% | small sample |
| 2 | 9 | 4 | 44.4% | 18.9% to 73.3% | small sample |
| 3 | 9 | 1 | 11.1% | 2.0% to 43.5% | small sample |

## Game length

Basis: completed games.

| metric | n | mean |
|---|---|---|
| turns | 9 | 33.6 |
| duration (s) | 9 | 209.6 |

## Decision latency (ms)

| source | decisions | with latency | mean | median | p95 |
|---|---|---|---|---|---|
| all | 0 | 0 | n/a | n/a | n/a |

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
| decisions resolved without LLM inference | n/a% (0 of 0) |
| bridge auto-passes (telemetry, separate) | n/a (games with data: 0) |
| invalid decision attempts | 0 |
| timeouts | 0 |
| engine errors | 1 |
| paused games | 0 |

## Missing (not reported by the games, shown as n/a above)

- latency_ms.overall: no decision recorded a latency
- llm.requests: no game has LLM seats
- llm.input_tokens: no game has LLM seats
- llm.output_tokens: no game has LLM seats
- llm.cache_read_tokens: no game has LLM seats
- decisions_without_llm: no decision records with a source
- bridge_auto_passes: no game telemetry reports bridge_auto_passes
