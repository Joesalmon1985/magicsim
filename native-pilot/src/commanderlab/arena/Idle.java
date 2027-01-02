package commanderlab.arena;

import mage.abilities.Ability;
import mage.abilities.ActivatedAbility;
import mage.constants.Outcome;
import mage.constants.RangeOfInfluence;
import mage.constants.Zone;
import mage.game.Game;
import mage.player.ai.ComputerPlayer;

import java.util.UUID;

/**
 * Sits there and does nothing: to see how fast a pilot wins when nobody hinders it. What a set position has put on its table it uses one at a time in
 * answer to whatever others do: harmless, but it asks the others again.
 */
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
        if (!game.getStack().isEmpty() && !game.getStack().getFirst().isControlledBy(getId())) {
            for (ActivatedAbility a : getPlayable(game, true)) {
                if (!a.isManaAbility() && game.getState().getZone(a.getSourceId()) == Zone.BATTLEFIELD && activateAbility((ActivatedAbility) a.copy(), game)) {
                    return true;
                }
            }
        }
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
