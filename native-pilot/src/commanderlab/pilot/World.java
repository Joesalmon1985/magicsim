package commanderlab.pilot;

import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.GameImpl;
import mage.game.LazyCardMap;
import mage.game.permanent.Permanent;
import mage.players.Player;
import mage.util.IdUtil;
import mage.util.RandomUtil;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Random;
import java.util.Set;
import java.util.UUID;
import java.util.function.Supplier;

/** What belongs to one imagined game: whose thoughts it is, how far it runs, and which of its cards nobody at the table could name. */
final class World {

    final UUID me;
    /** The turn that is thought about; once it is over the game stops. */
    int turn;
    /** Let everything pass until its own next main phase, whichever turn that is. */
    boolean onward;
    /** Think about answers only: stop as soon as the stack is empty. */
    final boolean react;
    final Judge judge;
    final Set<UUID> hidden;
    Tape tape;
    int asked, questions;
    boolean stuck;
    /** The others play their turns and answer, instead of letting everything pass; and how often they have answered something. */
    boolean active;
    int foiled, acts, actsTurn;

    World(UUID me, int turn, boolean react, Judge judge, Set<UUID> hidden) {
        this.me = me;
        this.turn = turn;
        this.react = react;
        this.judge = judge;
        this.hidden = hidden;
    }

    World fork(Tape tape) {
        World w = new World(me, turn, react, judge, new HashSet<>(hidden));
        w.tape = tape;
        w.onward = onward;
        w.active = active;
        w.foiled = foiled;
        return w;
    }

    /** May this player's cards that came from the unknown be counted on? Once the library is gone they are all seen. */
    boolean unknown(UUID card) {
        return hidden.contains(card);
    }

    /** Runs something in an imagined game: neither its random numbers nor its object ids come from the real one. */
    static <T> T aside(long seed, Supplier<T> what) {
        Random before = RandomUtil.simulate(new Random(seed));
        Object ids = IdUtil.begin(seed | 1, "sim");
        try {
            return what.get();
        } finally {
            IdUtil.restore(ids);
            RandomUtil.simulate(before);
        }
    }

    /**
     * A copy of the real game as this player may know it: the other players' hands and libraries mixed, its own library shuffled
     * (but for a top card it may look at), and every one of those cards marked as unknown. What the others hide is not what they really hold but a guess;
     * another number of the table gives another guess, up to a hundred with the own cards where they were.
     */
    static Game imagine(Game real, UUID me, boolean react, Judge judge, long seed, Beliefs beliefs, int table) {
        return aside(seed, () -> {
            Game g = copy(real);
            Set<UUID> hidden = new HashSet<>();
            World w = new World(me, real.getTurnNum(), react, judge, hidden);
            for (Player old : new ArrayList<>(g.getState().getPlayers().values())) {
                if (!old.hasLost() && !old.hasLeft()) {
                    g.getState().getPlayers().put(old.getId(), new SimPlayer(old, w));
                }
            }
            mix(g, me, real.getPlayer(me) instanceof Seat s && s.topKnown() != null ? s.topKnown() : Set.of(), hidden, beliefs, seed, table);
            return g;
        });
    }

    /** From this number on a guessed table also has the own library in another order. */
    static final int OTHER = 100;

    /** Every card whose place this player cannot know gets a new one. Where it was before makes no difference to where it goes. */
    private static void mix(Game g, UUID me, Set<UUID> put, Set<UUID> hidden, Beliefs beliefs, long seed, int table) {
        for (Player p : g.getState().getPlayers().values()) {
            if (p.hasLost() || p.hasLeft()) {
                continue;
            }
            boolean own = p.getId().equals(me);
            List<Card> pool = new ArrayList<>();
            for (UUID id : p.getLibrary().getCardList()) {
                pool.add(((GameImpl) g).lookAtCard(id));        // only moved about, never changed
            }
            List<Card> top = new ArrayList<>();
            while (own && !pool.isEmpty() && (put.contains(pool.get(0).getId()) || top.isEmpty() && (p.isTopCardRevealed() || seesTop(p, g)))) {
                top.add(pool.remove(0));
            }
            int hand = p.getHand().size();
            Set<UUID> seen = new HashSet<>();
            if (!own) {
                g.getState().getRevealed().values().forEach(cards -> seen.addAll(cards));
                for (Card c : p.getHand().getCards(g)) {
                    if (!seen.contains(c.getId())) {
                        pool.add(c);
                    }
                }
            }
            Random random = new Random(seed * 31 + p.getName().hashCode() + (own ? table < OTHER ? 0 : 104729L * table : 7919L * table));
            if (!own && beliefs != null) {
                List<Card> known = new ArrayList<>(pool);
                known.removeIf(c -> !beliefs.met.contains(c.getId()));
                // ids of their own: what is made later in this imagined game must never get the id of a guessed card
                Object ids = IdUtil.begin(seed * 31 + table, "guess " + p.getName());
                List<Card> guess;
                try {
                    guess = beliefs.guess(p, pool.size() - known.size(), g, me, random);
                } finally {
                    IdUtil.restore(ids);
                }
                if (guess.size() == pool.size() - known.size()) {
                    pool.stream().filter(c -> !known.contains(c)).forEach(c -> Beliefs.drop(c, g));
                    g.loadCards(new java.util.LinkedHashSet<>(guess), p.getId());
                    pool = known;
                    pool.addAll(guess);
                }
            }
            pool.sort(Comparator.comparing(Card::getName).thenComparing(Card::getId));
            Collections.shuffle(pool, random);
            if (!own) {
                List<UUID> kept = new ArrayList<>(p.getHand());
                p.getHand().clear();
                for (UUID id : kept) {
                    if (seen.contains(id)) {
                        p.getHand().add(id);
                    }
                }
                while (p.getHand().size() < hand && !pool.isEmpty()) {
                    Card c = pool.remove(pool.size() - 1);
                    g.getState().setZone(c.getId(), Zone.HAND);
                    p.getHand().add(c);
                    hidden.add(c.getId());
                }
            }
            p.getLibrary().clear();
            for (Card c : top) {
                p.getLibrary().putOnBottom(c, g);
            }
            for (Card c : pool) {
                g.getState().setZone(c.getId(), Zone.LIBRARY);
                p.getLibrary().putOnBottom(c, g);
                hidden.add(c.getId());
            }
        }
    }

    /** For tests: another game that this player could not tell from this one. */
    static void swap(Game real, UUID me, Set<UUID> put, long seed) {
        aside(seed, () -> {
            mix(real, me, put, new HashSet<>(), null, seed, 0);
            return null;
        });
    }

    /** For tests: everything about a game that thinking about it must leave alone. */
    static String print(Game g) {
        StringBuilder b = new StringBuilder(g.getTurnNum() + " " + g.getTurnStepType() + " " + g.getStack().size());
        for (Player p : g.getState().getPlayers().values()) {
            b.append("\n").append(p.getName()).append(' ').append(p.getLife()).append(' ').append(p.getManaPool().getMana()).append(' ').append(p.hasLost())
                    .append(new ArrayList<>(p.getHand())).append(p.getLibrary().getCardList()).append(new ArrayList<>(p.getGraveyard()));
        }
        for (Permanent x : g.getBattlefield().getAllPermanents()) {
            b.append("\n").append(x.getId()).append(x.getName()).append(x.isTapped()).append(x.getDamage()).append(x.getControllerId()).append(x.getCounters(g));
        }
        return b.toString();
    }

    /** A copy whose cards are copied when they are first read. The game it comes from must not change while the copy is in use. */
    static Game copy(Game game) {
        return LazyCardMap.copyLazily(game::createSimulationForAI);
    }

    private static boolean seesTop(Player p, Game g) {
        for (Permanent x : g.getBattlefield().getAllActivePermanents(p.getId())) {
            if (Profile.of(x, g).text.contains("look at the top card of your library any time")) {
                return true;
            }
        }
        return false;
    }
}
