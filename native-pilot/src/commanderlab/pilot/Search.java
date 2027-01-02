package commanderlab.pilot;

import mage.MageObject;
import mage.abilities.ActivatedAbility;
import mage.abilities.PlayLandAbility;
import mage.abilities.mana.ActivatedManaAbilityImpl;
import mage.cards.Card;
import mage.constants.TurnPhase;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;

/**
 * Looks for the best line through the rest of a turn, or the best answer to what is on the stack. Every step is carried out by the
 * engine itself on a copy of the game; a won game is a game the engine has ended.
 */
final class Search {

    /** One thing done: an ability with its decisions, or nothing (the priority is passed). */
    static final class Step {
        ActivatedAbility ability;
        List<Tape.Entry> script = List.of();
        String what;
        /** How the table looks afterwards, and whether something came that could not be foreseen. */
        String after;
        boolean news;
    }

    static final class Node {
        Game game;
        World world;
        Node parent;
        List<Step> steps = List.of();
        double value, later;
        boolean over;
        int depth;
        String shape;
        Map<String, Integer> stock;
    }

    private record Move(Node from, Step step, double hope, int serial, int first, List<Step> loop, int rounds) {
    }

    static int sims, lost;
    static long nanos;

    private final Judge judge;
    private final UUID me;
    private final long seed, end;
    private final PriorityQueue<Move> queue = new PriorityQueue<>((a, b) -> a.hope != b.hope ? Double.compare(b.hope, a.hope) : a.serial - b.serial);
    private final Set<String> seen = new HashSet<>();
    private final Set<String> banned;
    private int serial;
    Node root, best;
    private final List<Node> nodes = new ArrayList<>();
    int tried;

    /** The same thoughts one turn later: the root is a game that has been played on to the next own main phase. */
    private Search(Node later, UUID me, Judge judge, long seed, long millis, Set<String> banned) {
        this.judge = judge;
        this.me = me;
        this.seed = seed;
        this.banned = banned;
        end = System.nanoTime() + millis * 1000000;
        root = later;
        best = root;
    }

    /**
     * Plays the best few ends of this turn on, the others passing, and looks what its own next turn could make of each of them with the
     * cards known now. What is worth most then is what this turn should aim for.
     */
    Node ahead(int width, int most, long millis) {
        if (best.value >= Judge.WIN || root.world.react) {
            return best;
        }
        List<Node> ends = new ArrayList<>();
        nodes.add(root);
        nodes.sort((a, b) -> Double.compare(b.value, a.value));
        Set<String> kinds = new HashSet<>();
        for (Node n : nodes) {
            if (ends.size() >= width || n.value < best.value - 25) {
                break;
            }
            if (kinds.add(kind(n))) {
                ends.add(n);
            }
        }
        if (ends.size() < 2) {
            return best;
        }
        long stop = System.nanoTime() + millis * 1000000;
        Node first = best;
        double top = -1e9;
        for (int i = 0; i < ends.size(); i++) {
            Node n = ends.get(i);
            long share = (stop - System.nanoTime()) / 1000000 / (ends.size() - i);
            if (share < 20) {
                break;
            }
            Double later = World.aside(seed + 1, () -> next(n, share, most));
            double v = later == null ? n.value - 5 : later >= Judge.WIN ? n.value + 120 : 0.4 * n.value + 0.6 * later;
            n.later = later == null ? Double.NaN : later;
            if (v > top) {
                top = v;
                first = n;
            }
        }
        best = first;
        return best;
    }

    private Double next(Node n, long millis, int most) {
        Node m = new Node();
        m.game = World.copy(n.game);
        m.world = n.world.fork(new Tape(List.of()));
        m.world.onward = true;
        enter(m);
        Step pass = new Step();
        if (!act(m, pass)) {
            return null;
        }
        if (Math.abs(judge.position(m.game, me, m.world.hidden)) >= Judge.WIN) {
            return judge.position(m.game, me, m.world.hidden);
        }
        m.world.onward = false;
        m.world.turn = m.game.getTurnNum();
        m.world.asked = 0;
        settle(m);
        Search s = new Search(m, me, judge, seed + 1, millis, banned);
        s.run(most);
        tried += s.tried;
        return s.best.value;
    }

    /** What distinguishes two ends of a turn for the next one: the cards left and the table. */
    private String kind(Node n) {
        Map<String, Integer> names = new TreeMap<>();
        for (UUID id : n.game.getPlayer(me).getHand()) {
            Card c = n.game.getCard(id);
            names.merge("h" + (c == null || n.world.unknown(id) ? "?" : c.getName()), 1, Integer::sum);
        }
        for (Permanent p : n.game.getBattlefield().getAllActivePermanents(me)) {
            names.merge(p.getName(), 1, Integer::sum);
        }
        return names.toString();
    }

    Search(Game real, UUID me, boolean react, Judge judge, long seed, long millis, Set<String> banned) {
        this.judge = judge;
        this.me = me;
        this.seed = seed;
        this.banned = banned;
        end = System.nanoTime() + millis * 1000000;
        root = new Node();
        root.game = World.imagine(real, me, react, judge, seed);
        root.world = ((SimPlayer) root.game.getPlayer(me)).world;
        settle(root);
        best = root;
    }

    /** The steps of the best line; empty: do nothing. */
    List<Step> line() {
        List<Step> res = new ArrayList<>();
        for (Node n = best; n != root; n = n.parent) {
            res.addAll(0, n.steps);
        }
        return res;
    }

    /** When something is on the stack, doing nothing means that it resolves: the root is worth what the table is worth then. */
    void baseline() {
        World.aside(seed, () -> {
            if (!root.game.getStack().isEmpty()) {
                Node n = new Node();
                n.game = World.copy(root.game);
                n.world = root.world.fork(new Tape(List.of()));
                enter(n);
                Step pass = new Step();
                pass.what = "pass";
                if (act(n, pass)) {
                    settle(n);
                    root.value = n.value;
                }
            }
            return null;
        });
    }

    Search run(int most) {
        World.aside(seed, () -> {
            long from = System.nanoTime();
            open(root);
            while (!queue.isEmpty() && tried < most && System.nanoTime() < end && best.value < Judge.WIN) {
                Move m = queue.poll();
                Node n = m.loop != null ? repeat(m) : play(m);
                tried++;
                if (n == null) {
                    lost++;
                    continue;
                }
                nodes.add(n);
                if (better(n)) {
                    best = n;
                }
                if (!n.over) {
                    String s = state(n, false);
                    if (seen.add(s)) {
                        open(n);
                        loops(n);
                    }
                }
            }
            sims += tried;
            nanos += System.nanoTime() - from;
            return null;
        });
        return this;
    }

    private boolean better(Node n) {
        return n.value > best.value + 0.01;
    }

    /** Everything that could be done next. */
    private void open(Node n) {
        Player p = n.game.getPlayer(me);
        List<ActivatedAbility> can = p.getPlayable(n.game, true);
        Set<String> names = new HashSet<>();
        boolean bare = p.getLibrary().size() == 0;
        for (ActivatedAbility a : can) {
            if (a instanceof ActivatedManaAbilityImpl || a.isManaAbility()) {
                continue;
            }
            UUID source = a.getSourceId();
            if (!bare && n.world.unknown(source)) {
                continue;
            }
            MageObject o = n.game.getObject(source);
            if (o == null) {
                continue;
            }
            Zone zone = n.game.getState().getZone(source);
            String what = o.getName() + "|" + a + "|" + zone;
            if (!names.add(what + (zone == Zone.BATTLEFIELD && n.game.getPermanent(source) != null && n.game.getPermanent(source).isTapped() ? "T" : "")) || banned.contains(what)) {
                continue;
            }
            Step s = new Step();
            s.ability = a;
            s.what = what;
            queue.add(new Move(n, s, n.value + hope(a, o, zone, p, n.game) - n.depth * 0.2, serial++, 0, null, 0));
        }
        if (!n.world.react) {
            Step s = new Step();
            s.what = "pass";
            queue.add(new Move(n, s, n.value + (n.game.getTurnPhaseType() == TurnPhase.PRECOMBAT_MAIN ? 1.5 : 0.5), serial++, 0, null, 0));
        }
    }

    private double hope(ActivatedAbility a, MageObject o, Zone zone, Player p, Game game) {
        Profile f = Profile.of(o, game);
        if (a instanceof PlayLandAbility) {
            return 12;
        }
        if (zone == Zone.BATTLEFIELD) {
            return 4;
        }
        if (f.mana > 0 || f.once > 0) {
            return 9 - f.cost * 0.5;
        }
        return 3 + (f.tutors ? 3 : 0) + (f.wins ? 3 : 0) + (f.permanent ? 3 : 0) + f.play * 0.3 - (f.counters ? 4 : 0) - f.cost * 0.2
                + (o instanceof Card ? judge.plan.wants((Card) o, p, game) * 0.2 : 0);
    }

    private Node play(Move m) {
        Node n = new Node();
        n.parent = m.from;
        n.depth = m.from.depth + 1;
        n.game = World.copy(m.from.game);
        Tape tape = new Tape(m.step.script);
        n.world = m.from.world.fork(tape);
        enter(n);
        boolean fine = act(n, m.step);
        // the other ways to do the same, whether this one worked or not
        for (int i = m.first; i < tape.points.size() && i < m.first + 8; i++) {
            Tape.Point p = tape.points.get(i);
            List<Integer> order = new ArrayList<>();
            for (int j = 0; j < p.ids.size(); j++) {
                if (j != p.pick) {
                    order.add(j);
                }
            }
            order.sort((a, b) -> Double.compare(p.scores[b], p.scores[a]));
            int width = p.kind.startsWith("target") && p.ids.size() > 15 ? 8 : 4;
            for (int k = 0; k < order.size() && k < width; k++) {
                int j = order.get(k);
                Step s = new Step();
                s.ability = m.step.ability;
                s.what = m.step.what;
                s.script = tape.instead(i, j);
                double less = 1.5 + k * 1.5 + Math.min(6, Math.max(0, p.scores[p.pick] - p.scores[j]) * 0.5);
                queue.add(new Move(m.from, s, m.hope - less, serial++, i + 1, null, 0));
            }
        }
        if (!fine) {
            return null;
        }
        Step done = new Step();
        done.ability = m.step.ability;
        done.what = m.step.what;
        done.script = tape.taken(tape.points.size());
        n.steps = List.of(done);
        settle(n);
        done.after = state(n, false);
        done.news = m.from.world.hidden.size() != n.world.hidden.size() || fresh(n) != fresh(m.from);
        // an ability that could be used again at once: several times is a plan of its own (cards for life, say)
        if (m.step.ability != null && n.game.getState().getZone(m.step.ability.getSourceId()) == Zone.BATTLEFIELD && !n.over
                && !(m.step.ability instanceof PlayLandAbility) && m.from.game.getState().getZone(m.step.ability.getSourceId()) == Zone.BATTLEFIELD) {
            for (int k : new int[]{4, 9}) {
                queue.add(new Move(n, null, n.value + 2, serial++, 0, List.of(done), k));
            }
        }
        return n;
    }

    private int fresh(Node n) {
        int c = 0;
        for (UUID id : n.game.getPlayer(me).getHand()) {
            c += n.world.unknown(id) ? 1 : 0;
        }
        return c * 1000 + n.game.getPlayer(me).getLibrary().size();
    }

    private void enter(Node n) {
        for (Player p : n.game.getState().getPlayers().values()) {
            if (p instanceof SimPlayer) {
                ((SimPlayer) p).enter(n.world);
            }
        }
    }

    /** Does the step and lets the game run to the next decision. */
    private boolean act(Node n, Step step) {
        Game g = n.game;
        Player p = g.getPlayer(me);
        try {
            if (step.ability == null) {
                p.pass(g);
            } else if (!p.activateAbility((ActivatedAbility) step.ability.copy(), g)) {
                return false;
            }
            g.getState().handleSimultaneousEvent(g);
            g.applyEffects();
            g.resume();
        } catch (RuntimeException | StackOverflowError e) {
            return false;
        }
        return !n.world.stuck && g.getTotalErrorsCount() == 0;
    }

    private void settle(Node n) {
        n.value = judge.position(n.game, me, n.world.hidden);
        n.over = Math.abs(n.value) >= Judge.WIN || n.game.getTurnNum() != n.world.turn;
        n.shape = state(n, true);
    }

    // --- loops: the same table again with more of something

    private void loops(Node n) {
        List<Step> cycle = new ArrayList<>();
        Node a = n;
        for (int back = 0; back < 8 && a.parent != null; back++) {
            cycle.addAll(0, a.steps);
            a = a.parent;
            if (a.shape.equals(n.shape) && cycle.size() < 12 && cycle.stream().allMatch(s -> s.ability != null)) {
                int more = 0;
                boolean less = false;
                for (String k : union(a.stock, n.stock)) {
                    int d = n.stock.getOrDefault(k, 0) - a.stock.getOrDefault(k, 0);
                    more += d > 0 ? 1 : 0;
                    less |= d < 0;
                }
                if (more > 0 && !less) {
                    queue.add(new Move(n, null, n.value + 1000, serial++, 0, cycle, 130));
                }
                return;
            }
        }
    }

    private static Set<String> union(Map<String, Integer> a, Map<String, Integer> b) {
        Set<String> s = new HashSet<>(a.keySet());
        s.addAll(b.keySet());
        return s;
    }

    private Node repeat(Move m) {
        Node n = new Node();
        n.parent = m.from;
        n.depth = m.from.depth + 1;
        n.game = World.copy(m.from.game);
        n.world = m.from.world;
        List<Step> done = new ArrayList<>();
        int rounds = 0;
        long stop = Math.min(end + 3000000000L, System.nanoTime() + 6000000000L);
        while (rounds < m.rounds && System.nanoTime() < stop) {
            for (Step s : m.loop) {
                n.world = n.world.fork(new Tape(s.script));
                enter(n);
                if (!act(n, s)) {
                    return null;
                }
                settle(n);
                Step again = new Step();
                again.ability = s.ability;
                again.what = s.what;
                again.script = s.script;
                again.after = state(n, false);
                done.add(again);
                if (n.over) {
                    n.steps = done;
                    return n;
                }
            }
            if (m.rounds > 20 && !n.shape.equals(m.from.shape)) {
                break;
            }
            rounds++;
            int mana = n.stock.getOrDefault("pool", 0);
            if (mana > 60) {
                break;
            }
        }
        n.steps = done;
        return rounds == 0 ? null : n;
    }

    /** The table as text. With {@code bare}, only what stands where: amounts go to the node's stock instead. */
    private String state(Node n, boolean bare) {
        Map<String, Integer> stock = new HashMap<>();
        String s = look(n.game, me, n.world.hidden, bare ? stock : null);
        if (bare) {
            n.stock = stock;
        }
        return s;
    }

    static String look(Game g, UUID me, Set<UUID> hidden, Map<String, Integer> stock) {
        StringBuilder sb = new StringBuilder();
        sb.append(g.getTurnNum()).append(g.getTurnStepType());
        for (Player p : g.getState().getPlayers().values()) {
            boolean own = p.getId().equals(me);
            Map<String, Integer> names = new TreeMap<>();
            for (Permanent c : g.getBattlefield().getAllActivePermanents(p.getId())) {
                String k = c.getName() + (c.isTapped() ? "T" : "") + (c.isCreature(g) && c.hasSummoningSickness() ? "S" : "");
                if (stock != null) {
                    stock.merge("power" + own, c.isCreature(g) ? c.getPower().getValue() * (own ? 1 : -1) : 0, Integer::sum);
                    stock.merge("counters", own ? c.getCounters(g).getTotalCount() : 0, Integer::sum);
                } else {
                    k += c.getPower().getValue() + "," + c.getDamage() + "," + c.getCounters(g).getTotalCount();
                }
                names.merge(k, 1, Integer::sum);
            }
            if (stock != null) {
                names.forEach((k, v) -> stock.merge("n" + k, own ? v : 0, Integer::sum));
                sb.append(own ? names.keySet() : "");
                stock.merge(own ? "life" : "theirs", own ? p.getLife() : -p.getLife(), Integer::sum);
                if (own) {
                    stock.put("pool", p.getManaPool().getMana().count());
                    stock.put("hand", p.getHand().size());
                }
                sb.append(p.hasLost());
                continue;
            }
            sb.append('#').append(p.getLife()).append(names).append(p.getGraveyard().size()).append(',').append(p.getLandsPlayed()).append(p.getManaPool().getMana());
            sb.append(p.getHand().size());
            if (own) {
                List<String> hand = new ArrayList<>();
                for (UUID id : p.getHand()) {
                    Card c = g.getCard(id);
                    hand.add(c == null || hidden != null && hidden.contains(id) ? "?" : c.getName());
                }
                Collections.sort(hand);
                sb.append(hand);
            }
        }
        if (stock == null) {
            sb.append(g.getStack().size());
        }
        return sb.toString();
    }
}
