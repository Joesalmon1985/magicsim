package commanderlab.arena;

import commanderlab.pilot.NativePilot;
import mage.cards.repository.CardScanner;

import java.nio.file.Path;

/** Kept games (-Dpilot.snaps) thought about again: Again file... */
public final class Again {

    public static void main(String[] args) throws Exception {
        CardScanner.scan();
        for (String f : args) {
            System.out.println(Path.of(f).getFileName() + "\t" + NativePilot.again(Path.of(f)));
        }
        System.exit(0);
    }
}
