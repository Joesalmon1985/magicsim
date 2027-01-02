package commanderlab.arena;

import commanderlab.pilot.NativePilot;
import mage.cards.Card;
import mage.cards.decks.Deck;
import mage.cards.decks.importer.DeckImporter;
import mage.cards.repository.CardInfo;
import mage.cards.repository.CardRepository;
import mage.cards.repository.RepositoryUtil;
import mage.constants.MultiplayerAttackOption;
import mage.constants.PhaseStep;
import mage.constants.RangeOfInfluence;
import mage.game.CommanderFreeForAll;
import mage.game.Game;
import mage.game.GameOptions;
import mage.game.PutToBattlefieldInfo;
import mage.game.mulligan.MulliganType;
import mage.player.ai.ComputerPlayer;
import mage.players.Player;
import org.apache.log4j.Level;
import org.apache.log4j.Logger;

import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * Set positions in which the turn can be won, played for real by the pilot against three players who do nothing.
 * <pre>Puzzle puzzles.txt deck.dck out.txt skill [part of parts]</pre>
 * One puzzle a line, tab separated: name, hand, battlefield, graveyard (cards parted by "; "), and another deck of
 * the same folder if it is to be that one, and what the next player has on the table to answer with. The deck fills the libraries.
 */
public final class Puzzle {

    /** The pilot, who finds the position on the table in its first main phase. */
    public static final class Solver extends NativePilot {
        private String[] set;
        boolean done;
        int seen;

        Solver(String[] set, int skill) {
            super("P1", RangeOfInfluence.ALL, skill);
            this.set = set;
        }

        Solver(Solver other) {
            super(other);
            this.set = other.set;
            this.done = other.done;
        }

        @Override
        public Solver copy() {
            return new Solver(this);
        }

        @Override
        public boolean chooseMulligan(Game game) {
            return false;
        }

        @Override
        public boolean priority(Game game) {
            if (!done && game.isActivePlayer(getId()) && game.getTurnStepType() == PhaseStep.PRECOMBAT_MAIN) {
                done = true;
                for (Card c : getHand().getCards(game)) {
                    getLibrary().putOnBottom(c, game);
                }
                getHand().clear();
                // a deck has one of each: what the position puts somewhere is not in the library or the command zone as well
                for (int i = 1; i < set.length && i < 4; i++) {
                    for (String n : set[i].split("; ")) {
                        List<Card> own = new ArrayList<>(getLibrary().getCards(game));
                        getCommandersIds().forEach(id -> own.add(game.getCard(id)));
                        own.stream().filter(c -> c != null && !c.isBasic(game) && c.getName().equals(n.strip())).findFirst().ifPresent(c -> {
                            getLibrary().remove(c.getId(), game);
                            game.getState().getCommand().removeIf(o -> o.getSourceId().equals(c.getId()));
                            game.setZone(c.getId(), mage.constants.Zone.OUTSIDE);
                        });
                    }
                }
                List<PutToBattlefieldInfo> table = new ArrayList<>();
                cards(set, 2).forEach(c -> table.add(new PutToBattlefieldInfo(c, false)));
                game.cheat(getId(), new ArrayList<>(), cards(set, 1), table, cards(set, 3), new ArrayList<>(), new ArrayList<>());
                if (set.length > 5) {
                    List<PutToBattlefieldInfo> other = new ArrayList<>();
                    cards(set, 5).forEach(c -> other.add(new PutToBattlefieldInfo(c, false)));
                    game.cheat(game.getOpponents(getId()).iterator().next(), new ArrayList<>(), new ArrayList<>(), other, new ArrayList<>(), new ArrayList<>(), new ArrayList<>());
                }
                game.getBattlefield().getAllActivePermanents(getId()).forEach(p -> p.beginningOfTurn(game));
                game.applyEffects();
                relearn();
            }
            return super.priority(game);
        }
    }

    private static List<Card> cards(String[] set, int i) {
        List<Card> res = new ArrayList<>();
        if (set.length > i) {
            for (String n : set[i].split("; ")) {
                if (!n.isBlank()) {
                    CardInfo c = CardRepository.instance.findCard(n.strip());
                    if (c == null) {
                        throw new IllegalArgumentException("no card " + n);
                    }
                    res.add(c.createCard());
                }
            }
        }
        return res;
    }

    public static void main(String[] args) throws Exception {
        PrintStream log = System.out;
        Logger.getRootLogger().setLevel(Level.toLevel(System.getProperty("arena.log", "OFF")));
        RepositoryUtil.bootstrapLocalDb();
        StringBuilder out = new StringBuilder();
        int part = args.length > 4 ? Integer.parseInt(args[4]) : 0, parts = args.length > 5 ? Integer.parseInt(args[5]) : 1, n = 0;
        for (String line : Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8)) {
            if (line.isBlank() || n++ % parts != part) {
                continue;
            }
            String[] set = line.split("\t");
            String res;
            long from = System.nanoTime();
            try {
                res = play(set, args[1], Integer.parseInt(args[3]));
            } catch (Throwable e) {
                res = "error\t" + e;
            }
            String said = res.split("\t")[0] + "\t" + set[0] + "\t" + (System.nanoTime() - from) / 1000000 + "\t" + res.replaceFirst("^[^\t]*\t?", "") + "\n";
            log.print(said);
            out.append(said);
            Files.writeString(Path.of(args[2]), out, StandardCharsets.UTF_8);
        }
        System.out.println("audit: " + commanderlab.pilot.NativePilot.audit());
        System.exit(0);
    }

    private static String play(String[] set, String deckFile, int skill) throws Exception {
        CommanderFreeForAll game = new CommanderFreeForAll(MultiplayerAttackOption.MULTIPLE, RangeOfInfluence.ALL, MulliganType.GAME_DEFAULT.getMulligan(1), 40, 7);
        game.setNumPlayers(4);
        GameOptions options = new GameOptions();
        options.randomSeed = 7;
        options.seatOrder = List.of("P1", "P2", "P3", "P4");
        mage.util.IdUtil.begin(options.randomSeed, "setup");      // the same position is thought about in the same order every time
        Solver me = new Solver(set, skill);
        for (int i = 0; i < 4; i++) {
            mage.util.IdUtil.begin(options.randomSeed, "P" + (i + 1));
            Player p = i == 0 ? me : set.length > 5 ? new Idle("P" + (i + 1), RangeOfInfluence.ALL, 0) : new ComputerPlayer("P" + (i + 1), RangeOfInfluence.ALL);
            String from = set.length > 4 ? Path.of(deckFile).resolveSibling(set[4] + ".resolved.dck").toString() : deckFile;
            Deck deck = Deck.load(DeckImporter.importDeckFromFile(from, false), true, false);
            game.loadCards(deck.getCards(), p.getId());
            game.loadCards(deck.getSideboard(), p.getId());
            game.addPlayer(p, deck);
        }
        mage.util.IdUtil.restore(null);
        game.setGameOptions(options);
        game.setStartingPlayerId(me.getId());
        Thread t = new Thread(null, () -> game.start(me.getId()), "GAME puzzle", 64L << 20);
        t.setDaemon(true);
        t.start();
        long end = System.nanoTime() + 480000000000L;
        while (t.isAlive() && (game.getTurnNum() < 2 || me.getId().equals(game.getActivePlayerId())) && System.nanoTime() < end) {
            t.join(20);
        }
        boolean won = me.hasWon();
        game.end();
        t.join(3000);
        return (won ? "won" : me.loops() > 0 ? "loop" : "no") + "\t" + me.told();
    }
}
