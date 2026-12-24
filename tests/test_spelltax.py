"""What Damping Sphere and its like add to our spells, read from their rules texts."""
from commander_lab.agents.csi import spelltax
from tests.test_bluefarm_boards import CAT

SPHERE = spelltax.Tax(each=1, lands_c=True)


def rules(name):
    return (CAT.get(name) or {}).get("rules")


def test_the_reader():
    assert spelltax.read([(rules("Damping Sphere"), False)]) == SPHERE == spelltax.read([(rules("Damping Sphere"), True)])
    assert spelltax.read([(rules("Defense Grid"), False)]).theirs == 3
    assert spelltax.read([(("Noncreature spells cost {1} more to cast.",), True)]).noncreature == 1
    others = ("Spells your opponents cast cost {1} more to cast.",)
    assert spelltax.read([(others, False)]).always == 1 and not any(spelltax.read([(others, True)]))
    assert not any(spelltax.read([(rules("Sol Ring"), False), (None, True)]))
    assert SPHERE.on(0) == 0 and SPHERE.on(2) == SPHERE.on(2, creature=True) == 2
    thalia = spelltax.Tax(noncreature=1)
    assert thalia.on(3) == 1 and thalia.on(3, creature=True) == 0
    assert spelltax.Tax(theirs=3).on(0) == 0 and spelltax.Tax(theirs=3).on(0, my_turn=False) == 3
