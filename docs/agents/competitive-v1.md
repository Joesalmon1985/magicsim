# Competitive Commander Agent v1 (CCA-001)

A deck-aware cEDH player for the four `cedh-pod-v1` tournament lists. Like GCA-001, it makes every decision itself with
deterministic rules: no LLM inference, no neural networks, no external decision services, no random strategic choices.
It sees only what a player in its seat would see. Brief: [../briefs/competitive-commander-agent-v1.md](../briefs/competitive-commander-agent-v1.md).

Seat type `competitive`, config `configs/agents/cca-001.toml`, code in `commander_lab/agents/competitive/`.
How to play against it: [../cedh/playing-against-cedh.md](../cedh/playing-against-cedh.md). Results:
[../benchmarks/cedh-pod-v1.md](../benchmarks/cedh-pod-v1.md).

## Relation to GCA-001

CCA-001 **imports** the generalist and does not modify it. GCA-001 (commit `9797b3b`, `configs/agents/generalist-v1.toml`)
stays frozen; its 20 specialists still run inside CCA-001 and handle combat, blocking, ordinary development and every
prompt the cEDH layer has no opinion on. CCA-001 adds nine specialists and a per-decision strategic state, and its
config sets GCA-001's own mulligan weight to 0 (the cEDH mulligan replaces it). The same arbiter sums the weighted
scores: `Σ weight × score` per action, the best valid action wins, and ties go to the engine's order.

```
DecisionRequest
  └─ build_view / classify_request              (GCA-001)
  └─ CedhState  per decision, from seat-visible state only
       zones          our hand, battlefield, graveyard, exile, command zone; the rest of the decklist is "library"
       mana plan      exact: which untapped sources produce which colours (mana.py)
       line statuses  every catalogued line for our deck: ready / tutor / develop / blocked / risky / dormant
       plan           the persistent plan (best line), kept across decisions; abandonments counted
       risk           chance an opponent interacts with a win attempt, from hand sizes and open mana only
  └─ 20 GCA-001 specialists + 9 cEDH specialists → Recommendations
  └─ arbiter (GCA-001)
```

## The cEDH specialists

| id | Decides |
|---|---|
| `cedh_mulligan` | Keep or ship from mana sources, fast mana, tutors, interaction, engines and the line pieces held; ships slow sevens |
| `win_planner` | Executes ready lines step by step: casts the first piece in the main phase with an empty stack, responds to its own trigger with the payoff (Oracle + Consultation/Pact), casts Silence or Grand Abolisher first when risk is high and it is affordable together with the line, casts fast mana that enables the line |
| `assembly` | Tutors for a line's missing piece (more when one piece is missing), deploys engine pieces that are not held, refuses X tutors whose X would be too small for the target |
| `card_adviser` | Per-card rules from `roles.py`: never cast (Final Fortune), hold win pieces until a line is ready, hold counterspells and Silence for the stack, deploy rocks and moxen early, keep temporary mana for a planned sequence, Ad Nauseam and Necropotence life floors, Sisay and Thrasios activations, never crack Lion's Eye Diamond outside a line |
| `stack` | Counters the top opposing stack object when its danger is above `counter_threshold`; protects our spell in a counter war; uses Pact of Negation only on a win attempt; picks the cheapest applicable counter |
| `cedh_target` | Names a card not in our library for Demonic Consultation; picks tutor targets (completes a line > line piece > protection > mana > card advantage > answers), respecting the search's restriction and the announced X; counterspell and copy targets |
| `cedh_ask` | Yes/no prompts: Multikicker capped (the GCA-001 repeated-prompt loop cannot recur), always pay the Pact upkeep, Tainted Pact declines, Mana Vault untap, Tymna draws above a life floor, Deadpool exchange declined |
| `loop` | Runs a productive loop (Kinnan or Nyxbloom with Basalt/Grim Monolith) a bounded number of times for a defined outlet, then spends the mana on that outlet (Thrasios draws keep cards in the library; Finale of Devastation) |
| `reservation` | Penalises spells that would leave an imminent line without the mana it needs |

Every specialist can be switched off for ablations with `disable_<id> = 1` in `[params]`.

## Card advisers

Every one of the 247 unique cards across the four lists has an adviser (`roles.py`; generated report:
[../cedh/adviser-coverage.md](../cedh/adviser-coverage.md)). Bespoke tables cover the cards whose use depends on
the deck: counterspells (scope, free conditions, cost), redirects, tutors (what they find, where it goes, speed, X),
fast mana, draw engines, stax, removal, copies, untappers, commanders and combo pieces. Everything else gets a
generic adviser derived from its type and text, which defers to the GCA-001 specialists.

## Combination catalogue

`data/cedh/lines.toml` lists 24 lines, each using only cards in its deck's pinned list (a test checks this). Lines
returned by Commander Spellbook's find-my-combos for the exact list carry its id. Each line is **executable** (the
win planner plays it), **assembly** (pieces tutored, protected and deployed, finished by ordinary priority play) or
**documented** (recognised and interrupted only). Generated report: [../cedh/combination-catalogue.md](../cedh/combination-catalogue.md).

## Exact mana planning

`mana.py` turns each untapped source into a unit with its possible colours: dual and tri lands, "any colour" sources,
filters, Gaea's Cradle (counting creatures), Selvala, Bloom Tender, Kinnan's extra mana from nonland sources, and
restricted mana. Units are matched to a cost's coloured symbols by bipartite matching, so "{U}{U}{B}" with Underground
Sea, Island and Swamp is payable, and with three Swamps is not. Summoning-sick creatures are skipped unless haste comes
from Samut, Hazoret's Champion, Shang-Chi or Tyvar. Fast mana in hand counts towards a line's total.

## Seat-visible information

The cEDH state uses our own hand and library count, public zones, opponents' hand sizes and open mana. It never reads
another player's hand or library. The "library" set is our decklist minus the cards we can see, the same deduction a
human player makes.

## Robustness

* Loops are bounded per turn (`loop_iteration_cap`, the outlet's planned draws) and recorded in memory.
* Asks that repeat are capped (`ask_repeat_cap`, `multikicker_cap`).
* A search that the engine refuses is not repeated: cards outside the search's restriction score -60, and when none
  fits the agent finds nothing.
* If the cEDH state fails to build, the GCA-001 layer still plays; the error is counted in the agent's statistics.

## Configuration

`configs/agents/cca-001.toml` holds GCA-001's genes unchanged (except its mulligan weight, 0), the nine cEDH weights (1.0)
and the cEDH parameters (thresholds, life floors, caps).
