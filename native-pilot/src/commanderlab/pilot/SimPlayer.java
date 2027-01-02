package commanderlab.pilot;

import mage.abilities.Ability;
import mage.cards.Cards;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.match.MatchPlayer;
import mage.players.Player;
import mage.target.Target;
import mage.target.common.TargetCardInLibrary;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** A player of an imagined game. The one whose thoughts it is stops the game whenever there is something to decide; the others pass. */
final class SimPlayer extends Seat {

    World world;
    /** What it has looked for in its library: still known once it lies on top after the shuffle. */
    private final Set<UUID> chosen = new HashSet<>();

    SimPlayer(Player real, World world) {
        super(real.getId());
        this.world = world;
        this.userData = real.getUserData();
        super.restore(real);
        if (real.getMatchPlayer() != null) {
            this.matchPlayer = new MatchPlayer(real.getMatchPlayer(), this);
        }
    }

    SimPlayer(SimPlayer other) {
        super(other);
        this.world = other.world;
        this.chosen.addAll(other.chosen);
    }

    @Override
    public SimPlayer copy() {
        return new SimPlayer(this);
    }

    @Override
    Judge judge() {
        return world.judge;
    }

    @Override
    void question() {
        if (++world.questions > 4000) {
            throw new IllegalStateException("questions without end");
        }
    }

    void enter(World w) {
        world = w;
        tape = getId().equals(w.me) ? w.tape : null;
    }

    @Override
    void took(UUID id, Target target, Ability source, Game game) {
        if (target instanceof TargetCardInLibrary && game.getState().getZone(id) == Zone.LIBRARY) {
            world.hidden.remove(id);
            chosen.add(id);
        }
    }

    @Override
    public void shuffleLibrary(Ability source, Game game) {
        world.hidden.addAll(getLibrary().getCardList());
        super.shuffleLibrary(source, game);
    }

    @Override
    public boolean putCardsOnTopOfLibrary(Cards cards, Game game, Ability source, boolean anyOrder) {
        boolean known = world.me.equals(getId()) && cards.stream().anyMatch(chosen::contains);
        boolean res = super.putCardsOnTopOfLibrary(cards, game, source, anyOrder);
        if (known) {
            cards.stream().filter(chosen::contains).forEach(world.hidden::remove);
        }
        return res;
    }

    @Override
    public boolean priority(Game game) {
        if (++world.asked > 2500) {
            world.stuck = true;
            game.pause();
            return false;
        }
        boolean mine = getId().equals(world.me), still = game.getStack().isEmpty();
        if (world.onward) {
            if (mine && still && game.isMainPhase() && game.isActivePlayer(getId()) && game.getTurnNum() != world.turn) {
                game.pause();
                return false;
            }
            pass(game);
            return false;
        }
        if (game.getTurnNum() != world.turn || still && (world.react || mine && game.isMainPhase() && game.isActivePlayer(getId()))) {
            game.pause();
            return false;
        }
        pass(game);
        return false;
    }
}
