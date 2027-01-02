package commanderlab.pilot;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Every decision inside an action (a target, a mode, an X, a yes or no), in order. A simulation records what was on offer
 * and what was taken; giving the first entries of a recording back as the script, with another last entry, is how another
 * way to play the same action is tried. The player in the real game reads the script of the line it has chosen.
 */
final class Tape {

    /** What was on offer once, best guess first in {@code order}. */
    static final class Point {
        String kind;
        List<String> ids;
        List<String> names;
        double[] scores;
        int pick;
    }

    /** One decision, as it is remembered: by the object if it is still there, otherwise by its name. */
    record Entry(String kind, String id, String name) {
    }

    final List<Entry> script;
    final List<Point> points = new ArrayList<>();
    private int at;
    /** What was answered last to the same question: asked again and again, it gets the same answer unless the script says otherwise. */
    private final Map<String, String> habit = new HashMap<>();

    Tape(List<Entry> script) {
        this.script = script;
    }

    int pick(String kind, List<String> ids, List<String> names, double[] scores) {
        int best = 0;
        for (int i = 1; i < scores.length; i++) {
            if (scores[i] > scores[best]) {
                best = i;
            }
        }
        int pick = scripted(kind, ids, names);
        if (pick < 0) {
            pick = best;
            if (kind.startsWith("use:") && habit.containsKey(kind)) {
                pick = Math.max(0, ids.indexOf(habit.get(kind)));
            }
        }
        if (kind.startsWith("use:")) {
            habit.put(kind, ids.get(pick));
        }
        Point p = new Point();
        p.kind = kind;
        p.ids = ids;
        p.names = names;
        p.scores = scores;
        p.pick = pick;
        points.add(p);
        return pick;
    }

    private int scripted(String kind, List<String> ids, List<String> names) {
        for (int i = at; i < script.size(); i++) {
            Entry e = script.get(i);
            if (e.kind.equals(kind)) {
                int found = ids.indexOf(e.id);
                if (found < 0) {
                    found = names.indexOf(e.name);
                }
                if (found >= 0) {
                    at = i + 1;
                }
                return found;
            }
        }
        return -1;
    }

    List<Entry> taken(int upTo) {
        List<Entry> res = new ArrayList<>();
        for (Point p : points.subList(0, upTo)) {
            res.add(new Entry(p.kind, p.ids.get(p.pick), p.names.get(p.pick)));
        }
        return res;
    }

    /** The recording up to this point, and there the other choice. */
    List<Entry> instead(int point, int pick) {
        List<Entry> res = taken(point);
        Point p = points.get(point);
        res.add(new Entry(p.kind, p.ids.get(pick), p.names.get(pick)));
        return res;
    }
}
