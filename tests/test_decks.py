from pathlib import Path

import pytest

from commander_lab import decks
from commander_lab.decks import (Deck, local_checks, parse_decklist, parse_deck_file, to_dck,
                                 validate_deck_file, engine_check, DEFAULT_ENGINE_ROOT)

FIX = Path(__file__).parent / "fixtures" / "decks"
PRECONS = DEFAULT_ENGINE_ROOT / "Mage.Client" / "release" / "sample-decks" / "Commander" / "Tarkir Dragonstorm (2025)"


def codes(issues):
    return {(i.severity, i.code) for i in issues}


def test_plain_sections():
    d = parse_deck_file(FIX / "plain_100.txt")
    assert d.commanders == ["Test Commander"]
    assert d.total_count == 100 and d.main_count == 99
    assert not [i for i in local_checks(d) if i.severity == "error"]


def test_moxfield_style_with_sideboard_ignored():
    d = parse_deck_file(FIX / "moxfield_100.txt")
    assert d.commanders == ["Test Commander"]
    assert "Sideboard Thing" not in [n for _, n in d.cards]
    assert ("Forest" in [n for _, n in d.cards]) and d.total_count == 100
    assert "Test Card 01" in [n for _, n in d.cards]  # set annotation stripped


def test_cmdr_suffix_and_comments():
    d = parse_deck_file(FIX / "cmdr_suffix.txt")
    assert d.commanders == ["Test Commander"]
    assert d.total_count == 100


def test_xmage_dck_two_commanders():
    d = parse_deck_file(FIX / "xmage_two_cmdr.dck")
    assert d.name == "Two Cmdr"
    assert d.commanders == ["Test Partner A", "Test Partner B"]
    assert d.printings["Forest"] == "TST:300"
    assert ("warning", "two_commanders") in codes(local_checks(d))


def test_formats_inline():
    d = parse_decklist("Commanders:\nAtraxa, Praetors' Voice\nMainboard\n1x Sol Ring (C21) 263\nCommand Tower [CMR:350]\n"
                       "2 Island\nSideboard\n1 Swords to Plowshares\n")
    assert d.commanders == ["Atraxa, Praetors' Voice"]
    assert d.cards == [(1, "Sol Ring"), (1, "Command Tower"), (2, "Island")]
    d2 = parse_decklist("SB: 1 [X:1] Foo\n1 [X:2] Bar\n")
    assert d2.commanders == ["Foo"] and d2.cards == [(1, "Bar")]
    d3 = parse_decklist("1 Bar\n1 Baz", commanders=["Baz"])
    assert d3.commanders == ["Baz"] and d3.cards == [(1, "Bar")]
    d4 = parse_decklist("About\nName My Deck\n\nDeck\n1 Sol Ring\n")
    assert d4.name == "My Deck" and d4.cards == [(1, "Sol Ring")]


def test_size_and_missing_commander_errors():
    d = parse_decklist("1 Sol Ring\n1 Island")
    c = codes(local_checks(d))
    assert ("error", "size") in c and ("error", "no_commander") in c


def test_singleton_error_and_exemptions():
    base = "Commander\n1 Boss\nDeck\n"
    bad = parse_decklist(base + "2 Sol Ring\n10 Snow-Covered Island\n20 Forest\n")
    msgs = [i for i in local_checks(bad) if i.code == "singleton"]
    assert len(msgs) == 1 and "Sol Ring" in msgs[0].message
    ok = parse_decklist(base + "30 Relentless Rats\n7 Seven Dwarves\n9 Nazgûl\n20 Wastes\n")
    assert not [i for i in local_checks(ok) if i.code == "singleton"]
    over = parse_decklist(base + "8 Seven Dwarves\n10 Nazgul\n")
    assert len([i for i in local_checks(over) if i.code == "singleton"]) == 2


def test_commander_duplicated_in_main_is_error():
    d = parse_decklist("Commander\n1 Boss\nDeck\n2 Boss\n")
    assert ("error", "singleton") in codes(local_checks(d))


def test_to_dck_round_trip():
    d = parse_deck_file(FIX / "xmage_two_cmdr.dck")
    text = to_dck(d)
    assert "SB: 1 [TST:500] Test Partner A" in text
    d2 = parse_decklist(text)
    assert (d2.name, d2.commanders, d2.cards) == (d.name, d.commanders, d.cards)
    plain = parse_deck_file(FIX / "plain_100.txt")
    p2 = parse_decklist(to_dck(plain))
    assert p2.commanders == plain.commanders and p2.cards == plain.cards  # placeholder tags stripped again


def test_validate_report_local_only():
    r = validate_deck_file(FIX / "plain_100.txt")
    assert r["ok"] and r["engine"] is None
    assert "OK" in decks.render_report(r)


# ------------------------------------------------------------------ engine (slow: starts a JVM, ~20 s each)

@pytest.mark.engine
@pytest.mark.parametrize("name", ["Abzan Armor (WBG)", "Temur Roar (URG)"])
def test_engine_legal_precons(name):
    r = engine_check(PRECONS / f"{name}.dck", DEFAULT_ENGINE_ROOT)
    assert r.tool_error is None, r.tool_error
    assert r.legal, r.errors
    assert r.card_count == 100 and len(r.commanders) == 1 and not r.unknown_cards


def _abzan_lines():
    return (PRECONS / "Abzan Armor (WBG).dck").read_text(encoding="utf-8").splitlines()


def _msgs(r):
    return " | ".join(f"{e['type']}:{e['group']}:{e['message']}" for e in r.errors)


# XMage's Commander validator stops after size / singleton / commander errors and only then checks colour
# identity, so each defect is exercised on its own deck.

@pytest.mark.engine
def test_engine_wrong_colour_identity(tmp_path):
    out = [("1 [M10:146] Lightning Bolt" if "Arbor Adherent" in l else l) for l in _abzan_lines()]
    p = tmp_path / "colour.dck"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    r = engine_check(p, DEFAULT_ENGINE_ROOT)
    assert r.tool_error is None, r.tool_error
    assert not r.legal and r.card_count == 100
    assert "Lightning Bolt" in _msgs(r), _msgs(r)


@pytest.mark.engine
def test_engine_duplicate_nonbasic_and_99_cards(tmp_path):
    out = []
    for l in _abzan_lines():
        if "Anguished Unmaking" in l:
            out += [l, l]
        elif "Access Tunnel" in l:
            continue
        else:
            out.append(l)
    # +1 duplicate, -1 Access Tunnel => 100 but a duplicate; then drop one more card => 99
    dup = tmp_path / "dup.dck"
    dup.write_text("\n".join(out) + "\n", encoding="utf-8")
    r = engine_check(dup, DEFAULT_ENGINE_ROOT)
    assert not r.legal and r.card_count == 100
    assert "Anguished Unmaking" in _msgs(r) and "Too many" in _msgs(r)

    short = [l for l in _abzan_lines() if "Access Tunnel" not in l]
    p99 = tmp_path / "short.dck"
    p99.write_text("\n".join(short) + "\n", encoding="utf-8")
    r = engine_check(p99, DEFAULT_ENGINE_ROOT)
    assert not r.legal and r.card_count == 99
    assert any(e["type"] == "DECK_SIZE" for e in r.errors), _msgs(r)


@pytest.mark.engine
def test_engine_name_only_deck_resolves(tmp_path):
    d = parse_decklist("Commander\nFelothar the Steadfast\nDeck\n1 Sol Ring\n")
    p = tmp_path / "small.dck"
    p.write_text(to_dck(d), encoding="utf-8")
    r = engine_check(p, DEFAULT_ENGINE_ROOT, resolved_out=tmp_path / "resolved.dck")
    assert not r.unknown_cards and r.commanders == ["Felothar the Steadfast"]
    assert "[" in (tmp_path / "resolved.dck").read_text(encoding="utf-8")
    assert "XXX" not in (tmp_path / "resolved.dck").read_text(encoding="utf-8")


def test_parse_strips_category_hashtags():
    d = parse_decklist("Commander\n1 Licia, Sanguine Tribune\nDeck\n"
                       "1 Aetherflux Reservoir (BRR) 2 #Lifegain #Wincon\n"
                       "1 Sol Ring (SOC) 427 *F* #Ramp\n"
                       "1 Serra Ascendant (PLST) M11-28 #Lifegain\n1 Plains\n")
    assert [n for _, n in d.cards] == ["Aetherflux Reservoir", "Sol Ring", "Serra Ascendant", "Plains"]
    assert d.printings["Aetherflux Reservoir"] == "BRR:2"
    assert d.printings["Serra Ascendant"] == "PLST:M11-28"
