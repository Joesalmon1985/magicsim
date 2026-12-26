"""Whether a permanent's own abilities are switched off, read from what stands on it (batch E of tr-v9: our own Collector Ouphe was taken to be off)."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import resources


def permanent(*rules):
    return NS(name="X", rules=list(rules), card={"types": ["Creature"], "rules": list(rules)})


@pytest.mark.parametrize("rule", ["Activated abilities of artifacts can't be activated.", "Activated abilities of creatures can't be activated.",
                                  "Activated abilities of sources with the chosen name can't be activated unless they're mana abilities."])
def test_a_card_that_switches_off_others_is_not_off_itself(rule):
    assert not resources.restricted(permanent(rule, "{T}: Add one mana of any color."))


@pytest.mark.parametrize("rule", ["{this} can't use activated abilities", "Its activated abilities can't be activated.",
                                  "Activated abilities of {this} can't be activated."])
def test_a_card_whose_own_abilities_are_off_is(rule):
    assert resources.restricted(permanent(rule, "{T}: Add one mana of any color."))
