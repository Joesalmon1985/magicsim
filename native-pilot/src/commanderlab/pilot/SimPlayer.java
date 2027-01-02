package commanderlab.pilot;

import mage.abilities.Ability;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.match.MatchPlayer;
import mage.players.Player;
import mage.target.Target;
import mage.target.common.TargetCardInLibrary;

import java.util.UUID;

/** A player of an imagined game. The one whose thoughts it is stops the game whenever there is something to decide; the others pass. */
final class SimPlayer extends Seat {

    World world;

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
    }

    @Override
    public SimPlayer copy() {
        return new SimPlayer(this);
    }

    @Override
    Judge judge() {
        return world.judge;
    }

    void enter(World w) {
        world = w;
        tape = getId().equals(w.me) ? w.tape : null;
    }

    @Override
    void took(UUID id, Target target, Ability source, Game game) {
        if (target instanceof TargetCardInLibrary && game.getState().getZone(id) == Zone.LIBRARY) {
            world.hidden.remove(id);
        }
    }

    @Override
    public boolean priority(Game game) {
        if (++world.asked > 600) {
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
