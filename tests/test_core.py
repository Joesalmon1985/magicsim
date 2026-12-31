"""Decisions, deterministic layer, players, LLM player and provider behaviour (no engine, no network)."""

from __future__ import annotations

import json

import pytest

from commander_lab.decisions import LegalSpec, build_request, fallback_decision, parse_context, validate, split_amounts
from commander_lab.deterministic import try_resolve
from commander_lab.llm.base import AUTH, ERROR, OK, RATE_LIMITED, InferencePaused, LLMResponse
from commander_lab.llm.claude_code import ClaudeCodeProvider, classify_failure
from commander_lab.llm.mock import MockProvider
from commander_lab.players.base import SeatInfo
from commander_lab.players.heuristic import HeuristicPlayer, mana_value
from commander_lab.players.llm import LLMPlayer, render_prompt
from commander_lab.players.random_legal import RandomLegalPlayer
from tests.fakes import board, select


def req_from(raw, seat=0, name="Me", last_board=None):
    return build_request(raw, game_id="g1", seat=seat, player_name=name, seq=1, last_board=last_board)


CHOICES = [{"index": 0, "id": "p3", "name": "Lightning Bolt", "action": "cast", "mana_cost": "{R}"},
           {"index": 1, "id": "p7", "name": "Mountain", "action": "land"}]


# ------------------------------------------------------------- decisions

def test_parse_context():
    assert parse_context("T3 PRECOMBAT_MAIN (Alice) YOUR_MAIN") == (3, "PRECOMBAT_MAIN", "Alice")
    assert parse_context("T0 PREGAME") == (0, "PREGAME", None)
    assert parse_context("") == (None, None, None)


def test_build_request_reuses_last_board_when_unchanged():
    b = board("Me", ["Sol Ring"])
    r = req_from(select(CHOICES, board_unchanged=True), last_board=b)
    assert r.observation["board"] == b
    assert r.turn == 3 and r.step == "PRECOMBAT_MAIN"


@pytest.mark.parametrize("params,ok", [
    ({"choice": "p3"}, True), ({"choice": "1"}, True), ({"choice": "no"}, True),
    ({"choice": "p99"}, False), ({}, False), ({"choice": "p3", "bogus": 1}, False),
])
def test_validate_select(params, ok):
    legal = LegalSpec(response_type="select", choices=CHOICES)
    assert (validate(params, legal) is None) == ok


def test_validate_required_target_cannot_be_declined():
    legal = LegalSpec(response_type="select", choices=CHOICES, required=True, can_cancel=False)
    assert validate({"choice": "no"}, legal) is not None
    assert fallback_decision(legal) == {"choice": "p3"}


def test_validate_numeric_and_multi_part():
    amt = LegalSpec(response_type="amount", min=0, max=5)
    assert validate({"amount": 3}, amt) is None
    assert validate({"amount": 6}, amt) is not None
    assert validate({"amount": "3"}, amt) is not None
    multi = LegalSpec(response_type="multi_amount", items=[{"name": "a"}, {"name": "b"}], total_min=3, total_max=3)
    assert validate({"amounts": [1, 2]}, multi) is None
    assert validate({"amounts": [1, 1]}, multi) is not None
    assert validate({"amounts": [3]}, multi) is not None
    assert validate({"pile": 2}, LegalSpec(response_type="pile")) is None
    assert validate({"pile": 3}, LegalSpec(response_type="pile")) is not None
    combat = LegalSpec(response_type="select", choices=CHOICES, combat_phase="declare_attackers")
    assert validate({"attackers": "p3,p7"}, combat) is None
    assert validate({"attackers": "p3"}, LegalSpec(response_type="select", choices=CHOICES)) is not None
    assert validate({"choice": "maybe"}, LegalSpec(response_type="boolean")) is not None


# ------------------------------------------------------------- deterministic layer

def test_deterministic_forced_single_option():
    r = req_from(select([CHOICES[0]], required=True, can_cancel=False))
    d = try_resolve(r)
    assert d is not None and d.params == {"choice": "p3"} and d.source == "deterministic"


def test_deterministic_is_conservative():
    # one playable spell but passing allowed: strategic, must go to the player
    assert try_resolve(req_from(select([CHOICES[0]]))) is None
    # mulligan is never automatic
    assert try_resolve(req_from({"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean",
                                 "message": "Mulligan hand?"})) is None
    # combat is never automatic
    assert try_resolve(req_from(select([CHOICES[0]], combat_phase="declare_attackers"))) is None
    # optional target
    assert try_resolve(req_from(select([CHOICES[0]], required=False, can_cancel=True))) is None


def test_deterministic_fixed_amount():
    r = req_from({"action_pending": True, "action_type": "GAME_GET_AMOUNT", "response_type": "amount", "min": 2, "max": 2})
    assert try_resolve(r).params == {"amount": 2}


# ------------------------------------------------------------- simple players

def test_random_player_always_valid_and_reproducible():
    reqs = [req_from(select(CHOICES)),
            req_from({"action_pending": True, "action_type": "GAME_GET_AMOUNT", "response_type": "amount", "min": 1, "max": 4}),
            req_from({"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean", "message": "Use ability?"}),
            req_from({"action_pending": True, "action_type": "GAME_GET_MULTI_AMOUNT", "response_type": "multi_amount",
                      "items": [{}, {}], "total_min": 3, "total_max": 3}),
            req_from(select(CHOICES, combat_phase="declare_attackers"))]
    a, b = RandomLegalPlayer(seed=7), RandomLegalPlayer(seed=7)
    for r in reqs * 10:
        da, db = a.decide(r), b.decide(r)
        assert validate(da.params, r.legal) is None, (da.params, r.legal)
        assert da.params == db.params


def test_heuristic_player():
    h = HeuristicPlayer()
    assert h.decide(req_from(select(CHOICES))).params == {"choice": "p7"}  # land first
    mull = req_from({"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean",
                     "message": "Mulligan hand?", "your_hand": [{"name": "Island", "is_land": True}] + [{"name": "x"}] * 6})
    assert h.decide(mull).params == {"choice": "yes"}
    assert mana_value("{3}{W}{W}") == 5 and mana_value("{X}{R}") == 1


# ------------------------------------------------------------- LLM player

def seat_info(seat=1, name="Claude1"):
    return SeatInfo(game_id="g1", seat=seat, name=name, commander="Felothar the Steadfast",
                    decklist=["1 Felothar the Steadfast (commander)", "1 Sol Ring"],
                    opponents=[{"name": "Opp", "commander": "Zurgo Stormrender"}], deck_name="Abzan Armor")


def test_llm_player_valid_answer_and_restricted_tag():
    prov = MockProvider(model="haiku", responder=[{"choice": "p3", "reason": "bolt the threat", "plan": "race"}])
    p = LLMPlayer(prov)
    p.on_game_start(seat_info())
    d = p.decide(req_from(select(CHOICES, board_=board("Claude1", ["Lightning Bolt"]))))
    assert d.params == {"choice": "p3"} and d.source == "llm:haiku" and d.rationale == "bolt the threat"
    assert p.plan == "race"


def test_claude_sources_are_restricted():
    from commander_lab.decisions import Decision
    assert Decision(params={"choice": "no"}, source="llm:claude-haiku").restricted
    assert Decision(params={"choice": "no"}, source="plan:llm:claude-haiku").restricted
    assert not Decision(params={"choice": "no"}, source="heuristic").restricted


def test_llm_player_retries_invalid_then_falls_back():
    prov = MockProvider(responder=[{"choice": "p99", "reason": "x"}, {"choice": "p98", "reason": "y"}])
    p = LLMPlayer(prov, max_retries=1)
    p.on_game_start(seat_info())
    r = req_from(select(CHOICES))
    d = p.decide(r)
    assert d.source == "fallback" and d.params == {"choice": "no"}
    assert len(d.invalid_attempts) == 2
    assert "not valid" in prov.calls[1]["prompt"]


def test_llm_player_recovers_after_one_invalid():
    prov = MockProvider(responder=[{"choice": "p99", "reason": "x"}, {"choice": "p7", "reason": "land"}])
    p = LLMPlayer(prov)
    p.on_game_start(seat_info())
    d = p.decide(req_from(select(CHOICES)))
    assert d.params == {"choice": "p7"} and len(d.invalid_attempts) == 1


@pytest.mark.parametrize("kind", [RATE_LIMITED, AUTH])
def test_llm_player_pauses_on_limits_never_falls_back(kind):
    prov = MockProvider(responder=lambda s, p, sc: LLMResponse(kind=kind, text="You've hit your session limit"))
    p = LLMPlayer(prov)
    p.on_game_start(seat_info())
    with pytest.raises(InferencePaused) as ei:
        p.decide(req_from(select(CHOICES)))
    assert ei.value.kind == kind


def test_llm_session_rotation_carries_plan():
    prov = MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "pass", "plan": "hold up removal"})
    p = LLMPlayer(prov, session_max_decisions=2)
    p.on_game_start(seat_info())
    for _ in range(5):
        p.decide(req_from(select(CHOICES)))
    ids = [c["session_id"] for c in prov.calls]
    assert len(set(ids)) == 3  # rotated twice
    third_session_first = next(c for c in prov.calls if c["session_id"] == ids[-1])
    assert "hold up removal" in third_session_first["prompt"]


def test_prompt_is_compact_and_incremental():
    prov = MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "pass"})
    p = LLMPlayer(prov)
    p.on_game_start(seat_info())
    for _ in range(3):
        p.decide(req_from(select(CHOICES, board_=board("Claude1", ["Lightning Bolt"]))))
    # decklist only in the system prompt, never repeated per decision
    assert all("Sol Ring" not in c["prompt"] for c in prov.calls)
    assert "Sol Ring" in prov.calls[0]["system"]


# ------------------------------------------------------------- Claude Code provider (no real calls)

def test_classify_failure():
    assert classify_failure("You've hit your session limit · resets 3pm") == RATE_LIMITED
    assert classify_failure("API Error: 429 Request rejected") == RATE_LIMITED
    assert classify_failure("Not logged in · Please run /login") == AUTH
    assert classify_failure("Invalid API key") == AUTH
    assert classify_failure("something else broke") == ERROR


@pytest.fixture
def provider(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_LAB_CLAUDE", "claude")
    return ClaudeCodeProvider(model="haiku", workdir=tmp_path)


def test_provider_strips_billing_env(provider, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-should-not-pass")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://example.invalid")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    env = provider.child_env()
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_BASE_URL" not in env and "ANTHROPIC_AUTH_TOKEN" not in env


def test_provider_args_isolated_session(provider):
    s = provider.new_session("g1:seat1", "SYSTEM")
    args = provider.build_args(s, {"type": "object"})
    assert "--bare" not in args
    assert args[args.index("--model") + 1] == "haiku"
    assert args[args.index("--tools") + 1] == ""
    assert "--session-id" in args and "--resume" not in args
    s.started = True
    args2 = provider.build_args(s, {"type": "object"})
    assert args2[args2.index("--resume") + 1] == s.session_id


def test_provider_parses_structured_output_and_usage(provider):
    s = provider.new_session("g1:seat1", "SYSTEM")
    out = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "",
                      "session_id": s.session_id, "structured_output": {"choice": "p3", "reason": "go"},
                      "usage": {"input_tokens": 120, "output_tokens": 30, "cache_read_input_tokens": 900},
                      "total_cost_usd": 0.0012, "modelUsage": {"claude-haiku-5-5": {}}})
    r = provider.parse_output(s, 0, out, "", 1500.0)
    assert r.kind == OK and r.data == {"choice": "p3", "reason": "go"}
    assert r.usage["input_tokens"] == 120 and r.usage["cache_read_input_tokens"] == 900
    assert r.model == "claude-haiku-5-5" and s.started


def test_provider_reports_limit_as_rate_limited(provider):
    s = provider.new_session("g1:seat1", "SYSTEM")
    out = json.dumps({"type": "result", "subtype": "error", "is_error": True, "result": "You've hit your weekly limit"})
    r = provider.parse_output(s, 1, out, "", 100.0)
    assert r.kind == RATE_LIMITED and not s.started


def test_provider_reports_auth(provider):
    s = provider.new_session("g1:seat1", "SYSTEM")
    r = provider.parse_output(s, 1, "", "Not logged in · Please run /login", 100.0)
    assert r.kind == AUTH


def test_render_prompt_contains_legal_options():
    r = req_from(select(CHOICES, board_=board("Me", ["Lightning Bolt"], {"Opp": 7})))
    text = render_prompt(r)
    assert "p3: Lightning Bolt" in text and "Opp: life 40" in text and "hand 7" in text


def test_parse_real_xmage_context():
    assert parse_context("T1 Precombat Main/Precombat Main (Heur1) YOUR_MAIN") == (1, "PRECOMBAT_MAIN", "Heur1")
    assert parse_context("T2 Combat/Declare Attackers (Rand4)") == (2, "DECLARE_ATTACKERS", "Rand4")


def test_deterministic_pass_when_nothing_playable():
    raw = {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "boolean",
           "message": "Play instants and activated abilities", "board": board("Me", ["Counterspell"])}
    d = try_resolve(req_from(raw))
    assert d is not None and d.params == {"choice": "no"} and d.source == "deterministic"


def test_no_auto_pass_if_something_is_playable():
    b = board("Me", ["Counterspell"])
    b[0]["hand"][0]["playable"] = True
    raw = {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "boolean",
           "message": "Play instants and activated abilities", "board": b}
    assert try_resolve(req_from(raw)) is None


def test_attackers_validation():
    legal = LegalSpec(response_type="select", combat_phase="declare_attackers",
                      choices=[{"index": 0, "id": "p1", "name": "Bear"}, {"index": 1, "id": "p2", "name": "Elf"}])
    assert validate({"attackers": "p1,p2"}, legal) is None
    assert validate({"attackers": "all"}, legal) is None
    assert validate({"attackers": "p1,all"}, legal) is not None
    assert validate({"attackers": "p9"}, legal) is not None


def test_optional_target_is_not_auto_picked():
    raw = {"action_pending": True, "action_type": "GAME_TARGET", "response_type": "index", "required": False,
           "can_cancel": True, "message": "Select up to one creature",
           "choices": [{"index": 0, "id": "p72", "name": "Ape Token"}], "board": board("Me", [])}
    r = req_from(raw)
    assert r.legal.can_pass and try_resolve(r) is None
    raw.update(required=True, can_cancel=False)
    d = try_resolve(req_from(raw))
    assert d is not None and d.params == {"choice": "p72"}


def test_implausible_x_is_rejected_and_players_stay_small():
    legal = LegalSpec(response_type="amount", min=0, max=2147483647)
    assert validate({"amount": 949223458}, legal) is not None
    assert validate({"amount": 5}, legal) is None
    raw = {"action_pending": True, "action_type": "GAME_GET_AMOUNT", "response_type": "amount", "min": 0,
           "max": 2147483647, "message": "Announce the value for {X}", "board": board("Me", []), "untapped_lands": 4}
    r = req_from(raw)
    assert RandomLegalPlayer(seed=3).decide(r).params["amount"] <= 10
    assert HeuristicPlayer().decide(r).params["amount"] == 4
    assert "no fixed limit" in render_prompt(r, None)


def test_claude_code_thinking_off_by_default(monkeypatch):
    from commander_lab.llm.claude_code import ClaudeCodeProvider
    monkeypatch.setenv("MAX_THINKING_TOKENS", "8000")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    p = ClaudeCodeProvider(exe="claude")
    env = p.child_env()
    assert p.model == "claude-haiku-4-5"
    assert env["MAX_THINKING_TOKENS"] == "0" and "ANTHROPIC_API_KEY" not in env
    assert "MAX_THINKING_TOKENS" not in ClaudeCodeProvider(exe="claude", thinking=True).child_env()


def test_split_amounts_meets_every_minimum():
    """Battle box, 28 Dec 2026: four counters on two targets were answered 4 and 0 until the game stalled."""
    two = [{"min": 1, "max": 4}, {"min": 1, "max": 4}]
    legal = LegalSpec(response_type="multi_amount", items=two, total_min=4, total_max=4)
    assert validate({"amounts": [4, 0]}, legal) is not None
    assert fallback_decision(legal) == {"amounts": [3, 1]}
    assert validate(fallback_decision(legal), legal) is None
    assert split_amounts([{}, {}], 3) == [3, 0]                              # no ranges given: as before
    assert split_amounts([{"min": 0, "max": 2}, {"min": 0, "max": 5}], 6) == [2, 4]
