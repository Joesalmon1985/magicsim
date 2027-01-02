package commanderlab.arena;

import mage.abilities.Ability;
import mage.constants.Outcome;
import mage.constants.RangeOfInfluence;
import mage.game.Game;
import mage.player.ai.ComputerPlayer;

import java.util.UUID;

/** Sits there and does nothing: to see how fast a pilot wins when nobody hinders it. */
public final class Idle extends ComputerPlayer {

    public Idle(String name, RangeOfInfluence range, int skill) {
        super(name, range);
    }

    private Idle(Idle other) {
        super(other);
    }

    @Override
    public Idle copy() {
        return new Idle(this);
    }

    @Override
    public boolean chooseMulligan(Game game) {
        return false;
    }

    @Override
    public boolean chooseUse(Outcome outcome, String message, Ability source, Game game) {
        return false;
    }

    @Override
    public boolean priority(Game game) {
        pass(game);
        return false;
    }

    @Override
    public void selectAttackers(Game game, UUID attackingPlayerId) {
    }

    @Override
    public void selectBlockers(Ability source, Game game, UUID defendingPlayerId) {
    }
}
