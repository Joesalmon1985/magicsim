package commanderlab.pilot;

import mage.MageObject;
import mage.Mana;
import mage.abilities.Ability;
import mage.abilities.ActivatedAbility;
import mage.abilities.DelayedTriggeredAbility;
import mage.abilities.PlayLandAbility;
import mage.abilities.costs.Cost;
import mage.abilities.costs.common.DiscardHandCost;
import mage.abilities.costs.common.DiscardTargetCost;
import mage.abilities.costs.common.SacrificeSourceCost;
import mage.abilities.costs.common.SacrificeTargetCost;
import mage.abilities.costs.common.TapSourceCost;
import mage.abilities.mana.ActivatedManaAbilityImpl;
import mage.cards.Card;
import mage.constants.TurnPhase;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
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
        String show() {
            return what.split("\\|")[0] + script.stream().map(e -> "/" + e.name()).reduce("", String::concat);
        }

        ActivatedAbility ability;
        List<Tape.Entry> script = List.of();
        String what;
        /** How the table looks afterwards, and whether something came that could not be foreseen. */
        String after;
        static final String ANY = "*";
        boolean news;
        /** It showed something new, but the line goes on whatever it was. */
        boolean blind;
        /** Plenty of mana in the pool afterwards. */
        boolean rich;
        /** Tap everything for mana first: something will untap it. */
        boolean afloat, lands;
    }

    static final class Node {
        Game game;
        World world;
        Node parent;
        List<Step> steps = List.of();
        /** What it is worth to stop here; and how promising it is to go on from here. */
        double value, hope, later;
        /** The parts of a way to win that were all at hand somewhere on this line; and which of them it has used. */
        Set<String> keys = new HashSet<>();
        Set<String> spent = new HashSet<>();
        final Map<String, Integer> ways = new HashMap<>();
        /** What could be done in the turns after it, one for each table it was tried at. */
        final List<Course.Stage> next = new ArrayList<>();
        /** How many steps have been tried from here on. */
        int tries;
        /** It ends well only if the next turn wins. */
        boolean over, doomed;
        int depth;
        String shape;
        Map<String, Integer> stock;
    }

    private record Move(Node from, Step step, double hope, int serial, int first, List<Step> loop, int rounds, double now) {
        Move(Node from, Step step, double hope, int serial, int first, List<Step> loop, int rounds) {
            this(from, step, hope, serial, first, loop, rounds, hope);
        }
    }

    /** Steps tried; those that could not be done; those the engine itself failed at: a fault to look into, not a bad move. */
    static int sims, lost, broken;
    static long nanos;

    private final Judge judge;
    private final UUID me;
    private final long seed;
    private long end, budget;
    /** Thinking time: the clock's, or with -Dpilot.rate=N a count of N moves tried to the second, which is the same on every machine and run. */
    private static final long RATE = Long.getLong("pilot.rate", 0);
    static long moves;

    private static volatile long started;
    private static volatile Thread thread;

    static {
        if (Boolean.getBoolean("pilot.log")) {
            Thread w = new Thread(() -> {       // says where the engine is when one move takes longer than five seconds
                long said = 0;
                while (true) {
                    try {
                        Thread.sleep(1000);
                    } catch (InterruptedException e) {
                        return;
                    }
                    long s = started;
                    if (s != 0 && s != said && System.nanoTime() - s > 5000000000L) {
                        said = s;
                        StackTraceElement[] at = thread.getStackTrace();
                        if (java.util.Arrays.stream(at).anyMatch(e -> e.getMethodName().equals("act"))) {
                            StringBuilder b = new StringBuilder("SLOW MOVE");
                            java.util.Arrays.stream(at).limit(60).forEach(e -> b.append("\n      ").append(e.getClassName()).append('.').append(e.getMethodName()).append(' ').append(e.getLineNumber()));
                            System.out.println(b);
                        }
                    }
                }
            }, "slow moves");
            w.setDaemon(true);
            w.start();
        }
    }

    static long now() {
        return RATE == 0 ? System.nanoTime() : moves * (1000000000L / RATE);
    }
    private final PriorityQueue<Move> queue = new PriorityQueue<>((a, b) -> a.now != b.now ? Double.compare(b.now, a.now) : a.serial - b.serial);
    private final Set<String> seen = new HashSet<>();
    private final Set<String> banned;
    private int serial;
    Node root, best;
    /** At how many of the guessed tables the winning line got through. */
    double chance = 1;
    private final List<Node> nodes = new ArrayList<>();
    int tried;

    /** The same thoughts one turn later: the root is a game that has been played on to the next own main phase. */
    private Search(Node later, UUID me, Judge judge, long seed, long millis, Set<String> banned) {
        this.judge = judge;
        this.me = me;
        this.seed = seed;
        this.banned = banned;
        budget = millis * 1000000;
        root = later;
        best = root;
    }

    /**
     * Plays the best few ends of this turn on, the others passing, and looks what its own next turn could make of each of them with the
     * cards known now. What is worth most then is what this turn should aim for.
     */
    Node ahead(int width, int most, long millis) {
        if (root.world.react) {
            return best;
        }
        base = judge.position(root.game, me, root.world.hidden);
        List<Node> ends = new ArrayList<>();
        if (best.value >= Judge.WIN) {
            chance = through(best);
            if (chance < 1) {
                safer();
            }
            if (chance == 1) {
                return best;
            }
            ends.add(best);     // it may be stopped: is there something better to do first?
        }
        double good = nodes.stream().mapToDouble(n -> n.value).filter(v -> v < Judge.WIN).max().orElse(root.value);
        // of two that are worth the same the shorter: what leads to nothing else is not worth doing
        nodes.add(0, root);
        nodes.sort(Comparator.comparingDouble((Node n) -> -Math.rint(n.value * 1000)).thenComparingInt(n -> line(n).size()));
        Set<String> kinds = new HashSet<>();
        for (Node n : nodes) {
            if (ends.size() >= width || n.value < good - 25) {
                break;
            }
            if (n.value >= Judge.WIN) {
                continue;
            }
            if (kinds.add(kind(n))) {
                ends.add(n);
            }
        }
        // what a handful of new cards is worth shows only when they are looked at
        int had = drawn(root);
        nodes.stream().filter(n -> !n.doomed && n.value < Judge.WIN && n.value > root.value - 120 && drawn(n) >= had + 3).findFirst().filter(n -> !ends.contains(n)).ifPresent(ends::add);
        nodes.stream().filter(n -> n.doomed && n.game.getState().getTurnMods().size() > 0).findFirst().ifPresent(ends::add);
        if (ends.size() < 2) {
            return best;
        }
        long stop = now() + millis * 1000000;
        Map<Node, double[]> sums = new HashMap<>();
        // every line at the same tables, table after table: what differs is the line and not the luck
        for (int k = 1; k <= TABLES; k++) {
            for (int i = 0; i < ends.size(); i++) {
                long parts = (TABLES - k) * ends.stream().mapToLong(Search::share).sum() + ends.subList(i, ends.size()).stream().mapToLong(Search::share).sum();
                long share = (stop - now()) / 1000000 * share(ends.get(i)) / parts;
                if (share < 15 && k > 1) {
                    break;
                }
                // a win found with this order of the library is tried with it; what anything else leads to must not hang on it
                Trial t = trial(ends.get(i), ends.get(i).value >= Judge.WIN ? k : World.OTHER + k, share, most);
                double[] s = sums.computeIfAbsent(ends.get(i), x -> new double[2]);
                s[0] += t.worth;
                s[1]++;
            }
        }
        double top = -1e9;
        for (Node n : ends) {
            double[] s = sums.get(n);
            if (s != null) {
                n.later = s[0] / s[1];
                if (n.later > top + 1e-9) {
                    top = n.later;
                    best = n;
                }
            }
        }
        return best;
    }

    /** Of the time for the next turn: a line that loses unless that turn wins hangs on finding the win. */
    private static long share(Node end) {
        return end.doomed ? 5 : 1;
    }

    /** Cards in its hand that it has not seen. */
    private int drawn(Node n) {
        Set<UUID> hand = new HashSet<>(n.game.getPlayer(me).getHand());
        hand.retainAll(n.world.hidden);
        return hand.size();
    }

    /** At how many of the guessed tables this win gets through. */
    private double through(Node win) {
        int won = 0;
        for (int k = 1; k <= 2 * TABLES; k++) {
            won += trial(win, k, -1, 0).won ? 1 : 0;
        }
        return won / (2.0 * TABLES);
    }

    /**
     * The win found can be stopped. Does it get through more often if something else is done first: a spell that keeps the others quiet, one that draws
     * out their answer, one that takes it from them? Everything that can be done now is tried before the same line.
     */
    private void safer() {
        List<Step> line = line(best);
        Set<String> used = new HashSet<>();
        line.forEach(s -> used.add(s.what));
        List<Node> starts = new ArrayList<>();
        for (Node n : nodes) {
            if (n.parent == root && !n.over && !n.doomed && n.steps.size() == 1 && used.add(n.steps.get(0).what)) {
                starts.add(n);
            }
        }
        World.aside(seed, () -> {
            for (Move m : new ArrayList<>(queue)) {
                if (m.from == root && m.loop == null && m.step.ability != null && starts.size() < 16 && used.add(m.step.what)) {
                    Node n = play(m);
                    if (n != null && !n.over && !n.doomed) {
                        starts.add(n);
                    }
                }
            }
            return null;
        });
        for (Node start : starts) {
            Node end = new Node();
            end.parent = start;
            end.steps = line;
            boolean wins = World.aside(seed, () -> {
                end.game = World.copy(start.game);
                end.world = start.world.fork(new Tape(List.of()));
                return follow(end, line);
            });
            if (wins) {
                end.value = end.hope = Judge.WIN;
                double c = through(end);
                if (c > chance) {
                    chance = c;
                    best = end;
                }
                if (c == 1) {
                    return;
                }
            }
        }
    }

    /** For set positions that ask what can be done and not whether it would be let happen: the others pass at every table. */
    private static final boolean PASSIVE = Boolean.getBoolean("pilot.passive");
    /** At how many guessed tables the best lines of a turn are tried. */
    private static final int TABLES = Integer.getInteger("pilot.tables", 2);
    /** What a won game is worth beside positions, and a lost one: as much as a few turns of good development, for a win that is uncertain. */
    private static final double WON = 300, SOON = 220;

    /** How a line went at one table: what came of it, and whether it won at once. */
    record Trial(double worth, boolean won, int foiled) {
    }

    /** What wins and losses are measured from: the position thought about, without what a line may have to go through on its way. */
    private double base;

    private final Map<Integer, Node> tables = new HashMap<>();

    /** The position thought about at another guessed table, the own cards being the same. */
    private Node table(int k) {
        return tables.computeIfAbsent(k, x -> {
            Node n = new Node();
            n.game = World.imagine(real, me, root.world.react, judge, seed, beliefs, k);
            n.world = ((SimPlayer) n.game.getPlayer(me)).world;
            return n;
        });
    }

    /**
     * Carries a line out at a table where the others answer and play their turns, up to the own next turn, and looks what that turn could make of it
     * (and whether that would stand up to them).
     */
    private Trial trial(Node end, int k, long millis, int most) {
        Node t = table(k);
        return World.aside(seed + k, () -> {
            Node n = new Node();
            n.game = World.copy(t.game);
            n.world = t.world.fork(new Tape(List.of()));
            n.world.active = !PASSIVE;
            boolean won = follow(n, line(end));
            if (won || n.world.foiled == 0 && end.value >= Judge.WIN) {
                return new Trial(base + WON, true, n.world.foiled);
            }
            int foiled = n.world.foiled;
            double now = worth(n);
            if (now <= base - WON) {
                return new Trial(now, false, foiled);
            }
            if (millis < 0) {
                return new Trial(now, false, foiled);
            }
            long until = now() + millis * 1000000;
            if (drawn(n) >= 2 && !end.doomed && n.game.getTurnNum() == n.world.turn && n.game.isMainPhase() && n.game.getStack().isEmpty()) {
                // it holds cards it had not seen: at this table they are these, and the turn is not over
                n.world = n.world.fork(new Tape(List.of()));
                n.world.hidden.removeAll(n.game.getPlayer(me).getHand());
                n.world.active = false;
                n.world.asked = 0;
                settle(n);
                Search s = new Search(n, me, judge, seed + 31L * k, Math.max(10, millis / 2), banned);
                s.run(most);
                tried += s.tried;
                n = new Node();
                n.game = World.copy(s.root.game);
                n.world = s.root.world.fork(new Tape(List.of()));
                n.world.active = !PASSIVE;
                int before = n.world.foiled;
                if (follow(n, s.line()) || s.best.value >= Judge.WIN && n.world.foiled == before) {
                    return new Trial(base + SOON, false, foiled);
                }
                now = worth(n);
                if (now <= base - WON) {
                    return new Trial(now, false, foiled);
                }
            }
            double then = after(n, k, until, most, HORIZON - 1, end.next);
            if (end.doomed && then < Judge.WIN / 2) {
                return new Trial(base - WON, false, foiled);       // it loses by itself unless the next turn wins, and that does not
            }
            return new Trial(then >= Judge.WIN ? base + WON : then >= Judge.WIN / 2 ? base + SOON : 0.4 * now + 0.6 * then, false, foiled);
        });
    }

    /** How many own turns a plan reaches over, this one counted. */
    private static final int HORIZON = Integer.getInteger("pilot.horizon", 2);

    /**
     * Lets the others play their turns and thinks about the own next one. Gives what it is worth (WIN: the game was over before, half of it: that turn wins
     * against them) and notes what to do in it.
     */
    private double after(Node n, int k, long until, int most, int left, List<Course.Stage> plans) {
            n.world = n.world.fork(new Tape(List.of()));
            double now = worth(n);
            n.world.onward = true;
            enter(n);
            if (!act(n, new Step())) {
                return now - 5;
            }
            double then = judge.position(n.game, me, n.world.hidden);
            if (Math.abs(then) >= Judge.WIN) {
                return then > 0 ? Judge.WIN : base - WON;
            }
            Set<UUID> drawn = new HashSet<>(n.world.hidden);
            n.world.hidden.removeAll(n.game.getPlayer(me).getHand());      // by then it has seen what it drew: at this table these cards
            n.world.onward = false;
            n.world.active = false;
            n.world.turn = n.game.getTurnNum();
            n.world.asked = 0;
            settle(n);
            Search s = new Search(n, me, judge, seed + k, Math.max(10, (until - now()) / 1000000 / Math.max(1, left)), banned);
            s.run(most);
            tried += s.tried;
            List<Course.Stage> next = new ArrayList<>();
            boolean wins = false;
            if (s.best.value >= Judge.WIN || left > 1) {
                Node m = new Node();
                m.game = World.copy(n.game);
                m.world = n.world.fork(new Tape(List.of()));
                m.world.active = !PASSIVE;
                wins = s.best.value >= Judge.WIN && (follow(m, s.line()) || m.world.foiled == n.world.foiled);
                if (wins) {
                    then = Judge.WIN / 2;
                } else if (s.best.value >= Judge.WIN) {
                    then = Math.max(base - WON / 2, worth(m));        // they stopped it
                } else {
                    follow(m, s.line());
                    then = Math.min(s.best.value, 0.5 * s.best.value + 0.5 * after(m, k, until, most, left - 1, next));
                }
            } else {
                then = s.best.value;
            }
            if (!s.line().isEmpty()) {
                plans.add(Course.stage(n.game, me, drawn, s.line(), then, wins, next));
            }
            return then;
    }

    private double worth(Node n) {
        double v = judge.position(n.game, me, n.world.hidden);
        return v <= -Judge.WIN ? base - WON : v >= Judge.WIN ? base + WON : v;
    }

    /** Carries the steps out as far as they go; true: that won the game. */
    private boolean follow(Node n, List<Step> line) {
        for (Step s : line) {
            n.world = n.world.fork(new Tape(s.script));
            enter(n);
            if (!act(n, s)) {
                break;
            }
            if (Math.abs(judge.position(n.game, me, n.world.hidden)) >= Judge.WIN || n.game.getTurnNum() != n.world.turn) {
                break;
            }
        }
        return judge.position(n.game, me, n.world.hidden) >= Judge.WIN;
    }

    private Game real;
    private Beliefs beliefs;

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

    Search(Game real, UUID me, boolean react, Judge judge, long seed, long millis, Set<String> banned, Beliefs beliefs) {
        this.real = real;
        this.beliefs = beliefs;
        this.judge = judge;
        this.me = me;
        this.seed = seed;
        this.banned = banned;
        budget = millis * 1000000;
        root = new Node();
        root.game = World.imagine(real, me, react, judge, seed, beliefs, 0);
        root.world = ((SimPlayer) root.game.getPlayer(me)).world;
        World.aside(seed, () -> {
            notes = Same.notes(root.game);
            settle(root);       // it may play on to see whether a debt can be paid
            return null;
        });
        best = root;
    }

    /** The steps of the best line; empty: do nothing. */
    List<Step> line() {
        return line(best);
    }

    private List<Step> line(Node end) {
        List<Step> res = new ArrayList<>();
        for (Node n = end; n != root; n = n.parent) {
            res.addAll(0, n.steps);
        }
        while (!res.isEmpty() && res.get(res.size() - 1).afloat) {
            res.remove(res.size() - 1);     // mana for nothing
        }
        for (int i = 0; i + 1 < res.size(); i++) {
            Step s = res.get(i);
            if (s.news && s.rich && s.what.equals(res.get(i + 1).what)) {
                s.after = Step.ANY;     // plenty of mana: what is drawn on the way changes nothing
                s.news = false;
                s.blind = true;
            }
        }
        return res;
    }

    /**
     * The chosen line with what pays for itself before what cannot be foreseen: after a surprise the rest of the line is thought about again, and the mana
     * that such a card needs may be gone by then. Only as far as the line, played out in that order, is worth no less.
     */
    List<Step> sooner() {
        List<Step> line = line();
        int i = 0;
        while (i < line.size() && !line.get(i).news && !line.get(i).blind) {
            i++;
        }
        if (best.over && best.value < Judge.WIN) {
            return line;
        }
        for (int j = i + 1, tries = 0; j < line.size() && tries < 4; j++) {
            Step s = line.get(j);
            if (s.news || s.blind || s.afloat || s.ability == null || root.game.getState().getZone(s.ability.getSourceId()) != Zone.HAND
                    || Profile.of(root.game.getObject(s.ability.getSourceId()), root.game).land) {
                continue;
            }
            tries++;
            List<Step> other = new ArrayList<>(line);
            other.add(i, other.remove(j));
            int at = i;
            List<Step> done = World.aside(seed, () -> inOrder(other, at));
            if (done != null) {
                line = done;
                i++;
            }
        }
        return line;
    }

    /** These steps from the position thought about; nothing if they cannot be done so, if the one at this place costs mana on balance, or if it ends worse. */
    private List<Step> inOrder(List<Step> line, int at) {
        Node n = new Node();
        n.game = World.copy(root.game);
        n.world = root.world;
        List<Step> done = new ArrayList<>();
        for (Step s : line) {
            int had = done.size() == at ? within(n.game) : 0;
            n.world = n.world.fork(new Tape(s.script));
            enter(n);
            if (!act(n, s)) {
                return null;
            }
            settle(n);
            if (done.size() == at && !n.over && within(n.game) < Math.min(had, ENDLESS)) {
                return null;
            }
            Step again = new Step();
            again.ability = s.ability;
            again.afloat = s.afloat;
            again.lands = s.lands;
            again.what = s.what;
            again.script = s.script;
            again.news = s.news;
            again.blind = s.blind;
            again.rich = s.rich;
            again.after = Step.ANY.equals(s.after) ? s.after : state(n, false);
            done.add(again);
            if (n.over) {
                break;
            }
        }
        return n.value >= Math.min(best.value, Judge.WIN) - 1 ? done : null;
    }

    /** Mana it has in the pool and could still make. */
    private int within(Game g) {
        Player p = g.getPlayer(me);
        return Math.max(p.getManaPool().getMana().count(), judge.manaNow(p, g));       // what the engine calls available has the pool in it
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
            long from = now(), lent = 0;      // what it took to get here is not thinking
            end = from + budget;
            open(root);
            if (!root.keys.isEmpty() && !root.world.react) {
                end += end - from;      // a way to win is at hand: take the time to find it
            }
            first.forEach(this::retrace);
            while (!queue.isEmpty() && tried < most && now() < end && best.value < Judge.WIN) {
                Move m = next();
                long began = now();
                Node n = m.loop != null ? repeat(m) : play(m);
                if (m.loop != null && m.rounds > 9 && n != null && lent < end - from) {
                    long more = now() - began + 500000000L;     // a loop played out is a new position: time to look at what it allows
                    lent += more;
                    end += more;
                }
                if (TRACE) {
                    System.out.printf("  %s%s%s: %s%n", "  ".repeat(m.from.depth), m.loop != null ? "repeat " : m.step.what.split("\\|")[0], m.step == null ? "" : m.step.script.stream().map(e -> "/" + e.name()).reduce("", String::concat),
                            n == null ? "failed" : String.format("%.1f hope %.1f", n.value, n.hope) + (DETAIL && !n.over ? "  [" + judge.parts(n.game, me, n.world.hidden) + "]" : ""));
                }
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
                    if (fresh(n, Same.print(n.game, me, n.world.hidden, notes, true)) && !idle(n)) {
                        // another position of the same size: not the same, and so not left out, but something really different comes before it
                        boolean alike = !about.add(look(n.game, me, n.world.hidden, null));
                        if (alike) {
                            n.hope -= ALIKE;
                        }
                        open(n);
                        if (!alike) {
                            loops(n);
                        }
                    }
                }
            }
            sims += tried;
            nanos += now() - from;
            return null;
        });
        return this;
    }

    /** Has this position not been reached before? With -Dpilot.audit=true it is also checked that positions taken for the same offer the same and are worth the same. */
    private boolean fresh(Node n, String print) {
        boolean first = seen.add(print);
        if (AUDIT) {
            List<String> can = new ArrayList<>();
            // asked of a copy, with random numbers of its own: a check must not change what it checks
            Game asked = World.copy(n.game);
            World.aside(1, () -> asked.getPlayer(me).getPlayable(asked, true)).forEach(a -> can.add((n.game.getObject(a.getSourceId()) == null ? "" : n.game.getObject(a.getSourceId()).getName()) + "|" + a));
            Collections.sort(can);
            String is = can + String.format(" %.3f", n.value);
            audited.computeIfAbsent(print, k -> is);
            String loose = look(n.game, me, n.world.hidden, null);
            audited.computeIfAbsent(loose, k -> is);
            AUDITED[0]++;
            AUDITED[1] += first ? 0 : 1;
            AUDITED[2] += audited.get(print).equals(is) ? 0 : 1;
            if (!audited.get(print).equals(is) && AUDITED[2] < 6) {
                System.out.println("AUDIT " + audited.get(print) + "\n  but " + is + "\n  at " + print);
            }
            AUDITED[3] += loosely.add(loose) ? 0 : 1;
            AUDITED[4] += audited.get(loose).equals(is) ? 0 : 1;
        }
        return first;
    }

    private static final double ALIKE = Double.parseDouble(System.getProperty("pilot.alike", "100"));
    private final Set<String> about = new HashSet<>();

    static String audit() {
        return String.format("%d positions, %d taken for known ones, %d of them wrongly; %d loops cut short, %d of them wrongly; %d steps failed in the engine", AUDITED[0], AUDITED[1], AUDITED[2], AUDITED[5], AUDITED[6], broken);
    }

    private static final boolean AUDIT = Boolean.getBoolean("pilot.audit");
    /** Positions; taken for the same; of those not the same; the last two for a comparison by amounts; loops cut short; of those not as by the rules. */
    static final int[] AUDITED = new int[7];
    private final Map<String, String> audited = new HashMap<>();
    private final Set<String> loosely = new HashSet<>();
    /** What the rules had noted about objects when the thinking began. */
    private Map<String, String> notes = Map.of();

    private boolean better(Node n) {
        return n.value > best.value + 0.01;
    }

    /** Everything that could be done next. */
    private void open(Node n) {
        if (n.parent == null) {
            ground = n.hope;
        }
        Player p = n.game.getPlayer(me);
        List<ActivatedAbility> can = p.getPlayable(n.game, true);
        judge.plan.look(p, n.game, n.world.hidden, n.keys);
        Set<String> names = new HashSet<>();
        if (TRACE) {
            System.out.println("  " + "  ".repeat(n.depth) + "could: " + can.stream().map(a -> String.valueOf(n.game.getObject(a.getSourceId()) == null ? a : n.game.getObject(a.getSourceId()).getName())).toList() + " keys " + n.keys + " gy " + p.getGraveyard().size() + " board " + n.game.getBattlefield().getAllActivePermanents(me).stream().map(x -> x.getName()).toList() + " progress " + judge.plan.progress(p, n.game, n.world.hidden));
        }
        boolean bare = p.getLibrary().size() == 0, digs = Judge.digs(p, n.game);
        int pool = p.getManaPool().getMana().count();
        double spin = spins(n) ? 15 : 0, turn = spin > 0 ? 80 : 0;       // a way to unlimited mana that stands ready comes before all that mana is for
        for (ActivatedAbility a : can) {
            if ((a instanceof ActivatedManaAbilityImpl || a.isManaAbility()) && !dear(a) && !(digs && a.getCosts().stream().anyMatch(c -> c instanceof SacrificeSourceCost))) {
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
            if (pool > ENDLESS && zone == Zone.BATTLEFIELD && untaps(a, o) && dull(a)) {
                continue;       // mana enough
            }
            if (pool <= ENDLESS && zone != Zone.LIBRARY && (n.steps.isEmpty() || !n.steps.get(n.steps.size() - 1).afloat)
                    && (untaps(a, o) || a.getManaCostsToPay().containsX() && zone != Zone.BATTLEFIELD)) {
                Step t = new Step();
                t.afloat = true;
                String rule = a.getRule().toLowerCase(java.util.Locale.ROOT);
                t.lands = Profile.of(o, n.game).text.contains("land") || rule.contains("target permanent") || rule.contains("other target permanents");
                t.what = "mana first";
                if (!banned.contains(t.what) && names.add(t.what)) {
                    add(new Move(n, t, (stale.contains(t.what) ? Math.min(n.hope, ground) - 25 : n.hope + (n.parent == null ? FIRST : spin) + (n.keys.contains(o.getName()) ? 14 + turn : 8)), serial++, 0, null, 0));
                }
            }
            Step s = new Step();
            s.ability = a;
            s.what = what;
            add(new Move(n, s, (stale.contains(what) ? Math.min(n.hope, ground) - 25 : n.hope + hope(a, o, zone, p, n.game, n.keys) + (n.parent == null ? FIRST : spin > 0 && zone == Zone.BATTLEFIELD && untaps(a, o) ? spin + (n.keys.contains(o.getName()) ? turn : 0) : 0)) - n.depth * 0.2, serial++, 0, null, 0));
        }
        if (n.world.react && n.parent == null && n.game.isActivePlayer(me) && n.game.isMainPhase() && !n.game.getStack().isEmpty()) {
            // to let it all resolve and go on with the own turn: tried before anything is paid for what would happen anyway
            Step s = new Step();
            s.what = "pass";
            add(new Move(n, s, n.hope + FIRST + 500, serial++, 0, null, 0));
        }
        if (!n.world.react) {
            Step s = new Step();
            s.what = "pass";
            add(new Move(n, s, n.hope + (n.game.getTurnPhaseType() != TurnPhase.PRECOMBAT_MAIN ? 0.5 : enough(n) ? 500 : 1.5), serial++, 0, null, 0));
        }
    }

    /** Lines worth trying before anything else: what was planned for this turn, or what is left of a line that met something unforeseen. */
    final List<List<Step>> first = new ArrayList<>();

    private void retrace(List<Step> line) {
        Node at = root;
        for (Step s : line) {
            Step again = new Step();
            again.ability = s.ability;
            again.afloat = s.afloat;
            again.lands = s.lands;
            again.what = s.what == null ? "pass" : s.what;
            again.script = s.script;
            Node n = best.value >= Judge.WIN ? null : play(new Move(at, again, at.hope, serial++, 0, null, 0));
            tried++;
            if (n == null) {
                return;
            }
            nodes.add(n);
            if (better(n)) {
                best = n;
            }
            if (n.over) {
                return;
            }
            if (fresh(n, Same.print(n.game, me, n.world.hidden, notes, true))) {
                about.add(look(n.game, me, n.world.hidden, null));
                open(n);
            }
            at = n;
        }
    }

    private double hope(ActivatedAbility a, MageObject o, Zone zone, Player p, Game game, Set<String> keys) {
        Profile f = Profile.of(o, game);
        if (a instanceof PlayLandAbility) {
            return 12;
        }
        if (f.entersToWin && zone != Zone.BATTLEFIELD && p.getLibrary().size() < 2) {
            return 400;     // now or never
        }
        if (p.getLibrary().size() == 0 && !keys.isEmpty()) {
            return a.isManaAbility() || f.mana > 0 || f.once > 0 ? 60 - f.cost : 0;       // and until it is paid for only mana helps
        }
        if (p.getManaPool().getMana().count() >= 50 && a.getManaCostsToPay().containsX()) {
            return 25;      // any amount of mana is something to it
        }
        if (zone == Zone.BATTLEFIELD) {
            return keys.contains(o.getName()) ? 12 : 4;
        }
        if (f.mana > 0 || f.once > 0) {
            return (keys.contains(o.getName()) || f.once > 0 && !keys.isEmpty() ? 21 : 9) - f.cost * 0.5;       // it pays for what is ready
        }
        return 3 + (f.tutors ? 3 : 0) + (f.wins ? 3 : 0) + (f.permanent ? 3 : 0) + f.play * 0.3 - (f.counters ? 4 : 0) - f.cost * 0.2
                + (keys.contains(o.getName()) ? 20 : o instanceof Card ? judge.plan.wants((Card) o, p, game) * 0.2 : 0);
    }

    private Node play(Move m) {
        Node n = new Node();
        n.parent = m.from;
        n.depth = m.from.depth + 1;
        n.game = World.copy(m.from.game);
        for (Node a = m.from; a != null; a = a.parent) {
            a.tries++;
        }
        Tape tape = new Tape(m.step.script);
        n.world = m.from.world.fork(tape);
        enter(n);
        boolean fine = act(n, m.step);
        if (!fine) {
            others(m, tape, m.hope, false);
            return null;
        }
        Step done = new Step();
        done.ability = m.step.ability;
        done.afloat = m.step.afloat;
        done.lands = m.step.lands;
        done.what = m.step.what;
        done.script = tape.taken(tape.points.size());
        n.steps = List.of(done);
        String from = m.step.what.split("\\|")[0];
        n.keys.addAll(m.from.keys);
        // a part of it cast counts, and one that used itself up; an ability used once more does not, and who passes has given it up for now
        if (m.step.ability != null || m.step.afloat) {
            n.spent.addAll(m.from.spent);
            boolean there = there(m.from.game, from);
            if (m.from.keys.contains(from) && (m.step.what.endsWith("|" + Zone.BATTLEFIELD) ? there && !there(n.game, from) : !there)) {
                n.spent.add(from);
            }
        }
        for (String k : m.from.keys) {
            // what a card that looks for others found and cast at once has done its part as well
            if (judge.plan.seeks(from) && !buried(m.from.game, k) && buried(n.game, k)) {
                n.spent.add(k);
            }
        }
        if (m.step.ability != null && Profile.of(n.game.getObject(m.step.ability.getSourceId()) instanceof MageObject o ? o : m.step.ability.getSourceObject(m.from.game), n.game).entersToWin) {
            n.spent.clear();     // it has come, and the game goes on: that was not the way
        }
        settle(n);
        done.after = state(n, false);
        done.rich = n.game.getPlayer(me).getManaPool().getMana().count() > 20;
        // another answer to a part of the combination is as promising as what this one led to
        others(m, tape, n.spent.size() > m.from.spent.size() ? Math.max(m.hope > FIRST && m.from.parent == null ? m.hope - FIRST : m.hope, n.hope) : m.hope, true);
        done.news = m.from.world.hidden.size() != n.world.hidden.size() || fresh(n) != fresh(m.from);
        // an ability that could be used again at once: several times is a plan of its own (cards for life, say)
        if (m.step.ability != null && n.game.getState().getZone(m.step.ability.getSourceId()) == Zone.BATTLEFIELD && !n.over
                && !(m.step.ability instanceof PlayLandAbility) && !(m.step.ability instanceof ActivatedAbility u && n.game.getObject(u.getSourceId()) != null && untaps(u, n.game.getObject(u.getSourceId()))) && m.from.game.getState().getZone(m.step.ability.getSourceId()) == Zone.BATTLEFIELD) {
            boolean rich = n.game.getPlayer(me).getManaPool().getMana().count() > 40;
            int had = m.from.game.getPlayer(me).getLibrary().size(), has = n.game.getPlayer(me).getLibrary().size();
            int all = had > has ? (has - 2) / (had - has) : 30;        // with mana for it: to the end of the library, all but the last two cards
            for (int k : rich ? all > 9 ? new int[]{9, all} : new int[]{Math.max(1, all)} : new int[]{4, 9}) {
                add(new Move(n, done, n.hope + (rich && had > has ? k == all ? 40 : 30 : 2), serial++, 0, List.of(done), k));
            }
        }
        return n;
    }

    private boolean buried(Game game, String name) {
        return game.getPlayer(me).getGraveyard().getCards(game).stream().anyMatch(c -> c.getName().equals(name));
    }

    private boolean there(Game game, String name) {
        return game.getBattlefield().getAllActivePermanents(me).stream().anyMatch(x -> x.getName().equals(name));
    }

    /** A branch that has been tried often without an end has had its chance: its next steps come later than what has not been tried. */
    private double tired(Move m) {
        double tired = 0;
        for (Node a = spins(m.from) ? null : m.from; a != null && a.parent != null; a = a.parent) {
            tired += a.depth <= 3 ? a.tries * TIRED : 0;
        }
        return tired;
    }

    private void add(Move m) {
        queue.add(new Move(m.from, m.step, m.hope, m.serial, m.first, m.loop, m.rounds, m.hope - tired(m)));
    }

    /** The most promising step by what has been tried since it was put there. */
    private Move next() {
        while (true) {
            Move m = queue.poll();
            double now = m.hope - tired(m);
            if (queue.isEmpty() || now >= m.now - 1e-9 || now >= queue.peek().now) {
                return m;
            }
            queue.add(new Move(m.from, m.step, m.hope, m.serial, m.first, m.loop, m.rounds, now));
        }
    }

    /** Nothing done so far but making mana and untapping what makes it, twelve steps at most: a loop shows only after several of them. */
    private boolean spins(Node n) {
        if (n.parent == null || n.depth > 12) {
            return false;
        }
        for (Node a = n; a.parent != null; a = a.parent) {
            for (Step s : a.steps) {
                MageObject o = s.ability == null ? null : a.game.getObject(s.ability.getSourceId());
                if (!s.afloat && (o == null || !(s.ability instanceof ActivatedAbility b) || s.what.endsWith("|" + Zone.HAND) || !untaps(b, o))) {
                    return false;
                }
            }
        }
        return true;
    }

    private static final double TIRED = Double.parseDouble(System.getProperty("pilot.tired", "0.15"));

    /** Everything that can be done at once is tried once before anything else. */
    private static final double FIRST = 2000;

    /** The other ways to do the same, whether this one worked or not. */
    private void others(Move m, Tape tape, double hope, boolean fine) {
        if (m.from.parent == null && hope > FIRST) {
            hope -= FIRST;
        }
        // each further way to do one thing is worth a little less: it must not keep everything else from being tried
        hope -= (m.from.ways.merge(m.step.what, 1, Integer::sum) - 1) * (m.step.afloat ? 5 : 1);
        Map<String, Integer> asked = new HashMap<>();
        for (int i = 0; i < tape.points.size() && i < m.first + (m.step.afloat ? 2 : 8); i++) {
            Tape.Point p = tape.points.get(i);
            // the same question over and over (every copy of a spell asks it): what the first answer leads to shows what the others would
            int again = p.names.size() == 2 && p.names.contains("yes") ? asked.merge(p.kind, 1, Integer::sum) - 1 : 0;
            if (i < m.first) {
                continue;
            }
            if (p.kind.startsWith("x:")) {
                // too much: a little less. Paid: less of it leaves mana for something else
                int had = Integer.parseInt(p.ids.get(p.pick));
                int k = 0;
                for (int j = p.pick + 1; j < p.ids.size() && k < (fine ? 4 : 1); j++) {
                    int x = Integer.parseInt(p.ids.get(j));
                    if (fine && x != had - 1 && x != had - 2 && x != had / 2 && x != 0) {
                        continue;
                    }
                    Step s = new Step();
                    s.ability = m.step.ability;
                    s.what = m.step.what;
                    s.script = tape.instead(i, j);
                    add(new Move(m.from, s, hope - (fine ? 1.5 + k : 0.2), serial++, fine ? i + 1 : i, null, 0));
                    k++;
                }
                if (!fine) {
                    return;
                }
                continue;
            }
            List<Integer> order = new ArrayList<>();
            for (int j = 0; j < p.ids.size(); j++) {
                if (j != p.pick) {
                    order.add(j);
                }
            }
            order.sort((a, b) -> Double.compare(p.scores[b], p.scores[a]));
            boolean fuel = p.kind.startsWith("fuel");       // which cards of the graveyard pay for it hardly ever matters
            int width = m.step.afloat ? 1 : fuel ? 2 : p.kind.startsWith("target") && p.ids.size() > 15 ? 8 : p.kind.startsWith("word") || p.kind.startsWith("order") ? 2 : 4;
            Set<String> named = new HashSet<>(List.of(p.names.get(p.pick)));
            order.removeIf(j -> !named.add(p.names.get(j)));
            for (int k = 0; k < order.size() && k < width; k++) {
                int j = order.get(k);
                Step s = new Step();
                s.ability = m.step.ability;
                s.afloat = m.step.afloat;
                s.lands = m.step.lands;
                s.what = m.step.what;
                s.script = tape.instead(i, j);
                // of two cards that both belong to the way to win it is on, neither is the lesser one
                boolean part = p.kind.startsWith("target") && m.from.keys.contains(p.names.get(j));
                double less = again * 4 + (part ? 0.1 : (fuel ? 10 : 1.5) + k * 1.5 + Math.min(6, Math.max(0, p.scores[p.pick] - p.scores[j]) * 0.5));
                add(new Move(m.from, s, hope - less, serial++, i + 1, null, 0));
            }
        }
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
        Seat seat = (Seat) p;
        moves++;
        started = System.nanoTime();
        thread = Thread.currentThread();
        try {
            seat.floating = step.afloat || step.ability != null && step.ability.isManaAbility();
            if (step.afloat) {
                afloat(p, g, step.lands);
            } else if (step.ability == null) {
                p.pass(g);
            } else if (!p.activateAbility((ActivatedAbility) step.ability.copy(), g)) {
                return false;
            }
            g.getState().handleSimultaneousEvent(g);
            g.applyEffects();
            g.resume();
        } catch (RuntimeException | StackOverflowError e) {
            if (TRACE) {
                System.out.println("  broke off: " + e + " at " + java.util.Arrays.stream(e.getStackTrace()).limit(6).toList());
            }
            return false;
        } finally {
            seat.floating = false;
        }
        if (TRACE && (n.world.stuck || g.getTotalErrorsCount() > 0)) {
            System.out.println("  broke off: " + (n.world.stuck ? "asked without end" : "engine errors " + g.getTotalErrorsCount()));
        }
        broken += n.world.stuck || g.getTotalErrorsCount() > 0 ? 1 : 0;
        return !n.world.stuck && g.getTotalErrorsCount() == 0;
    }

    /** Everything that gives mana for nothing but being tapped. */
    static boolean afloat(Player p, Game g, boolean lands) {
        boolean any = false;
        List<Permanent> all = new ArrayList<>(g.getBattlefield().getAllActivePermanents(p.getId()));
        all.sort(java.util.Comparator.comparingInt(x -> Combat.swings(x, g)));     // who can attack comes last, and only for mana that is short
        for (Permanent x : all) {
            if (Combat.swings(x, g) > 1 && p.getManaPool().getMana().count() >= 10) {
                break;
            }
            if (x.isTapped() || x.isLand(g) && !lands || x.isCreature(g) && frees(x, g)) {
                continue;
            }
            for (ActivatedManaAbilityImpl a : new ArrayList<>(x.getAbilities(g).getAvailableActivatedManaAbilities(Zone.BATTLEFIELD, p.getId(), g))) {
                if (a.getCosts().size() == 1 && a.getCosts().get(0) instanceof TapSourceCost && a.getManaCosts().isEmpty()
                        && p.activateAbility(a, g)) {
                    any = true;
                    break;
                }
            }
        }
        // then what gives more than it asks for
        for (Permanent x : all) {
            if (x.isTapped() || Combat.swings(x, g) > 1 && p.getManaPool().getMana().count() >= 10 || Judge.yields(x, g) < 1) {
                continue;
            }
            for (ActivatedManaAbilityImpl a : new ArrayList<>(x.getAbilities(g).getAvailableActivatedManaAbilities(Zone.BATTLEFIELD, p.getId(), g))) {
                if (!dear(a) && !a.getManaCosts().isEmpty() && a.getCosts().stream().allMatch(c -> c instanceof TapSourceCost) && p.activateAbility(a, g)) {
                    any = true;
                    break;
                }
            }
        }
        return any;
    }

    /** Could it be tapped to untap something else? Then that is what it is for. */
    private static boolean frees(Permanent x, Game g) {
        for (Ability a : x.getAbilities(g)) {
            if (a instanceof ActivatedAbility b && !a.isManaAbility() && a.getCosts().stream().anyMatch(c -> c instanceof TapSourceCost) && untaps(b, x)) {
                return true;
            }
        }
        return false;
    }

    /** Mana for more than a tap and the thing itself: whether and when is a decision, not a way to pay. */
    private static boolean dear(ActivatedAbility a) {
        for (Cost c : a.getCosts()) {
            if (c instanceof DiscardHandCost || c instanceof SacrificeTargetCost || c instanceof DiscardTargetCost) {
                return true;
            }
        }
        return false;
    }

    /** An ability that does nothing but untap. */
    private static boolean dull(ActivatedAbility a) {
        String s = a.getRule().toLowerCase(java.util.Locale.ROOT);
        return !s.contains("draw") && !s.contains("damage") && !s.contains("token") && !s.contains("counter");
    }

    /** Would this untap things that give mana? */
    private static boolean untaps(ActivatedAbility a, MageObject o) {
        String s = (a.getRule() + (a.getZone() == Zone.BATTLEFIELD ? "" : o.getName())).toLowerCase(java.util.Locale.ROOT);
        return s.contains("untap all") || s.contains("untap up to") || s.contains("untap each") || s.contains("untap two") || s.contains("untap x")
                || s.contains("untap {this}") || s.contains("untap " + o.getName().toLowerCase(java.util.Locale.ROOT)) || s.contains("exiled card") && s.contains("copy")
                || a.getZone() == Zone.BATTLEFIELD && Judge.BLINK.matcher(s).find();
    }

    private void settle(Node n) {
        n.hope = judge.position(n.game, me, n.world.hidden);
        n.value = Math.abs(n.hope) >= Judge.WIN ? n.hope : n.hope - judge.ruin(n.game, me);
        if (!n.spent.isEmpty() && n.game.getPlayer(me) != null) {       // half a combination looks worse than none: go on
            Player p = n.game.getPlayer(me);
            n.hope += judge.plan.progress(p, n.game, n.world.hidden, n.spent) - judge.plan.progress(p, n.game, n.world.hidden) + Math.min(3, n.spent.size()) * 25;
        }
        int pool = n.game.getPlayer(me) == null ? 0 : n.game.getPlayer(me).getManaPool().getMana().count();
        n.hope += pool > ENDLESS ? 200 : Math.min(pool, 20) * (n.keys.isEmpty() ? 0.5 : 2);       // mana without end: whatever can be bought with it comes first
        if (n.game.getPlayer(me) != null && Judge.digs(n.game.getPlayer(me), n.game)) {
            n.hope += Math.min(n.game.getPlayer(me).getGraveyard().size(), 60) * 1.0;      // as good as cards in hand, while it lasts
        }
        n.over = Math.abs(n.value) >= Judge.WIN || n.game.getTurnNum() != n.world.turn;
        n.shape = state(n, true);
        boolean owes = !n.over && !n.world.onward && owes(n.game);
        if (owes && n.parent != null && n.parent.doomed) {
            n.value -= Judge.WIN / 2;       // as doomed as what it comes from
            n.doomed = true;
        } else if (owes) {
            // something it has done will cost it the game unless it pays later: see whether it lives to its next turn
            Node m = new Node();
            m.game = World.copy(n.game);
            m.world = n.world.fork(new Tape(List.of()));
            m.world.onward = true;
            enter(m);
            boolean alive = act(m, new Step()) && judge.position(m.game, me, m.world.hidden) > -Judge.WIN;
            for (int i = 0; i < 4 && alive && owes(m.game); i++) {
                // it has reached another main phase or turn, and that may be its last
                m.world.turn = m.game.getTurnNum();
                m.world.asked = 0;
                alive = act(m, new Step()) && judge.position(m.game, me, m.world.hidden) > -Judge.WIN;
            }
            if (!alive) {
                n.value -= Judge.WIN / 2;
                n.doomed = true;
            }
        }
    }

    private boolean owes(Game game) {
        for (DelayedTriggeredAbility a : game.getState().getDelayed()) {
            if (me.equals(a.getControllerId()) && String.valueOf(a.getRule()).toLowerCase(java.util.Locale.ROOT).contains("lose the game")) {
                return true;
            }
        }
        return false;
    }

    // --- loops: the same table again with more of something

    private void loops(Node n) {
        List<Step> cycle = new ArrayList<>();
        Node a = n;
        for (int back = 0; back < 8 && a.parent != null; back++) {
            cycle.addAll(0, a.steps);
            a = a.parent;
            if (a.shape.equals(n.shape) && cycle.size() < 12 && cycle.stream().allMatch(s -> s.ability != null || s.afloat)) {
                int more = 0;
                boolean less = false;
                for (String k : union(a.stock, n.stock)) {
                    int d = n.stock.getOrDefault(k, 0) - a.stock.getOrDefault(k, 0);
                    more += d > 0 && !(k.equals("pool") && a.stock.get(k) > ENDLESS) ? 1 : 0;
                    less |= d < 0;
                }
                if (more > 0 && !less && !enough(n)) {
                    // the same loop from the same table once: what is found after it counts, not the loop again
                    Set<String> kinds = new java.util.TreeSet<>();
                    cycle.forEach(s -> kinds.add(s.what));
                    if (!looped.add(kinds + " " + kind(n) + open(n.game))) {
                        return;
                    }
                    kinds.forEach(stale::add);
                    add(new Move(n, null, n.hope + 1000, serial++, 0, cycle, 130));
                }
                return;
            }
        }
    }

    /** Mana made and spent on untapping what made it, and no more of it than before: nothing to go on from. */
    private boolean idle(Node n) {
        for (Node a = n; a.parent != null; a = a.parent) {
            for (Step s : a.steps) {
                MageObject o = s.ability == null ? null : a.game.getObject(s.ability.getSourceId());
                if (!s.afloat && (o == null || !(s.ability instanceof ActivatedAbility) || a.parent.game.getState().getZone(s.ability.getSourceId()) != Zone.BATTLEFIELD
                        || !untaps((ActivatedAbility) s.ability, o))) {
                    return false;
                }
            }
            if (a.parent.shape != null && a.parent.shape.equals(n.shape) && !n.steps.get(n.steps.size() - 1).afloat) {
                Mana was = a.parent.game.getPlayer(me).getManaPool().getMana(), is = n.game.getPlayer(me).getManaPool().getMana();
                if (Same.covers(was, is) && Same.print(a.parent.game, me, a.parent.world.hidden, notes, false).equals(Same.print(n.game, me, n.world.hidden, notes, false))) {
                    return true;
                }
            }
        }
        return false;
    }

    /** Attackers for everybody: more of them would win nothing more. */
    private static boolean enough(Node n) {
        return n.stock.getOrDefault("powertrue", 0) > -1.2 * n.stock.getOrDefault("theirs", 0) + 10;
    }

    /** So much mana in the pool counts as mana without end. A loop stops at twice that, so that a purchase does not fall below it. */
    private static final int ENDLESS = 50;

    /** What the position thought about looks like: the steps of a loop already run come after everything that has not been tried from there. */
    private double ground = 1e9;
    private final Set<String> looped = new HashSet<>(), stale = new HashSet<>();

    private int open(Game g) {
        int lands = 0;
        for (Permanent p : g.getBattlefield().getAllActivePermanents(me)) {
            lands += p.isLand(g) && !p.isTapped() ? 1 : 0;
        }
        return lands;
    }

    private static Set<String> union(Map<String, Integer> a, Map<String, Integer> b) {
        Set<String> s = new HashSet<>(a.keySet());
        s.addAll(b.keySet());
        return s;
    }

    private static final boolean TRACE = !System.getProperty("pilot.trace", "false").equals("false");
    private static final boolean DETAIL = "detail".equals(System.getProperty("pilot.trace"));
    int loops;

    /** The check of the shortcut: the same rounds by the rules must end in the very same position. */
    private void played(Node slow, List<Step> loop, int rounds, Node quick) {
        boolean fine = true;
        long before = moves;
        for (int i = 0; i < rounds && fine; i++) {
            for (Step s : loop) {
                slow.world = slow.world.fork(new Tape(s.script));
                enter(slow);
                fine &= act(slow, s);
            }
        }
        moves = before;
        AUDITED[5]++;
        String a = Same.print(slow.game, me, slow.world.hidden, notes, true), b = Same.print(quick.game, me, quick.world.hidden, notes, true);
        if (!fine || !a.equals(b)) {
            AUDITED[6]++;
            System.out.println("AUDIT of a loop: " + rounds + " rounds " + (fine ? "end otherwise:\n  " + a + "\n  but " + b : "cannot be played"));
        }
    }

    /** As much mana as could be of use: enough to buy every card of the library, where something sells them. */
    private int plenty(Node n) {
        Player p = n.game.getPlayer(me);
        int price = 0;
        List<MageObject> all = new ArrayList<>(n.game.getBattlefield().getAllActivePermanents(me));
        Set<UUID> near = new HashSet<>(p.getHand());
        near.addAll(p.getCommandersIds());
        for (UUID id : near) {
            Card c = n.world.unknown(id) ? null : n.game.getCard(id);
            if (c != null) {
                all.add(c);
            }
        }
        for (MageObject o : all) {
            int one = Profile.of(o, n.game).price;
            price = one > 0 && (price == 0 || one < price) ? one : price;
        }
        return 2 * ENDLESS + price * p.getLibrary().size();
    }

    private Node repeat(Move m) {
        boolean round = m.step == null && m.rounds > 20;        // it comes back to where it began; else: one thing done again and again
        loops += round ? 1 : 0;
        Node n = new Node();
        n.parent = m.from;
        n.depth = m.from.depth + 1;
        n.game = World.copy(m.from.game);
        n.world = m.from.world;
        n.keys.addAll(m.from.keys);
        n.spent.addAll(m.from.spent);
        List<Step> done = new ArrayList<>();
        int rounds = 0, plenty = plenty(n);
        Mana held = n.game.getPlayer(me).getManaPool().getMana();
        Map<String, Integer> had = m.from.stock, before = had;
        // the position and the mana before the last round, and before the one that is compared with it
        String still = "";
        Mana from = held;
        long stop = round ? Math.min(end + 3000000000L, now() + 6000000000L) : now() + 12000000000L;
        while (rounds < m.rounds && now() < stop) {
            if (round && rounds > 0) {
                still = Same.print(n.game, me, n.world.hidden, notes, false);
                from = n.game.getPlayer(me).getManaPool().getMana().copy();
            }
            for (Step s : m.loop) {
                n.world = n.world.fork(new Tape(s.script));
                enter(n);
                if (!act(n, s)) {
                    if (TRACE) {
                        System.out.println("  not again after " + done.size() + ": " + s.what + " of " + m.loop.stream().map(x -> x.what.split("\\|")[0] + "|" + x.what.substring(x.what.lastIndexOf('|'))).toList()
                                + " pool " + n.game.getPlayer(me).getManaPool().getMana() + " grave " + n.game.getPlayer(me).getGraveyard().size());
                    }
                    // it has run dry: as many rounds as there are
                    return rounds > 0 ? repeat(new Move(m.from, m.step, m.hope, m.serial, m.first, m.loop, round ? Math.min(rounds, 20) : rounds)) : null;
                }
                settle(n);
                Step again = new Step();
                again.ability = s.ability;
                again.afloat = s.afloat;
                again.lands = s.lands;
                again.what = s.what;
                again.script = s.script;
                again.after = state(n, false);
                again.rich = held.count() > 40;
                again.news = again.rich && s.news;
                done.add(again);
                if (n.over) {
                    n.steps = done;
                    return n;
                }
            }
            if (round && !n.shape.equals(m.from.shape)) {
                break;
            }
            rounds++;
            if (round) {
                boolean grown = false;
                for (Map.Entry<String, Integer> e : n.stock.entrySet()) {
                    grown |= e.getValue() > before.getOrDefault(e.getKey(), 0);
                }
                if (!grown) {
                    break;
                }
                before = n.stock;
            }
            int mana = n.stock.getOrDefault("pool", 0);
            if (round && (mana > plenty || enough(n))) {
                break;
            }
            if (round && rounds >= 2 && mana >= 12) {
                // one more round by the rules, and the very same position but for more mana in no colour less: what was done once can be done again
                Mana now = n.game.getPlayer(me).getManaPool().getMana();
                boolean only = Same.covers(now, from) && still.equals(Same.print(n.game, me, n.world.hidden, notes, false));
                if (TRACE && !only) {
                    String is = Same.print(n.game, me, n.world.hidden, notes, false);
                    int i = 0;
                    while (i < is.length() && i < still.length() && is.charAt(i) == still.charAt(i)) {
                        i++;
                    }
                    System.out.println("UNLIKE " + from + " now " + now + ": " + (is.equals(still) ? "" : still.substring(Math.max(0, i - 60), Math.min(still.length(), i + 60)) + " now " + is.substring(Math.max(0, i - 60), Math.min(is.length(), i + 60))));
                }
                Mana gain = now.copy();
                gain.subtract(from);
                if (only && gain.count() > 0 && gain.getAny() == 0) {
                    int more = Math.min(500, (plenty - mana) / gain.count() + 1);
                    Ability by = m.loop.stream().filter(s -> s.ability != null).findFirst().get().ability;
                    Node slow = AUDIT ? new Node() : null;
                    if (slow != null) {
                        slow.game = World.copy(n.game);
                        slow.world = n.world;
                    }
                    for (int i = 0; i < more; i++) {
                        n.game.getPlayer(me).getManaPool().addMana(gain.copy(), n.game, by);
                        for (Step s : m.loop) {
                            Step again = new Step();
                            again.ability = s.ability;
                            again.afloat = s.afloat;
                            again.lands = s.lands;
                            again.what = s.what;
                            again.script = s.script;
                            again.after = Step.ANY;
                            done.add(again);
                        }
                    }
                    settle(n);
                    if (slow != null) {
                        int rest = more;
                        World.aside(1, () -> {
                            played(slow, m.loop, rest, n);
                            return null;
                        });
                    }
                    break;
                }
            }
        }
        if (TRACE) {
            System.out.println("  repeat " + m.rounds + " of " + m.loop.stream().map(s -> s.what.split("\\|")[0]).toList() + ": " + rounds + " rounds, " + done.size()
                    + " steps, mana " + n.stock.get("pool") + ", " + n.value + " from " + m.from.value + (n.shape.equals(m.from.shape) ? "" : " changed"));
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
                    if (Judge.digs(p, g)) {
                        stock.put("grave", p.getGraveyard().size());
                    }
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
