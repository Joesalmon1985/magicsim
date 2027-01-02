package commanderlab.pilot;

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
        Map<UUID, UUID> spread = new LinkedHashMap<>();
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
                    spread.putIfAbsent(a.getId(), defender);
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
        return res;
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
