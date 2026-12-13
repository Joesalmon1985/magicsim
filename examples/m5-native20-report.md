# Commander Lab report

> Caution: small samples prove nothing. Rates marked 'small sample' rest on fewer than 30 appearances, and the intervals are wide. Do not call one AI or deck better on this evidence.

## Games

| total | completed | failed | incomplete | paused |
|---|---|---|---|---|
| 20 | 19 | 0 | 1 | 0 |

By status: completed 19, timeout 1

## Win rates

Basis: completed games with a winner; each seat appearance counts once. A fair four-seat table gives 25% per seat.

### By commander

| commander | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| Eshki, Temur's Roar | 19 | 5 | 26.3% | 11.8% to 48.8% | small sample |
| Felothar the Steadfast | 19 | 3 | 15.8% | 5.5% to 37.6% | small sample |
| Shiko and Narset, Unified | 19 | 6 | 31.6% | 15.4% to 54.0% | small sample |
| Zurgo Stormrender | 19 | 5 | 26.3% | 11.8% to 48.8% | small sample |

### By player type

| type | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| native | 76 | 19 | 25.0% | 16.6% to 35.8% |  |

### By seat position

| seat | n | wins | win rate | 95% interval (Wilson) | note |
|---|---|---|---|---|---|
| 0 | 19 | 3 | 15.8% | 5.5% to 37.6% | small sample |
| 1 | 19 | 6 | 31.6% | 15.4% to 54.0% | small sample |
| 2 | 19 | 5 | 26.3% | 11.8% to 48.8% | small sample |
| 3 | 19 | 5 | 26.3% | 11.8% to 48.8% | small sample |

## Game length

Basis: completed games.

| metric | n | mean |
|---|---|---|
| turns | 19 | 42.4 |
| duration (s) | 19 | 350.9 |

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
| timeouts | 1 |
| engine errors | 0 |
| paused games | 0 |

## Missing (not reported by the games, shown as n/a above)

- latency_ms.overall: no decision recorded a latency
- llm.requests: no game has LLM seats
- llm.input_tokens: no game has LLM seats
- llm.output_tokens: no game has LLM seats
- llm.cache_read_tokens: no game has LLM seats
- decisions_without_llm: no decision records with a source
- bridge_auto_passes: no game telemetry reports bridge_auto_passes
