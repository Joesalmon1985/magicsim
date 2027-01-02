package commanderlab.pilot;

import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * The game as a race. For its own seat: in how many turns could it win, by the nearest combination or by attacking? For every other: how soon could that one win
 * or kill it? From the two comes one figure, the chance to be first, and every objective is worth what it would add to that: no objective has a value of its
 * own, and a deck that cannot be raced is stopped for the same reason for which a race that is won is run.
 */
final class Race {

    enum Goal {COMBINE, ATTACK, STOP, DEFEND, BUILD}

    /** Turns until it wins by a combination, and by damage. */
    double combine = FAR, attack = FAR;
    /** For each other player: turns until it has killed this one with what it has on the table, and until it may win otherwise. */
    final List<Rival> rivals = new ArrayList<>();

    record Rival(UUID id, String name, double kills, double wins) {
        double soon() {
            return Math.min(kills, wins);
        }
    }

    static final double FAR = 12;
    /**
     * So many turns apart the race is half decided; and how much faster a good player wins than what it shows on the table says. Both fitted to 600 turns of
     * games against the specialists and itself (docs/native-pilot/RESULTS.md): at 1 and 2, "90 %" was won one time in five.
     */
    private static final double SURE = Double.parseDouble(System.getProperty("pilot.sure", "3")), PACE = Double.parseDouble(System.getProperty("pilot.pace", "0.5"));

    static Race of(Player me, Game game, Set<UUID> hidden, Plan plan) {
        Race r = new Race();
        r.combine = plan.turnsToWin(me, game, hidden);
        double power = 0, guard = 0;
        for (Permanent c : game.getBattlefield().getAllActivePermanents(me.getId())) {
            if (c.isCreature(game)) {
                power += Combat.power(c, game);
                guard += c.isTapped() ? 0 : Math.max(1, c.getToughness().getValue());
            }
        }
        double life = 0;
        for (Player o : game.getPlayers().values()) {
            if (o.getId().equals(me.getId()) || o.hasLost() || o.hasLeft()) {
                continue;
            }
            double hit = 0, block = 0;
            for (Permanent c : game.getBattlefield().getAllActivePermanents(o.getId())) {
                if (c.isCreature(game)) {
                    hit += Combat.power(c, game);
                    block += 1;
                }
            }
            life += Math.max(1, o.getLife()) + block * 2;
            // one of three it may attack; and it will not stop growing
            double blow = Math.max(0, hit - guard * 0.4) * 0.5 + 0.5;
            r.rivals.add(new Rival(o.getId(), o.getName(), Math.min(FAR, lasts(me.getLife(), blow, 1)), Math.min(FAR, (1 + (1 - plan.threat(o, game) / 60) * 9) * PACE)));
        }
        r.attack = Math.min(FAR, lasts(life, power * 0.8, 0.7));
        return r;
    }

    /** Turns until so much life is gone, if the blows grow a little each turn. */
    private static double lasts(double life, double blow, double more) {
        if (life <= 0) {
            return 0;
        }
        // blow * t + more * t * t / 2 = life
        return (-blow + Math.sqrt(blow * blow + 2 * more * life)) / more;
    }

    double mine() {
        return Math.min(combine, attack);
    }

    double theirs() {
        return rivals.stream().mapToDouble(Rival::soon).min().orElse(FAR * 2);
    }

    /** The chance to be first. */
    double chance() {
        return chance(mine(), theirs());
    }

    private static double chance(double mine, double theirs) {
        return 1 / (1 + Math.exp((mine - theirs) / SURE));
    }

    /** What each objective would add to the chance, if this turn went into it. */
    Map<Goal, Double> goals() {
        Map<Goal, Double> res = new EnumMap<>(Goal.class);
        double now = chance(), them = theirs();
        res.put(Goal.COMBINE, chance(Math.min(attack, Math.max(0, combine - 1.5)), them) - now);
        res.put(Goal.ATTACK, chance(Math.min(combine, Math.max(0, attack - 1.5)), them) - now);
        res.put(Goal.BUILD, chance(Math.max(0, mine() - 1), them) - now);
        Rival first = first();
        if (first != null) {
            double others = rivals.stream().filter(r -> r != first).mapToDouble(Rival::soon).min().orElse(FAR);
            res.put(Goal.STOP, first.wins < first.kills ? chance(mine(), Math.min(others, Math.min(first.kills, first.wins + 3))) - now : 0);
            res.put(Goal.DEFEND, first.kills <= first.wins ? chance(mine(), rivals.stream().mapToDouble(r -> Math.min(r.wins, r.kills + 2.5)).min().orElse(FAR)) - now : 0);
        }
        return res;
    }

    /** Who is nearest to ending it. */
    Rival first() {
        return rivals.stream().min(Comparator.comparingDouble(Rival::soon)).orElse(null);
    }

    String show() {
        Rival f = first();
        return String.format("own win in %.1f turns (combination %.1f, attack %.1f); first of the others %s in %.1f (kills %.1f, wins %.1f); chance %.0f%%", mine(), combine, attack,
                f == null ? "nobody" : f.name, theirs(), f == null ? 0 : f.kills, f == null ? 0 : f.wins, chance() * 100);
    }
}
