package mage.client.bridge;

import mage.cards.decks.DeckCardLists;
import mage.cards.repository.CardScanner;
import mage.players.net.UserData;
import mage.players.net.UserGroup;
import mage.players.net.UserSkipPrioritySteps;
import mage.remote.Connection;
import mage.remote.Session;
import mage.remote.SessionImpl;
import org.apache.log4j.Logger;

import java.io.IOException;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Commander AI Lab, P5: several bridge seats in one JVM (keepAlive mode only).
 *
 * <p>Each seat is exactly what {@link BridgeClient#main} builds for one seat: its own
 * {@link BridgeMageClient}, its own {@link SessionImpl} (its own server login and callback
 * channel, so the server sends it only that seat's views), its own callback handler and its own
 * MCP HTTP server on its own port. The seats share only the JVM: classes, the JIT, the read-only
 * card repository. The bridge package has no mutable static state, so no seat can see another
 * seat's hidden information through this process.
 *
 * <p>Lives in package {@code mage.client.bridge} to reuse the bridge's package-level helpers;
 * {@code tryJoinTable} is private and is reached by reflection.
 *
 * <p>Usage: {@code java ... mage.client.bridge.MultiSeatBridge --server H --port P
 * --seat NAME=MCPPORT [--seat NAME=MCPPORT ...]}. Optional system properties:
 * {@code xmage.bridge.maxInteractionsPerTurn}, {@code xmage.bridge.errorlogDir} (one
 * {@code NAME-errors.log} per seat). The process exits when stdin closes.
 */
public final class MultiSeatBridge {

    private static final Logger logger = Logger.getLogger(MultiSeatBridge.class);
    private static final int PING_INTERVAL_MS = 20000;
    /** Set by {@link LabNode}: standard input belongs to the spectator, and the process ends with it. */
    static final String IN_NODE = "lab.node";

    private record Seat(String name, int mcpPort, BridgeMageClient client, Session session, McpServer mcp) {
    }

    private MultiSeatBridge() {
    }

    public static void main(String[] args) throws Exception {
        String server = "localhost";
        int port = 17171;
        List<String[]> seatSpecs = new ArrayList<>();
        for (int i = 0; i < args.length - 1; i += 2) {
            switch (args[i]) {
                case "--server" -> server = args[i + 1];
                case "--port" -> port = Integer.parseInt(args[i + 1]);
                case "--seat" -> seatSpecs.add(args[i + 1].split("=", 2));
                default -> throw new IllegalArgumentException("unknown argument " + args[i]);
            }
        }
        if (seatSpecs.isEmpty()) {
            throw new IllegalArgumentException("at least one --seat NAME=MCPPORT is required");
        }
        CardScanner.scanned = true; // lazy card loading, as BridgeClient does

        Method tryJoinTable = BridgeClient.class.getDeclaredMethod("tryJoinTable",
                Session.class, UUID.class, String.class, DeckCardLists.class, UUID.class);
        tryJoinTable.setAccessible(true);

        List<Seat> seats = new ArrayList<>();
        for (String[] spec : seatSpecs) {
            seats.add(startSeat(spec[0], Integer.parseInt(spec[1]), server, port, tryJoinTable));
        }
        logger.info("MultiSeatBridge: " + seats.size() + " seats connected and serving MCP");

        AtomicBoolean stdinClosed = new AtomicBoolean(false);
        if (!Boolean.getBoolean(IN_NODE)) Thread.ofVirtual().name("MCP-Stdin-Watcher").start(() -> {
            try {
                while (System.in.read() != -1) {
                    // drain
                }
            } catch (IOException ignored) {
            }
            stdinClosed.set(true);
        });
        long lastPing = System.currentTimeMillis();
        while (!stdinClosed.get()) {
            Thread.sleep(1000);
            if (System.currentTimeMillis() - lastPing >= PING_INTERVAL_MS) {
                for (Seat s : seats) {
                    s.session().ping();
                }
                lastPing = System.currentTimeMillis();
            }
        }
        logger.info("Stdin closed, shutting down " + seats.size() + " seats");
        for (Seat s : seats) {
            s.mcp().stop();
            s.client().stop();
        }
        System.exit(0);
    }

    private static Seat startSeat(String username, int mcpPort, String server, int port, Method tryJoinTable) {
        BridgeMageClient client = new BridgeMageClient(username);
        Session session = new SessionImpl(client);
        client.setSession(session);
        BridgeCallbackHandler handler = client.getCallbackHandler();
        handler.setKeepAliveAfterGame(true);
        String errorDir = System.getProperty("xmage.bridge.errorlogDir");
        if (errorDir != null && !errorDir.isEmpty()) {
            handler.setErrorLogPath(errorDir + java.io.File.separator + username + "-errors.log");
        }
        Integer maxInteractions = BridgeClient.getOptionalIntProperty("xmage.bridge.maxInteractionsPerTurn");
        if (maxInteractions != null) {
            handler.setMaxInteractionsPerTurn(maxInteractions);
        }

        Connection connection = new Connection();
        connection.setHost(server);
        connection.setPort(port);
        connection.setUsername(username);
        connection.setPassword("");
        connection.setProxyType(Connection.ProxyType.NONE);
        connection.setSocketWriteTimeout(30000);
        connection.setNumberOfCallRetries(3);
        // identical to BridgeClient.main
        connection.setUserData(new UserData(UserGroup.PLAYER, 0, true, false, new UserSkipPrioritySteps(), "world",
                false, true, true, false, false, true, 1, true, false, ""));
        if (!session.connectStart(connection)) {
            throw new IllegalStateException(username + ": failed to connect: " + session.getLastError());
        }
        UUID roomId = session.getMainRoomId();
        if (roomId == null) {
            throw new IllegalStateException(username + ": no main room");
        }
        handler.setJoinHandler((deckPath, targetTableId) -> {
            DeckCardLists deck = BridgeClient.loadDeck(deckPath);
            try {
                return (UUID) tryJoinTable.invoke(null, session, roomId, client.getUsername(), deck, targetTableId);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException(e);
            }
        });
        McpServer mcp = new McpServer(client, true);
        Thread.ofVirtual().name("MCP-Server-" + username).start(() -> mcp.start(mcpPort));
        logger.info("Seat " + username + " connected; MCP on port " + mcpPort);
        return new Seat(username, mcpPort, client, session, mcp);
    }
}
