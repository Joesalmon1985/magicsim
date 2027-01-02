package commanderlab.pilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mage.cards.Card;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * What this deck is trying to do, kept from turn to turn: the ways to win its own cards allow, how near each is, and the
 * one it is working on. It says what is worth having; how to get there is the search's business.
 */
final class Plan {

    /** One way to win: for each part, the cards that can play it. */
    static final class Route {
        String id;
        List<Set<String>> parts = new ArrayList<>();
        double weight;
    }

    private static List<Route> all;

    final List<Route> routes = new ArrayList<>();
    Route focus;

    private static synchronized List<Route> known() {
        if (all == null) {
            all = new ArrayList<>();
            String file = System.getProperty("pilot.combos", "");
            if (!file.isEmpty()) {
                try {
                    JsonObject o = JsonParser.parseString(Files.readString(Path.of(file), StandardCharsets.UTF_8)).getAsJsonObject();
                    for (JsonElement e : o.getAsJsonArray("combinations")) {
                        JsonObject c = e.getAsJsonObject();
                        Route r = new Route();
                        r.id = c.get("id").getAsString();
                        for (JsonElement g : c.getAsJsonArray("groups")) {
                            Set<String> names = new HashSet<>();
                            g.getAsJsonArray().forEach(n -> names.add(n.getAsString()));
                            r.parts.add(names);
                        }
                        String gains = String.valueOf(c.get("gains"));
                        String kind = c.has("kind") && !c.get("kind").isJsonNull() ? c.get("kind").getAsString() : "";
                        r.weight = "synergy".equals(kind) ? 0.08 : "win".equals(kind) ? 1 : gains.contains("mana") ? 0.5 : 0.3;
                        all.add(r);
                    }
                } catch (Exception e) {
                    throw new IllegalStateException("combinations: " + file, e);
                }
            }
        }
        return all;
    }

    /** Its own deck is known to a player: every route all of whose parts are in it. */
    void learn(Player me, Game game) {
        Set<String> deck = new HashSet<>();
        for (Card c : game.getCards()) {
            if (c.isOwnedBy(me.getId())) {
                deck.add(c.getName());
                if (c.getName().contains(" // ")) {
                    deck.add(c.getName().split(" // ")[0]);
                }
            }
        }
        routes.clear();
        for (Route r : known()) {
            Route own = new Route();
            own.id = r.id;
            own.weight = r.weight * (r.parts.size() <= 2 ? 1 : r.parts.size() == 3 ? 0.8 : 0.5);
            for (Set<String> part : r.parts) {
                Set<String> have = new HashSet<>(part);
                have.retainAll(deck);
                if (have.isEmpty()) {
                    break;
                }
                own.parts.add(have);
            }
            if (own.parts.size() == r.parts.size() && !own.parts.isEmpty()) {
                routes.add(own);
            }
        }
    }

    /** Where each of the player's own cards that it may know of stands: how much of the way it has come. */
    private Map<String, Double> places(Player me, Game game, Set<UUID> hidden) {
        Map<String, Double> res = new HashMap<>();
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            Profile f = Profile.of(p, game);
            res.merge(p.getName(), f.entersToWin ? 0.15 : 1.0, Math::max);       // its moment has passed
        }
        for (UUID id : me.getHand()) {
            Card c = game.getCard(id);
            if (c != null && (hidden == null || !hidden.contains(id))) {
                res.merge(c.getName(), 0.8, Math::max);
            }
        }
        for (Card c : top(me, game)) {
            if (hidden != null && !hidden.contains(c.getId())) {
                res.merge(c.getName(), 0.65, Math::max);       // put there by its own tutor
            }
        }
        for (UUID id : me.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null) {
                res.merge(c.getName(), 0.65, Math::max);
            }
        }
        for (Card c : me.getGraveyard().getCards(game)) {
            res.merge(c.getName(), 0.25, Math::max);
        }
        return res;
    }

    private static List<Card> top(Player me, Game game) {
        return me.getLibrary().hasCards() ? List.of(game.getCard(me.getLibrary().getCardList().get(0))) : List.of();
    }

    /** Cards in hand that can look for any other. */
    private static int tutors(Player me, Game game, Set<UUID> hidden) {
        int n = 0;
        for (UUID id : me.getHand()) {
            Card c = game.getCard(id);
            n += c != null && (hidden == null || !hidden.contains(id)) && Profile.of(c, game).finds ? 1 : 0;
        }
        return n;
    }

    /** How near a way to win is: every part counts by where it is, and a tutor stands in for a part that is missing. */
    private static double near(Route r, Map<String, Double> at, String with, int tutors) {
        double v = r.weight;
        for (Set<String> part : r.parts) {
            double best = 0;
            for (String n : part) {
                best = Math.max(best, n.equals(with) ? 0.8 : at.getOrDefault(n, 0.0));
            }
            if (best < 0.5 && tutors > 0) {
                tutors--;
                best = 0.5;
            }
            v *= Math.max(best, 0.15);
        }
        return v;
    }

    double progress(Player me, Game game, Set<UUID> hidden) {
        if (routes.isEmpty()) {
            return 0;
        }
        Map<String, Double> at = places(me, game, hidden);
        int tutors = tutors(me, game, hidden);
        double first = 0, second = 0;
        for (Route r : routes) {
            double v = near(r, at, null, tutors);
            if (v > first) {
                second = first;
                first = v;
                focus = r;
            } else if (v > second) {
                second = v;
            }
        }
        return first * 45 + second * 12;
    }

    /** Notes which cards belong to a way to win all of whose parts are at hand. */
    void look(Player me, Game game, Set<UUID> hidden, Set<String> ready) {
        Map<String, Double> at = places(me, game, hidden);
        for (Route r : routes) {
            if (r.weight < 0.2) {
                continue;
            }
            boolean all = true;
            Set<String> cards = new HashSet<>();
            for (Set<String> part : r.parts) {
                boolean any = false;
                for (String n : part) {
                    if (at.getOrDefault(n, 0.0) >= 0.6) {
                        any = true;
                        cards.add(n);
                    }
                }
                all &= any;
            }
            if (all) {
                ready.addAll(cards);
            }
        }
    }

    private static Map<String, List<Route>> index;
    private final Map<String, Double> threats = new java.util.concurrent.ConcurrentHashMap<>();

    private static synchronized Map<String, List<Route>> index() {
        if (index == null) {
            index = new HashMap<>();
            for (Route r : known()) {
                if (r.weight >= 0.2) {
                    r.parts.stream().flatMap(Set::stream).distinct().forEach(n -> index.computeIfAbsent(n, k -> new ArrayList<>()).add(r));
                }
            }
        }
        return index;
    }

    /** How near another player is to one of the known ways to win, by what everybody can see: table and command zone. */
    double threat(Player p, Game game) {
        Map<String, Double> at = new java.util.TreeMap<>();
        for (Permanent x : game.getBattlefield().getAllActivePermanents(p.getId())) {
            if (index().containsKey(x.getName()) && !Profile.of(x, game).entersToWin) {
                at.put(x.getName(), 1.0);
            }
        }
        for (UUID id : p.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null && index().containsKey(c.getName())) {
                at.putIfAbsent(c.getName(), 0.6);
            }
        }
        return at.isEmpty() ? 0 : threats.computeIfAbsent(at.toString(), k -> {
            double most = 0;
            for (String n : at.keySet()) {
                for (Route r : index().get(n)) {
                    most = Math.max(most, near(r, at, null, 0));
                }
            }
            return most * 60;
        });
    }

    /** What having this card in hand would add. */
    double wants(Card c, Player me, Game game) {
        if (routes.isEmpty()) {
            return 0;
        }
        Map<String, Double> at = places(me, game, null);
        String name = c.getName();
        if (at.getOrDefault(name, 0.0) >= 0.8) {
            at.remove(name);        // it is the one asked about: what would be lost
        }
        int tutors = tutors(me, game, null);
        boolean finds = Profile.of(c, game).finds;
        if (finds && game.getState().getZone(c.getId()) == mage.constants.Zone.HAND) {
            tutors--;
        }
        double best = 0, with = 0;
        for (Route r : routes) {
            double v = near(r, at, null, tutors);
            best = Math.max(best, v);
            with = Math.max(with, finds ? near(r, at, null, tutors + 1) : 0);
            for (Set<String> part : r.parts) {
                if (part.contains(name)) {
                    with = Math.max(with, near(r, at, name, tutors));
                    break;
                }
            }
        }
        return Math.max(0, Math.max(with - best, with * 0.3)) * 45;
    }
}
