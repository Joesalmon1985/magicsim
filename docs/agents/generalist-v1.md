# Generalist Combat Agent v1

A programmatic Commander player: it makes every decision itself with deterministic heuristics.
It does not use LLM inference, neural networks, external decision services or random choices.
The same request in the same game state always gives the same answer. One implementation pilots
every deck; a deck profile changes preferences, never code.

How it plays each of the four benchmark decks: [generalist-v1-decks.md](generalist-v1-decks.md).

**Frozen reference: GCA-001.** The agent at commit `9797b3b` (code in `commander_lab/agents/generalist/`,
config `configs/agents/generalist-v1.toml`) is the frozen reference competitor GCA-001. Later work (the
Competitive Commander Agent, CCA-001; brief in [../briefs/competitive-commander-agent-v1.md](../briefs/competitive-commander-agent-v1.md))
must add an improved version alongside it, not change it. Benchmark results:
[../benchmarks/core-combat-pod-v1.md](../benchmarks/core-combat-pod-v1.md#results).

Seat type `generalist` (see `configs/core-combat-pod-v1.toml`). Code is in `commander_lab/agents/generalist/`.

## How a decision is made

```
DecisionRequest (seat-visible observation + engine's legal choices)
  └─ view.build_view      typed view of the board; card facts from the static catalogue
  └─ core.classify_request mulligan / priority / attackers / blockers / attack_target / target /
                           choose_ability / choose_choice / ask / amount / multi_amount / pile / unknown
  └─ 19 specialists       each returns Recommendations: action, score, reason, features, specialist id
  └─ arbiter.arbitrate    Σ weight[specialist] × score per distinct action; best valid action wins;
                          ties go to the engine's listing order; nothing valid → conservative fallback
  └─ Decision             params + rationale ("lead specialist: reasons") + plan JSON
                          (kind, lead, total, top contributions, rejected actions)
```

The engine stays authoritative. Specialists only score choices the engine offered. The arbiter checks
each candidate with `decisions.validate` against the legal spec before choosing it. If the engine still
refuses a block, `GeneralistPlayer.revise` drops only the pairs it named and the seat resubmits once.

## Specialists

| id | Decides / influences |
|---|---|
| mulligan | Keep/mulligan from land count, cheap ramp, required colours (profile), free first mulligan; looser after each mulligan |
| land | Which land to play (untapped vs tapped, needed colours, bounce lands too early), which land to fetch |
| mana | Colour choices, "which mana to produce", mana distribution prompts: the colour the hand needs most |
| ramp | Rocks, dorks and land ramp early (Sol Ring first via catalogue `cast_priority`) |
| creature | Board development by mana value; haste before combat; anthems with a board; equipment needs a body |
| card_advantage | Draw spells when the hand is small; "pay life and draw" only above a life floor |
| attack | Bounded attack search per defender (see Combat); per-attacker defender prompts follow the stored plan |
| block | Free kills, good trades, double blocks, chump blocks only to survive or against commander lethal |
| threat | Scores opponents (board value, power, commander damage dealt to us, cards in hand) |
| targeting | Works out the target intent (catalogue intent of the spell on the stack, prompt wording) and ranks targets |
| removal | Casts removal only when a worthwhile opposing target exists; holds instants unless the target is a threat |
| protection | Protection in response to an opponent's removal or wipe on the stack; team pumps before a big attack |
| board_wipe | Wipes when the opponents' losses exceed ours by a threshold; one-sided wipes count only what dies |
| commander | Casts the commander, with a tax penalty; profile conditions (Éowyn waits for another Human) |
| activated | Fetch lands, tribe activations (Lathril's drain), equip, token makers, draw at the right time; per-turn cap |
| sacrifice | Sacrifice, discard and put-on-bottom choices: lowest value first; tokens and decayed creatures first |
| priority | The pass baseline (higher on other players' turns); loop guard against re-choosing a spell that keeps failing |
| sequencing | Lands before spells, mana before other spells, anthems/haste before combat, bigger affordable spells first; also modes, optional costs, X values, piles and other generic prompts |
| tribal | Tribe members and payoffs (scaled by members on board); naming our tribe |

## Valuation (`valuation.py`)

Permanent value = mana value + power/toughness + keywords (evasion, deathtouch, lifelink…) + role
bonuses (commander, card engine, tribal payoff, mana producer) + catalogue `value_bonus`. Tokens are
discounted and lands count little. For opposing creatures it adds danger: commander damage already dealt
to us, and whether it threatens lethal. These values feed every choice:

- **Harmful targeting** picks the highest-value opposing target; our own permanents score negative.
- **Beneficial targeting** picks the highest-value friendly target, or the highest power when the catalogue says so (Chandra's Ignition).
- **Sacrifice and discard** pick the lowest value.
- **Removal** adds a bonus for threats: a commander, power 5 or more, a finisher, or a high-value engine.

## Combat (`combat.py`)

- Fighters carry power, toughness, first strike, double strike, deathtouch, trample, indestructible,
  menace, flying/reach, can't block, decayed and can't be blocked.
- `predict_blocks` models a sensible defender: free kills, then good trades, double blocks against
  menace or big attackers, and chump blocks only when the damage would be lethal. Trample damage
  carries over.
- `plan_attack` tries up to `max_attack_search` candidate sets per defender: all, the safe ones, the
  evasive ones, and the top k by power. Each set scores:
  - expected damage × (1 + aggression)
  - plus the material balance
  - plus attack-trigger bonuses
  - plus lethal and elimination bonuses
  - plus a small preference for hitting the leader
  - minus a crack-back penalty when the counter-attack would take us below `attack_keep_blockers_life`.
- Spare safe attackers are then spread to other opponents.
- `plan_blocks` makes the blocking decisions described for the block specialist.

## Progression and stalls

- Aggression starts from the profile and rises each round after `aggression_start_turn` (rounds).
- It rises further after `stall_rounds_without_attack` of our turns without an attack.
- The loop guard stops a spell from being re-chosen after `max_same_choice_per_turn` failed attempts
  in one turn.
- X costs shrink after a failed payment.
- Blocks: never a lone blocker on a menace attacker, and a block prompt that comes back more than
  `max_same_block_prompt` times in one turn gets "no blocks". XMage drops an illegal block silently and
  asks again, which once stalled a benchmark game.
- Removal that only destroys or deals damage ignores indestructible permanents (printed, granted, or from a
  counter) when it looks for a worthwhile target.
- Engine side: the bridge's mana auto-payer skips a source it has tapped three times in a row for one payment
  (`patches/mage-bench/0001-bridge-mana-source-loop-guard.patch`, applied by `scripts/setup.ps1`).
- The runner's stall and timeout limits stay in force. A timeout is recorded as a failed experiment.
  The agent never forces a winner.

## Configuration and evolution

`configs/agents/generalist-v1.toml` holds every weight (one per specialist) and every numeric parameter.
`AgentConfig.genome()` flattens them to `{"w.<specialist>": …, "p.<param>": …}`, and `with_genome()`
returns a modified copy. That is the interface a future evolutionary optimiser needs. Deck profiles
(`data/profiles/<benchmark>/<deck>.toml`) can override parameters and multiply weights per deck.

## Information boundary

The agent reads only the seat-visible observation: its own hand, public zones and the stack. Card
facts come from the static catalogue, which is public card text. Tests check that:
- an opponent's hand present in the observation does not change the decision;
- a decision opens no file, socket or subprocess;
- the agent package imports no LLM or random module.

## Recorded limitations

The agent counts the following per game, and `agents.json` saves the counts:
- prompts it does not really understand (`unsupported`);
- cards missing from the catalogue (`unknown_card:`, classified on the fly from visible rules text);
- engine rejections.

The benchmark report lists them.

## Shared player interface

`GeneralistPlayer` implements `commander_lab.players.base.Player`: `on_game_start`, `decide`,
`on_rejected`, `on_game_end` and `describe`, plus the optional `revise` and `game_stats`. Any future
agent (an evolved generalist, a learned policy, the LLM player) plugs into the same seats. That shared
interface is what an Axelrod-style round-robin tournament needs. No tournament is implemented yet.
