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
     * (but for a top card it may look at), and every one of those cards marked as unknown.
     */
    static Game imagine(Game real, UUID me, boolean react, Judge judge, long seed) {
        return aside(seed, () -> {
            Game g = copy(real);
            Set<UUID> hidden = new HashSet<>();
            World w = new World(me, real.getTurnNum(), react, judge, hidden);
            for (Player old : new ArrayList<>(g.getState().getPlayers().values())) {
                if (old.hasLost() || old.hasLeft()) {
                    continue;
                }
                SimPlayer p = new SimPlayer(old, w);
                g.getState().getPlayers().put(old.getId(), p);
                boolean own = p.getId().equals(me);
                List<Card> pool = new ArrayList<>();
                for (UUID id : p.getLibrary().getCardList()) {
                    pool.add(((GameImpl) g).lookAtCard(id));        // only moved about, never changed
                }
                List<Card> top = new ArrayList<>();
                Set<UUID> put = real.getPlayer(me) instanceof Seat s && s.topKnown() != null ? s.topKnown() : Set.of();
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
                Collections.shuffle(pool, RandomUtil.getRandom());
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
            return g;
        });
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
