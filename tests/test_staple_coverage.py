"""Coverage of staple-knowledge-v1: every catalogued card has an explicitly registered, non-trivial adviser."""

from __future__ import annotations

from commander_lab.agents.staple import build_registry, coverage
from commander_lab.agents.staple.registry import load_catalogue


def test_catalogue_is_frozen_v1():
    cat = load_catalogue()
    assert cat["meta"]["catalogue"] == "staple-knowledge-v1"
    assert len(cat["card"]) == 136
    assert all(c["xmage"].startswith("implemented") for c in cat["card"])


def test_every_card_has_an_adviser_with_real_hooks():
    rows = coverage()
    missing = [r["name"] for r in rows if r["adviser"] is None]
    assert missing == [], f"{len(missing)} uncovered: {missing}"
    hollow = [r["name"] for r in rows if not (set(r["hooks"]) - {"mulligan"})]
    assert hollow == [], f"advisers with no decision hook: {hollow}"
    nosummary = [r["name"] for r in rows if not r["summary"]]
    assert nosummary == []


def test_registry_holds_no_card_outside_the_catalogue_by_accident():
    names = {c["name"] for c in load_catalogue()["card"]}
    extra = sorted(set(build_registry().names()) - names)
    assert extra == [], extra
