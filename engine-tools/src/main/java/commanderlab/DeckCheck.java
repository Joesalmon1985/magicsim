package commanderlab;

import mage.cards.decks.Deck;
import mage.cards.decks.DeckCardInfo;
import mage.cards.decks.DeckCardLists;
import mage.cards.decks.DeckValidator;
import mage.cards.decks.DeckValidatorError;
import mage.cards.decks.importer.DeckImporter;
import mage.cards.repository.CardRepository;
import mage.cards.repository.CardScanner;
import mage.cards.repository.RepositoryUtil;
import mage.deck.Commander;

import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Validates one XMage .dck file against the Commander rules, the way the server would.
 * Usage: DeckCheck deck.dck [--type "Variant Magic - Commander"] [--write-resolved out.dck]
 * Run with the working directory set to a folder that contains the XMage "db" folder.
 * Prints one JSON object on stdout; all logging goes to stderr.
 */
public final class DeckCheck {

    public static void main(String[] args) throws Exception {
        PrintStream out = new PrintStream(System.out, true, StandardCharsets.UTF_8);
        System.setOut(System.err); // keep stdout clean for the JSON

        String path = null;
        String resolvedOut = null;
        for (int i = 0; i < args.length; i++) {
            if (args[i].equals("--write-resolved")) {
                resolvedOut = args[++i];
            } else if (args[i].equals("--type")) {
                i++; // only Commander is supported; accepted for forward compatibility
            } else {
                path = args[i];
            }
        }
        if (path == null) {
            out.println("{\"error\":\"usage: DeckCheck deck.dck [--write-resolved out.dck]\"}");
            System.exit(2);
        }

        RepositoryUtil.bootstrapLocalDb();
        if (CardRepository.instance.getContentVersionConstant() < 0 || cardDbEmpty()) {
            System.err.println("Card DB empty, scanning (slow)...");
            CardScanner.scan();
        }

        StringBuilder messages = new StringBuilder();
        DeckCardLists lists = DeckImporter.importDeckFromFile(path, messages, false);

        List<String> unknown = new ArrayList<>();
        Matcher m = Pattern.compile("ERROR, can't find card \\[(.*?)\\]").matcher(messages);
        while (m.find()) {
            unknown.add(m.group(1));
        }

        Deck deck = Deck.load(lists, true, false);

        List<String> commanders = new ArrayList<>();
        for (var c : deck.getSideboard()) {
            commanders.add(c.getName());
        }

        List<DeckValidatorError> errors = new ArrayList<>();
        boolean legal = false;
        String validatorFailure = null;
        try {
            DeckValidator validator = new Commander();
            legal = validator.validate(deck);
            errors.addAll(validator.getErrorsList());
        } catch (Throwable t) {
            validatorFailure = t.toString();
        }
        if (!unknown.isEmpty()) {
            legal = false;
        }

        if (resolvedOut != null) {
            writeResolved(lists, resolvedOut);
        }

        StringBuilder sb = new StringBuilder("{");
        sb.append("\"legal\":").append(legal && validatorFailure == null);
        sb.append(",\"card_count\":").append(deck.getCards().size() + deck.getSideboard().size());
        sb.append(",\"main_count\":").append(deck.getCards().size());
        sb.append(",\"commanders\":").append(strArray(commanders));
        sb.append(",\"unknown_cards\":").append(strArray(unknown));
        sb.append(",\"errors\":[");
        for (int i = 0; i < errors.size(); i++) {
            DeckValidatorError e = errors.get(i);
            if (i > 0) sb.append(',');
            sb.append("{\"type\":").append(q(e.getErrorType().toString()))
                    .append(",\"group\":").append(q(e.getGroup()))
                    .append(",\"message\":").append(q(e.getMessage())).append('}');
        }
        sb.append("]");
        sb.append(",\"import_messages\":").append(q(messages.toString()));
        if (validatorFailure != null) {
            sb.append(",\"validator_failure\":").append(q(validatorFailure));
        }
        sb.append('}');
        out.println(sb);
        out.flush();
        System.exit(0); // H2 / scheduler threads would otherwise keep the JVM alive
    }

    private static boolean cardDbEmpty() {
        return CardRepository.instance.getNames().isEmpty();
    }

    private static void writeResolved(DeckCardLists lists, String file) throws Exception {
        Map<String, Integer> main = new LinkedHashMap<>();
        Map<String, Integer> side = new LinkedHashMap<>();
        fill(lists.getCards(), main);
        fill(lists.getSideboard(), side);
        StringBuilder sb = new StringBuilder();
        if (lists.getName() != null && !lists.getName().isEmpty()) {
            sb.append("NAME:").append(lists.getName()).append('\n');
        }
        main.forEach((k, v) -> sb.append(v).append(' ').append(k).append('\n'));
        side.forEach((k, v) -> sb.append("SB: ").append(v).append(' ').append(k).append('\n'));
        Files.writeString(Path.of(file), sb.toString(), StandardCharsets.UTF_8);
    }

    private static void fill(List<DeckCardInfo> cards, Map<String, Integer> into) {
        for (DeckCardInfo c : cards) {
            String key = "[" + c.getSetCode() + ":" + c.getCardNumber() + "] " + c.getCardName();
            into.merge(key, 1, Integer::sum);
        }
    }

    private static String strArray(List<String> l) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < l.size(); i++) {
            if (i > 0) sb.append(',');
            sb.append(q(l.get(i)));
        }
        return sb.append(']').toString();
    }

    private static String q(String s) {
        if (s == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c)); else sb.append(c);
            }
        }
        return sb.append('"').toString();
    }
}
