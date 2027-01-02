package commanderlab.pilot;

import mage.MageObject;
import mage.abilities.Ability;
import mage.abilities.mana.ActivatedManaAbilityImpl;
import mage.constants.CardType;
import mage.game.Game;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** What a card is for, read from its own rules text: no list of names. */
final class Profile {

    private static final Map<String, Profile> KNOWN = new ConcurrentHashMap<>();
    private static final Pattern ADD = Pattern.compile("add ((?:\\{[wubrgc0-9]+})+)");
    private static final Pattern LIFT = Pattern.compile("(?:whenever|if) you tap an? ([a-z ]*?) ?for mana,.*(?:add|produces)");
    private static final Pattern SEEK = Pattern.compile("search your library for ([a-z ,]*?) ?cards?\\b");
    private static final Pattern RAISE = Pattern.compile("(?:return|put) ([^.]*?)\\bcards?\\b(?: with mana value \\d+ or less)? from (?:your|a) graveyard (?:to|onto) (?:the battlefield|your hand)");
    private static final Pattern UPTO = Pattern.compile("mana value (\\d+) or less");
    private static final Pattern SYMBOL = Pattern.compile("\\{([wubrgc0-9]+)}");

    final String name;
    final String text;
    final int cost;
    final boolean land, creature, permanent, instant;
    /** Mana it gives each turn, and mana it gives once. */
    double mana, once;
    boolean draws, tutors, counters, removes, sweeps, wins, engine, free, haste, entersToWin;
    /** What kinds of card it can look for: each entry the words a card's type line must have, none at all for any card. */
    final List<String[]> seeks = new ArrayList<>();
    /** It can do so again and again from the table. */
    boolean seeksAgain;
    /** What it finds goes on top of the library: not for this turn. */
    boolean later;
    /** It makes other things give more mana: which (land, nonland, creature, permanent), and how much more each. */
    /** While it is on the table its owner's graveyard can be used like a hand. */
    boolean digs;
    /** What it brings back from its owner's graveyard: the words the card's type line must have (none for any card), or null; and up to what mana value. */
    String[] raises;
    int raisesTo = 99;
    /** Mana of each colour (WUBRG) it can give, and mana of each colour it costs. */
    final int[] gives = new int[5], asks = new int[5];
    /** Mana for which it gives a card as often as it is paid; 0: it does not. */
    int price;
    /** Tapped once it stays tapped, unless something is done about it. */
    final boolean stays;
    /** What it gives depends on what else is there. */
    boolean counts;
    String lifts;

    /** The mana it makes a turn as the table is now. */
    double makes(mage.game.permanent.Permanent p, Game game) {
        return counts ? Math.max(0.2, Math.min(15, Judge.yields(p, game))) : mana;
    }

    double lift;
    /** What it is worth in play, without power and toughness; and what it is worth in hand. */
    double play, hand;
    /** The same without what its mana cost alone suggests. */
    final double does;

    private static final String WUBRG = "WUBRG";

    private void colours(String rule) {
        if (rule.contains("discard your hand") || rule.contains("among")) {
            return;     // not for what is in hand; or only what others have
        }
        Matcher m = ADD.matcher(rule);
        int[] n = new int[5];
        if (m.find()) {
            Matcher s = SYMBOL.matcher(m.group(1));
            while (s.find()) {
                int k = WUBRG.indexOf(Character.toUpperCase(s.group(1).charAt(0)));
                if (k >= 0) {
                    n[k]++;
                }
            }
        } else if (rule.contains("color")) {
            java.util.Arrays.fill(n, rule.contains("two mana") ? 2 : rule.contains("three mana") ? 3 : 1);
        }
        for (int i = 0; i < 5; i++) {
            gives[i] = Math.max(gives[i], n[i]);
        }
    }

    private Profile(MageObject o, Game game) {
        name = o.getName();
        cost = o.getManaValue();
        land = o.isLand(game);
        creature = o.isCreature(game);
        instant = o.isInstant(game);
        permanent = !instant && !o.isSorcery(game);
        List<String> lines = new ArrayList<>();
        double extra = 0;
        if (o instanceof mage.cards.Card c) {
            for (String s : c.getManaCostSymbols()) {
                int k = s.length() == 3 ? WUBRG.indexOf(s.charAt(1)) : -1;
                if (k >= 0) {
                    asks[k]++;
                }
            }
        }
        for (Ability a : o.getAbilities()) {
            String rule = String.valueOf(a.getRule()).replaceAll("<[^>]*>", "").toLowerCase(Locale.ROOT);
            lines.add(rule);
            if (a instanceof ActivatedManaAbilityImpl) {
                double n = 1;
                Matcher m = ADD.matcher(rule);
                if (m.find()) {
                    n = 0;
                    Matcher s = SYMBOL.matcher(m.group(1));
                    while (s.find()) {
                        n += Character.isDigit(s.group(1).charAt(0)) ? Integer.parseInt(s.group(1)) : 1;
                    }
                } else if (rule.contains("two mana")) {
                    n = 2;
                } else if (rule.contains("three mana")) {
                    n = 3;
                }
                Matcher pay = Pattern.compile("^\\{([0-9])}").matcher(rule);
                if (pay.find()) {
                    n -= Integer.parseInt(pay.group(1));
                }
                if (rule.contains("sacrifice {this}") || rule.matches(".*sacrifice (this|" + Pattern.quote(name.toLowerCase(Locale.ROOT)) + ").*")) {
                    once = Math.max(once, n);
                } else {
                    mana = Math.max(mana, n);
                    counts |= rule.contains("for each") || rule.contains("equal to") || rule.contains("where x") || rule.contains("number of");
                }
                colours(rule);
                continue;
            }
            if (!permanent && !land) {
                Matcher gives = ADD.matcher(rule);
                if (gives.find()) {         // a ritual: what it gives beyond what it costs
                    double n = 0;
                    Matcher s = SYMBOL.matcher(gives.group(1));
                    while (s.find()) {
                        n += Character.isDigit(s.group(1).charAt(0)) ? Integer.parseInt(s.group(1)) : 1;
                    }
                    once = Math.max(once, n - cost);
                    colours(rule);
                }
            }
            boolean again = a.getAbilityType().isActivatedAbility() && !a.getAbilityType().name().equals("SPELL") || a.getAbilityType().isTriggeredAbility();
            boolean coming = rule.contains("enters") && !rule.contains("whenever");
            if (rule.contains("draw") && rule.contains("card") || rule.contains("top") && rule.matches(".*put (that|those|the) cards? into your hand.*")) {
                draws = true;
                boolean bought = rule.matches("^[^.:]*\\{[0-9wubrgx].*?: .*");       // each card costs mana
                if (again && !coming && bought && a.getAbilityType().isActivatedAbility()) {
                    price = Math.max(1, a.getManaCosts().manaValue());
                }
                extra += !again || coming ? 1 : bought ? 3 : rule.contains("opponent") || rule.contains("pay 1 life") ? 9 : 6;
                engine |= again && !coming;
            }
            if (rule.contains("search your library")) {
                tutors = true;
                if (land) {
                    java.util.Arrays.fill(gives, 1);        // it fetches what is missing
                }
                if (rule.contains("as many times as you choose, you may pay")) {
                    seeks.add(new String[0]);       // it goes through the library until it finds it
                    tutors = true;
                }
                Matcher what = SEEK.matcher(rule);
                if (what.find()) {
                    for (String kind : what.group(1).replaceAll("\\b(basic|permanent|nonland|up to|one|two|three|x|a|an|and|with|different|names?)\\b", " ").split("\\bor\\b|,")) {
                        seeks.add(kind.trim().isEmpty() ? new String[0] : kind.trim().split("\\s+"));
                    }
                    seeksAgain |= again && !coming && permanent && !rule.contains("sacrifice {this}");
                }
                extra += again && !coming ? 6 : 1;
                engine |= again && !coming;
            }
            if (rule.contains("treasure")) {
                extra += again && !coming ? 4 : 1;
                engine |= again && !coming;
            }
            if (rule.contains("win the game") || rule.contains("loses the game")) {
                wins = true;
                entersToWin |= coming;
            }
            if (rule.contains("opponent") && (rule.contains("can't") || rule.contains("cost") && rule.contains("more"))) {
                extra += 5;
                engine = true;
            }
            if (rule.contains("whenever") || rule.contains("at the beginning of")) {
                extra += rule.contains("combat damage") ? 0.5 : 2;       // it has to get through first
                engine = true;
            } else if (again && !coming) {
                extra += 1.5;
            } else if (a.getAbilityType().name().equals("STATIC")) {
                extra += rule.length() < 16 ? 0.7 : 1.5;
            }
            haste |= rule.equals("haste");
            Matcher more = LIFT.matcher(rule);
            if (more.find()) {
                lifts = more.group(1).contains("nonland") ? "nonland" : more.group(1).contains("land") || more.group(1).contains("forest") || more.group(1).contains("swamp") ? "land"
                        : more.group(1).contains("creature") ? "creature" : "permanent";
                lift = rule.contains("three times") ? 2 : 1;
            }
        }
        text = String.join("\n", lines);
        stays = permanent && text.contains("{this} doesn't untap during your untap step");
        later = text.contains("on top in any order") || text.contains("card on top") || text.contains("on top of your library");
        counters = text.contains("counter target");
        removes = text.contains("destroy target") || text.contains("exile target") || text.contains("damage to any target") || text.contains("damage to target")
                || text.contains("return target") && text.contains("owner's hand");
        sweeps = text.contains("destroy all") || text.contains("exile all") || text.contains("return all") || text.contains("each creature");
        free = cost == 0 || text.contains("rather than pay") || text.contains("without paying its mana cost");
        digs = permanent && (text.contains("graveyard has escape") || text.matches("(?s).*(cast|play) [^.]*from your graveyard.*") && !text.contains("cast {this} from your graveyard") && !text.contains("this card from your graveyard"));
        Matcher up = RAISE.matcher(text);
        while (!land && raises == null && up.find()) {
            String kinds = up.group(1).replaceAll("\\b(up to|target|a|an|another|one|two|three|x|or|nonlegendary|noncreature|nonland|card|cards|permanent|with|your|those)\\b|[^a-z ]", " ").trim();
            raises = kinds.isEmpty() ? new String[0] : kinds.split(" +");
            Matcher most = UPTO.matcher(up.group());
            raisesTo = most.find() ? Integer.parseInt(most.group(1)) : 99;
        }
        extra = Math.min(extra, 15);
        does = extra;
        play = land ? 0 : Math.max(extra, permanent ? cost * 1.1 : 0) + (o.getCardType(game).contains(CardType.PLANESWALKER) ? 4 : 0);
        hand = land ? 3 : 3 + Math.min(5, cost * 0.5) + (tutors ? 4 : 0) + (draws ? 1.5 : 0) + (counters ? 4.5 : 0) + (removes ? 3 : 0) + (free ? 1.5 : 0)
                + (wins ? 3 : 0) + (mana > 0 || once > 0 ? 2 : 0);
    }

    static Profile of(MageObject o, Game game) {
        Profile p = KNOWN.get(o.getName());
        if (p == null || p.land != o.isLand(game) && !p.creature) {
            p = new Profile(o, game);
            KNOWN.put(o.getName(), p);
        }
        return p;
    }
}
