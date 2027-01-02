package commanderlab.pilot;

import commanderlab.arena.Arena;
import mage.abilities.ActivatedAbility;
import mage.cards.Card;
import mage.constants.PhaseStep;
import mage.constants.RangeOfInfluence;
import mage.game.Game;
import mage.game.stack.StackObject;
import mage.players.Player;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** The general pilot: a plan that lasts, a search that carries it out on the engine's own rules. */
public class NativePilot extends Seat implements Arena.Told {

    /** What the pilot remembers; shared by every copy the engine makes of the player. */
    private static final class Mind {
        final Plan plan = new Plan();
        final Judge judge = new Judge(plan);
        final Deque<Search.Step> line = new ArrayDeque<>();
        /** Searches of this turn whose line gained nothing, what the turn has gained so far, and what it started from. */
        int idle;
        double gain, opened = Double.NaN;
        final Set<String> failed = new HashSet<>();
        final Set<UUID> top = new HashSet<>();
        final Beliefs beliefs = new Beliefs();
        final Course course = new Course();
        /** What was still to come of a line when something unforeseen happened. */
        List<Search.Step> left = List.of();
        String expected;
        int loops, turn = -1, snapped = -1, answers, searches, sims, followed, misfires;
        long nanos, spentThisTurn, seed = 1;
        boolean learned, mulled;
    }

    private static final boolean LOG = Boolean.getBoolean("pilot.log");
    /** What the checks of its own shortcuts have found so far (-Dpilot.audit=true). */
    public static String audit() {
        return Search.audit();
    }

    /** Loops its searches have found, for the puzzles. */
    public int loops() {
        return mind.loops;
    }

    private static final long serialVersionUID = 1;

    transient Mind mind;
    private final int skill;

    public NativePilot(String name, RangeOfInfluence range, int skill) {
        super(name, range);
        this.skill = Integer.getInteger("pilot.skill", skill);
        this.mind = new Mind();
    }

    public NativePilot(NativePilot other) {
        super(other);
        this.skill = other.skill;
        this.mind = other.mind;
    }

    private void readObject(java.io.ObjectInputStream in) throws java.io.IOException, ClassNotFoundException {
        in.defaultReadObject();
        mind = new Mind();
    }

    private static final String SNAPS = System.getProperty("pilot.snaps", "");

    /** With -Dpilot.snaps=folder: the whole game is kept at each of its own main phases, to be thought about again later (arena.Again). */
    private void snap(Game game) {
        if (SNAPS.isEmpty() || mind.snapped == game.getTurnNum()) {
            return;
        }
        mind.snapped = game.getTurnNum();
        java.nio.file.Path file = java.nio.file.Path.of(SNAPS, String.format("%s-T%02d.snap", getName(), game.getTurnNum()));
        Game copy = game.createSimulationForAI();
        try (java.io.ObjectOutputStream out = new java.io.ObjectOutputStream(new java.util.zip.GZIPOutputStream(new java.io.BufferedOutputStream(java.nio.file.Files.newOutputStream(file))))) {
            out.writeObject(copy);
            out.writeObject(playerId);
            out.writeLong(mind.seed);
            out.writeObject(new HashSet<>(mind.top));
        } catch (java.io.IOException | RuntimeException e) {
            log(game, "could not be kept: " + e);
        }
    }

    /** Thinks about a kept game again, as it did then. */
    public static String again(java.nio.file.Path file) throws Exception {
        return again(file, 0);
    }

    /**
     * Would it have decided the same if the cards it cannot see had been elsewhere, and does thinking leave the game and its random numbers alone?
     * "same" if so.
     */
    public static String blind(java.nio.file.Path file, int others) throws Exception {
        String first = again(file, 0);
        for (int i = 1; i <= others; i++) {
            String other = again(file, i);
            if (!other.equals(first)) {
                return "differs: " + first + " | " + other;
            }
        }
        return first.startsWith("touched") ? first : "same";
    }

    private static String again(java.nio.file.Path file, int swap) throws Exception {
        try (java.io.ObjectInputStream in = new java.io.ObjectInputStream(new java.util.zip.GZIPInputStream(new java.io.BufferedInputStream(java.nio.file.Files.newInputStream(file)))) {
            @Override
            protected java.io.ObjectStreamClass readClassDescriptor() throws java.io.IOException, ClassNotFoundException {
                java.io.ObjectStreamClass kept = super.readClassDescriptor();       // a game kept by an older build may be read by a newer one
                java.io.ObjectStreamClass now = java.io.ObjectStreamClass.lookup(Class.forName(kept.getName(), false, NativePilot.class.getClassLoader()));
                return now == null ? kept : now.getFields().length == kept.getFields().length ? now : kept;
            }
        }) {
            Game game = (Game) in.readObject();
            UUID id = (UUID) in.readObject();
            NativePilot p = (NativePilot) game.getPlayer(id);
            p.mind.seed = in.readLong();
            p.mind.top.addAll((Set<UUID>) in.readObject());
            p.learn(game);
            if (swap > 0) {
                String real = World.print(game);
                World.swap(game, id, p.mind.top, 1000 + swap);
                if (real.equals(World.print(game))) {
                    return "nothing was swapped";
                }
            }
            String before = World.print(game);
            mage.util.RandomUtil.setSeed(77);
            int next = mage.util.RandomUtil.nextInt();
            mage.util.RandomUtil.setSeed(77);
            Search s = p.think(game, false, 150L * Integer.getInteger("pilot.skill", p.skill));
            String after = World.print(game);
            if (!before.equals(after)) {
                List<String> was = List.of(before.split("\n")), is = List.of(after.split("\n"));
                return "touched the game: " + was.stream().filter(x -> !is.contains(x)).toList() + " is now " + is.stream().filter(x -> !was.contains(x)).toList();
            }
            if (mage.util.RandomUtil.nextInt() != next) {
                return "touched the random numbers of the game";
            }
            String audit = Boolean.getBoolean("pilot.audit") ? " audit " + Search.audit() : "";
            return audit + String.format("%.1f -> %.1f (then %.0f), %d tried: %s", s.root.value, s.best.value, s.best.later, s.tried, s.line().stream().map(Search.Step::show).toList());
        }
    }

    @Override
    public NativePilot copy() {
        return new NativePilot(this);
    }

    @Override
    Judge judge() {
        return mind.judge;
    }

    @Override
    Set<UUID> topKnown() {
        return mind.top;
    }

    private void learn(Game game) {
        if (!mind.learned) {
            mind.plan.learn(this, game);
            mind.learned = true;
            Beliefs.ready();
            if (LOG && Boolean.getBoolean("pilot.trace")) {
                game.getCards().stream().filter(c -> c.isOwnedBy(playerId)).map(c -> Links.show(Profile.of(c, game))).distinct().sorted().forEach(s -> log(game, s));
                game.getCards().stream().filter(c -> c.isOwnedBy(playerId) && Profile.of(c, game).raises != null)
                        .forEach(c -> log(game, c.getName() + " brings back " + List.of(Profile.of(c, game).raises) + " up to " + Profile.of(c, game).raisesTo));
            }
            log(game, "routes " + mind.plan.routes.size() + String.format(", creatures count %.2f", mind.plan.body));
        }
    }

    /** Its cards are not what they were. */
    protected void relearn() {
        mind.learned = false;
    }

    private void log(Game game, String s) {
        if (LOG) {
            String line = "[" + getName() + " T" + game.getTurnNum() + " " + game.getTurnStepType() + "] " + s;
            String file = System.getProperty("pilot.logfile", "");
            if (file.isEmpty()) {
                System.out.println(line);
            } else {
                try {
                    java.nio.file.Files.writeString(java.nio.file.Path.of(file), line + "\n", java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
                } catch (java.io.IOException e) {
                    System.out.println(line);
                }
            }
        }
    }

    /**
     * A hand is kept for the mana it can really make in the first turns: lands, and what a first land can already pay for. The first
     * mulligan of a multiplayer game is free, so the first seven have to be better than merely playable.
     */
    @Override
    public boolean chooseMulligan(Game game) {
        learn(game);
        int lands = 0, n = getHand().size();
        double fast = 0, early = 0, can = 0;
        int[] gives = mind.plan.gives(this, game, null);
        for (Card c : getHand().getCards(game)) {
            Profile f = Profile.of(c, game);
            if (f.land) {
                lands++;
                continue;
            }
            early += f.cost <= 3 || f.free ? 1 : 0;
            boolean paid = f.cost <= 3;
            for (int i = 0; i < 5; i++) {
                paid &= f.asks[i] <= gives[i];
            }
            can += paid ? 1 : 0;
            boolean needs = f.text.contains("discard") || f.text.contains("legendary") || f.text.contains("metalcraft") || f.text.contains("imprint");
            fast += f.text.contains("discard your hand") ? 0
                    : f.mana > 0 && f.cost <= 1 ? needs ? 0.5 : f.creature ? 0.8 : 1
                    : f.mana > 0 && f.cost == 2 ? 0.4 : f.once > 0 && f.cost <= 1 ? 0.3 : 0;
        }
        boolean free = n == 7 && !mind.mulled;
        double mana = lands + Math.min(fast, 2);
        boolean again = n > 4 && (lands == 0 && mana < 2 || lands > 5 || lands == 5 && early == 0 || n >= 6 && can == 0 || mana < (free ? 2.4 : n >= 6 ? 1.9 : 1.3));
        log(game, (again ? "not kept: " : "kept: ") + getHand().getCards(game).stream().map(Card::getName).toList() + String.format(" mana %.1f, %.0f to cast", mana, can));
        mind.mulled = true;
        return again;
    }

    @Override
    public boolean priority(Game game) {
        attentive();
        game.resumeTimer(getTurnControlledBy());
        try {
            return play(game);
        } finally {
            game.pauseTimer(getTurnControlledBy());
        }
    }

    private boolean play(Game game) {
        game.getState().setPriorityPlayerId(playerId);
        game.firePriorityEvent(playerId);
        learn(game);
        mind.beliefs.look(game, playerId);
        if (game.getTurnNum() != mind.turn) {
            mind.turn = game.getTurnNum();
            mind.line.clear();
            mind.failed.clear();
            mind.spentThisTurn = 0;
            mind.opened = Double.NaN;
            mind.gain = 0;
            mind.left = List.of();
            mind.answers = 0;
            mind.idle = 0;
            mind.gain = 0;
            if (game.isActivePlayer(playerId)) {
                log(game, mind.plan.review(this, game, mind.judge.manaNow(this, game)));
                if (LOG) {
                    Race r = Race.of(this, game, null, mind.plan);
                    log(game, r.show() + " " + r.goals());
                }
            }
            if (LOG && game.isActivePlayer(playerId)) {
                log(game, "life " + getLife() + ", mana " + mind.judge.manaNow(this, game) + "; hand " + getHand().getCards(game).stream().map(Card::getName).toList()
                        + "; board " + game.getBattlefield().getAllActivePermanents(playerId).stream().map(x -> x.getName() + (x.isTapped() ? "(T)" : "")).toList()
                        + "; others " + game.getOpponents(playerId).stream().map(o -> game.getPlayer(o).getName() + " " + game.getPlayer(o).getLife()).toList());
            }
        }
        boolean mine = game.isActivePlayer(playerId), still = game.getStack().isEmpty();
        if (mine && still && game.isMainPhase()) {
            return main(game);
        }
        if (!still && !game.getStack().getFirst().isControlledBy(playerId)) {
            return answer(game);
        }
        if (!mine && still && game.getTurnStepType() == PhaseStep.END_TURN && nextIsMe(game)) {
            return search(game, true, 300L * skill / 4, 0.5);
        }
        pass(game);
        return false;
    }

    private boolean nextIsMe(Game game) {
        UUID id = game.getActivePlayerId();
        for (int i = 0; i < 8; i++) {
            List<UUID> order = List.copyOf(game.getState().getPlayerList());
            id = order.get((order.indexOf(id) + 1) % order.size());
            Player p = game.getPlayer(id);
            if (p != null && p.isInGame()) {
                return id.equals(playerId);
            }
        }
        return false;
    }

    private boolean main(Game game) {
        if (!mind.line.isEmpty()) {
            String now = Search.look(game, playerId, null, null);
            if (now.equals(mind.expected) || Search.Step.ANY.equals(mind.expected)) {
                mind.followed++;
                return step(game);
            }
            if (mind.expected != null) {
                int i = 0;
                while (i < now.length() && i < mind.expected.length() && now.charAt(i) == mind.expected.charAt(i)) {
                    i++;
                }
                log(game, "not as expected: " + cut(mind.expected, i) + " but " + cut(now, i));
            }
            mind.left = List.copyOf(mind.line);
            mind.line.clear();
        }
        return search(game, false, 150L * skill, 0);
    }

    private static String cut(String s, int i) {
        return s.substring(Math.max(0, i - 40), Math.min(s.length(), i + 40));
    }

    private boolean answer(Game game) {
        StackObject top = game.getStack().getFirst();
        if (top == null) {
            pass(game);
            return false;
        }
        return search(game, true, 100L * skill, 2);
    }

    private Search think(Game game, boolean react, long millis) {
        mind.beliefs.look(game, playerId);
        Search s = new Search(game, playerId, react, mind.judge, mind.seed += 7919, millis, mind.failed, mind.beliefs);
        if (react) {
            s.baseline();
        }
        if (!react) {
            s.first.addAll(mind.course.due(this, game));
            if (!mind.left.isEmpty()) {
                s.first.add(mind.left);
            }
        }
        s.run(100000);
        mind.plan.found |= s.best.value >= Judge.WIN;
        if (!react) {
            s.ahead(5, 60, millis * 3 / 2);
        }
        return s;
    }

    /** Looks for something better than passing. */
    private boolean search(Game game, boolean react, long millis, double margin) {
        if (react && getPlayable(game, true).stream().allMatch(a -> a.isManaAbility())) {
            pass(game);
            return false;
        }
        if (mind.spentThisTurn > skill * (react || mind.gain < 5 ? 4000000000L : mind.gain < 100 ? 15000000000L : 40000000000L)) {       // a turn that gets somewhere may take longer
            millis /= 8;
        }
        if (!react) {
            snap(game);
        }
        long from = Search.now(), clock = System.nanoTime();
        int before = Search.sims;
        Search s;
        try {
            s = think(game, react, millis);
        } catch (RuntimeException | StackOverflowError e) {
            log(game, "search failed: " + e);
            if (LOG) {
                e.printStackTrace(System.out);
            }
            mind.misfires++;
            pass(game);
            return false;
        }
        long took = Search.now() - from;
        mind.searches++;
        mind.loops += s.loops;
        mind.sims += Search.sims - before;
        mind.nanos += System.nanoTime() - clock;       // by the clock, whatever the thinking is counted in
        mind.spentThisTurn += took;
        mind.line.clear();
        List<Search.Step> line = react ? s.line() : s.sooner();
        // each further answer in one turn has to be worth more: small gains for ever make the game a draw
        if (react && s.best.value < s.root.value + margin + Math.max(0, mind.answers - 8) * 4) {
            line = List.of();
        } else if (react) {
            mind.answers++;
        }
        if (!react) {
            double step = s.best.value - s.root.value;
            mind.opened = Double.isNaN(mind.opened) ? s.root.value : mind.opened;
            mind.gain = Math.max(step, s.best.value - mind.opened);        // by the whole turn so far, not by its last step alone
            // nothing gained by it again and again: enough of that
            if (!line.isEmpty() && step < 1 && ++mind.idle > 5) {
                line = List.of();
            }
        }
        if (!react || !line.isEmpty()) {
            log(game, String.format("%d tried in %d ms, %.1f -> %.1f (then %.0f%s): %s", s.tried, took / 1000000, s.root.value, s.best.value, s.best.later, s.chance < 1 ? String.format("; a win gets through at %.0f%%", s.chance * 100) : "",
                    line.stream().limit(12).map(Search.Step::show).toList()));
        }
        mind.line.addAll(line);
        mind.left = List.of();
        if (!react && !s.best.next.isEmpty()) {
            mind.course.keep(game.getTurnNum(), s.best.next);
            if (LOG) {
                log(game, "next turn: " + mind.course.show());
            }
        }
        return step(game);
    }

    /** The next step of the line, in the real game. */
    private boolean step(Game game) {
        Search.Step s = mind.line.poll();
        if (s == null) {
            tape = null;
            pass(game);
            return false;
        }
        tape = new Tape(s.script);
        mind.expected = s.news ? null : s.after;
        floating = s.afloat || s.ability != null && s.ability.isManaAbility();
        try {
            return carry(s, game);
        } finally {
            floating = false;
        }
    }

    private boolean carry(Search.Step s, Game game) {
        if (s.afloat) {
            if (!Search.afloat(this, game, s.lands)) {
                mind.failed.add(s.what);
                mind.line.clear();
            }
            return true;
        }
        if (s.ability == null) {
            pass(game);
            return false;
        }
        if (!activateAbility((ActivatedAbility) s.ability.copy(), game)) {
            mind.misfires++;
            mind.failed.add(s.what);
            mind.line.clear();
            log(game, "could not: " + s.what);
        }
        return true;
    }

    @Override
    public String told() {
        return String.format(java.util.Locale.ROOT, "{\"searches\":%d,\"sims\":%d,\"ms\":%d,\"followed\":%d,\"misfires\":%d,\"routes\":%d,\"kept\":%d,\"dropped\":%d,\"broken\":%d}",
                mind.searches, mind.sims, mind.nanos / 1000000, mind.followed, mind.misfires, mind.plan.routes.size(), mind.course.kept, mind.course.dropped, Search.broken);
    }
}
