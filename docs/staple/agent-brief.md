# SCS-001 adviser agents: shared brief

You are one of several parallel agents implementing card advisers for the **Staple Card Specialist (SCS-001)** in
Magicsim (an XMage-based Commander AI lab). Read, in this order, from YOUR worktree:

1. `docs/briefs/staple-card-specialist-v1.md`: the owner's brief. Sections 4-9 and 11 define the depth expected.
2. `docs/staple/README.md`: architecture, precedence bands, file ownership.
3. `commander_lab/agents/staple/framework.py`, `state.py`, `reservations.py`, `specialist.py`, `threat.py`,
   `combos.py`, `categories/common.py`: the interfaces you build on.
4. The reference advisers: `categories/mana.py` (PermanentRock, BurstRock, Ritual), `categories/interaction.py`
   (Counterspell / Force of Will), `categories/combo.py` (ThassasOracle), `categories/cards.py` (Rhystic Study).
5. `commander_lab/agents/competitive/specialists.py` and `roles.py` (CCA-001, read-only): what already exists.
   Reuse its helpers (`danger_of`, `counter_applies`, `counter_castable`, `search_allows`, `tutor_can_find`,
   `role_of`, `parse_cost`) by importing them; never edit CCA-001 files.
6. `data/staple/staple-knowledge-v1.toml`: every card's Oracle text, Game Changer status and cEDH rank.

## Rules

* **Edit only the files your assignment names.** Shared framework files (framework.py, state.py, reservations.py,
  specialist.py, registry.py, common.py) belong to the lead: if you need a helper there, write it locally in your
  own module and say so in your report so the lead can promote it. Never edit CCA-001 or GCA-001 files.
* Work in your own worktree and branch (given in your assignment). Commit checkpoints with explicit paths after
  each finished group of cards. Never push, never switch branches, never touch other folders.
* Shell is Git Bash on Windows; `python` is Python 3.12. Run `python -m pytest -q tests/` before each commit.
  The lab catalogue for tests is `data/catalogue/staple-v1.json` (contains every staple card and the pod decks).
* Runtime must be fully programmatic: no LLM, network, randomness or neural nets. Read only seat-visible state via
  `StapleState` (never an opponent's hand or library; never assume unseen opponent cards).
* **Every assigned card gets an explicitly registered adviser** (`reg.add(...)` with a `kind` and a one-line
  `summary` of its intended use). Share one class per strategic category with per-card parameters; write a
  bespoke subclass where the card's use differs. A generic adviser is acceptable only where it really captures
  the card's use. Do not claim coverage with a bare casting bonus.
* Advice semantics: return `Advice` via `self.advise(choice_or_action, score, explanation, band=..., ...)`, filling
  `features`, `target`, `timing`, `requires`, `combos`, `retain` and `avoid` where meaningful. Scores follow
  CCA-001's scale: passing ~1-2.5, an ordinary good spell 4-8, card band capped at 12, soft hold -15, hard
  reservation -60, victory band only for a real immediate win or stopping one. Remember the SupersededProxy: for
  SCS-owned cards the generalist ramp/card_advantage/removal/board_wipe and CCA's card_adviser no longer score
  priority casts, so YOUR cast advice carries the card's whole value (positive when it should be cast now!).
  CCA-001's win planner (+150/160 per line step), assembly, stack (+25 + danger counters) and loop specialists
  still run: do not duplicate them; refine around them.
* Opponent side: implement each card's `threat` hook when an opponent controlling it matters, returning a
  `Threat` with level powerful/useful/imminent/remove_now from public facts only, and `restricts` drawn from this
  vocabulary: `search`, `draw`, `extra_draw`, `commander`, `cast`, `noncreature`, `activated`, `artifact_mana`,
  `graveyard`, `counter_our_spells`, `etb`, `attack`, `tutor_reveal`, `second_spell`, `lifegain`, `sacrifice`, `discard`, `upkeep`.
  Agent F turns restrictions into advice on our choices; you do not.
* Hooks: `cast` (also called for land plays: action "land"; give the value DIFFERENCE, the generalist land specialist still scores every land play), `activate` (texts = lowercased ability text), `modify` (only for controller_is_me cases of your
  own cards, e.g. our Seedborn Muse changing how we value instant-speed plays), `target` (prompts whose source is
  this card: tutor targets, modes, pitch costs, sacrifice choices), `ask` (yes/no, X amounts, optional triggers,
  upkeep costs), `mulligan` (opening-hand value, typically -2..+3), `threat`, `reserve`.
  Boolean answers are `{"choice": "yes"}` / `{"choice": "no"}`; amount answers `{"amount": n}`; choices
  `{"choice": "<id>"}` (pass the choice dict and `advise` converts it).
* Tests: write `tests/test_staple_<your module>.py` with MOCKED scenarios built from `tests/staple_fixtures.py`
  (`agent`, `request`, `me_player`, `opps`, `card`, `land`, `creature`, `cast`, `activate`, `target_choice`,
  `staple_recs`, `score_for`, `decide`). For EVERY assigned card at least: appropriate use, inappropriate use (or
  retention), and where relevant targeting / cost decisions. For combo-critical cards also: complete, incomplete,
  insufficient mana, wrong colours, opposing disruption, protection, recovery. Prefer `decide()` (the full agent)
  for at least one test per category so the interaction with CCA-001 is exercised. Name tests
  `test_<card_slug>_<behaviour>`.
* Docs: append to `docs/staple/cards/<your module>.md` one section per card: why it is powerful, when to play /
  hold, before / after, targets / modes / costs, resources, synergies and combos, common mistakes, how opponents
  disrupt it, how its value changes over the game, and *which hooks implement which of these* (the executable
  heuristic). Keep each card to ~8-15 lines; be accurate to Oracle text.

## Report (under 350 words)

Cards covered (count, and any card you could not cover and why), classes written, tests added and passing,
helpers you wrote locally that belong in common.py, any interface problem you hit, your final commit hash.
