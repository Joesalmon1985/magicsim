package commanderlab.arena;

import mage.constants.RangeOfInfluence;
import mage.game.Game;
import mage.player.ai.ComputerPlayer7;

/** XMage's own strongest player as it is, with a note of how long it has thought. */
public final class Mad extends ComputerPlayer7 implements Arena.Told {

    private long nanos, asked;

    public Mad(String name, RangeOfInfluence range, int skill) {
        super(name, range, skill);
    }

    private Mad(Mad other) {
        super(other);
        nanos = other.nanos;
        asked = other.asked;
    }

    @Override
    public Mad copy() {
        return new Mad(this);
    }

    @Override
    public boolean priority(Game game) {
        long from = System.nanoTime();
        try {
            return super.priority(game);
        } finally {
            nanos += System.nanoTime() - from;
            asked++;
        }
    }

    @Override
    public String told() {
        return "{\"ms\":" + nanos / 1000000 + ",\"searches\":" + asked + "}";
    }
}
