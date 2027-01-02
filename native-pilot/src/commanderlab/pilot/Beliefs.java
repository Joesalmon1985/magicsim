package commanderlab.pilot;

import mage.cards.Card;
import mage.cards.repository.CardInfo;
import mage.cards.repository.CardRepository;
import mage.constants.SuperType;
import mage.constants.Zone;
import mage.filter.FilterMana;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.game.stack.StackObject;
import mage.players.Player;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * What an opponent may be holding, from what anybody at the table can know: its commander's colours, the cards it has shown, and what decks are made of.
 * A whole deck is guessed at a time, the likelier the more of the shown cards it holds, so that the guessed cards go together. The opponent's own list is
 * never looked at, nor is any known list with the same commander.
 */
final class Beliefs {

    private record Pool(Set<String> commanders, int bracket, Set<String> cards, Set<String> colours) {
    }

    private static List<Pool> pools;
    private static final Map<String, Card> MADE = new ConcurrentHashMap<>();
    private static final List<String> BRACKETS = List.of("B2", "B3", "B4", "B5", "cEDH");

    /** Every card of theirs that has lain open at some time: it is known wherever it goes. */
    final Set<UUID> met = new HashSet<>();
    /** The power of this table, by what its own deck is most like. */
    private double power = -1;

    private static synchronized List<Pool> pools() {
        if (pools == null) {
            List<Pool> res = new ArrayList<>();
            String file = System.getProperty("pilot.pools", ""), by = System.getProperty("pilot.combos", "");
            if (file.isEmpty() && !by.isEmpty()) {
                Path p = Path.of(by).resolveSibling("../native/pools.tsv").normalize();     // both are parts of the lab's data
                file = Files.exists(p) ? p.toString() : "";
            }
            try {
                for (String line : file.isEmpty() ? List.<String>of() : Files.readAllLines(Path.of(file), StandardCharsets.UTF_8)) {
                    String[] p = line.split("\t");
                    Set<String> who = Set.of(p[0].split("\\|")), colours = new HashSet<>();
                    for (String c : who) {
                        Card card = made(c);
                        if (card != null) {
                            colours.addAll(colours(card));
                        }
                    }
                    res.add(new Pool(who, BRACKETS.indexOf(p[1]), new HashSet<>(List.of(p[2].split("\\|"))), colours));
                }
            } catch (IOException e) {
                throw new IllegalStateException("no deck make-ups in " + file, e);
            }
            pools = res;
        }
        return pools;
    }

    /** Reads what decks are made of, before any thinking is timed. */
    static void ready() {
        pools();
    }

    private static Card made(String name) {
        Card c = MADE.get(name);
        if (c == null) {
            CardInfo info = CardRepository.instance.findCard(name.split(" // ")[0]);
            c = info == null ? null : info.createCard();
            if (c != null) {
                MADE.put(name, c);
            }
        }
        return c;
    }

    private static Set<String> colours(Card c) {
        Set<String> res = new HashSet<>();
        FilterMana m = c.getColorIdentity();
        if (m.isWhite()) res.add("W");
        if (m.isBlue()) res.add("U");
        if (m.isBlack()) res.add("B");
        if (m.isRed()) res.add("R");
        if (m.isGreen()) res.add("G");
        return res;
    }

    /** Takes note of everything that lies open. */
    void look(Game game, UUID me) {
        for (Permanent x : game.getBattlefield().getAllActivePermanents()) {
            if (!x.isFaceDown(game)) {
                met.add(x.getId());
            }
        }
        for (Player p : game.getState().getPlayers().values()) {
            met.addAll(p.getGraveyard());
        }
        for (StackObject o : game.getStack()) {
            met.add(o.getSourceId());
        }
        for (Card c : game.getExile().getCardsInRange(game, me)) {
            if (!c.isFaceDown(game)) {
                met.add(c.getId());
            }
        }
        game.getState().getRevealed().values().forEach(met::addAll);
    }

    /** As many cards as this opponent hides, as they might be; none if nothing is known about decks at all. */
    List<Card> guess(Player o, int n, Game game, UUID me, Random random) {
        if (pools().isEmpty()) {
            return List.of();
        }
        Set<String> who = new HashSet<>(), may = new HashSet<>(), shown = new HashSet<>();
        for (UUID id : o.getCommandersIds()) {
            Card c = game.getCard(id);
            if (c != null) {
                who.add(c.getName());
                may.addAll(colours(c));
            }
        }
        for (UUID id : met) {
            Card c = game.getCard(id);
            if (c != null && c.isOwnedBy(o.getId()) && !c.getSuperType(game).contains(SuperType.BASIC)) {
                shown.add(c.getName());
            }
        }
        shown.removeAll(who);
        if (power < 0) {
            power = like(game, me);
        }
        List<Pool> all = new ArrayList<>();
        List<Double> weight = new ArrayList<>();
        double sum = 0;
        for (Pool p : pools()) {
            if (!Collections.disjoint(p.commanders, who)) {
                continue;
            }
            Set<String> both = new HashSet<>(p.colours), any = new HashSet<>(p.colours);
            both.retainAll(may);
            any.addAll(may);
            double w = Math.pow((both.size() + 0.2) / (any.size() + 0.2), 2) * Math.exp(-1.2 * Math.abs(p.bracket - power));
            for (String s : shown) {
                w *= p.cards.contains(s) ? 2 : 1;
            }
            all.add(p);
            weight.add(w);
            sum += w;
        }
        List<Card> res = new ArrayList<>();
        Set<String> taken = new HashSet<>(shown);
        taken.addAll(who);
        for (int round = 0; round < 6 && res.size() < n && sum > 0; round++) {
            double at = random.nextDouble() * sum;
            int i = 0;
            while (i < all.size() - 1 && (at -= weight.get(i)) > 0) {
                i++;
            }
            List<String> cards = new ArrayList<>(all.get(i).cards);
            Collections.sort(cards);
            Collections.shuffle(cards, random);
            for (String s : cards) {
                Card c = res.size() < n && taken.add(s) ? made(s) : null;
                if (c != null && may.containsAll(colours(c))) {
                    Card x = c.copy();
                    x.assignNewId();
                    res.add(x);
                }
            }
        }
        Collections.shuffle(res, random);
        return res;
    }

    private static double like(Game game, UUID me) {
        Set<String> own = new HashSet<>();
        for (Card c : game.getCards()) {
            if (c.isOwnedBy(me)) {
                own.add(c.getName());
            }
        }
        double[] most = new double[BRACKETS.size()];
        for (Pool p : pools()) {
            Set<String> same = new HashSet<>(p.cards);
            same.retainAll(own);
            most[p.bracket] = Math.max(most[p.bracket], same.size());
        }
        int best = 0;
        for (int i = 1; i < most.length; i++) {
            best = most[i] > most[best] ? i : best;
        }
        return best;
    }

    /** Takes a card that nobody at the table can name out of the imagined game. */
    static void drop(Card c, Game g) {
        g.getState().setZone(c.getId(), Zone.OUTSIDE);
    }
}
