"""A tax with storm counts the spells of the turn that this seat saw (csi/interact/seen.py, answers.tax_share)."""

from commander_lab.agents.csi.interact.answers import tax_share
from tests.test_aim import position
from tests.test_one_answer import item


def table(lands=5):
    part, ctx = position({"Sisay": ["Command Tower"] * lands, "Kinnan": []}, kind="priority")
    ctx.view.active_player = "Sisay"
    return part, ctx


def sees(part, ctx, *spells, who="Sisay"):
    """The seat is asked with each spell alone on the stack; the last one stays there."""
    for i, name in enumerate(spells):
        ctx.view.stack = [{**item(who, name), "id": f"{who}{ctx.view.turn}{ctx.view.active_player}{i}"}]
        part.look(ctx)
    return tax_share(ctx, "Flusterstorm", ctx.view.stack[0])


def test_the_spells_that_have_left_the_stack_count():
    one, three, six = (sees(*table(), *(["Dark Ritual"] * n + ["Vampiric Tutor"])) for n in (0, 2, 5))
    assert one < three < six == 1.0


def test_a_tax_without_storm_is_the_same():
    part, ctx = table()
    sees(part, ctx, "Dark Ritual", "Dark Ritual", "Vampiric Tutor")
    assert tax_share(ctx, "Daze", ctx.view.stack[0]) < 0.2


def test_another_players_turn_starts_again():
    """The engine's turn number is the same for all four players' turns."""
    part, ctx = table()
    sees(part, ctx, "Dark Ritual", "Dark Ritual", who="Kinnan")
    ctx.view.active_player = "Kinnan"
    assert sees(part, ctx, "Vampiric Tutor") == sees(*table(), "Vampiric Tutor")


def test_a_spell_seen_twice_counts_once():
    part, ctx = table()
    first = sees(part, ctx, "Vampiric Tutor")
    part.look(ctx)
    part.look(ctx)
    assert tax_share(ctx, "Flusterstorm", ctx.view.stack[0]) == first
