"""A list that is none of the lab's: its cards are looked up once and the pilots know them by name (F-282). No JVM here."""
import json
from pathlib import Path

from commander_lab import catalogue as c

LAB = Path(__file__).resolve().parents[1] / "data/catalogue/lab-decks-v1.json"
MOON = {"found": True, "query": "Blood Moon", "name": "Blood Moon", "mana_cost": "{2}{R}", "mana_value": 3, "types": ["ENCHANTMENT"],
        "subtypes": [], "supertypes": [], "rules": ["Nonbasic lands are Mountains."]}


def test_unknown_cards_are_looked_up_once_and_known_ones_stay_as_they_are(tmp_path, monkeypatch):
    asked = []

    def dump(names, engine_root=None, workdir=None):
        asked.append(names)
        return {c.fold("Blood Moon"): MOON}
    monkeypatch.setattr(c, "dump_cards", dump)
    more = tmp_path / "x" / "more.json"
    assert c.learn(["Sol Ring", "Blood Moon", "No Such Card"], more, LAB) == ["No Such Card"]
    assert asked == [["Blood Moon", "No Such Card"]]                 # Sol Ring is in the catalogue
    assert c.learn(["Blood Moon"], more, LAB) == [] and len(asked) == 1
    monkeypatch.delenv(c.MORE_CARDS, raising=False)
    plain = c.Catalogue.load(LAB)
    assert plain.get("Blood Moon") is None
    doc = json.loads(more.read_text(encoding="utf-8"))
    doc["cards"]["sol ring"] = dict(MOON, name="Sol Ring")
    more.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv(c.MORE_CARDS, str(more))
    told = c.Catalogue.load(LAB)
    assert told.get("Blood Moon")["types"] == ["ENCHANTMENT"] and told.get("Sol Ring") == plain.get("Sol Ring")
    monkeypatch.setenv(c.MORE_CARDS, str(tmp_path / "gone.json"))
    assert c.Catalogue.load(LAB).cards == plain.cards
