"""What the rest of the pilot may ask the interaction part, and the part that is not there.

The winning and developing modules know only this file. ``NoInteraction`` answers "nothing" to every question, so the pilot
plays its own game without an interaction part; player.py puts csi/interact's ``Interaction`` in its place.
"""

from __future__ import annotations

from typing import Any


WIN_LINE = "csi_win_line"        # {"turn", "choice", "cards", "begun"}: a win this turn that a deck's own search is playing out


def win_line(ctx: Any, choice: Any = None, cards: Any = ()) -> None:
    """A development search has a win for this turn: ``choice`` is its next play, ``cards`` what the plays after it still use. Without a choice:
    it has none (any more). The coordinator's committed wins are known by other means."""
    mem = ctx.memory.__dict__
    old = mem.get(WIN_LINE) or {}
    if choice is None:
        mem.pop(WIN_LINE, None)
    else:
        mem[WIN_LINE] = {"turn": ctx.view.turn, "choice": str(choice), "cards": frozenset(cards), "begun": old.get("turn") == ctx.view.turn and old.get("begun", False)}


def win_played(ctx: Any, choice: Any) -> None:
    """The choice just made: where it is that search's play, its win is under way."""
    line = ctx.memory.__dict__.get(WIN_LINE)
    if line and line["turn"] == ctx.view.turn and line["choice"] == str(choice):
        line["begun"] = True


def win_under_way(ctx: Any) -> frozenset:
    """The cards that the win under way still uses; none: no such win is."""
    line = getattr(getattr(ctx, "memory", None), "__dict__", {}).get(WIN_LINE)
    return line["cards"] if line and line["turn"] == ctx.view.turn and line["begun"] and ctx.view.my_turn else frozenset()


class NoInteraction:
    # -- recommendations, in the places the specialist and the stack coordinator ask for them
    def protect_win(self, ctx: Any) -> list:
        """Answers to what is aimed at our own win."""
        return []

    def stop_win(self, ctx: Any) -> list:
        """Answers to an opposing win: on the stack, on the board, in combat."""
        return []

    def pact_guard(self, ctx: Any) -> list:
        """Vetoes on Pact of Negation for anything but a win."""
        return []

    def conserve(self, ctx: Any, csi: Any) -> list:
        """Vetoes on casts that would leave a needed answer unpayable."""
        return []

    def answer_target(self, ctx: Any) -> list:
        """The target of an answer: the stack object it was cast for."""
        return []

    def opp_choice(self, ctx: Any) -> list:
        """What we hand an opponent who makes us choose."""
        return []

    def stop_target(self, ctx: Any) -> list:
        """The target of an answer cast to stop a win."""
        return []

    def lock_target(self, ctx: Any) -> list:
        """An opposing artifact lock for our removal."""
        return []

    def aim(self, ctx: Any) -> list:
        """The target of our removal, bounce, theft or damage where no win names it."""
        return []

    def replaces(self) -> frozenset:
        """The general advisers whose question this part answers itself: they are not asked."""
        return frozenset()

    def keeps(self, ctx: Any) -> tuple:
        """The held answers whose mana a payment should leave, the best first."""
        return ()

    def for_the_win(self, ctx: Any) -> tuple:
        """The held counterspells that need mana, while no free one is held: what a win about to be cast should leave payable."""
        return ()

    def braces(self, ctx: Any, name: str) -> bool:
        """This held card gets us through an attack that we would not live through before our next turn."""
        return False

    def worth_keeping(self, ctx: Any, within: float = 2.0) -> tuple:
        """((worth, held answer, the mana it needs), ...) against a win ``within`` so many turns, for a choice among ways to the same end."""
        return ()

    def reserves(self, ctx: Any, names: list, held: bool = True) -> dict:
        """{answer: the turns it takes from the nearest opposing win until our next turn}, as fuel for a free one too (card_worth.py)."""
        return {}

    def new_hands(self, ctx: Any, name: str) -> float:
        """How much nearer to their wins this wheel in our hand brings the opponents, 1 for a win at once (exchange.py)."""
        return 0.0

    def waiting_land(self, ctx: Any) -> dict:
        """{land: whose win it answers}: the land drop a planner leaves out when no step of its own needs the mana."""
        return {}

    def helped(self, ctx: Any, names: Any, cost: int = 0) -> list:
        """(turns, opponent) of each named one with one more card of its choice, the furthest from winning first."""
        return []

    def misread(self, ctx: Any, recs: list) -> list:
        """The recommendations of others that misread a lock on the table: they are left out."""
        return []

    # -- what the pilot itself asks
    def castable_answers(self, ctx: Any, item: dict, win_this_turn: bool) -> list[str]:
        """The answers to an opposing stack item we can cast now, best first."""
        return []

    def others_answered(self, ctx: Any, name: str, against: list) -> bool:
        """Of ``against``, all that stands against our win, this answer takes one, and other answers of ours take the rest (pact.never_due)."""
        return False

    def against_win(self, ctx: Any) -> dict | None:
        """Who could answer our win now and on our next turn, {"risk", "later", "open", "cards", "who"}; None where nobody plays against us."""
        return None

    def covered_by(self, ctx: Any, pieces: Any, beside: Any) -> str:
        """The card we hold that protects a win of these pieces now, free or paid beside it; "" for none."""
        return ""

    def cover_ahead(self, ctx: Any, pieces: Any) -> tuple[int, int, bool]:
        """(protection held and not payable now, how much our library holds, whether a search we can cast brings one)."""
        return 0, 0, False

    def seek_cover(self, ctx: Any, pieces: Any, spare: Any) -> list:
        """While a win is held for protection: the shield put down, or the search that brings one."""
        return []

    def beaten(self, ctx: Any, pieces: Any = ()) -> str:
        """Why a win that waits may never come: a win or an attack of an opponent that nothing we hold stops; "" for neither."""
        return ""

    def loop_defence(self, ctx: Any) -> None:
        """Notes an opposing spell aimed at a win step cast outside a turn plan."""

    def shield_first(self, ctx: Any, csi: Any, acts: tuple):
        """(acts, result) of a verified win changed to put a shield first, or None: go now."""
        return None

    def guard_commander(self, ctx: Any, csi: Any, acts: tuple):
        """(acts, result, state) of a verified win changed so that a commander is in play when its key spell is cast, for the answer that
        is free with one, or None: go as planned."""
        return None

    def shield_found(self, ctx: Any, csi: Any, recs: list) -> list:
        """A shield before the first step of a win that is certain and planned afresh at every step (an opponent splits a pile of it)."""
        return []

    def shield_win(self, ctx: Any, behind: Any) -> Any:
        """A win found by the search, about to be committed, with a spell of ours put before it that keeps opponents from answering
        it, or None: go now. ``behind(card name)``: the route that casts that card first and still wins, or None."""
        return None

    def wanted(self, ctx: Any) -> tuple | None:
        """(the opposing object on top of the stack that is aimed at our win, the cards of our deck that counter it, whether one we hold
        can be cast now), or None. Digging for one is the win part's (coordinator._reach)."""
        return None

    def hold_back(self, ctx: Any, recs: list, kind: str) -> list:
        """Vetoes on what any part recommended."""
        return []

    def read_clock(self, ctx: Any) -> list[dict]:
        """How many turns each opponent is from winning, the closest first: for the record."""
        return []

    def wins_this_turn(self, ctx: Any) -> bool:
        """The opponent whose turn runs wins on it with what is in play, the mana that is left and what is on the stack (last_turn.py)."""
        return False

    def nearest_win(self, ctx: Any) -> float:
        """From 0 to 1, how near the closest opposing win is: 1 when it comes on that player's next turn (posture.py)."""
        return 0.0

    def answer_risk(self, ctx: Any) -> float | None:
        """The chance that an opponent answers a win tried now, from what everyone sees; None where nobody can."""
        return None

    def note_answer(self, ctx: Any, verdict: Any) -> None:
        """Remembers what the answer just cast was cast for."""


NOBODY = NoInteraction()


def part(ctx: Any) -> NoInteraction:
    """The interaction part of the pilot whose decision this is, or the one that answers "nothing"."""
    spec = getattr(getattr(ctx, "memory", None), "__dict__", {}).get("csi_spec")
    return getattr(spec, "interact", None) or NOBODY
