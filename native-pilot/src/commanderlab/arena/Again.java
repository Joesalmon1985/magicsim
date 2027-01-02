package commanderlab.arena;

import commanderlab.pilot.NativePilot;
import mage.cards.repository.CardScanner;

import java.nio.file.Path;

/** Kept games (-Dpilot.snaps) thought about again: Again file...; with -Dagain.blind=N, also in N games that look the same to the player. */
public final class Again {

    public static void main(String[] args) throws Exception {
        CardScanner.scan();
        for (String f : args) {
            String said;
            try {
                said = Integer.getInteger("again.blind", 0) > 0 ? NativePilot.blind(Path.of(f), Integer.getInteger("again.blind")) : NativePilot.again(Path.of(f));
            } catch (Exception e) {
                said = "not read: " + e;
            }
            System.out.println(Path.of(f).getFileName() + "\t" + said);
        }
        System.exit(0);
    }
}
