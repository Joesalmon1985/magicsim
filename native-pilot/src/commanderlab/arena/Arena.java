package commanderlab.arena;

import mage.cards.decks.Deck;
import mage.cards.decks.importer.DeckImporter;
import mage.cards.repository.CardRepository;
import mage.cards.repository.CardScanner;
import mage.cards.repository.RepositoryUtil;
import mage.constants.MultiplayerAttackOption;
import mage.constants.RangeOfInfluence;
import mage.game.CommanderFreeForAll;
import mage.game.Game;
import mage.game.GameOptions;
import mage.game.events.TableEvent;
import mage.game.CommanderFreeForAllMatch;
import mage.game.match.Match;
import mage.game.match.MatchOptions;
import mage.game.mulligan.MulliganType;
import mage.players.Player;
import org.apache.log4j.Level;
import org.apache.log4j.Logger;

import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Whole Commander games in one process, without server or clients, between players that live in the engine.
 * <pre>Arena jobs.txt out.jsonl</pre>
 * A job is one line, tab separated: id, seed, greatest turn, greatest minutes, then four times "pilot|deck file".
 * Pilots: mad:SKILL, or a class name with a constructor (String, RangeOfInfluence, int), as "class:SKILL".
 * A job whose id stands in out.jsonl already is not played again. Started in a folder that holds the card database ("db").
 */
public final class Arena {

    private static final String MAD = "commanderlab.arena.Mad";

    private Arena() {
    }

    public static void main(String[] args) throws Exception {
        PrintStream log = System.out;
        Logger.getRootLogger().setLevel(Level.toLevel(System.getProperty("arena.log", "OFF")));
        RepositoryUtil.bootstrapLocalDb();
        if (CardRepository.instance.findCard("Island") == null) {
            CardScanner.scan();
        }
        Path out = Path.of(args[1]);
        String done = Files.exists(out) ? Files.readString(out) : "";
        for (String line : Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8)) {
            if (line.isBlank()) {
                continue;
            }
            String[] job = line.split("\t");
            if (done.contains("\"id\":\"" + job[0] + "\"")) {
                continue;
            }
            String result = play(job);
            log.println(result);
            if (!Boolean.getBoolean("arena.dry")) Files.writeString(out, result + "\n", StandardCharsets.UTF_8, StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        }
        System.exit(0);
    }

    static Player player(String kind, String name) throws Exception {
        String[] k = kind.split(":");
        String type = k[0].equals("mad") ? MAD : k[0].equals("idle") ? Idle.class.getName() : k[0];
        int skill = k.length > 1 ? Integer.parseInt(k[1]) : 1;
        return (Player) (type.equals("old") ? Variant.old() : Class.forName(type)).getConstructor(String.class, RangeOfInfluence.class, int.class).newInstance(name, RangeOfInfluence.ALL, skill);
    }

    static Game game(String[] job, List<Player> seats) throws Exception {
        CommanderFreeForAll game = new CommanderFreeForAll(MultiplayerAttackOption.MULTIPLE, RangeOfInfluence.ALL,
                MulliganType.GAME_DEFAULT.getMulligan(1), 40, 7);
        game.setNumPlayers(job.length - 4);
        Match match = new CommanderFreeForAllMatch(new MatchOptions("arena", "Commander Free For All", true));      // MAD asks each player for its match record
        GameOptions options = new GameOptions();
        options.randomSeed = Long.parseLong(job[1]);
        options.seatOrder = new ArrayList<>();
        for (int i = 4; i < job.length; i++) {
            String[] seat = job[i].split("\\|");
            mage.util.IdUtil.begin(options.randomSeed, "P" + (i - 3));      // each seat its own, or two decks with the same card would share its id
            Player p = player(seat[0], "P" + (i - 3));
            Deck deck = Deck.load(DeckImporter.importDeckFromFile(seat[1], false), true, false);
            options.seatOrder.add(p.getName());
            game.loadCards(deck.getCards(), p.getId());
            game.loadCards(deck.getSideboard(), p.getId());
            game.addPlayer(p, deck);
            match.addPlayer(p, deck);
            seats.add(p);
        }
        game.setGameOptions(options);
        if (Boolean.getBoolean("pilot.log")) {
            game.addTableEventListener(e -> {
                if (e.getEventType() == TableEvent.EventType.INFO) {
                    System.out.println("  T" + game.getTurnNum() + " " + String.valueOf(e.getMessage()).replaceAll("<[^>]*>", ""));
                }
            });
        }
        return game;
    }

    private static String play(String[] job) throws Exception {
        List<Player> seats = new ArrayList<>();
        mage.util.IdUtil.begin(Long.parseLong(job[1]), "setup");      // the same deal gives the same ids, and so the same order of choices
        Game game;
        try {
            game = game(job, seats);
        } finally {
            mage.util.IdUtil.restore(null);
        }
        int turns = Integer.parseInt(job[2]);
        long end = System.nanoTime() + (long) (Double.parseDouble(job[3]) * 60e9), from = System.nanoTime();
        AtomicReference<Throwable> wrong = new AtomicReference<>();
        StringBuilder outOrder = new StringBuilder();
        Thread t = new Thread(null, () -> {
            try {
                game.start(null);
            } catch (Throwable e) {
                wrong.set(e);
            }
        }, "GAME " + job[0], 64L << 20);
        t.setDaemon(true);
        t.start();
        String why = "won";
        boolean[] gone = new boolean[seats.size()];
        while (t.isAlive()) {
            t.join(50);
            for (int i = 0; i < gone.length; i++) {
                if (!gone[i] && seats.get(i).hasLost()) {
                    gone[i] = true;
                    outOrder.append(outOrder.length() == 0 ? "" : ",").append(i + 1).append("@").append(game.getTurnNum());
                }
            }
            if (game.getTurnNum() > turns) {
                why = "turns";
            } else if (System.nanoTime() > end) {
                why = "time";
            } else {
                continue;
            }
            game.end();
            t.join(40000);
            break;
        }
        int winner = 0;
        for (int i = 0; i < seats.size(); i++) {
            if (seats.get(i).hasWon() && why.equals("won")) {
                winner = i + 1;
            }
        }
        if (wrong.get() != null) {
            why = "error " + wrong.get();
            wrong.get().printStackTrace();
        } else if (winner == 0 && why.equals("won")) {
            why = "draw";
        }
        StringBuilder sb = new StringBuilder("{\"id\":\"" + job[0] + "\",\"seed\":" + job[1] + ",\"end\":\"" + why.replace('"', '\'').replace('\\', '/').replace('\n', ' ')
                + "\",\"winner\":" + winner + ",\"turns\":" + game.getTurnNum() + ",\"errors\":" + game.getTotalErrorsCount()
                + ",\"seconds\":" + (System.nanoTime() - from) / 1000000000L + ",\"out\":\"" + outOrder + "\",\"seats\":[");
        for (int i = 0; i < seats.size(); i++) {
            Player p = seats.get(i);
            String[] seat = job[i + 4].split("\\|");
            sb.append(i == 0 ? "" : ",").append("{\"pilot\":\"").append(seat[0]).append("\",\"deck\":\"")
                    .append(Path.of(seat[1]).getFileName().toString().replaceAll("(\\.resolved)?\\.(dck|txt)$", "")).append("\",\"life\":").append(p.getLife());
            if (p instanceof Told) {
                sb.append(",\"told\":").append(((Told) p).told());
            }
            sb.append('}');
        }
        return sb.append("]}").toString();
    }

    /** A player that has figures of its own to add to the result. */
    public interface Told {
        /** One JSON object. */
        String told();
    }
}
