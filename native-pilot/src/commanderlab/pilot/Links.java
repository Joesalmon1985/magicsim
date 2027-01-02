package commanderlab.pilot;

import mage.cards.Card;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.EnumSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

/**
 * What cards do for each other. Every card gives some things and lives on others, read from its rules text: an outlet gives deaths, a payoff lives on
 * them, a token maker gives the bodies. A card is worth more beside what feeds it and nothing beside what does not, whatever the cards are called.
 */
final class Links {

    enum Thing {DEATHS, BODIES, ARRIVALS, CASTS, CARDS, ARTIFACTS, GRAVE, LIFE, UNTAPS, COUNTERS}

    private record Side(EnumSet<Thing> gives, EnumSet<Thing> eats) {
    }

    private static final Map<String, Side> KNOWN = new ConcurrentHashMap<>();

    private static boolean has(String text, String pattern) {
        return PATTERNS.computeIfAbsent(pattern, p -> Pattern.compile(p)).matcher(text).find();
    }

    private static final Map<String, Pattern> PATTERNS = new ConcurrentHashMap<>();

    private static Side of(Profile f) {
        return KNOWN.computeIfAbsent(f.name, k -> {
            EnumSet<Thing> g = EnumSet.noneOf(Thing.class), e = EnumSet.noneOf(Thing.class);
            String t = f.text;
            if (has(t, "sacrifice (a|an|another|two|x) [^:.]*(creature|permanent|artifact)[^:.]*:") || has(t, "destroy all creatures|each player sacrifices")) {
                g.add(Thing.DEATHS);
                e.add(Thing.BODIES);
            }
            if (has(t, "create [^.]*creature token") || has(t, "return [^.]*creature card[^.]* to the battlefield")) {
                g.addAll(EnumSet.of(Thing.BODIES, Thing.ARRIVALS));
            }
            if (has(t, "(treasure|clue|food|artifact)[^.]* token")) {
                g.add(Thing.ARTIFACTS);
            }
            if (f.draws) {
                g.add(Thing.CARDS);
            }
            if (!f.permanent && !f.land) {
                g.add(Thing.CASTS);
            }
            if (f.permanent && f.mana > 0 && !f.land && !f.creature) {
                g.add(Thing.ARTIFACTS);
            }
            if (has(t, "mill|put the top [^.]* into (your|their) graveyard|discard")) {
                g.add(Thing.GRAVE);
            }
            if (has(t, "you gain [^.]*life")) {
                g.add(Thing.LIFE);
            }
            if (has(t, "untap (target|all|another|up to)")) {
                g.add(Thing.UNTAPS);
            }
            if (has(t, "put [^.]*\\+1/\\+1 counter")) {
                g.add(Thing.COUNTERS);
            }
            if (has(t, "when(ever)? [^.,]*(dies|is put into a graveyard)") && !has(t, "^when \\{this} dies") || has(t, "whenever you sacrifice")) {
                e.add(Thing.DEATHS);
            }
            if (has(t, "whenever (a|another|one or more|a nontoken)[^.,]*creature[^.,]* enters")) {
                e.add(Thing.ARRIVALS);
            }
            if (has(t, "whenever you cast")) {
                e.add(Thing.CASTS);
            }
            if (has(t, "whenever you draw")) {
                e.add(Thing.CARDS);
            }
            if (has(t, "for each artifact|artifacts? you control|affinity for artifacts|whenever [^.,]*artifact[^.,]* enters|sacrifice an artifact")) {
                e.add(Thing.ARTIFACTS);
            }
            if (f.digs || has(t, "return [^.]*card[^.]*from your graveyard|cards in your graveyard|from your graveyard")) {
                e.add(Thing.GRAVE);
            }
            if (has(t, "whenever you gain life")) {
                e.add(Thing.LIFE);
            }
            if (f.permanent && !f.land && (f.mana >= 2 || has(t, "\\{t}:") && f.mana <= 0)) {
                e.add(Thing.UNTAPS);
            }
            if (has(t, "counters? on it|remove [^.:]*counter|proliferate|for each counter")) {
                e.add(Thing.COUNTERS);
            }
            return new Side(g, e);
        });
    }

    /** What the cards on a player's table, and those it holds, add to each other; each card of a kind beyond the first adds less. */
    static double worth(Player p, Game game, Set<UUID> hidden) {
        int n = Thing.values().length;
        double[] gives = new double[n], eats = new double[n], both = new double[n];
        for (Permanent x : game.getBattlefield().getAllActivePermanents(p.getId())) {
            count(of(Profile.of(x, game)), 1, gives, eats, both);
        }
        for (UUID id : p.getHand()) {
            Card c = hidden != null && hidden.contains(id) ? null : game.getCard(id);
            if (c != null) {
                count(of(Profile.of(c, game)), 0.4, gives, eats, both);
            }
        }
        double v = 0;
        for (int i = 0; i < n; i++) {
            double pairs = gives[i] * eats[i] - both[i];       // not a card with itself
            v += pairs <= 0 ? 0 : Math.sqrt(pairs);
        }
        return v;
    }

    private static void count(Side s, double weight, double[] gives, double[] eats, double[] both) {
        for (Thing t : s.gives) {
            gives[t.ordinal()] += weight;
            both[t.ordinal()] += s.eats.contains(t) ? weight * weight : 0;
        }
        for (Thing t : s.eats) {
            eats[t.ordinal()] += weight;
        }
    }

    static String show(Profile f) {
        Side s = of(f);
        return f.name + " gives " + s.gives + " lives on " + s.eats;
    }
}
