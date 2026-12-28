# Missing words, first half of the cards (Abrupt Decay to Marvin)

100 cards, files `commander_lab/pilot/cards/a_*.py`. What no word could say is `Unsaid` there. Proposed words, general
form first; the most useful ones for play come first.

## Words that change what the pilot can do

| Proposed word | Says | Cards |
|---|---|---|
| `AddMana(any=1, among="own permanents", each=True)` | one mana of **each** colour in `among`, not one of our choice | Bloom Tender |
| `AbilitiesOf(what, zone, given_to)` (static) | this permanent, or permanents that match, have all activated abilities of the cards that match | Marvin (our creatures), Agatha's Soul Cauldron (creature cards exiled with it, for our creatures with a +1/+1 counter) |
| `SearchSplit(count, taken, to, rest, different_names)` | find several; an opponent chooses `taken` of them for `to`, the others go to `rest` | Intuition (3, 1 to hand, rest graveyard), Gifts Ungiven (4, 2 to graveyard, rest hand) |
| `Search(zones=(LIBRARY, GRAVEYARD))` | the card may come from another zone too | Finale of Devastation, Invasion of Ikoria |
| `MakeToken(copy_of=..., tapped, size, types)` and `Filter(name="discarded")` | a copy of the card that caused the trigger, with changes | Hashaton; Flash Photography and Into the Flood Maw (tapped Fish) need parts of it |
| `Choose(modes, least, most)` (effect) | modes inside a trigger or ability; `modes` exists only for spells | Hullbreaker Horror (0-1), Ertai (0-1), Black Market Connections (1-3), Derevi (tap or untap) |
| `CannotLose(who)`, `CannotWin(who)` (statics, for `Grant`) | nobody loses or wins for that reason this turn; a floor of 1 life against damage only | Angel's Grace |
| `GainControl(what, lasts, giving)` | control of a permanent, or an exchange | Gilded Drake, Loki's Scepter |
| `Return(each=True)` with `whose="target"`, `to=BOTTOM` | a whole graveyard into the library | Endurance |
| `EitherCost(a, b)`, with `PayMana(text)` as a cost part | a further cost with a choice | Louisoix's Sacrifice |
| `DigForLife(look, life, to)` | look at the top cards, pay life to see the next ones | Lim-Dûl's Vault |
| `Animate(what, power, toughness, keywords)` | a permanent becomes a creature | Badgermole Cub (earthbend), Imposter Mech (crew) |
| `CountersFree(who=OPPONENTS)` | whose free spells are countered. Without `who` our own would be | Lavinia; written as a trigger with `Was("cast without mana")` |
| `Filter(min_value=Count(...))` or "above their lands" | a bound that depends on the caster | Lavinia |
| `Trigger.nth = 2` | the second card drawn or spell cast by that player this turn | Faerie Mastermind, Gleaming Splendor, Kraum, Lotho; written `Was("their second this turn")` |
| `ExtraTrigger(what)` | triggered abilities of these permanents trigger once more | Delney |
| `Boost.each`, `PutCounters.each` | one target, or all that match. Now a filter reads as all | Dismember, Emiel, Agatha's Soul Cauldron |

## Small ones

- `NoCounter` for a spell paid with certain mana, and a chosen type: Cavern of Souls, Delighted Halfling.
- `Ward(cost)`: Colossal Skyturtle, Hexing Squelcher. `Surveil(n)`: Hedge Maze.
- A trigger "tapped for mana" beside `TAPPED`: Forbidden Orchard.
- `Counter(then_to=EXILE)`: Force of Negation. "The spell goes to the library": Green Sun's Zenith.
- A lasting set of keywords and a trigger given to a creature: Legolas's Quick Reflexes. `Grant` takes statics and abilities, no triggers.
- Flash under a condition on the target: Flash Photography.
- Said in words only, because rare: Dack Fayden, Deadpool's text box, the other side of Invasion of Ikoria, Gran-Gran's Lessons,
  the adapt ability of Biomancer's Familiar, the vanishing of Flesh Duplicate.

## For the owner of `model/`

New plain texts used in existing fields:

- `Trigger.when`: `"first main phase"` (Black Market Connections); `"discarded"` as in Necropotence (Hashaton).
- `Was`: `"their second this turn"`, `"cast without mana"`, and the key of the way or option used: `"overload"`, `"gift"`.
- `ExileObject(zone=LIBRARY, each=True)`: the whole library (Leveler). `Return(zone=COMMAND)`: Derevi.
- `MakeToken("", copy_of=...)`: the token has no name of its own.
- `EntersAsCopy` is always "may". Without a copy a 0/0 dies.
- `Tax(-2, minimum=1, abilities=True)`: the minimum only limits the reduction. It must not raise an ability that costs {0}
  (Biomancer's Familiar), unlike Trinisphere.
- `Filter.other` matters for the untap of Ioreth and Formidable Speaker and the blink of Emiel: they cannot choose themselves.
- `Louisoix's Sacrifice`: the way `pay` replaces the sacrifice in `extra`; other ways do not replace `extra`.
- Tokens Fish, Shapeshifter, Spirit and Squirrel are described in `a_permanents.py`.

## The test

`_activated` in `tests/pilot/test_cards.py` counts `equip` and `cycling`, not `transmute` or `crew`. An `Ability` for the transmute of Drift of
Phantasms would fail it, so it is `Unsaid`, although the words exist: `Ability("transmute", "{1}{U}{U}", extra=(DiscardCost(SELF),),
zone=HAND, sorcery_speed=True, effects=(Search(Filter(value="same")),))`. Add `"transmute"` to the test, then replace the text.
