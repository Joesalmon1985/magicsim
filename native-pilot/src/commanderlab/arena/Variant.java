package commanderlab.arena;

import java.io.File;
import java.io.IOException;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.HashMap;
import java.util.Map;

/**
 * The pilot a second time in the same game, from another build or with other settings: -Darena.old=FOLDER[;key=value...]. Its classes are loaded from that
 * folder by a loader of their own, so that both keep their own settings and counts; the engine is shared.
 */
final class Variant extends URLClassLoader {

    private static final String PILOT = "commanderlab.pilot.";
    private static Class<?> old;

    private Variant(File folder) throws IOException {
        super(new URL[]{folder.toURI().toURL()}, Variant.class.getClassLoader());
    }

    @Override
    protected Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
        synchronized (getClassLoadingLock(name)) {
            Class<?> c = findLoadedClass(name);
            return c != null ? c : name.startsWith(PILOT) ? findClass(name) : super.loadClass(name, resolve);
        }
    }

    static synchronized Class<?> old() throws Exception {
        if (old == null) {
            String[] said = System.getProperty("arena.old").split(";");
            File folder = new File(said[0]);
            Map<String, String> before = new HashMap<>();
            for (int i = 1; i < said.length; i++) {
                String[] kv = said[i].split("=", 2);
                before.put(kv[0], System.setProperty(kv[0], kv[1]));
            }
            before.put("pilot.snaps", System.clearProperty("pilot.snaps"));
            Variant v = new Variant(folder);
            // settings are read when a class is first used: all of them now, while they are set
            for (String f : new File(folder, PILOT.replace('.', '/')).list((d, n) -> n.endsWith(".class"))) {
                Class.forName(PILOT + f.substring(0, f.length() - 6), true, v);
            }
            before.forEach((k, was) -> {
                if (was == null) {
                    System.clearProperty(k);
                } else {
                    System.setProperty(k, was);
                }
            });
            old = v.loadClass(PILOT + "NativePilot");
        }
        return old;
    }
}
