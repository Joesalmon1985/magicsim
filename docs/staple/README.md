# SCS-001: Staple Card Specialist

A reusable library of card advisers for any Commander agent: every current Commander Game Changer and the 100
most-included cEDH cards (catalogue `staple-knowledge-v1`). Brief: [../briefs/staple-card-specialist-v1.md](../briefs/staple-card-specialist-v1.md).
Fully programmatic at runtime: no LLM, no network, no neural network, no randomness.

**Status (15 Dec 2026):** complete. Start at [REPORT.md](REPORT.md) (deliverables and commands); the round is in
[diagnostic/round1-report.md](diagnostic/round1-report.md), the tests in [laboratory.md](laboratory.md), coverage in
[coverage-matrix.md](coverage-matrix.md), and the resume notes in [HANDOVER.md](HANDOVER.md).

## Architecture

```
DecisionRequest ─ build_view / classify (GCA-001) ─ CedhState (CCA-001, reused: exact mana, zones, line statuses)
   └─ StapleCardSpecialist (id "staple")
        StapleState      seat-visible cards by zone; relevant = visible ∩ registry (one dict lookup per card)
        ReservationBook  validate (expire / prerequisite failed) → advisers' reserve hooks → suspend on own ready
                         win or opponent's imminent win
        hooks            priority: cast / activate / modify (cards on any battlefield) / reservations / opponent
                         restrictions;  target, ask, amount: the source card only;  mulligan: the hand
        bands            clamp each score to its precedence band → Recommendation (features carry every field)
   └─ SupersededProxy around card_adviser, ramp, card_advantage, removal, board_wipe:
        drops their priority recommendations for SCS-owned cards (no double-counting)
   └─ shared arbiter (unchanged)
```

| Rank | Band | SCS cap | Who emits it |
|---|---|---|---|
| 1 | legality, mandatory | n/a | XMage + arbiter validation |
| 2 | victory | 150 | win planner (+150/160); SCS: Oracle with library ≤ devotion, counters stopping an imminent win |
| 3 | combo | 40 | win planner, assembly, loop (CCA-001) |
| 4 | reservation | 60 (hard −60, soft −15) | SCS reservation book; CCA reservation specialist |
| 5 | card | 12 | SCS card advisers |
| 6 | general | 4 | generalist specialists |
| 7 | pass | n/a | generalist priority |

Caps are configurable (`scs_band_*`), the order is not.

## Files and ownership

| Path | Contents | Owner |
|---|---|---|
| `commander_lab/agents/staple/framework.py` | Advice, Threat, CardAdviser hooks, bands, Registry | lead |
| `.../state.py` | StapleState features | lead |
| `.../reservations.py` | Reservation, ReservationBook | lead |
| `.../specialist.py` | StapleCardSpecialist, SupersededProxy, install | lead |
| `.../combos.py` | deck-independent staple combinations | lead + Agent E |
| `.../threat.py` | threat grading | Agent F |
| `.../categories/mana.py` | permanent/temporary mana, lands, multipliers, cost reduction, dorks | Agent B |
| `.../categories/cards.py` | recurring/immediate/life card advantage, tutors | Agent C |
| `.../categories/interaction.py` | counters, free interaction, protection, win-window enablers | Agent D1 |
| `.../categories/control.py` | targeted removal, wipes, bounce, stax and hate pieces | Agent D2 |
| `.../categories/combo.py` | combo pieces, finishers, recursion, copy, blink, untap, alt costs | Agent E |
| `.../categories/opponent.py` | opposing restrictions → advice on our choices | Agent F |
| `data/staple/` | frozen catalogue + raw snapshots | Agent A |
| `tests/test_staple_*.py`, `tests/staple_fixtures.py` | Card Intelligence Laboratory | Agent G (+ each owner's own) |
| `commander_lab/agents/competitive/player.py` | 3-line hook only | lead (agreed with the cEDH session) |
