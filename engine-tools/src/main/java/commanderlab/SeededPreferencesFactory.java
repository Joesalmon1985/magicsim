package commanderlab;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Properties;
import java.util.prefs.Preferences;
import java.util.prefs.PreferencesFactory;

/**
 * In-memory java.util.prefs, pre-filled from a properties file.
 *
 * The Commander Lab GUI client is launched with
 *   -Djava.util.prefs.PreferencesFactory=commanderlab.SeededPreferencesFactory
 *   -Dcommanderlab.prefs.seed=C:\...\client-prefs.properties
 * The seed file is a read-only snapshot of the owner's own XMage client settings (stops, sizes,
 * rendering) with a few overrides (server, port, user name, private image folder). Every change
 * the client makes lives in memory and dies with the process, so the owner's real preferences
 * (the Windows registry node HKCU\Software\JavaSoft\Prefs\mage\client) are never written.
 *
 * Seed keys are "node path|key", for example "mage/client|cardImagesPath".
 */
public final class SeededPreferencesFactory implements PreferencesFactory {

    public static final String SEED_PROPERTY = "commanderlab.prefs.seed";

    private static final Preferences USER = new MemoryPreferencesFactory.Node(null, "");
    private static final Preferences SYSTEM = new MemoryPreferencesFactory.Node(null, "");

    static {
        String seed = System.getProperty(SEED_PROPERTY, "");
        if (!seed.isEmpty()) {
            load(Paths.get(seed));
        }
    }

    static void load(Path file) {
        Properties props = new Properties();
        try (InputStream in = Files.newInputStream(file)) {
            props.load(in);
        } catch (IOException e) {
            System.err.println("commanderlab: cannot read preference seed " + file + ": " + e);
            return;
        }
        for (String name : props.stringPropertyNames()) {
            int bar = name.indexOf('|');
            if (bar <= 0) {
                continue;
            }
            USER.node(name.substring(0, bar)).put(name.substring(bar + 1), props.getProperty(name));
        }
    }

    @Override
    public Preferences userRoot() {
        return USER;
    }

    @Override
    public Preferences systemRoot() {
        return SYSTEM;
    }
}
