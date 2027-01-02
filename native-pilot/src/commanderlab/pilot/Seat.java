package commanderlab.pilot;

import mage.MageItem;
import mage.MageObject;
import mage.abilities.Ability;
import mage.abilities.Mode;
import mage.abilities.Modes;
import mage.abilities.TriggeredAbility;
import mage.abilities.costs.mana.ManaCost;
import mage.cards.Card;
import mage.cards.Cards;
import mage.choices.Choice;
import mage.constants.Outcome;
import mage.constants.RangeOfInfluence;
import mage.constants.Zone;
import mage.game.Game;
import mage.game.permanent.Permanent;
import mage.player.ai.ComputerPlayer;
import mage.players.Player;
import mage.target.Target;
import mage.target.TargetCard;

import java.io.Serializable;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * A player whose every choice goes through a tape. The real player and its copies in the simulations share this class, so
 * what was simulated is what is played.
 */
abstract class Seat extends ComputerPlayer {

    /** Null: choose by judgement alone, and record nothing. */
    private static final long serialVersionUID = 1;

    transient Tape tape;

    Seat(String name, RangeOfInfluence range) {
        super(name, range);
    }

    Seat(UUID id) {
        super(id);
    }

    Seat(Seat other) {
        super(other);
        this.tape = other.tape;
    }

    /** While a cost is paid: the one source to take the mana from. */
    private MageObject only;

    @Override
    public List<MageObject> getAvailableManaProducers(Game game) {
        return only != null ? new ArrayList<>(List.of(only)) : super.getAvailableManaProducers(game);
    }

    @Override
    public List<Permanent> getAvailableManaProducersWithCost(Game game) {
        return only != null ? new ArrayList<>() : super.getAvailableManaProducersWithCost(game);
    }

    @Override
    public boolean playMana(Ability ability, ManaCost unpaid, String promptText, Game game) {
        List<MageObject> all = super.getAvailableManaProducers(game);
        all.addAll(super.getAvailableManaProducersWithCost(game));
        if (++paying > 4) {         // a source that is to be paid for with itself, for ever
            if (paying == 5 && Boolean.getBoolean("pilot.log")) {
                System.out.println("PAYING for itself: " + ability.getSourceObject(game) + " " + ability + " left " + unpaid.getText());
            }
            paying--;
            return false;
        }
        only = Payment.source(this, unpaid, all, game);
        try {
            if (only != null && super.playMana(ability, unpaid, promptText, game)) {
                return true;
            }
            only = null;
            return super.playMana(ability, unpaid, promptText, game);
        } finally {
            only = null;
            paying--;
        }
    }

    /** How many payments are under way, one for the other. */
    private transient int paying;

    /** What is known about the cards of this table. */
    abstract Judge judge();

    private int pick(String kind, Ability source, Game game, List<String> ids, List<String> names, double[] scores) {
        if (ids.size() == 1) {
            return 0;
        }
        String of = "";
        if (source != null) {
            MageObject o = source.getSourceObject(game);
            of = o == null ? "" : o.getName();
        }
        return (tape == null || game.inCheckPlayableState() ? new Tape(List.of()) : tape).pick(kind + ":" + of, ids, names, scores);
    }

    private int pick(String kind, Ability source, Game game, List<String> options, double[] scores) {
        return pick(kind, source, game, options, options, scores);
    }

    // --- targets and cards

    /** Called for every question; an imagined game that asks without end is given up. */
    void question() {
    }

    private boolean targets(Outcome outcome, Target target, Ability source, Game game, Cards from) {
        question();
        if (target.getMessage(game) != null && target.getMessage(game).equals("Select a starting player")) {
            target.add(getId(), game);
            return true;
        }
        if (from != null && from.isEmpty()) {
            return false;
        }
        UUID by = target.getAffectedAbilityControllerId(getId());
        String ask = target.getMessage(game);
        boolean upward = ask != null && ask.contains("last one chosen will be topmost") && ask.contains("your library");      // the best comes last
        boolean any = false;
        for (int n = 0; n < 200 && !target.isChoiceCompleted(by, source, game, from); n++) {
            if (target.getMaxNumberOfTargets() > 0 && target.getSize() >= target.getMaxNumberOfTargets()) {
                any = true;     // filled before it was asked
                break;
            }
            List<String> ids = new ArrayList<>(), names = new ArrayList<>();
            List<Double> worth = new ArrayList<>();
            Set<UUID> possible = target.possibleTargets(by, source, game, from);
            for (UUID id : possible) {
                if (target.contains(id)) {
                    continue;
                }
                MageItem o = game.getPlayer(id) != null ? game.getPlayer(id) : game.getObject(id);
                if (o == null || from == null && o instanceof Card c && !(o instanceof Permanent) && !c.isOwnedBy(getId()) && game.getState().getZone(c.getId()) == Zone.HAND) {
                    continue;       // the rules engine offers every hand; nobody has shown this one
                }
                String name = o instanceof Player ? ((Player) o).getName() : ((MageObject) o).getName();
                double w = (upward ? -1 : 1) * judge().target(upward ? Outcome.DrawCard : outcome, target, source, o, this, game);
                int same = names.indexOf(name);
                if (same >= 0 && !(o instanceof Permanent) && target.getZone() != Zone.STACK) {
                    continue;       // the same card twice
                }
                ids.add(id.toString());
                names.add(o instanceof Permanent t && t.isTapped() ? name + " (T)" : name);
                worth.add(w);
            }
            if (ids.isEmpty()) {
                break;
            }
            if (target.isChosen(game)) {
                ids.add("stop");
                names.add("stop");
                worth.add(0.0);
            }
            boolean fuel = target.isNotTarget() && target.getZone() == Zone.GRAVEYARD && outcome == Outcome.Exile;
            int i = pick(fuel ? "fuel" : "target", source, game, ids, names, worth.stream().mapToDouble(Double::doubleValue).toArray());
            if (ids.get(i).equals("stop")) {
                break;
            }
            UUID id = UUID.fromString(ids.get(i));
            took(id, target, source, game);
            if (target.isNotTarget()) {
                target.add(id, game);
            } else {
                target.addTarget(id, source, game);
            }
            any = true;
        }
        return any && target.isChosen(game) && !target.getTargets().isEmpty();
    }

    /** Its own cards on top of its library that it has put there itself. */
    Set<UUID> topKnown() {
        return null;
    }

    private void putOnTop(Collection<? extends Card> cards) {
        Set<UUID> known = topKnown();
        if (known != null) {
            cards.stream().filter(c -> c != null && c.isOwnedBy(getId())).forEach(c -> known.add(c.getId()));
        }
    }

    @Override
    public boolean putCardsOnTopOfLibrary(Cards cards, Game game, Ability source, boolean anyOrder) {
        putOnTop(cards.getCards(game));
        return super.putCardsOnTopOfLibrary(cards, game, source, anyOrder);
    }

    @Override
    public boolean putCardOnTopXOfLibrary(Card card, Game game, Ability source, int xFromTheTop, boolean withName) {
        if (xFromTheTop <= 1) {
            putOnTop(List.of(card));
        }
        return super.putCardOnTopXOfLibrary(card, game, source, xFromTheTop, withName);
    }

    @Override
    public void shuffleLibrary(Ability source, Game game) {
        if (topKnown() != null) {
            topKnown().clear();
        }
        super.shuffleLibrary(source, game);
    }

    /** A card was picked by name: a simulation may now count on it. */
    void took(UUID id, Target target, Ability source, Game game) {
    }

    @Override
    public boolean choose(Outcome outcome, Target target, Ability source, Game game) {
        return targets(outcome, target, source, game, null);
    }

    @Override
    public boolean choose(Outcome outcome, Target target, Ability source, Game game, Map<String, Serializable> options) {
        return targets(outcome, target, source, game, null);
    }

    @Override
    public boolean chooseTarget(Outcome outcome, Target target, Ability source, Game game) {
        return targets(outcome, target, source, game, null);
    }

    @Override
    public boolean chooseTarget(Outcome outcome, Cards cards, TargetCard target, Ability source, Game game) {
        return targets(outcome, target, source, game, cards);
    }

    @Override
    public boolean choose(Outcome outcome, Cards cards, TargetCard target, Ability source, Game game) {
        return targets(outcome, target, source, game, cards);
    }

    // --- yes or no, names, numbers, modes

    /** The question asked last, and how often in a row. */
    private String asked;
    private int again;
    /** Attackers or blockers are being declared. */
    private boolean fighting;

    /**
     * The engine cuts some cards short for a computer, which might go on without end: Ad Nauseam gives it one card, Lim-Dul's Vault one look. This seat knows
     * when to stop and plays them as they are written. Only where the engine waits for a legal declaration of blockers its way out is needed.
     */
    @Override
    public boolean isComputer() {
        return fighting;
    }

    /** To take another player's turn is more than it can do. */
    @Override
    public boolean controlPlayersTurn(Game game, UUID playerUnderControlId, String info) {
        return false;
    }

    /** Called whenever it gets priority. */
    void attentive() {
        fighting = false;
    }

    @Override
    public boolean chooseUse(Outcome outcome, String message, String secondMessage, String trueText, String falseText, Ability source, Game game) {
        question();
        if (message != null && message.contains("Reset to original target")) {
            return true;        // the engine asks until it hears yes
        }
        double yes = judge().use(outcome, message, source, this, game);
        String rule = source == null || source.getRule() == null ? "" : source.getRule().toLowerCase(java.util.Locale.ROOT);
        String what = source == null ? message : source.getId() + "|" + message;
        again = what != null && what.equals(asked) ? again + 1 : 0;
        asked = what;
        if (again > 0 && (rule.contains("repeat this process any number of times") || rule.contains("as many times as you choose"))) {
            return yes > 0;     // whether to go on depends on what has just been seen, not on what was foreseen
        }
        if (again > 150 || again > 3 && message != null && message.startsWith("You can cast")) {
            return false;
        }
        return pick("use", source, game, List.of("yes", "no"), new double[]{yes, 0}) == 0;
    }

    /** It taps for mana without a cost to pay: the colour is a decision of its own. */
    boolean floating;

    private boolean colour(Choice choice, Game game) {
        List<String> options = new ArrayList<>(choice.getChoices());
        Map<String, Integer> need = judge().colours(this, game);
        double[] scores = new double[options.size()];
        for (int i = 0; i < scores.length; i++) {
            scores[i] = need.getOrDefault(options.get(i), 0);
        }
        choice.setChoice(options.get(pick("colour", null, game, options, scores)));
        return choice.isChosen();
    }

    @Override
    public boolean choose(Outcome outcome, Choice choice, Game game) {
        if (floating && choice.isManaColorChoice() && !choice.isKeyChoice() && choice.getChoices() != null && choice.getChoices().size() > 1) {
            return colour(choice, game);
        }
        if (choice.isManaColorChoice() || choice.isKeyChoice() || choice.getChoices() == null || choice.getChoices().size() < 2) {
            if (choice.isKeyChoice() && !choice.isManaColorChoice() && choice.getKeyChoices().size() > 1) {
                List<String> keys = new ArrayList<>(choice.getKeyChoices().keySet());
                List<String> names = keys.stream().map(k -> choice.getKeyChoices().get(k)).collect(Collectors.toList());
                if (keys.size() > 40) {
                    keys = keys.subList(0, 40);
                    names = names.subList(0, 40);
                }
                double[] scores = new double[keys.size()];
                for (int i = 0; i < scores.length; i++) {
                    scores[i] = -i * 0.01;
                }
                choice.setChoiceByKey(keys.get(pick("key", null, game, keys, names, scores)), false);
                return true;
            }
            return super.choose(outcome, choice, game);
        }
        List<String> options = judge().words(choice, this, game);
        double[] scores = new double[options.size()];
        for (int i = 0; i < scores.length; i++) {
            scores[i] = -i * 0.5;
        }
        choice.setChoice(options.get(pick("word", null, game, options, scores)));
        return choice.isChosen();
    }

    /** Mana in any combination of colours: one by one, each in the colour that is then needed most. */
    @Override
    public List<Integer> getMultiAmountWithIndividualConstraints(Outcome outcome, List<mage.util.MultiAmountMessage> messages, int totalMin, int totalMax,
                                                                 mage.constants.MultiAmountType type, Game game) {
        if (type != mage.constants.MultiAmountType.MANA || totalMax > 200) {
            return super.getMultiAmountWithIndividualConstraints(outcome, messages, totalMin, totalMax, type, game);
        }
        Map<String, Integer> need = judge().colours(this, game);
        int[] got = new int[messages.size()];
        double[] want = new double[got.length];
        for (int i = 0; i < got.length; i++) {
            String s = messages.get(i).message.replaceAll("[{}]", "");
            want[i] = need.getOrDefault(s.length() > 1 ? s : Map.of("W", "White", "U", "Blue", "B", "Black", "R", "Red", "G", "Green").getOrDefault(s, ""), 0);
        }
        for (int n = 0; n < totalMax; n++) {
            int best = -1;
            for (int i = 0; i < got.length; i++) {
                if (got[i] < messages.get(i).max && (best < 0 || want[i] > want[best])) {
                    best = i;
                }
            }
            if (best < 0) {
                break;
            }
            got[best]++;
            want[best] -= 2;
        }
        return java.util.Arrays.stream(got).boxed().collect(Collectors.toList());
    }

    /** Every number below this one, close together at first and then further apart. */
    private static int[] less(int first) {
        List<Integer> res = new ArrayList<>();
        for (int n = first - 1, k = 1; n >= 0; n -= k) {
            res.add(n);
            k = n < 6 || first - n < 6 ? 1 : Math.max(1, n / 5);
        }
        return res.stream().mapToInt(Integer::intValue).toArray();
    }

    private int number(String kind, int min, int max, int guess, Ability source, Game game) {
        if (min >= max) {
            return min;
        }
        int top = max == Integer.MAX_VALUE ? Math.max(min, 1000) : max;
        int first = Math.max(min, Math.min(top, guess));
        List<String> options = new ArrayList<>(List.of("" + first));
        // what it could pay is an estimate: if the most turns out too much, a little less comes next
        for (int n : kind.equals("x") && first > 3 ? less(first)
                : new int[]{min, 1, 2, first / 2, first - 1, Math.min(top, first * 2)}) {
            if (n >= min && n <= top && !options.contains("" + n)) {
                options.add("" + n);
            }
        }
        double[] scores = new double[options.size()];
        for (int i = 0; i < scores.length; i++) {
            scores[i] = -i;
        }
        return Integer.parseInt(options.get(pick(kind, source, game, options, scores)));
    }

    @Override
    public int announceX(int min, int max, String message, Game game, Ability source, boolean isManaPay) {
        int guess = max == Integer.MAX_VALUE ? 10 : max;
        if (isManaPay) {
            int all = judge().manaNow(this, game);
            guess = Math.max(0, all - source.getManaCostsToPay().getUnpaid().manaValue());
        }
        return number("x", min, max, guess, source, game);
    }

    @Override
    public int getAmount(int min, int max, String message, Ability source, Game game) {
        return number("amount", min, max, Math.min(max, Math.max(min, 20)), source, game);
    }

    @Override
    public Mode chooseMode(Modes modes, Ability source, Game game) {
        List<Mode> free = modes.getAvailableModes(source, game).stream()
                .filter(m -> modes.isMayChooseSameModeMoreThanOnce() || !modes.getSelectedModes().contains(m.getId()))
                .filter(m -> m.getTargets().canChoose(source.getControllerId(), source, game))
                .collect(Collectors.toList());
        if (free.isEmpty()) {
            return null;
        }
        List<String> ids = new ArrayList<>(), names = new ArrayList<>();
        double[] scores = new double[free.size() + 1];
        for (int i = 0; i < free.size(); i++) {
            ids.add(free.get(i).getId().toString());
            names.add(String.valueOf(free.get(i).getEffects().getText(free.get(i))));
            scores[i] = 1 - i * 0.1;
        }
        boolean enough = modes.getSelectedModes().size() >= modes.getMinModes();
        if (enough) {
            ids.add("stop");
            names.add("stop");
        } else {
            scores = java.util.Arrays.copyOf(scores, free.size());
        }
        int i = pick("mode", source, game, ids, names, scores);
        return i < free.size() ? free.get(i) : null;
    }

    @Override
    public boolean choosePile(Outcome outcome, String message, List<? extends Card> pile1, List<? extends Card> pile2, Game game) {
        double a = pile1.stream().mapToDouble(c -> judge().inHand(c, this, game)).sum();
        double b = pile2.stream().mapToDouble(c -> judge().inHand(c, this, game)).sum();
        return pick("pile", null, game, List.of("1", "2"), new double[]{a, b}) == 0;
    }

    @Override
    public TriggeredAbility chooseTriggeredAbility(List<TriggeredAbility> abilities, Game game) {
        // what goes on the stack first happens last; abilities that read the same are the same
        Map<String, TriggeredAbility> each = new LinkedHashMap<>();
        for (TriggeredAbility a : abilities) {
            MageObject o = game.getObject(a.getSourceId());
            each.putIfAbsent((o == null ? "" : o.getName()) + ": " + a.getRule(), a);
        }
        if (each.size() < 2) {
            return abilities.isEmpty() ? null : abilities.get(0);
        }
        double[] scores = each.values().stream().mapToDouble(a -> {
            MageObject o = game.getObject(a.getSourceId());
            return o != null && Profile.of(o, game).entersToWin ? 2 : 0;       // the win comes when everything else is done
        }).toArray();
        return List.copyOf(each.values()).get(pick("order", null, game, List.copyOf(each.keySet()),
                each.keySet().stream().map(k -> k.length() > 45 ? k.substring(0, 45) : k).toList(), scores));
    }

    // --- combat

    @Override
    public void selectAttackers(Game game, UUID attackingPlayerId) {
        fighting = true;
        List<Combat.Attack> plans = Combat.attacks(this, judge(), game);
        int i = pick("attack", null, game, plans.stream().map(Combat.Attack::name).collect(Collectors.toList()),
                plans.stream().mapToDouble(Combat.Attack::score).toArray());
        for (Map.Entry<UUID, UUID> a : plans.get(i).who().entrySet()) {
            declareAttacker(a.getKey(), a.getValue(), game, false);
        }
    }

    @Override
    public void selectBlockers(Ability source, Game game, UUID defendingPlayerId) {
        fighting = true;
        for (Map.Entry<UUID, UUID> b : Combat.blocks(this, judge(), game).entrySet()) {
            declareBlocker(defendingPlayerId, b.getKey(), b.getValue(), game);
        }
    }

    static <T> Collection<T> safe(Collection<T> c) {
        return c == null ? List.of() : c;
    }
}
