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
        /** For each part the zones it has to be in when the way begins; none if that is not known. */
        List<Set<String>> zones = new ArrayList<>();
        double weight;
        int stood;
        int also;       // mana it takes, casting what has to be in hand included, but not what has to be on the table

        /** How far a card has come as this part, from nothing to all the way, by {@link Plan#places}; below nothing if it is gone for good. */
        double stands(int part, String n, Map<String, Double> at) {
            double v = at.getOrDefault(n, 0.0);
            Set<String> z = part < zones.size() ? zones.get(part) : Set.of();
            if (v >= 1 && !z.equals(Set.of("graveyard")) || v < 0) {
                return v;
            }
            if (z.contains("library") && (v == 0 || at.containsKey("top " + n)) || z.contains("graveyard") && at.containsKey("buried " + n)) {
                return 1;
            }
            return z.equals(Set.of("library")) ? 0.1 : z.equals(Set.of("graveyard")) ? Math.min(v, 0.65) : v;       // it has to go there first
        }

        /** The same with one more card in hand. */
        double stands(int part, String n, Map<String, Double> at, String with) {
            return !n.equals(with) ? stands(part, n, at) : part < zones.size() && zones.get(part).equals(Set.of("library")) ? 0.1 : 0.8;
        }

        /** What a card still costs as this part, if it can be had. */
        double price(int part, String n, Map<String, Double> at, Map<String, Integer> costs) {
            int cost = costs.getOrDefault(n, 4);
            boolean cast = part < zones.size() && zones.get(part).equals(Set.of("hand"));      // it is in the mana of the whole way
            return stands(part, n, at) >= 1 ? cast ? -Math.min(cost, also) : 0 : cast && also > 0 ? 0 : cost;
        }

        /** Parts that somebody has to do something for: what has only to be in the library is there by itself. */
        int work() {
            return Math.max(1, parts.size() - (int) zones.stream().filter(Set.of("library")::equals).count());
        }
    }

    private static List<Route> all;
    private static final java.util.regex.Pattern ASKS = java.util.regex.Pattern.compile("there (is|are)|you (control|have) (a|an|at least|two|three|four|five|enough)\\b|way to|can attack");

    final List<Route> routes = new ArrayList<>();
    /** The way to win it is working on: chosen at the start of a turn and kept until it is lost or another is clearly nearer. */
    Route aim;
    /** A win was found since the last turn began, and only the others stand in its way. */
    boolean found;
    /** How much this deck wins by attacking: what a creature's size is worth to it, from a third (a deck of spells and combinations) to all. */
    double body = 1;
    private final Map<String, Integer> costs = new HashMap<>();
    private final Map<String, Profile> known = new HashMap<>();
    private final Map<String, String> kinds = new HashMap<>();

    /**
     * Looks at the whole table at the start of its own turn and settles what it is working on. What counts is how much of the way
     * is done, how many turns of mana the rest still takes, and whether every part can still be had. Returns it in words, for the log.
     */
    String review(Player me, Game game, double mana) {
        Map<String, Double> at = places(me, game, null);
        List<List<String[]>> tutors = tutors(me, game, null);
        // a way whose parts could all be had and paid for a turn ago, and from which no win was found, has had its chance: something it needs is missing
        for (Route r : routes) {
            boolean all = true;
            for (int i = 0; i < r.parts.size(); i++) {
                int k = i;
                all &= r.parts.get(i).stream().anyMatch(n -> r.stands(k, n, at) >= 0.6);
            }
            if (all && turns(r, at, mana) == 0) {
                r.weight *= r.stood++ > 0 && !found ? 0.6 : 1;
            }
        }
        found = false;
        Route best = null;
        double most = 0, old = 0;
        for (Route r : routes) {
            double v = near(r, at, null, tutors) * Math.pow(0.88, turns(r, at, mana));
            if (v > most) {
                most = v;
                best = r;
            }
            old = r == aim ? v : old;
        }
        if (aim == null || old <= 0 || most > old * 1.3) {
            aim = best;
        }
        if (aim == null) {
            return "no way to win known: cards, mana and damage";
        }
        List<String> have = new ArrayList<>(), need = new ArrayList<>();
        for (int i = 0; i < aim.parts.size(); i++) {
            int k = i;
            String n = aim.parts.get(i).stream().max(java.util.Comparator.comparingDouble(x -> aim.stands(k, x, at))).orElse("");
            (aim.stands(i, n, at) >= 0.6 ? have : need).add(n);
        }
        return "aim " + aim.id + ": has " + have + ", needs " + need + ", about " + turns(aim, at, mana) + " turns of mana, " + tutors.size() + " ways to look for a card";
    }

    /** Turns of mana until the parts not yet on the table are paid for, with one more mana each turn. */
    private int turns(Route r, Map<String, Double> at, double mana) {
        double cost = r.also;
        for (int i = 0; i < r.parts.size(); i++) {
            double least = 99;
            for (String n : r.parts.get(i)) {
                least = Math.min(least, r.price(i, n, at, costs));
            }
            cost += least == 99 ? 4 : least;
        }
        int t = 0;
        while (cost > mana && t < 9) {
            cost -= mana;       // parts that stay can be cast over several turns
            mana++;
            t++;
        }
        return t;
    }

    private static synchronized List<Route> known() {
        if (all == null) {
            Map<String, Route> each = new java.util.LinkedHashMap<>();
            String shared = System.getProperty("pilot.combos", "");
            // beside the combinations all pilots share, this pilot's own corrections: the same id there replaces the shared one
            for (Path file : shared.isEmpty() ? List.<Path>of() : List.of(Path.of(shared), Path.of(shared).resolveSibling("../native/routes.json"))) {
                if (!Files.exists(file) && !file.equals(Path.of(shared))) {
                    continue;
                }
                try {
                    JsonObject o = JsonParser.parseString(Files.readString(file, StandardCharsets.UTF_8)).getAsJsonObject();
                    for (JsonElement e : o.getAsJsonArray("combinations")) {
                        JsonObject c = e.getAsJsonObject();
                        Route r = new Route();
                        r.id = c.get("id").getAsString();
                        for (JsonElement g : c.getAsJsonArray("groups")) {
                            Set<String> names = new HashSet<>();
                            g.getAsJsonArray().forEach(n -> names.add(n.getAsString()));
                            r.parts.add(names);
                        }
                        if (c.has("zones") && c.get("zones").isJsonArray()) {
                            for (JsonElement g : c.getAsJsonArray("zones")) {
                                Set<String> names = new HashSet<>();
                                g.getAsJsonArray().forEach(n -> names.add(n.getAsString()));
                                r.zones.add(names);
                            }
                        }
                        String gains = String.valueOf(c.get("gains"));
                        String kind = c.has("kind") && !c.get("kind").isJsonNull() ? c.get("kind").getAsString() : "";
                        r.weight = "synergy".equals(kind) ? 0.08 : "win".equals(kind) ? 1 : gains.contains("mana") ? 0.5 : 0.3;
                        r.weight *= r.parts.size() == 1 ? 0.3 : 1;        // one card that ends a game already going well
                        double known = c.has("popularity") && !c.get("popularity").isJsonNull() ? c.get("popularity").getAsDouble() : 2000;
                        r.weight *= Math.max(0.8, Math.min(1.1, 0.7 + 0.09 * Math.log10(1 + known)));       // much played: it works
                        // what else it asks for besides its cards, in words this pilot cannot check
                        int asks = c.has("any") && c.get("any").isJsonArray() ? c.getAsJsonArray("any").size() : 0;
                        if (c.has("before") && c.get("before").isJsonArray()) {
                            for (JsonElement b : c.getAsJsonArray("before")) {
                                asks += ASKS.matcher(b.getAsString().toLowerCase(java.util.Locale.ROOT)).find() ? 1 : 0;
                            }
                        }
                        r.weight *= Math.max(0.4, Math.pow(0.75, asks));
                        r.also = c.has("mana_value") && !c.get("mana_value").isJsonNull() ? c.get("mana_value").getAsInt() : 0;
                        each.put(r.id, r);
                    }
                } catch (Exception e) {
                    throw new IllegalStateException("combinations: " + file, e);
                }
            }
            all = new ArrayList<>(each.values());
        }
        return all;
    }

    /** Its own deck is known to a player: every route all of whose parts are in it. */
    void learn(Player me, Game game) {
        Set<String> deck = new HashSet<>();
        double power = 0;
        int cards = 0;
        for (Card c : game.getCards()) {
            if (c.isOwnedBy(me.getId())) {
                cards++;
                power += c.isCreature(game) ? Math.max(0, c.getPower().getValue()) : 0;
                deck.add(c.getName());
                costs.put(c.getName(), Profile.of(c, game).cost);
                known.put(c.getName(), Profile.of(c, game));
                kinds.put(c.getName(), (c.getSuperType(game) + " " + c.getCardType(game) + " " + c.getSubtype(game)).toLowerCase(java.util.Locale.ROOT));
                if (c.getName().contains(" // ")) {
                    deck.add(c.getName().split(" // ")[0]);
                }
            }
        }
        body = Math.max(0.33, Math.min(1, cards == 0 ? 1 : power / cards / 0.7));
        routes.clear();
        for (Route r : known()) {
            Route own = new Route();
            own.id = r.id;
            own.also = r.also;
            own.zones = r.zones;
            own.weight = r.weight * (r.work() <= 2 ? 1 : r.work() == 3 ? 0.8 : 0.5);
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

    /** Cards taken to be in its hand in place of those it has drawn and not seen: one of several draws it may have been. */
    List<Card> drawn = List.of();

    /** What is in its hand as far as it knows, and what is taken to be there. */
    List<Card> hand(Player me, Game game, Set<UUID> hidden) {
        List<Card> res = new ArrayList<>(drawn);
        for (UUID id : me.getHand()) {
            Card c = game.getCard(id);
            if (c != null && (hidden == null || !hidden.contains(id))) {
                res.add(c);
            }
        }
        return res;
    }

    /** Where each of the player's own cards that it may know of stands: how much of the way it has come. */
    private Map<String, Double> places(Player me, Game game, Set<UUID> hidden) {
        Map<String, Double> res = new HashMap<>();
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            Profile f = Profile.of(p, game);
            res.merge(p.getName(), f.entersToWin ? 0.15 : 1.0, Math::max);       // its moment has passed
        }
        for (mage.game.stack.StackObject o : game.getStack()) {
            if (o instanceof mage.game.stack.Spell && o.isControlledBy(me.getId())) {
                res.merge(o.getName(), 1.0, Math::max);      // on its way: what it needs beside it is still needed
            }
        }
        for (Card c : hand(me, game, hidden)) {
            res.merge(c.getName(), 0.8, Math::max);
        }
        for (Card c : top(me, game)) {
            if (hidden != null && !hidden.contains(c.getId())) {
                res.merge(c.getName(), 0.65, Math::max);       // put there by its own tutor
                res.put("top " + c.getName(), 1.0);
            }
        }
        for (UUID id : me.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null) {
                res.merge(c.getName(), 0.65, Math::max);
            }
        }
        double back = Judge.digs(me, game) ? 0.75 : 0.1;
        for (Card c : me.getGraveyard().getCards(game)) {
            // a tutor no longer finds it, but what brings cards back does
            res.merge(c.getName(), raised(c, me, game, hidden) ? Math.max(0.6, back) : back, Math::max);
            res.put("buried " + c.getName(), 1.0);
        }
        for (Card c : game.getExile().getAllCards(game)) {
            if (c.isOwnedBy(me.getId()) && !c.isFaceDown(game)) {
                res.putIfAbsent(c.getName(), -1.0);     // decks are singleton: there is no other
            }
        }
        return res;
    }

    /** Is there something in hand, or to be cast out of the graveyard, that brings this card back? */
    private boolean raised(Card c, Player me, Game game, Set<UUID> hidden) {
        List<Card> by = new ArrayList<>(me.getGraveyard().getCards(game));
        by.removeIf(x -> !Profile.of(x, game).text.contains("flashback"));
        by.addAll(hand(me, game, hidden));
        String type = (c.getSuperType(game) + " " + c.getCardType(game) + " " + c.getSubtype(game)).toLowerCase(java.util.Locale.ROOT);
        for (Card x : by) {
            Profile f = x == null || x.getId().equals(c.getId()) ? null : Profile.of(x, game);
            if (f != null && f.raises != null && c.getManaValue() <= f.raisesTo && java.util.Arrays.stream(f.raises).allMatch(type::contains)) {
                return true;
            }
        }
        return false;
    }

    private static List<Card> top(Player me, Game game) {
        return me.getLibrary().hasCards() ? List.of(game.getCard(me.getLibrary().getCardList().get(0))) : List.of();
    }

    /** What could look for a missing part: cards in hand, and what does so again and again from the table. Each says which kinds. */
    private List<List<String[]>> tutors(Player me, Game game, Set<UUID> hidden) {
        List<List<String[]>> res = new ArrayList<>();
        for (Card c : hand(me, game, hidden)) {
            Profile f = Profile.of(c, game);
            if (!f.land && !f.seeks.isEmpty() && !f.seeksAgain) {
                res.add(f.seeks);
            }
        }
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            Profile f = Profile.of(p, game);
            if (f.seeksAgain && !f.land) {
                res.add(f.seeks);
                res.add(f.seeks);       // and once more
            }
        }
        for (UUID id : me.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null && game.getState().getZone(id) == mage.constants.Zone.COMMAND && Profile.of(c, game).seeksAgain) {
                res.add(Profile.of(c, game).seeks);
            }
        }
        res.sort(java.util.Comparator.comparingInt(x -> x.stream().anyMatch(k -> k.length == 0) ? 1 : 0));       // the narrow ones first
        return res;
    }

    private boolean fetches(List<String[]> seeks, Set<String> part, Map<String, Double> at) {
        for (String n : part) {
            String type = kinds.get(n);
            if (type != null && !at.containsKey(n)) {        // in the library, as far as it knows
                for (String[] words : seeks) {
                    boolean all = true;
                    for (String w : words) {
                        all &= type.contains(w);
                    }
                    if (all) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    /** How near a way to win is: every part counts by where it is, and a tutor stands in for a part that is missing. */
    private double near(Route r, Map<String, Double> at, String with, List<List<String[]>> tutors) {
        double v = 1;
        int used = 0;      // a bit for each tutor
        for (int k = 0; k < r.parts.size(); k++) {
            Set<String> part = r.parts.get(k);
            double best = -1;
            for (String n : part) {
                best = Math.max(best, r.stands(k, n, at, with));
            }
            if (best < 0) {
                return 0;       // every card that could do it is gone for good
            }
            for (int i = 0; best < 0.5 && i < tutors.size() && i < 31; i++) {
                if ((used & 1 << i) == 0 && fetches(tutors.get(i), part, at)) {
                    used |= 1 << i;
                    best = 0.5;
                }
            }
            v *= best > 0 ? best : 0.3;
        }
        return r.weight * Math.pow(v, 2.0 / r.work());      // three parts of three are as near as two of two
    }

    /** Does this card of its own look for others? */
    boolean seeks(String name) {
        Profile f = known.get(name);
        return f != null && !f.land && !f.seeks.isEmpty();
    }

    /** Is this card a part of any of its ways to win? */
    boolean uses(String name) {
        return routes.stream().anyMatch(r -> r.parts.stream().anyMatch(part -> part.contains(name)));
    }

    double progress(Player me, Game game, Set<UUID> hidden) {
        return progress(me, game, hidden, Set.of());
    }

    /** With {@code spent}: parts already used in the line that is thought through, which have done their work wherever they are now. */
    double progress(Player me, Game game, Set<UUID> hidden, Set<String> spent) {
        if (routes.isEmpty()) {
            return 0;
        }
        Map<String, Double> at = places(me, game, hidden);
        List<List<String[]>> tutors = tutors(me, game, hidden);
        spent.forEach(n -> at.put(n, 1.0));
        double mana = brings(me, game, hidden), first = 0, second = 0;
        for (Route r : routes) {
            double v = worth(r, at, null, tutors, mana);
            if (v > first) {
                second = first;
                first = v;
            } else if (v > second) {
                second = v;
            }
        }
        return first + second * 0.24;
    }

    /** All the mana it could make in one turn: sources on the table, and what gives mana once, on the table or in hand. */
    /** Mana that will come in the next turns from what is in its hand, as last counted. */
    private double drops;

    private double brings(Player me, Game game, Set<UUID> hidden) {
        double mana = 0, ready = me.getManaPool().getMana().count();
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            Profile f = Profile.of(p, game);
            double makes = f.mana > 0 ? f.makes(p, game) : f.once;
            mana += p.isTapped() && f.stays ? 0 : makes;
            ready += p.isTapped() ? 0 : makes;
        }
        mana = Math.max(mana, ready);       // mana already made this turn counts as well
        drops = 0;
        for (Card c : hand(me, game, hidden)) {
            Profile f = Profile.of(c, game);
            mana += f.once > 0 ? f.once : f.cost == 0 && f.mana > 0 ? f.mana : 0;
            drops += f.land ? 1 : f.mana > 0 && f.cost > 0 && f.cost <= 2 ? Math.max(1, f.mana) : 0;
        }
        return mana;
    }

    /**
     * What a way to win is worth as it stands: a little for each part, and much more once every part can be had, less for each
     * mana that is still missing. A part that first has to be looked for counts half towards that.
     */
    private double worth(Route r, Map<String, Double> at, String with, List<List<String[]>> tutors, double mana) {
        double v = near(r, at, with, tutors) * (r == aim ? 57 : 50);
        double cost = r.also, sure = 1;
        int used = 0;
        for (int k = 0; k < r.parts.size(); k++) {
            Set<String> part = r.parts.get(k);
            double least = 99;
            for (String n : part) {
                if ((r.stands(k, n, at, with)) >= 0.6) {
                    least = Math.min(least, r.price(k, n, at, costs));
                }
            }
            for (int i = 0; least == 99 && i < tutors.size() && i < 31; i++) {
                if ((used & 1 << i) == 0 && fetches(tutors.get(i), part, at)) {
                    used |= 1 << i;
                    sure *= 0.5;
                    least = 4;
                }
            }
            if (least == 99) {
                return v;
            }
            cost += least;
        }
        double lacks = Math.max(0, cost - mana);
        // the mana still missing comes a turn at a time from what is in hand for it; what has first to be drawn takes much longer
        return v + 45 * r.weight * sure * Math.pow(0.85, lacks) * (Judge.DROPS ? Math.pow(0.85, Math.max(0, Math.min(lacks, 4) - drops)) : 1);
    }

    /**
     * Turns until the nearest way to win could be complete: the mana for the parts that are not on the table yet, with one more mana a turn, and for a part
     * that is nowhere the draws it takes to find it or what could look for it.
     */
    double turnsToWin(Player me, Game game, Set<UUID> hidden) {
        Map<String, Double> at = places(me, game, hidden);
        List<List<String[]>> tutors = tutors(me, game, hidden);
        double mana = brings(me, game, hidden), least = Race.FAR;
        double draws = 1;
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            Profile f = Profile.of(p, game);
            draws += f.draws && f.engine ? 1 : 0;
        }
        int library = Math.max(1, me.getLibrary().size());
        int[] gives = gives(me, game, hidden);
        for (Route r : routes) {
            if (r.weight < 0.2) {
                continue;
            }
            double cost = r.also, wait = (1 - Math.min(1, r.weight)) * 3;      // what else it asks for, or what has to follow it
            int used = 0;
            List<String> held = new ArrayList<>();
            for (int k = 0; k < r.parts.size(); k++) {
                Set<String> part = r.parts.get(k);
                double c = 99;
                int outs = 0;
                String cheap = null;
                for (String n : part) {
                    double where = r.stands(k, n, at);
                    double price = where >= 0.6 ? r.price(k, n, at, costs) : 99;
                    if (price < c) {
                        c = price;
                        cheap = where >= 1 ? null : n;
                    }
                    outs += where == 0 ? 1 : 0;
                }
                for (int i = 0; c == 99 && i < tutors.size() && i < 31; i++) {
                    if ((used & 1 << i) == 0 && fetches(tutors.get(i), part, at)) {
                        used |= 1 << i;
                        c = 4;
                        wait += 0.4;
                    }
                }
                if (c == 99) {
                    c = 2;
                    wait += outs == 0 ? Race.FAR : Math.min(6, library / (2.0 * outs * draws));
                }
                cost += c;
                if (cheap != null) {
                    held.add(cheap);
                }
                if (wait >= least) {
                    break;
                }
            }
            wait += missing(held, gives) * 1.5;        // mana enough is not enough if it is of the wrong colour
            double left = cost, has = Math.max(1, mana);
            while (left > has && wait < least) {
                left -= has;
                has += 1;
                wait += 1;
            }
            least = Math.min(least, wait + left / (has + 1) * 0.9);
        }
        return least;
    }

    /** How much mana of each colour it could make in one turn, a land from the hand counted in. */
    int[] gives(Player me, Game game, Set<UUID> hidden) {
        int[] res = new int[5];
        List<Profile> all = new ArrayList<>();
        game.getBattlefield().getAllActivePermanents(me.getId()).forEach(p -> all.add(Profile.of(p, game)));
        for (Card c : hand(me, game, hidden)) {
            Profile f = Profile.of(c, game);
            if (f.land || f.once > 0 || f.mana > 0 && f.cost <= 1) {
                all.add(f);
            }
        }
        mage.Mana m = me.getManaPool().getMana();
        int[] pool = {m.getWhite(), m.getBlue(), m.getBlack(), m.getRed(), m.getGreen()};
        for (int i = 0; i < 5; i++) {
            res[i] = pool[i] + m.getAny();
            for (Profile f : all) {
                res[i] += f.gives[i];
            }
        }
        return res;
    }

    /** Coloured mana that these cards ask for in one turn (permanents may come one after another) and that cannot be made. */
    private int missing(List<String> cards, int[] gives) {
        int res = 0;
        for (int i = 0; i < 5; i++) {
            int one = 0, sum = 0;
            for (String n : cards) {
                Profile f = known.get(n);
                if (f != null && f.permanent && !f.entersToWin) {
                    one = Math.max(one, f.asks[i]);
                } else if (f != null) {
                    sum += f.asks[i];
                }
            }
            res += Math.max(0, sum + one - gives[i]);
        }
        return res;
    }

    /**
     * Notes which cards belong to a way to win all of whose parts are at hand, or can be had this turn: what looks for a missing part stands in for it
     * if there is mana for all of it.
     */
    void look(Player me, Game game, Set<UUID> hidden, Set<String> ready) {
        Map<String, Double> at = places(me, game, hidden);
        Set<String> sought = new HashSet<>();
        List<Card> finders = new ArrayList<>();     // what looks for a card, in hand or ready on the table
        for (UUID id : me.getHand()) {
            Card c = hidden != null && hidden.contains(id) ? null : game.getCard(id);
            if (c != null && !Profile.of(c, game).land && !Profile.of(c, game).seeks.isEmpty() && !Profile.of(c, game).later) {
                finders.add(c);
            }
        }
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            if (Profile.of(p, game).seeksAgain && !Profile.of(p, game).land && !Profile.of(p, game).later && !p.isTapped()) {
                finders.add(p);
            }
        }
        for (Route r : routes) {
            if (r.weight < 0.2) {
                continue;
            }
            boolean all = true;
            Set<String> cards = new HashSet<>(), looked = new HashSet<>();
            double cost = r.also;
            for (int k = 0; k < r.parts.size(); k++) {
                boolean any = false;
                double least = 99;
                for (String n : r.parts.get(k)) {
                    if (r.stands(k, n, at) >= 0.6) {
                        any = true;
                        cards.add(n);
                        least = Math.min(least, r.price(k, n, at, costs));
                    }
                }
                for (Card c : any ? List.<Card>of() : finders) {
                    Profile f = Profile.of(c, game);
                    if (!any && !looked.contains(f.name) && fetches(f.seeks, r.parts.get(k), at)) {
                        any = true;
                        looked.add(f.name);
                        Set<String> found = r.parts.get(k).stream().filter(n -> !at.containsKey(n)).collect(java.util.stream.Collectors.toSet());
                        cards.addAll(found);
                        // what is found may pay for the rest
                        least = (c instanceof Permanent ? Math.max(1, f.price) : f.cost) - me.getLibrary().getCards(game).stream().filter(x -> found.contains(x.getName()))
                                .map(x -> Profile.of(x, game)).mapToDouble(x -> Math.max(0, Math.max(x.once, x.mana) - x.cost)).max().orElse(0);
                    }
                }
                cost += least;
                all &= any;
            }
            cards.addAll(looked);
            if (all && looked.isEmpty()) {
                ready.addAll(cards);
            } else if (all && cost <= brings(me, game, hidden)) {
                sought.addAll(cards);
            }
        }
        if (ready.isEmpty()) {
            ready.addAll(sought);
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
                    most = Math.max(most, near(r, at, null, List.of()));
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
        List<List<String[]>> tutors = tutors(me, game, null);
        Profile f = Profile.of(c, game);
        boolean finds = !f.land && !f.seeks.isEmpty();
        List<List<String[]>> more = new ArrayList<>(tutors);
        if (finds && game.getState().getZone(c.getId()) == mage.constants.Zone.HAND) {
            tutors.remove(f.seeks);
        } else if (finds) {
            more.add(f.seeks);
        }
        double best = 0, with = 0, mana = brings(me, game, null);
        for (Route r : routes) {
            best = Math.max(best, worth(r, at, null, tutors, mana));
            with = Math.max(with, finds ? worth(r, at, null, more, mana) : 0);
            for (Set<String> part : r.parts) {
                if (part.contains(name)) {
                    with = Math.max(with, worth(r, at, name, tutors, mana));
                    break;
                }
            }
        }
        return Math.max(0, Math.max(with - best, with * 0.3));
    }
}
