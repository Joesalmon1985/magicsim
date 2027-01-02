package commanderlab.pilot;

import mage.Mana;
import mage.abilities.Ability;
import mage.abilities.ActivatedAbilityImpl;
import mage.abilities.DelayedTriggeredAbility;
import mage.abilities.effects.ContinuousEffect;
import mage.abilities.effects.ContinuousEffectsList;
import mage.cards.Card;
import mage.constants.CardType;
import mage.constants.Duration;
import mage.constants.Zone;
import mage.counters.Counter;
import mage.game.ExileZone;
import mage.game.Game;
import mage.game.GameState;
import mage.game.permanent.Permanent;
import mage.game.stack.StackObject;
import mage.players.Player;
import mage.target.Target;
import mage.watchers.Watcher;
import mage.watchers.common.AbilityResolvedWatcher;

import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * When are two imagined positions the same? Only if the rules would treat them alike from here on: everything that is on the table, in the zones, on the
 * stack and waiting, and everything that has been counted this turn. Cards of one name in one condition may stand for each other, nothing else may.
 * Amounts alone never make two positions equal.
 */
final class Same {

    private static final Field VALUES, WATCHERS;
    private static final Map<Class<?>, Field[]> FIELDS = new ConcurrentHashMap<>();

    static {
        try {
            VALUES = GameState.class.getDeclaredField("values");
            VALUES.setAccessible(true);
            WATCHERS = GameState.class.getDeclaredField("watchers");
            WATCHERS.setAccessible(true);
        } catch (NoSuchFieldException e) {
            throw new IllegalStateException(e);
        }
    }

    private Same() {
    }

    /** What the rules have noted down about single objects (used this turn, chosen on entering and so on). */
    static Map<String, String> notes(Game g) {
        Map<String, String> res = new TreeMap<>();
        try {
            for (Map.Entry<?, ?> e : ((Map<?, ?>) VALUES.get(g.getState())).entrySet()) {
                res.put(String.valueOf(e.getKey()), plain(e.getValue()));
            }
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
        return res;
    }

    private static String plain(Object o) {
        if (o == null || o instanceof Number || o instanceof Boolean || o instanceof String || o instanceof Enum || o instanceof UUID) {
            return String.valueOf(o);
        }
        if (o instanceof Card c) {
            return c.getName();
        }
        if (o instanceof Collection<?> c) {
            List<String> all = new ArrayList<>();
            c.forEach(x -> all.add(plain(x)));
            Collections.sort(all);
            return all.toString();
        }
        return o.getClass().getSimpleName() + (o instanceof Map<?, ?> m ? m.size() : "");
    }

    /**
     * @param notes what was noted when the thinking began: only what has changed since is told apart
     * @param mana  whether the mana in the pool counts
     */
    static String print(Game g, UUID me, Set<UUID> hidden, Map<String, String> notes, boolean mana) {
        GameState s = g.getState();
        StringBuilder b = new StringBuilder(1200);
        b.append(s.getTurnNum()).append(g.getTurnStepType()).append(s.getActivePlayerId()).append(s.getExtraTurnId() != null).append(s.getTurnMods().size())
                .append(s.getMonarchId()).append(s.getInitiativeId());
        for (Player p : s.getPlayers().values()) {
            boolean own = p.getId().equals(me);
            b.append("\n#").append(p.getLife()).append(p.hasLost()).append(p.getLandsPlayed()).append('/').append(p.getLandsPerTurn()).append(p.getMaxHandSize());
            for (Counter c : p.getCountersAsCopy().values()) {
                b.append(c.getName()).append(c.getCount());
            }
            if (mana) {
                b.append(p.getManaPool().getMana()).append(p.getManaPool().getConditionalMana());
            }
            List<String> table = new ArrayList<>();
            for (Permanent x : g.getBattlefield().getAllPermanents()) {
                if (p.getId().equals(x.getControllerId())) {
                    table.add(one(x, g));
                }
            }
            Collections.sort(table);
            b.append(table).append("\ng").append(names(p.getGraveyard(), g, null)).append("h").append(p.getHand().size());
            b.append(names(p.getHand(), g, own ? hidden : null)).append("l").append(p.getLibrary().size());
            if (own) {
                int i = 0;
                for (UUID id : p.getLibrary().getCardList()) {      // what it knows to lie on top
                    Card c = i++ < 8 && (hidden == null || !hidden.contains(id)) ? g.getCard(id) : null;
                    if (c == null) {
                        break;
                    }
                    b.append(c.getName()).append(',');
                }
            }
        }
        for (ExileZone z : s.getExile().getExileZones()) {
            if (!z.isEmpty()) {
                b.append("\nx").append(z.getName()).append(names(z, g, null));
            }
        }
        for (StackObject o : s.getStack()) {
            b.append("\ns").append(o.getName()).append(o.getControllerId()).append(o.getStackAbility().getRule());
            for (UUID mode : o.getStackAbility().getModes().getSelectedModes()) {
                for (Target t : o.getStackAbility().getModes().get(mode).getTargets()) {
                    b.append(t.getTargets());
                }
            }
        }
        List<String> rest = new ArrayList<>();
        for (DelayedTriggeredAbility a : s.getDelayed()) {
            rest.add("d" + a.getRule() + a.getControllerId());
        }
        for (ContinuousEffectsList<?> all : s.getContinuousEffects().allEffectsLists) {
            for (ContinuousEffect e : all) {
                if (e.getDuration() != Duration.WhileOnBattlefield && e.getDuration() != Duration.WhileInGraveyard && e.getDuration() != Duration.WhileOnStack
                        && e.getDuration() != Duration.WhileControlled) {
                    rest.add("e" + e.getClass().getSimpleName() + e.getDuration());
                }
            }
        }
        for (Map.Entry<String, String> e : notes(g).entrySet()) {
            // uses are counted even where they are not limited: what is left of a limited one stands with its permanent
            if (!e.getValue().equals(notes.get(e.getKey())) && !(e.getKey().contains("ctivations") && table(e.getKey(), g))) {
                rest.add("n" + e.getKey() + e.getValue());
            }
        }
        try {
            for (Map.Entry<?, ?> e : ((Map<?, ?>) WATCHERS.get(s)).entrySet()) {
                rest.add("w" + e.getKey() + count((Watcher) e.getValue()));
            }
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
        Collections.sort(rest);
        return b.append('\n').append(rest).toString();
    }

    /** Is there at least as much of every colour? */
    static boolean covers(Mana a, Mana b) {
        return a.getWhite() >= b.getWhite() && a.getBlue() >= b.getBlue() && a.getBlack() >= b.getBlack() && a.getRed() >= b.getRed() && a.getGreen() >= b.getGreen()
                && a.getColorless() >= b.getColorless() && a.getGeneric() >= b.getGeneric() && a.getAny() >= b.getAny();
    }

    private static String one(Permanent x, Game g) {
        StringBuilder b = new StringBuilder(x.getName());
        b.append(x.isTapped() ? "T" : "").append(x.isCreature(g) && x.hasSummoningSickness() ? "S" : "").append(x.isPhasedIn() ? "" : "P").append(x.isTransformed() ? "2" : "")
                .append(x.isFlipped() ? "F" : "").append(x.isFaceDown(g) ? "D" : "").append(x.isCopy() ? "C" : "").append(x.getControllerId().equals(x.getOwnerId()) ? "" : "o");
        b.append(x.getPower().getValue()).append('/').append(x.getToughness().getValue()).append('-').append(x.getDamage());
        for (CardType t : x.getCardType(g)) {
            b.append(t.ordinal());
        }
        b.append('a').append(x.getAbilities(g).size());
        for (Ability a : x.getAbilities(g)) {
            if (a instanceof ActivatedAbilityImpl u && u.getMaxMoreActivationsThisTurn(g) < 1000) {
                b.append('u').append(u.getMaxMoreActivationsThisTurn(g));
            }
        }
        for (Counter c : x.getCounters(g).values()) {
            b.append(c.getName()).append(c.getCount());
        }
        if (x.getAttachedTo() != null) {
            b.append('@').append(name(x.getAttachedTo(), g));
        }
        if (!x.getAttachments().isEmpty()) {
            b.append('+').append(names(x.getAttachments(), g, null));
        }
        if (!x.getImprinted().isEmpty()) {
            b.append('i').append(names(x.getImprinted(), g, null));
        }
        return b.append(x.isPlaneswalker(g) ? x.canLoyaltyBeUsed(g) : "").toString();
    }

    private static boolean table(String note, Game g) {
        for (Permanent x : g.getBattlefield().getAllPermanents()) {
            if (note.contains(x.getId().toString())) {
                return true;
            }
        }
        return false;
    }

    private static String name(UUID id, Game g) {
        return g.getObject(id) == null ? "?" : g.getObject(id).getName();
    }

    private static List<String> names(Collection<UUID> ids, Game g, Set<UUID> hidden) {
        List<String> res = new ArrayList<>();
        for (UUID id : ids) {
            res.add(hidden != null && hidden.contains(id) ? "?" : name(id, g));
        }
        Collections.sort(res);
        return res;
    }

    /** What a watcher has counted: its numbers and how much it has listed, whichever objects they belong to. Notes of what paid for something past are no count. */
    private static String count(Watcher w) {
        StringBuilder b = new StringBuilder(w.conditionMet() ? "!" : "");
        for (Field f : FIELDS.computeIfAbsent(w.getClass(), Same::fields)) {
            try {
                b.append(w instanceof AbilityResolvedWatcher && f.get(w) instanceof Map<?, ?> m ? often(m) : amount(f.get(w))).append(',');
            } catch (IllegalAccessException e) {
                throw new IllegalStateException(e);
            }
        }
        return b.toString();
    }

    /** How often abilities have resolved this turn: cards ask for the second or third time, so that beyond ten times it is all the same. */
    private static String often(Map<?, ?> m) {
        return m.values().stream().map(x -> String.valueOf(Math.min(10, ((Number) x).intValue()))).sorted().toList().toString();
    }

    private static String amount(Object o) {
        if (o instanceof Number || o instanceof Boolean || o instanceof Enum) {
            return String.valueOf(o);
        }
        if (o instanceof Collection<?> c) {
            return "" + c.size();
        }
        if (o instanceof Map<?, ?> m) {
            String[] all = m.values().stream().map(Same::amount).filter(x -> !x.equals("0") && !x.isEmpty()).sorted().toArray(String[]::new);
            return Arrays.toString(all);
        }
        return "";
    }

    private static Field[] fields(Class<?> c) {
        List<Field> res = new ArrayList<>();
        for (Class<?> k = c; k != null && k != Watcher.class; k = k.getSuperclass()) {
            for (Field f : k.getDeclaredFields()) {
                if (!Modifier.isStatic(f.getModifiers())) {
                    f.setAccessible(true);
                    res.add(f);
                }
            }
        }
        return res.toArray(new Field[0]);
    }
}
