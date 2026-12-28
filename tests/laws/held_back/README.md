# Held back

A quarter of the witnesses and pairs, chosen by `store.held_back(id)`, and the same quarter of the made variations. They show
whether a repair holds for cases nobody looked at while repairing.

**Who may run them:** the reviewer of a change. Whoever writes or repairs the pilot does not run them, open these files, or ask
for a case from them.

    python tests/laws/run.py --held-back [--adapter ...] [--out scores.json]

**How to report:** the printed table and nothing else: pass, asked and moot by family. No ids, no positions, no hint which card
or which answer. "payment-possible 9 of 11 held back" sends the author back to the law and to the open cases of that family.

A case that has been shown to an author is used up: move it to the open file and put a new one in its place.
