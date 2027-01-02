package commanderlab.pilot;

import mage.MageObject;
import mage.abilities.Ability;
import mage.abilities.ActivatedAbility;
import mage.abilities.PlayLandAbility;
import mage.cards.Card;
import mage.cards.Cards;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.match.MatchPlayer;
import mage.game.stack.StackObject;
import mage.players.Player;
import mage.target.Target;
import mage.target.common.TargetCardInLibrary;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** A player of an imagined game. The one whose thoughts it is stops the game whenever there is something to decide; the others pass, or
 * at a table where they act play their turns and answer in the plainest way: enough to tell a line that stands up to them from one that does not. */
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
    public void lookAtCards(Ability source, String name, Cards cards, Game game) {
        if (getId().equals(world.me)) {
            chosen.addAll(cards);
        }
        super.lookAtCards(source, name, cards, game);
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
        attentive();
        if (++world.asked > 2500) {
            world.stuck = true;
            game.pause();
            return false;
        }
        Player self = game.getPlayer(world.me);
        if (self == null || self.hasLost() || self.hasLeft()) {
            game.pause();       // what the others do after that is no matter
            return false;
        }
        boolean mine = getId().equals(world.me), still = game.getStack().isEmpty();
        if (world.onward) {
            if (mine && still && game.isMainPhase() && game.isActivePlayer(getId()) && game.getTurnNum() != world.turn) {
                game.pause();
                return false;
            }
            return acts(game);
        }
        if (game.getTurnNum() != world.turn || still && (world.react || mine && game.isMainPhase() && game.isActivePlayer(getId()))) {
            game.pause();
            return false;
        }
        return acts(game);
    }

    /** True if it did something. */
    private boolean acts(Game game) {
        ActivatedAbility a = world.active ? game.getStack().isEmpty() ? develop(game) : reply(game) : null;
        if (a != null && activateAbility((ActivatedAbility) a.copy(), game)) {
            return true;
        }
        pass(game);
        return false;
    }

    /** Something to stop what is on the stack: another player's spell that matters, or what would stop an own one. */
    private ActivatedAbility reply(Game game) {
        StackObject top = game.getStack().getFirst();
        boolean mine = getId().equals(world.me);
        if (top == null || top.isControlledBy(getId()) || mine != (game.getStack().size() > 1) || !mine && !top.isControlledBy(world.me)) {
            return null;
        }
        MageObject what = game.getObject(top.getSourceId());
        Profile f = Profile.of(what == null ? top : what, game);
        if (mine ? !f.counters : !(f.wins || f.entersToWin || f.engine && f.play >= 6 || f.tutors || f.sweeps || f.cost >= 5 || f.digs || judge().plan.uses(f.name))) {
            return null;
        }
        boolean any = false;
        for (Card c : getHand().getCards(game)) {
            any |= Profile.of(c, game).counters;
        }
        if (!any) {
            return null;
        }
        for (ActivatedAbility a : getPlayable(game, true)) {
            MageObject o = game.getObject(a.getSourceId());
            if (o != null && Profile.of(o, game).counters && game.getState().getZone(a.getSourceId()) == Zone.HAND) {
                world.foiled += mine ? 0 : 1;
                return a;
            }
        }
        return null;
    }

    /** A land, what makes mana, then the best it can pay for; a few things a turn. */
    private ActivatedAbility develop(Game game) {
        if (!game.isActivePlayer(getId()) || !game.isMainPhase() || getId().equals(world.me)) {
            return null;
        }
        if (world.actsTurn != game.getTurnNum()) {
            world.actsTurn = game.getTurnNum();
            world.acts = 0;
        }
        if (++world.acts > 4) {
            return null;
        }
        ActivatedAbility best = null;
        double most = 2;
        for (ActivatedAbility a : getPlayable(game, true)) {
            MageObject o = game.getObject(a.getSourceId());
            if (o == null || a.isManaAbility() || game.getState().getZone(a.getSourceId()) == Zone.BATTLEFIELD || a.getManaCostsToPay().containsX()) {
                continue;
            }
            Profile f = Profile.of(o, game);
            double v = a instanceof PlayLandAbility ? 40 : f.mana > 0 && f.cost <= 3 ? 20 - f.cost : f.permanent ? f.play : f.removes && !f.instant || f.sweeps ? 5 : f.draws || f.tutors ? 4 : 0;
            if (v > most) {
                most = v;
                best = a;
            }
        }
        return best;
    }
}
