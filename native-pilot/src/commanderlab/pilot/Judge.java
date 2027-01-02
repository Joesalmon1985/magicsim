package commanderlab.pilot;

import mage.MageItem;
import mage.MageObject;
import mage.Mana;
import mage.abilities.Ability;
import mage.cards.Card;
import mage.choices.Choice;
import mage.constants.Outcome;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.game.permanent.PermanentToken;
import mage.game.stack.StackObject;
import mage.players.Player;
import mage.target.Target;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** What a card, a target and a whole position are worth. Measured in points: a won game is WIN, a card in hand about five. */
final class Judge {

    static final double WIN = 10000, UNKNOWN = 5.5;
    /** Whether cards drawn and not seen count as what a draw from its own deck gives on average, or only as so many cards. */
    private static final boolean DRAWS = !System.getProperty("pilot.draws", "true").equals("false");
    static final boolean DROPS = !"false".equals(System.getProperty("pilot.drops"));
    private static final double[] SOURCES = {9, 9, 8, 7, 6, 4.5, 3.5, 3, 2.5, 2};

    final Plan plan;

    /** What a pair of cards that feed each other is worth. */
    private static final double LINKS = Double.parseDouble(System.getProperty("pilot.links", "0"));
    /** What being sure to win the race is worth beside everything else. */
    private static final double RACE = Double.parseDouble(System.getProperty("pilot.race", "60"));

    Judge(Plan plan) {
        this.plan = plan;
    }

    double onBoard(Permanent p, Game game) {
        return onBoard(p, game, 1);
    }

    private double onBoard(Permanent p, Game game, double body) {
        Profile f = Profile.of(p, game);
        double v = p.isFaceDown(game) ? 1 : f.creature && body < 1 ? Math.max(f.does, f.play * body) : f.play;
        if (p.isCreature(game)) {
            int power = p.getPower().getValue(), tough = p.getToughness().getValue();
            if (game.getTurnPhaseType() == mage.constants.TurnPhase.POSTCOMBAT_MAIN) {       // what lasts until the end of the turn has had its use
                int more = p.getCounters(game).getCount("+1/+1") + 2;
                power = Math.min(power, p.getPower().getModifiedBaseValue() + more);
                tough = Math.min(tough, p.getToughness().getModifiedBaseValue() + more);
            }
            v += (Math.max(0, Math.min(power, 15)) * 1.1 + Math.max(0, Math.min(tough, 15)) * 0.4) * body;
            v += f.haste ? 0.3 : 0;
        }
        v += (f.mana + f.once * 0.4) * 2;
        if (p.isPlaneswalker(game)) {
            v += p.getCounters(game).getCount("loyalty") * 0.8;
        }
        return Math.max(0.3, v);
    }

    double inHand(Card c, Player me, Game game) {
        return Profile.of(c, game).hand;
    }

    int manaNow(Player me, Game game) {
        int most = 0;
        for (Mana m : me.getManaAvailable(game)) {
            most = Math.max(most, m.count());
        }
        return most;
    }

    /** How much the one who chooses wants this; below nothing: only if it must be. */
    double target(Outcome outcome, Target target, Ability source, MageItem o, Player me, Game game) {
        boolean good = outcome.isGood();
        if (o instanceof Player) {
            boolean own = o.getId().equals(me.getId());
            if (own) {
                // cards put from the own library into the own graveyard are cards to cast, if that can be done from there
                return good ? 5 : source != null && source.getRule().toLowerCase(java.util.Locale.ROOT).contains("mill") && digs(me, game) ? 20 : -5;
            }
            return good ? -3 : 4 + Math.max(0, seat((Player) o, game, null, false)) * 0.05 + (((Player) o).getLife() < 15 ? 3 : 0);
        }
        if (o instanceof Permanent p) {
            double v = onBoard(p, game) + (p.isLand(game) ? 3 : 0);
            boolean own = p.isControlledBy(me.getId());
            if (own && source != null && BLINK.matcher(source.getRule().toLowerCase(java.util.Locale.ROOT)).find()) {
                // what leaves and comes back is worth what its coming does, and that it is untapped again
                String t = Profile.of(p, game).text;
                boolean comes = t.contains("when {this} enters") || t.contains("enters or") || t.contains("whenever {this} enters");
                return (p instanceof PermanentToken ? -v : 1) + (comes ? 6 : 0) + (comes && t.contains("untap") ? 8 : 0) + (p.isTapped() ? 2 + Profile.of(p, game).mana * 2 : 0) + (plan.uses(p.getName()) ? 1 : 0);
            }
            if (outcome == Outcome.Untap || own && source != null && source.getRule().toLowerCase(java.util.Locale.ROOT).contains("untap")) {
                Profile f = Profile.of(p, game);
                return (own ? v : 0) + (!p.isTapped() ? 0 : own ? 10 + Math.max(f.mana, Math.min(12, yields(p, game))) * 3 + (f.text.contains("{t}:") || f.text.contains("{t},") ? 8 : 0) : 1);
            }
            return (good && outcome != Outcome.GainControl) == own ? v : -v;
        }
        if (o instanceof StackObject s) {
            double v = 5 + s.getManaValue();
            boolean own = s.isControlledBy(me.getId());
            return good == own ? v : -v;
        }
        if (o instanceof Card c) {
            boolean own = c.isOwnedBy(me.getId());
            Zone zone = game.getState().getZone(c.getId());
            double v = inHand(c, me, game) + plan.wants(c, me, game);
            if (Profile.of(c, game).land) {
                v += lands(me, game) < 4 && me.getHand().getCards(game).stream().noneMatch(h -> Profile.of(h, game).land) ? 5 : -1;
            }
            if (!own) {
                return outcome == Outcome.ReturnToHand ? -v : v;
            }
            if (zone == Zone.HAND) {
                // an effect may be good and its price a card all the same: what is exiled or discarded is what is missed least
                boolean price = source != null && PRICE.matcher(source.getRule().toLowerCase(java.util.Locale.ROOT)).find();
                return good && outcome != Outcome.DrawCard && !price ? v : -keep(c, v, me, game);
            }
            if (zone == Zone.GRAVEYARD || zone == Zone.EXILED) {
                return outcome == Outcome.Exile || outcome == Outcome.Detriment ? -v : v;
            }
            return v;
        }
        return good ? 1 : -1;
    }

    /** How often each colour is asked for by what it could still cast. */
    java.util.Map<String, Integer> colours(Player me, Game game) {
        java.util.Map<String, Integer> res = new java.util.HashMap<>();
        List<Card> cards = new ArrayList<>(me.getHand().getCards(game));
        cards.addAll(me.getGraveyard().getCards(game));
        me.getCommandersIds().forEach(id -> cards.add(game.getCard(id)));
        for (Card c : cards) {
            String cost = c == null ? "" : String.join("", c.getManaCostSymbols());
            int k = c == null || game.getState().getZone(c.getId()) != Zone.GRAVEYARD ? 3 : 1;
            for (String[] s : new String[][]{{"W", "White"}, {"U", "Blue"}, {"B", "Black"}, {"R", "Red"}, {"G", "Green"}}) {
                res.merge(s[1], cost.contains(s[0]) ? k : 0, Integer::sum);
            }
        }
        // what its permanents ask for to be used again, and what is there already
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            for (Ability a : p.getAbilities(game)) {
                if (a instanceof mage.abilities.ActivatedAbility && !a.getManaCosts().isEmpty()) {
                    String cost = a.getManaCosts().getText();
                    for (String[] s : new String[][]{{"W", "White"}, {"U", "Blue"}, {"B", "Black"}, {"R", "Red"}, {"G", "Green"}}) {
                        res.merge(s[1], cost.contains(s[0]) ? 3 : 0, Integer::sum);
                    }
                }
            }
        }
        Mana pool = me.getManaPool().getMana();
        res.merge("White", -2 * pool.getWhite(), Integer::sum);
        res.merge("Blue", -2 * pool.getBlue(), Integer::sum);
        res.merge("Black", -2 * pool.getBlack(), Integer::sum);
        res.merge("Red", -2 * pool.getRed(), Integer::sum);
        res.merge("Green", -2 * pool.getGreen(), Integer::sum);
        return res;
    }

    /** Yes or no, when nothing else is known: take what is offered, but do not pay the last life for it. */
    double use(Outcome outcome, String message, Ability source, Player me, Game game) {
        if (outcome == Outcome.AIDontUseIt) {
            return -1;
        }
        String text = (message + " " + (source == null ? "" : source.getRule())).toLowerCase(java.util.Locale.ROOT);
        if (text.contains("as many times as you choose")) {
            // it looks for something: on until what it sees is about as good as anything it could still find
            double best = me.getLibrary().getTopCards(game, 5).stream().mapToDouble(c -> plan.wants(c, me, game)).max().orElse(0);
            double most = me.getLibrary().getCards(game).stream().mapToDouble(c -> plan.wants(c, me, game)).max().orElse(0);
            return me.getLife() > 15 && best < 0.75 * most ? 1 : -1;
        }
        if (me.getLife() <= (text.contains("repeat this process") ? 10 : 12) && (text.contains("lose life") || text.contains("lose that much life") || text.contains("loses life") || text.contains("pay life"))) {
            return -1;
        }
        if (text.contains("may draw") && me.getLibrary().size() < 6) {
            return -1;      // the last cards are not drawn for nothing
        }
        if (text.contains("cumulative upkeep") && source != null && game.getPermanent(source.getSourceId()) != null) {
            // the price grows every turn: it is paid while it leaves most of the turn's mana for the turn
            return game.getPermanent(source.getSourceId()).getCounters(game).getCount(mage.counters.CounterType.AGE) <= Math.max(2, manaNow(me, game) / 3) ? 1 : -1;
        }
        // something asked for on the way is paid from what comes back next turn, never from what would stay tapped
        java.util.regex.Matcher tax = TAX.matcher(text);
        if (tax.find() && !text.contains("untap {this}")) {
            int spare = me.getManaPool().getMana().count();
            for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
                Profile f = Profile.of(p, game);
                spare += p.isTapped() || f.stays || f.mana <= 0 ? 0 : (int) f.mana;
            }
            return spare >= Integer.parseInt(tax.group(1)) ? 1 : -1;
        }
        // mana paid at the start of the turn to untap a source that gives no more than that
        java.util.regex.Matcher pay = UNTAP.matcher(text);
        if (pay.find() && source != null && game.getPermanent(source.getSourceId()) != null) {
            return Profile.of(game.getPermanent(source.getSourceId()), game).mana > Integer.parseInt(pay.group(1)) ? 1 : -1;
        }
        return 1;
    }

    private static final java.util.regex.Pattern TAX = java.util.regex.Pattern.compile("may pay \\{(\\d+)}");
    private static final java.util.regex.Pattern UNTAP = java.util.regex.Pattern.compile("may pay \\{(\\d+)}\\. if you do, untap \\{this}");

    /** The mana a tap of it gives on this table, less what it asks for. */
    static int yields(Permanent p, Game game) {
        int most = 0;
        for (Ability a : p.getAbilities(game)) {
            if (a instanceof mage.abilities.mana.ActivatedManaAbilityImpl m) {
                for (Mana x : m.getNetMana(game)) {
                    most = Math.max(most, x.count() - m.getManaCosts().manaValue());
                }
            }
        }
        return most;
    }

    static final java.util.regex.Pattern BLINK = java.util.regex.Pattern.compile("exile [^.]*(creature|permanent)[^.]*(,|\\.) (then )?return (it|that card|them) to the battlefield");

    private static final java.util.regex.Pattern PRICE = java.util.regex.Pattern.compile("(exile|discard)[^.]*(from your hand|\\bcards?\\b)");

    /** What it costs to lose this card from hand: lands count while there are few, and cards far out of reach count less. */
    private double keep(Card c, double v, Player me, Game game) {
        Profile f = Profile.of(c, game);
        int inHand = 0;
        for (Card h : me.getHand().getCards(game)) {
            inHand += Profile.of(h, game).land ? 1 : 0;
        }
        int have = lands(me, game) + inHand;
        if (f.land) {
            return have <= 3 ? 14 : have <= 5 ? 7 : 2;
        }
        int reach = lands(me, game) + 3;
        return Math.max(0.5, v - Math.max(0, f.cost - reach) * 1.5 + (lands(me, game) < 3 && f.cost <= 2 && (f.mana > 0 || f.once > 0) ? 4 : 0));
    }

    static int lands(Player me, Game game) {
        int n = 0;
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            n += p.isLand(game) ? 1 : 0;
        }
        return n;
    }

    /** The words worth saying when a word must be chosen, best first. */
    List<String> words(Choice choice, Player me, Game game) {
        List<String> res = new ArrayList<>();
        Set<String> all = choice.getChoices();
        if (all.size() <= 12) {
            res.addAll(all);
            return res;
        }
        // a card name, a creature type: what its own deck holds most of, and for a name one that is in nobody's deck
        java.util.Map<String, Integer> count = new java.util.HashMap<>();
        for (Card c : game.getCards()) {
            if (c.isOwnedBy(me.getId())) {
                if (all.contains(c.getName())) {
                    count.merge(c.getName(), 1, Integer::sum);
                }
                c.getSubtype(game).forEach(t -> {
                    if (all.contains(t.getDescription())) {
                        count.merge(t.getDescription(), 1, Integer::sum);
                    }
                });
            }
        }
        count.entrySet().stream().sorted((a, b) -> b.getValue() - a.getValue()).limit(6).forEach(e -> res.add(e.getKey()));
        for (String s : all) {
            if (!count.containsKey(s)) {
                res.add(Math.min(1, res.size()), s);
                break;
            }
        }
        return res;
    }

    static double life(int n) {
        if (n <= 0) {
            return -60;
        }
        // the last five are worth more than a card each; what the others can really do next turn is counted apart (danger)
        return Math.min(n, 5) * 10 + Math.max(0, Math.min(n, 10) - 5) * 4 + Math.max(0, Math.min(n, 20) - 10) * 1.3 + Math.max(0, Math.min(n, 40) - 20) * 0.3
                + Math.max(0, n - 40) * 0.1;
    }

    private static double sources(double n) {
        double v = 0;
        for (int i = 0; i < SOURCES.length && n > 0; i++, n--) {
            v += SOURCES[i] * Math.min(1, n);
        }
        return v + Math.max(0, n) * 1.2;
    }

    /** The parts of a position's value, for the trace. */
    String parts(Game game, UUID me, Set<UUID> hidden) {
        Player p = game.getPlayer(me);
        double mana = 0, board = 0;
        StringBuilder b = new StringBuilder();
        for (Permanent c : game.getBattlefield().getAllActivePermanents(me)) {
            Profile f = Profile.of(c, game);
            mana += f.mana;
            double w = onBoard(c, game, plan.body) - f.mana * 2;
            board += w;
            b.append(c.getName()).append(String.format(" %.1f, ", w));
        }
        return String.format("grave %d, library %d, pool %s, life %.1f, mana %.1f, board %.1f (%s), hand %d, progress %.1f, own %.1f", p.getGraveyard().size(), p.getLibrary().size(), p.getManaPool().getMana(), life(p.getLife()), sources(mana), board, b, p.getHand().size(), plan.progress(p, game, hidden), seat(p, game, hidden, true));
    }

    /** One player's own side of the table. */
    private double seat(Player p, Game game, Set<UUID> hidden, boolean own) {
        double v = life(p.getLife()), mana = 0, power = 0, all = 0, board = 0, spare = 0;
        int lands = 0, others = 0, beasts = 0;
        List<Profile> lifting = null;
        for (Permanent c : game.getBattlefield().getAllActivePermanents(p.getId())) {
            Profile f = Profile.of(c, game);
            double makes = f.mana > 0 ? f.makes(c, game) : 0;
            mana += (c.isTapped() && f.stays ? 0.3 : 1) * (f.creature && !f.land ? 0.85 : 1) * makes;
            // mana that comes once is worth no more on the table than in hand: it is for the turn that needs it
            spare += f.once > 0 && f.mana <= 0 ? (c instanceof PermanentToken ? 2.5 : f.hand - 0.3) : 0;
            double w = f.once > 0 && f.mana <= 0 && !f.creature ? 0 : onBoard(c, game, own ? plan.body : 1) - f.mana * 2;
            if (own && f.creature && f.cost > 2 && plan.body < 0.5 && f.does < 3 && f.mana <= 0 && p.getCommandersIds().contains(c.getId()) && !plan.uses(c.getName())) {
                w = -0.5;       // a body that this deck has no use for: its mana belongs to the way to win
            }
            board += f.land ? Math.min(w, 2) * 0.5 : w;
            power += c.isCreature(game) ? Combat.power(c, game) : 0;
            if (f.mana > 0) {
                lands += f.land ? 1 : 0;
                others += f.land ? 0 : 1;
                beasts += f.creature ? 1 : 0;
                all += makes;
            }
            if (f.lift > 0) {
                lifting = lifting == null ? new ArrayList<>() : lifting;
                lifting.add(f);
            }
        }
        for (Profile f : lifting == null ? List.<Profile>of() : lifting) {
            mana += f.lift > 1 ? all * f.lift : f.lifts.equals("land") ? lands : f.lifts.equals("nonland") ? others : f.lifts.equals("creature") ? beasts : lands + others;
        }
        // more and more of what is already plenty wins nothing
        v += Math.min(spare, 40) + Math.max(0, spare - 40) * 0.05;
        v += Math.min(board, 200) + Math.max(0, board - 200) * 0.1;
        v += sources(mana);
        v -= p.getCountersCount("poison") * 4;
        if (own) {
            int n = 0, drops = 0;
            boolean rich = p.getManaPool().getMana().count() >= 20;      // it can use them all this turn
            List<Card> hand = plan.hand(p, game, hidden);
            for (int i = hand.size(); i < p.getHand().size(); i++) {
                hand.add(null);
            }
            for (Card c : hand) {
                double w = c == null ? UNKNOWN : inHand(c, p, game);
                if (w != UNKNOWN) {
                    Profile f = Profile.of(c, game);
                    if (f.land && DROPS) {
                        // the land for the next turn is nearly as good as on the table, the one for the turn after it half, further ones little
                        double more = sources(mana + drops + Math.max(1, f.mana)) - sources(mana + drops);
                        w = drops == 0 ? 0.8 * more : drops == 1 ? 0.5 * more : Math.min(w, 0.3 * more);
                        drops++;
                    } else if (f.land || f.mana > 0) {     // what makes mana is worth more on the table, however much there is already
                        w = Math.min(w, 0.6 * (sources(mana + Math.max(1, f.mana)) - sources(mana)));
                    }
                }
                v += n++ < 7 || rich ? w : w * 0.3;
                v += w != UNKNOWN && Profile.of(c, game).entersToWin ? 8 : 0;      // it wins when it comes, so it must not come for nothing
            }
            v += plan.progress(p, game, hidden);
            v += LINKS > 0 ? LINKS * Links.worth(p, game, hidden) : 0;
            int left = p.getLibrary().size();
            if (left > 0 && hidden != null) {
                UUID top = p.getLibrary().getCardList().get(0);
                v += hidden.contains(top) ? 0 : DROPS && drops == 0 && Profile.of(game.getCard(top), game).land ? 0.7 * (sources(mana + 1) - sources(mana)) : inHand(game.getCard(top), p, game) * 0.8;
            }
        } else {
            v += Math.min(p.getHand().size(), 7) * UNKNOWN * 0.8 + plan.threat(p, game);
        }
        return v;
    }

    static boolean digs(Player me, Game game) {
        for (Permanent p : game.getBattlefield().getAllActivePermanents(me.getId())) {
            if (Profile.of(p, game).digs) {
                return true;
            }
        }
        return false;
    }

    /** What is only bearable on the way to something: kept apart, so that the search still looks at what comes after it. */
    double ruin(Game game, UUID me) {
        Player p = game.getPlayer(me);
        int left = p == null ? 0 : p.getLibrary().size();
        return left == 0 ? 400 : left < 8 ? 30 : 0;
    }

    /** The whole position, seen from one seat. */
    double position(Game game, UUID me, Set<UUID> hidden) {
        Player p = game.getPlayer(me);
        if (p == null || p.hasLost()) {
            return -WIN;
        }
        double most = -1e9, sum = 0;
        int n = 0;
        for (Player o : game.getPlayers().values()) {
            if (o.getId().equals(me) || o.hasLost() || o.hasLeft()) {
                continue;
            }
            double v = seat(o, game, null, false);
            most = Math.max(most, v);
            sum += v;
            n++;
        }
        if (n == 0 || p.hasWon()) {
            return WIN;
        }
        return own(p, game, hidden) - 0.25 * most - 0.25 * sum + (3 - n) * 40;
    }

    /** Its own side and its chance in the race: with cards in hand that it has not seen, the mean over several hands they may be. */
    private double own(Player p, Game game, Set<UUID> hidden) {
        List<Card> pool = new ArrayList<>();
        int unseen = 0;
        if (DRAWS && hidden != null) {
            for (UUID id : p.getHand()) {
                unseen += hidden.contains(id) ? 1 : 0;
            }
        }
        if (unseen > 0) {
            List<UUID> all = new ArrayList<>(p.getHand());
            all.addAll(p.getLibrary().getCardList());
            all.stream().filter(hidden::contains).map(game::getCard).filter(java.util.Objects::nonNull).forEach(pool::add);
            // an order of its own that has nothing to do with the library's, the same for every line of play that is compared
            int salt = game.getTurnNum() * 31 + 7;
            pool.sort(java.util.Comparator.<Card>comparingInt(c -> mix(c.getName().hashCode() + salt)).thenComparing(Card::getName));
        }
        if (pool.isEmpty()) {
            return seat(p, game, hidden, true) + RACE * Race.of(p, game, hidden, plan).chance();
        }
        int k = Math.min(unseen, pool.size()), hands = Math.max(3, Math.min(8, 16 / k));
        double v = 0;
        for (int i = 0; i < hands; i++) {
            List<Card> one = new ArrayList<>(k);
            for (int j = 0; j < k; j++) {
                one.add(pool.get((i * k + j) % pool.size()));
            }
            plan.drawn = one;
            v += seat(p, game, hidden, true) + RACE * Race.of(p, game, hidden, plan).chance();
        }
        plan.drawn = List.of();
        return v / hands;
    }

    private static int mix(int h) {
        h = (h ^ h >>> 16) * 0x45d9f3b;
        h = (h ^ h >>> 16) * 0x45d9f3b;
        return h ^ h >>> 16;
    }
}
