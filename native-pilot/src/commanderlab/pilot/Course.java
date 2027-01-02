package commanderlab.pilot;

import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * What it means to do over the coming turns. A stage is the steps of one own turn, what they need to be where when that turn begins, and what may follow:
 * one continuation for each way the others were imagined to answer, so the next turn takes the one whose needs are met. It is never obeyed blindly: the
 * steps of a stage are carried out first when that turn is thought about, and stand only if nothing better is found.
 */
final class Course {

    /** One turn of it. {@code needs}: the own cards it uses, each with the zone it has to be in. */
    record Stage(List<Search.Step> steps, Map<UUID, Zone> needs, double worth, boolean wins, List<Stage> next) {

        boolean stands(Player me, Game game) {
            for (Map.Entry<UUID, Zone> e : needs.entrySet()) {
                if (game.getState().getZone(e.getKey()) != e.getValue()
                        || e.getValue() == Zone.BATTLEFIELD && (game.getPermanent(e.getKey()) == null || !game.getPermanent(e.getKey()).isControlledBy(me.getId()))) {
                    return false;
                }
            }
            return true;
        }

        String show() {
            return (wins ? "win by " : "") + steps.stream().limit(6).map(Search.Step::show).toList() + (next.isEmpty() ? "" : " then " + next.get(0).show());
        }
    }

    /** What may follow this turn, the likeliest first. */
    private List<Stage> next = List.of();
    private int from = -1;
    /** How often a turn began with a stage of it that still stood, and with none. */
    int kept, dropped;

    /** The stage is only what this player knows: its steps and its own cards. */
    static Stage stage(Game at, UUID me, Set<UUID> hidden, List<Search.Step> steps, double worth, boolean wins, List<Stage> next) {
        Map<UUID, Zone> needs = new HashMap<>();
        Set<UUID> own = new HashSet<>(at.getPlayer(me).getHand());
        own.addAll(at.getPlayer(me).getGraveyard());
        for (Permanent p : at.getBattlefield().getAllActivePermanents(me)) {
            own.add(p.getId());
        }
        own.addAll(at.getPlayer(me).getCommandersIds());
        List<Search.Step> known = new ArrayList<>();
        for (Search.Step s : steps) {
            UUID id = s.ability == null ? null : s.ability.getSourceId();
            if (id != null && hidden.contains(id)) {
                break;      // a card it only imagined to have drawn: from there on it is a hope and not a plan
            }
            if (id != null && own.contains(id)) {
                needs.putIfAbsent(id, at.getState().getZone(id));
            }
            known.add(s);
        }
        return new Stage(known, needs, worth, wins && known.size() == steps.size(), next);
    }

    void keep(int turn, List<Stage> stages) {
        from = turn;
        next = stages.stream().filter(s -> !s.steps.isEmpty()).sorted(Comparator.comparingDouble(s -> -s.worth)).toList();
    }

    /** What was meant for the turn that begins now, as far as it still can be done; best first. */
    List<List<Search.Step>> due(Player me, Game game) {
        if (next.isEmpty() || game.getTurnNum() == from) {
            return List.of();
        }
        List<List<Search.Step>> res = new ArrayList<>();
        List<Stage> after = new ArrayList<>();
        for (Stage s : next) {
            if (s.stands(me, game)) {
                res.add(s.steps);
                after.addAll(s.next);
            }
        }
        kept += res.isEmpty() ? 0 : 1;
        dropped += res.isEmpty() ? 1 : 0;
        next = after;       // until this turn has been thought about, what was to follow it stays
        from = game.getTurnNum();
        return res;
    }

    String show() {
        return next.isEmpty() ? "nothing planned" : next.get(0).show() + (next.size() > 1 ? " or " + next.get(1).show() : "");
    }
}
