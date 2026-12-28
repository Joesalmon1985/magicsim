"""The one place where the laws meet the new pilot: position in, chosen answer and plan out. Its author may fill in more of
the plan; nothing else here knows the pilot."""

from __future__ import annotations

from copy import copy
from typing import Any

from .adapter import Case, Reply, Step


def request(row: dict[str, Any]) -> Any:
    from commander_lab.decisions import DecisionRequest, LegalSpec
    legal = {k: v for k, v in row["legal"].items() if k in LegalSpec.__dataclass_fields__}
    return DecisionRequest(game_id=row["game_id"], seat=row["seat"], player_name=row["player"], seq=int(row["decision_id"].rsplit(":", 1)[1]),
                           action_type=row["decision_type"], message=row["message"], context=row.get("context") or "", turn=row["turn"],
                           step=row["step"], active_player=row["active_player"], observation=row["observation"],
                           legal=LegalSpec(**legal), game_seq=row.get("game_seq"))


def seat_info(case: Case) -> Any:
    from commander_lab.players.base import SeatInfo
    s = case.seat
    return SeatInfo(game_id=case.row["game_id"], seat=s["seat"], name=s["name"], commander=s["commander"], decklist=list(s["decklist"]),
                    opponents=list(s["opponents"]), choice_seed="laws")


def _own(memory: Any) -> Any:
    """A copy: all in it is frozen but this one table."""
    memory = copy(memory)
    if hasattr(memory, "voices"):
        memory.voices = dict(memory.voices)
    return memory


class PilotAdapter:
    name = "pilot-v11"

    def ask(self, case: Case) -> Reply:
        from commander_lab.pilot.player import PilotPlayer
        player = PilotPlayer()
        player.on_game_start(seat_info(case))
        if case.memory is not None:
            player.pilot.memory = _own(case.memory)
        ours = True                                                  # it would have made the play that this question is about
        for row in case.before:
            did = player.decide(request(row)).params
            ours &= not row["legal"].get("choices") or str(did.get("choice")) == str(row["decision"].get("choice"))
        params = dict(player.decide(request(case.row)).params)
        said = player.pilot.record
        sure = [" > ".join(o.steps) for o in said.offers if o.certain and o.aim == "win"]
        return Reply(params, self._plan(player.pilot) if ours else (), said.aim or said.kind, win=(sure or [""])[0])

    def follow(self, case: Case, memory: Any) -> Any:
        """Only what is seen. What was sent is another player's, and the pilot does not take it for its own: of permissions given by a
        spell it knows nothing afterwards, and nothing of abilities used once a turn."""
        if memory is None:
            from commander_lab.pilot.player import PilotPlayer
            player = PilotPlayer()
            player.on_game_start(seat_info(case))
            memory = player.pilot.memory
        memory = _own(memory)
        memory.see(request(case.row))
        return memory

    @staticmethod
    def _plan(pilot: Any) -> tuple[Step, ...]:
        """The steps from the one just sent on."""
        going = pilot.progress
        id = lambda r: str(getattr(r, "id", "") or "")                                 # noqa: E731
        out = []
        for a in going.plan.steps[max(going.at - 1, 0):] if going.plan else ():
            a = getattr(a, "action", a)
            pays = tuple(i for s in a.payment.steps if (i := id(getattr(s, "source", None) or getattr(s, "ref", None))))
            out.append(Step(a.kind.value, id(a.source), pays, tuple(map(id, a.targets)), tuple(id(r) for p in a.picks for r in p.refs), a.x))
        return tuple(out)
