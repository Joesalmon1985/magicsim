# Joe's decks

The owner's own four Commander decks, from his playtest notes (`decklists current.txt`), converted
to plain decklists the lab reads (a `Commander` section and a `Deck` section).

| File | Commander |
|---|---|
| urdragon.txt | The Ur-Dragon |
| licia.txt | Licia, Sanguine Tribune |
| morcant.txt | High Perfect Morcant |
| oloro.txt | Oloro, Ageless Ascetic |

All four pass XMage's own Commander legality check (`.\lab.cmd deck check decks\joe\*.txt`).

One substitution: the Ur-Dragon list has *Search for the Frozen Esper*, which this XMage build
does not know. The owner's card notes say it plays as Nature's Claim ({G} instant: destroy target
artifact or enchantment, its controller gains 4 life), so the file uses Nature's Claim.

`configs/joe-decks-native.toml` plays the four against each other with XMage's native AI.
