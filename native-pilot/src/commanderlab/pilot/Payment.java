package commanderlab.pilot;

import mage.MageObject;
import mage.Mana;
import mage.abilities.costs.Cost;
import mage.abilities.costs.common.SacrificeSourceCost;
import mage.abilities.costs.mana.ManaCost;
import mage.abilities.costs.mana.ManaCosts;
import mage.abilities.mana.ActivatedManaAbilityImpl;
import mage.cards.Card;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.players.Player;

import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** Which of its sources a player should tap next for a cost: the one that is missed least by what it may still want to cast. */
final class Payment {

    private static final String COLOURS = "WUBRG";

    private Payment() {
    }

    private static int colours(Mana m) {
        if (m.getAny() > 0) {
            return 31;
        }
        return (m.getWhite() > 0 ? 1 : 0) | (m.getBlue() > 0 ? 2 : 0) | (m.getBlack() > 0 ? 4 : 0) | (m.getRed() > 0 ? 8 : 0) | (m.getGreen() > 0 ? 16 : 0);
    }

    /** How much each colour is still wanted: by the cards in hand that could be cast with what is left, and by its commanders. */
    private static double[] wanted(Seat me, Game game, int left) {
        double[] want = new double[5];
        Set<String> keys = new HashSet<>();
        me.judge().plan.look(me, game, null, keys);
        for (Card c : me.getHand().getCards(game)) {
            add(want, c, c.getManaValue() <= left ? keys.contains(c.getName()) ? 9 : 3 : 1);
        }
        for (UUID id : me.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null && game.getState().getZone(id) == Zone.COMMAND) {
                add(want, c, c.getManaValue() <= left ? 2 : 0.7);
            }
        }
        return want;
    }

    private static void add(double[] want, Card c, double k) {
        for (String s : c.getManaCostSymbols()) {
            for (int i = 0; i < 5; i++) {
                want[i] += s.indexOf(COLOURS.charAt(i)) >= 0 ? k : 0;
            }
        }
    }

    static MageObject source(Seat me, ManaCost unpaid, List<MageObject> producers, Game game) {
        if (producers.size() < 2) {
            return null;
        }
        ManaCost cost = unpaid instanceof ManaCosts<?> all && !all.isEmpty() ? (ManaCost) all.get(all.size() - 1) : unpaid;
        int due = Math.max(1, unpaid.getMana().count());
        int n = producers.size(), left = 0;
        int[] can = new int[n], most = new int[n];
        double[] pain = new double[n];
        boolean[] pays = new boolean[n];
        int[] supply = new int[5];
        for (int i = 0; i < n; i++) {
            MageObject o = producers.get(i);
            pain[i] = 99;
            for (ActivatedManaAbilityImpl a : o.getAbilities().getAvailableActivatedManaAbilities(Zone.BATTLEFIELD, me.getId(), game)) {
                double hurts = 0;
                for (Cost c : a.getCosts()) {
                    hurts += c instanceof SacrificeSourceCost ? 6 : 0;
                }
                String rule = a.getRule().toLowerCase(java.util.Locale.ROOT);
                hurts += rule.contains("damage to you") || rule.contains("life") ? 0.8 : 0;
                for (Mana m : a.getNetMana(game)) {
                    can[i] |= colours(m);
                    most[i] = Math.max(most[i], m.count());
                    if (cost.testPay(m)) {
                        pays[i] = true;
                        pain[i] = Math.min(pain[i], hurts);
                    }
                }
            }
            left += most[i];
            for (int c = 0; c < 5; c++) {
                supply[c] += (can[i] >> c & 1) * Math.max(1, most[i]);
            }
        }
        double[] want = wanted(me, game, left - due);
        MageObject best = null;
        double least = 1e9;
        for (int i = 0; i < n; i++) {
            if (!pays[i]) {
                continue;
            }
            MageObject o = producers.get(i);
            double p = pain[i] + (most[i] > due ? (most[i] - due) * 2 : -0.3 * most[i]);
            for (int c = 0; c < 5; c++) {
                if ((can[i] >> c & 1) != 0) {
                    p += want[c] / (Math.max(0, supply[c] - most[i]) + 0.5) + 0.1;
                }
            }
            if (o instanceof Permanent x) {
                p += x.isCreature(game) ? 0.5 + 0.5 * Math.min(8, Combat.swings(x, game)) : 0;
                p += Profile.of(x, game).stays ? 5 : 0;       // what stays tapped comes last
            }
            if (p < least) {
                least = p;
                best = o;
            }
        }
        return best;
    }
}
