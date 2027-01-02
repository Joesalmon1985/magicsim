package commanderlab.pilot;

import mage.constants.PhaseStep;
import mage.abilities.keyword.DeathtouchAbility;
import mage.abilities.keyword.DoubleStrikeAbility;
import mage.abilities.keyword.IndestructibleAbility;
import mage.game.Game;
import mage.game.combat.CombatGroup;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Ways to attack worth trying, and one sound way to block. */
final class Combat {

    record Attack(String name, Map<UUID, UUID> who, double score) {
    }

    private Combat() {
    }

    static int power(Permanent p, Game game) {
        int n = Math.max(0, p.getPower().getValue());
        return p.getAbilities(game).containsKey(DoubleStrikeAbility.getInstance().getId()) ? n * 2 : n;
    }

    /** What this creature could still hit for this turn if it is left untapped. */
    static int swings(Permanent p, Game game) {
        boolean before = game.getTurnStepType() == PhaseStep.UPKEEP || game.getTurnStepType() == PhaseStep.DRAW || game.getTurnStepType() == PhaseStep.PRECOMBAT_MAIN;
        return before && p.isCreature(game) && !p.isTapped() && game.isActivePlayer(p.getControllerId()) && p.canAttack(null, game) ? power(p, game) : 0;
    }

    private static boolean deadly(Permanent p, Game game) {
        return p.getPower().getValue() > 0 && p.getAbilities(game).containsKey(DeathtouchAbility.getInstance().getId());
    }

    private static boolean kills(Permanent a, Permanent b, Game game) {
        return !b.getAbilities(game).containsKey(IndestructibleAbility.getInstance().getId())
                && (deadly(a, game) || a.getPower().getValue() >= b.getToughness().getValue() - b.getDamage());
    }

    static List<Attack> attacks(Player me, Judge judge, Game game) {
        List<Attack> res = new ArrayList<>();
        res.add(new Attack("none", Map.of(), 0));
        List<Permanent> mine = new ArrayList<>();
        for (Permanent p : me.getAvailableAttackers(game)) {
            if (power(p, game) > 0) {
                mine.add(p);
            }
        }
        if (mine.isEmpty()) {
            return res;
        }
        for (UUID defender : game.getCombat().getDefenders()) {
            Player who = game.getPlayer(defender);
            Permanent walker = who == null ? game.getPermanent(defender) : null;
            if (walker != null) {
                who = game.getPlayer(walker.getControllerId());
            }
            if (who == null || who.getId().equals(me.getId())) {
                continue;
            }
            List<Permanent> blockers = new ArrayList<>();
            for (Permanent b : game.getBattlefield().getAllActivePermanents(who.getId())) {
                if (b.isCreature(game) && !b.isTapped()) {
                    blockers.add(b);
                }
            }
            Map<UUID, UUID> safe = new LinkedHashMap<>(), all = new LinkedHashMap<>();
            int safeHit = 0, allHit = 0;
            double risk = 0;
            for (Permanent a : mine) {
                if (!a.canAttack(defender, game)) {
                    continue;
                }
                int hit = power(a, game);
                boolean dies = false, blocked = false;
                for (Permanent b : blockers) {
                    if (b.canBlock(a.getId(), game)) {
                        blocked = true;
                        dies |= kills(b, a, game);
                    }
                }
                all.put(a.getId(), defender);
                allHit += hit;
                if (!dies) {
                    safe.put(a.getId(), defender);
                    safeHit += blocked ? hit / 2 : hit;
                } else {
                    risk += judge.onBoard(a, game) * 0.5;
                }
            }
            String at = (walker != null ? walker.getName() : who.getName());
            double each = walker != null ? 0.8 : who.getLife() <= allHit ? 3 : who.getLife() < 15 ? 0.9 : 0.5;
            if (!safe.isEmpty()) {
                res.add(new Attack(at + " safe", safe, safeHit * each));
            }
            if (all.size() > safe.size()) {
                res.add(new Attack(at + " all", all, allHit * each * (blockers.isEmpty() ? 1 : 0.6) - risk));
            }
        }
        Attack kill = kill(mine, me, game);
        if (kill != null) {
            res.add(kill);
        }
        return res;
    }

    /** As many opponents as can be killed at once, the weakest first, whoever they block. */
    private static Attack kill(List<Permanent> mine, Player me, Game game) {
        List<Permanent> free = new ArrayList<>(mine);
        free.sort((a, b) -> power(b, game) - power(a, game));
        List<Player> them = new ArrayList<>();
        for (UUID d : game.getCombat().getDefenders()) {
            Player p = game.getPlayer(d);
            if (p != null && !p.getId().equals(me.getId())) {
                them.add(p);
            }
        }
        them.sort((a, b) -> a.getLife() - b.getLife());
        Map<UUID, UUID> who = new LinkedHashMap<>();
        int dead = 0;
        for (Player p : them) {
            List<Permanent> blockers = new ArrayList<>();
            for (Permanent b : game.getBattlefield().getAllActivePermanents(p.getId())) {
                if (b.isCreature(game) && !b.isTapped()) {
                    blockers.add(b);
                }
            }
            List<Permanent> sent = new ArrayList<>();
            int sum = 0, stopped = 0, hold = blockers.size();
            for (Permanent a : free) {
                if (sum - stopped >= p.getLife()) {
                    break;
                }
                if (!a.canAttack(p.getId(), game)) {
                    continue;
                }
                sent.add(a);
                sum += power(a, game);
                if (hold > 0 && blockers.stream().anyMatch(b -> b.canBlock(a.getId(), game))) {
                    hold--;
                    stopped += power(a, game);      // the strongest are blocked
                }
            }
            if (sum - stopped >= p.getLife()) {
                sent.forEach(a -> who.put(a.getId(), p.getId()));
                free.removeAll(sent);
                dead++;
            }
        }
        return dead == 0 ? null : new Attack("kill " + dead, who, 100 * dead);
    }

    static Map<UUID, UUID> blocks(Player me, Judge judge, Game game) {
        Map<UUID, UUID> res = new LinkedHashMap<>();
        List<Permanent> coming = new ArrayList<>();
        int hit = 0;
        for (CombatGroup g : game.getCombat().getGroups()) {
            boolean here = me.getId().equals(g.getDefendingPlayerId());
            for (UUID id : g.getAttackers()) {
                Permanent a = game.getPermanent(id);
                if (here && a != null) {
                    coming.add(a);
                    hit += me.getId().equals(g.getDefenderId()) ? power(a, game) : 0;
                }
            }
        }
        if (coming.isEmpty()) {
            return res;
        }
        coming.sort((a, b) -> power(b, game) - power(a, game));
        List<Permanent> free = new ArrayList<>();
        for (Permanent b : game.getBattlefield().getAllActivePermanents(me.getId())) {
            if (b.isCreature(game) && !b.isTapped()) {
                free.add(b);
            }
        }
        int left = me.getLife() - hit;
        for (Permanent a : coming) {
            Permanent best = null;
            double most = 0;
            for (Permanent b : free) {
                if (!b.canBlock(a.getId(), game)) {
                    continue;
                }
                boolean win = kills(b, a, game), lose = kills(a, b, game);
                double cost = judge.onBoard(b, game), gain = power(a, game) * (left < 10 ? 1.5 : 0.4) + (left <= 0 ? 60 : left <= 5 ? 8 : 0);
                double v = gain + (win ? judge.onBoard(a, game) : 0) - (lose ? cost : 0) - cost * 0.02;
                if (v > most) {
                    most = v;
                    best = b;
                }
            }
            if (best != null) {
                free.remove(best);
                res.put(best.getId(), a.getId());
                left += power(a, game);
            }
        }
        return res;
    }
}
