"""Writes configs/agents/csi-001.toml: the frozen reference genome (cca-001-scs.toml, BlueFarm-Reference-v1) plus
the CSI-001 switch and its parameters. Regenerate after changing CSI_PARAMS; do not edit the output by hand.

    .\\.venv\\Scripts\\python.exe scripts\\csi_config.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "configs" / "agents" / "cca-001-scs.toml"
OUT = ROOT / "configs" / "agents" / "csi-001.toml"

# every CSI-001 heuristic weight and threshold, exposed for future optimisation (brief section 21)
CSI_PARAMS = [
    ("csi_enabled", 1, "CSI-001 card-centric pilot on (0: the reference pilot, unchanged)"),
    ("sisay_convert_budget", 2990, "decisions Sisay's loop-to-win executor may plan for in one turn: just under the bridge's per-turn cut-off (bridge_max_interactions_per_turn, 3000 in the training configs)"),
    ("kill_turn_budget", 5990, "interactions a loop executor may plan for in one turn once its own simulation verifies the kill (csi/killbudget.py: Sisay's Mount Doom, RogThras's kill plans); just under the bridge's per-turn cut-off of 6000 in configs/cedh/pod-csi-v1.toml, about 13 minutes at 0.13 s an interaction, inside the 20-minute stall watchdog; development and partial plans keep sisay_convert_budget"),
    ("csi_split_budget", 40, "kill-the-table attack (csi/combat.py): most attackers it may declare one by one (two engine prompts each) for a partial kill; beyond that it kills fewer opponents, finishing with one All attack. A split that kills every living opponent is never capped (tr-r08 c227)"),
    ("csi_goldfish", 0, "pure goldfish mode (loss-driven brief addendum 1): the earliest reliable win, with the multiplayer executioners (protect, disrupt, conserve) at weight 0 and the speed win mode; the win engine is the same code"),
    ("disable_stack", 0, "1: the stack interaction specialist (counters, counter wars) is not loaded (M3: goldfish configs)"),
    ("disable_removal", 0, "1: the generalist removal specialist is not loaded (M3: goldfish configs)"),
    ("disable_protection", 0, "1: the generalist protection specialist is not loaded (M3: goldfish configs)"),
    ("disable_threat", 0, "1: the generalist threat-targeting specialist is not loaded (M3: goldfish configs)"),
    ("disable_board_wipe", 0, "1: the generalist board wipe specialist is not loaded (M3: goldfish configs)"),
    ("scs_disable_interaction", 0, "1: the staple advisers of the interaction categories (counterspell, redirect, targeted_removal, mana_land_removal, stax, board_wipe, protection) give no advice, reservations included (M3: goldfish configs)"),
    ("scs_remora_goldfish", 0, "1: Mystic Remora's cumulative upkeep is paid only from mana the hand cannot use this turn (M3: goldfish configs)"),
    ("csi_model", 1, "the card model (Blue Farm, Kinnan) on; 0 for a deck it does not model: the reference play with the shared strategy experts (csi-001-basic)"),
    ("csi_keep", 1, "opening-hand keep rule (csi/keep.py) on for every deck: one-land and colour-dead hands go back, a hand of four or fewer cards stays (0: the pilots' own mulligan logic alone)"),
    ("csi_keep_floor", 4, "keep rule: a hand of this many cards or fewer is always kept (never mulligan to oblivion)"),
    ("csi_keep_one_land_sources", 2, "keep rule: cheap mana sources (rocks, dorks, moxen) a seven-card one-land hand needs besides its land (one fewer at six cards)"),
    ("csi_keep_one_land_plays", 2, "keep rule: cards a one-land hand must be able to cast by turn 3 from its own mana"),
    ("csi_keep_one_land_down_to", 7, "keep rule: the one-land refusal applies to hands of this many cards or more (7: never at six or fewer)"),
    ("csi_keep_one_land_paid", 1, "keep rule: on the paid second seven a one-land hand goes back only with no other mana source at all (0: never)"),
    ("csi_keep_exempt_pieces", 1, "keep rule: a one-land free seven with a tutor or a win-line piece and a turn-1 mana source is kept"),
    ("csi_keep_plan", 1, "goldfish keep plan (MK, csi/handplan.py): with csi_goldfish = 1 the keep and the London bottom ask the deck's development plan, on the shared resource model, for the expected turn of its first engine or win line, against the mulligan's calibrated value (data/csi/keep-plan-table.json); 0: keep.py's rules in goldfish too"),
    ("csi_keep_plan_margin", 0.25, "goldfish keep plan: a hand is kept while its expected turn is no more than this many turns later than the mulligan's"),
    ("csi_keep_plan_margin_free", 1.0, "goldfish keep plan: the same margin on the free seven (the estimate is noisy; a free mulligan needs a clearly worse hand)"),
    ("csi_depth", 6, "planner: actions searched per turn"),
    ("csi_budget", 2500, "planner: nodes per search"),
    ("csi_draw_budget", 400, "planner: nodes per enumerated next-turn draw"),
    ("csi_dig_life_floor", 12, "planner: dig life floor (Ad Nauseam and Necropotence use the values below)"),
    ("csi_necro_hand", 15, "Necropotence pays for cards up to this hand size with no end-step enabler open (Joe, 16 Dec: 15-20; research note 6: 7-15 cards)"),
    ("csi_necro_closed", 15, "... and at most this many cards in a turn with no end-step enabler (cleanup keeps the best seven; Joe 15-20, note 6 up to 15)"),
    ("csi_rain_risk", 0.35, "Rain of Filth (its mana sacrifices lands) is never cast for a win this turn riskier than this (held-out 70711 g01)"),
    ("csi_necro_hand_open", 25, "with Borne Upon a Wind or Valley Floodcaller held open: pay up to this hand size (the cards are used at our end step)"),
    ("csi_necro_life_floor", 10, "... while life stays at this or more (Joe, 16 Dec: not below 10)"),
    ("csi_adn_life_floor", 10, "Ad Nauseam reveals on above this life (Joe, 16 Dec)"),
    ("csi_adn_life_min", 3, "... and at or below it, while a win is likely but not assembled, down to this"),
    ("csi_win_now", 1000.0, "value of a verified win this turn"),
    ("csi_win_next", 100.0, "value of a verified win next turn (times its probability)"),
    ("csi_progress_weight", 1.0, "weight of the early-turn progress term"),
    ("csi_tymna_draw", 1.5, "progress per card Tymna draws each turn after combat (her value before a draw can win)"),
    ("csi_mull_free", 7.6, "free mulligan when the planner's expected winning turn for the seven is at least this (worst quarter of kept hands)"),
    ("csi_mull_down", 7.95, "mulligan down to six only when the expected winning turn is at least this (almost never wins)"),
    ("csi_lookahead_weight", 0.0, "value per turn sooner a development play's position wins (planner.expected_turn; research note 8)"),
    ("csi_no_route", 6.0, "progress lost when every route has a piece in exile (a Gamble discard under Necropotence exiled the Oracle)"),
    ("csi_route_breadth", 0.5, "progress credit for pieces of the routes other than the best (shared pieces keep more ways to win)"),
    ("csi_decision_nodes", 15000, "search nodes one decision may spend on next-turn searches before they are cut short"),
    ("csi_spent_budget", 40, "node budget of a next-turn search once the decision budget is spent"),
    ("csi_decision_ms", 400, "wall time (ms) for next-turn searches in one decision before they are cut short (win-now searches are not); 500 left the held-out p95 at 511 ms"),
    ("csi_turn_plan", 1, "commit to a verified win this turn as a turn plan and execute it step by step (turnplan.py); 0: decide each action afresh"),
    ("csi_dev_plan", 0, "on a turn with no win, plan the development sequence that most raises the chance to win later, and execute it (turnplan.plan_development)"),
    ("csi_dev_plan_steps", 5, "the most steps a development plan scripts before planning afresh"),
    ("csi_progress_margin", 1.0, "minimum value gain for a level-5 progress endorsement"),
    ("csi_veto_margin", 4.0, "value loss that vetoes an action at level 4"),
    ("csi_next_turn_execution", 0.6, "next-turn win probability treated as executing a winning sequence (level 3)"),
    ("csi_target_shortlist", 14, "tutor targets valued with the next-turn horizon"),
]

# executioner weights per deck (brief addendum, Joe 17 Dec 20:40): the selector picks the executioner with the highest
# weight x signal (commander_lab/agents/csi/strategy.py). The defaults reproduce pod round 1's fixed order; training
# tunes these by a deterministic search over registered seeds
EXECUTIONER_WHY = {
    "protect": "win protection: counter their counter over our win",
    "disrupt": "win disruption: an opposing win on the stack (signal = threat), or lethal combat (x 0.7)",
    "win": "the win executioner: a verified win this turn (turn plan and win search)",
    "conserve": "hold an answer's mana while an opponent is close (signal = threat 0.5-1.0)",
    "develop_mana": "development when the nearest route lacks mana",
    "develop_cards": "development otherwise (the valuer)",
}
STRATEGY_DEFAULTS = {"protect": 3.0, "disrupt": 2.0, "win": 1.5, "conserve": 1.0, "develop_mana": 0.45,
                     "develop_cards": 0.4}
WIN_MODE_WHY = {
    "speed": "win mode: go for the verified win now, unprotected (strategy.win_mode)",
    "protected": "win mode: cast Voice of Victory / Grand Abolisher first when the win still verifies after it",
    "wait": "win mode: cast the shield now and win next turn under it",
}
for _deck in ("bluefarm", "kinnan", "rogthras", "sisay"):
    CSI_PARAMS.append((f"csi_engine_attack_guard_{_deck}", 1.0,
                       f"{_deck}: engine and win-line pieces do not attack into blockers that kill them (engine_guard.py)"))
    for _e, _v in STRATEGY_DEFAULTS.items():
        CSI_PARAMS.append((f"sw_{_deck}_{_e}", _v, f"{_deck}: {EXECUTIONER_WHY[_e]}"))
    for _m in ("speed", "protected", "wait"):
        CSI_PARAMS.append((f"sw_{_deck}_{_m}", 1.0, f"{_deck}: {WIN_MODE_WHY[_m]}"))


# reference genes CSI-001 sets differently (the reference keeps its own value)
CSI_OVERRIDES = {
    # LEL-001 (lel-dev40a): 2-land sevens with three tutors, or with Demonic Tutor and Necropotence, were shipped
    # as "too few mana sources"; 7 of 40 games went to two mulligans
    "cedh_mull_min_sources": (2, "lands + fast mana + dorks a seven-card hand needs (reference: 3)"),
}


# M3 (AUDIT.md): goldfish is a component selection. The interaction specialists are not loaded, the staple interaction
# categories and their reservations are silent, nothing waits for protection (risk tolerance 1.0: a win window is never
# RISKY; no protection pieces required) and Remora's upkeep is paid only from idle mana. goldfish.py stays as the
# last-line veto and assertion.
GOLDFISH_PARAMS = {"csi_goldfish": 1, "disable_stack": 1, "disable_removal": 1, "disable_protection": 1,
                   "disable_threat": 1, "disable_board_wipe": 1, "scs_disable_interaction": 1,
                   "scs_remora_goldfish": 1}
GOLDFISH_OVERRIDES = {
    "combo_risk_tolerance": (1.0, "goldfish: a win window is never RISKY, no waiting for protection (M3)"),
    "scs_combo_risk_tolerance": (1.0, "goldfish: no waiting for protection (M3)"),
    "scs_protection_required": (0, "goldfish: no protection pieces wanted before a risky win attempt (M3)"),
}

BASIC = ROOT / "configs" / "agents" / "csi-001-basic.toml"
GOLD = ROOT / "configs" / "agents" / "csi-001-goldfish.toml"
BASIC_GOLD = ROOT / "configs" / "agents" / "csi-001-basic-goldfish.toml"


def main() -> None:
    write(OUT, CSI_OVERRIDES, {})
    # RogThras and Sisay (pod brief phase 3): the reference genome untouched, the card model off, so the reference
    # specialists play their lines and CSI adds only the shared strategy experts (stop a win, conserve)
    write(BASIC, {}, {"csi_model": 0}, name="csi-001-basic")
    # goldfish mode (brief addendum 1, 17 Dec 22:50): the same pilots, multiplayer executioners off
    # Kinnan without the engine attack guard in goldfish: gate tr-r07g-b9rc1 vs -noguard, 6 wins without, 4 with
    write(GOLD, dict(CSI_OVERRIDES, **GOLDFISH_OVERRIDES), dict(GOLDFISH_PARAMS, csi_engine_attack_guard_kinnan=0),
          name="csi-001-goldfish")
    write(BASIC_GOLD, GOLDFISH_OVERRIDES, dict(GOLDFISH_PARAMS, csi_model=0), name="csi-001-basic-goldfish")


def write(out, overrides, params, name="csi-001") -> None:
    text = SRC.read_text(encoding="utf-8")
    for k, (v, why) in overrides.items():
        text, n = re.subn(rf"^{k} = .*$", f"{k} = {v!r:<10} # {why}".replace("'", '"'), text, count=1, flags=re.M)
        assert n == 1, k
    text = re.sub(r"^# GENERATED.*\n", "", text, count=1, flags=re.M)
    text = re.sub(r'^name = "cca-001-scs"', f'name = "{name}"', text, count=1, flags=re.M)
    block = "".join(f"{k} = {params.get(k, v)!r:<10} # {why}\n".replace("'", '"') for k, v, why in CSI_PARAMS)
    text = text.replace("[params]\n", "[params]\n# CSI-001 (commander_lab/agents/csi)\n" + block, 1)
    head = ("# GENERATED by scripts/csi_config.py from cca-001-scs.toml (BlueFarm-Reference-v1); do not edit by hand.\n"
            "# CSI-001: the card-centric strategic intelligence pilot. The reference genome below is unchanged; CSI-001\n"
            "# reuses it for tactical execution and adds the csi_* parameters.\n")
    out.write_text(head + text, encoding="utf-8", newline="\n")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
