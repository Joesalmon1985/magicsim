package mage.client.bridge;

/**
 * Commander AI Lab: the server, the recording spectator and the four seats of one worker in one JVM.
 *
 * <p>Nothing about them changes: the seats and the spectator are the same programs ({@link MultiSeatBridge},
 * {@code ObserverMain}), each logged in over its own loopback connection, and the server sends each seat its own view
 * only. They share what three JVMs held three times: loaded classes, compiled code, the card database and the heap's
 * slack. A seat's code never gets a reference to the server's objects; what it knows still arrives as bytes on its socket
 * (tests/test_one_process.py checks that the bridge package names no server class).
 *
 * <p>Usage: {@code java ... mage.client.bridge.LabNode <arguments of MultiSeatBridge>} with the system properties of all
 * three. Standard input is the spectator's: a line creates a table, its end stops the process.
 */
public final class LabNode {

    private LabNode() {
    }

    public static void main(String[] args) throws Exception {
        System.setProperty(MultiSeatBridge.IN_NODE, "true");
        // by name, so that this package has no reference to the server or the spectator
        start("mage.server.Main", new String[0]);          // returns when the server listens
        Thread seats = new Thread(() -> {
            try {
                MultiSeatBridge.main(args);
            } catch (Throwable e) {
                e.printStackTrace();
                System.exit(1);
            }
        }, "Lab-Seats");
        seats.setDaemon(true);
        seats.start();
        start("mage.client.observer.ObserverMain", new String[0]);
    }

    private static void start(String main, String[] args) throws Exception {
        Class.forName(main).getMethod("main", String[].class).invoke(null, (Object) args);
    }
}
