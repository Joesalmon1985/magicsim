package commanderlab;

import mage.cards.repository.CardInfo;
import mage.cards.repository.CardRepository;
import mage.cards.repository.CardScanner;
import mage.cards.repository.RepositoryUtil;

import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/**
 * Dumps XMage's static card data (public card text, not game state) for a list of names.
 * Usage: CardDump names.txt  (one card name per line, UTF-8)
 * Run with the working directory set to a folder that contains the XMage "db" folder.
 * Prints one JSON object per line on stdout: {"name":..., "found":true, ...}; logging goes to stderr.
 */
public final class CardDump {

    public static void main(String[] args) throws Exception {
        PrintStream out = new PrintStream(System.out, true, StandardCharsets.UTF_8);
        System.setOut(System.err);
        if (args.length < 1) {
            out.println("{\"error\":\"usage: CardDump names.txt\"}");
            System.exit(2);
        }
        RepositoryUtil.bootstrapLocalDb();
        if (CardRepository.instance.getNames().isEmpty()) {
            System.err.println("Card DB empty, scanning (slow)...");
            CardScanner.scan();
        }
        for (String raw : Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8)) {
            String name = raw.strip();
            if (name.isEmpty()) {
                continue;
            }
            CardInfo c = CardRepository.instance.findPreferredCoreExpansionCard(name);
            if (c == null) {
                c = CardRepository.instance.findCard(name);
            }
            StringBuilder sb = new StringBuilder("{");
            sb.append("\"query\":").append(q(name));
            if (c == null) {
                sb.append(",\"found\":false}");
                out.println(sb);
                continue;
            }
            sb.append(",\"found\":true");
            sb.append(",\"name\":").append(q(c.getName()));
            sb.append(",\"mana_cost\":").append(q(String.join("", c.getManaCosts(CardInfo.ManaCostSide.ALL))));
            sb.append(",\"mana_value\":").append(c.getManaValue());
            sb.append(",\"types\":").append(arr(c.getTypes().stream().map(Object::toString).toList()));
            sb.append(",\"subtypes\":").append(arr(c.getSubTypes().stream().map(Object::toString).toList()));
            sb.append(",\"supertypes\":").append(arr(c.getSupertypes().stream().map(Object::toString).toList()));
            sb.append(",\"power\":").append(q(c.getPower()));
            sb.append(",\"toughness\":").append(q(c.getToughness()));
            sb.append(",\"loyalty\":").append(q(c.getStartingLoyalty()));
            sb.append(",\"colors\":").append(q(c.getColor().toString()));
            sb.append(",\"rules\":").append(arr(c.getRules()));
            sb.append(",\"set\":").append(q(c.getSetCode()));
            sb.append(",\"number\":").append(q(c.getCardNumber()));
            sb.append(",\"double_faced\":").append(c.isDoubleFacedCard() || c.isDoubleFaced());
            sb.append(",\"second_side\":").append(q(c.isDoubleFacedCard() ? c.getDoubleFacedSecondSideName() : c.getSecondSideName()));
            sb.append(",\"split\":").append(c.isSplitCard());
            sb.append('}');
            out.println(sb);
        }
        out.flush();
        System.exit(0);
    }

    private static String arr(List<String> xs) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < xs.size(); i++) {
            if (i > 0) sb.append(',');
            sb.append(q(xs.get(i)));
        }
        return sb.append(']').toString();
    }

    private static String q(String s) {
        if (s == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        for (char ch : s.toCharArray()) {
            switch (ch) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (ch < 0x20) sb.append(String.format("\\u%04x", (int) ch));
                    else sb.append(ch);
                }
            }
        }
        return sb.append('"').toString();
    }
}
