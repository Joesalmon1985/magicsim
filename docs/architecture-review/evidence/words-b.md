# Missing words, second half of the cards (Marwyn to Yavimaya Coast)

99 cards, files `commander_lab/pilot/cards/b_*.py`, with the land side of Sink into Stupor and seven tokens. What no word could say
is `Unsaid` there. Names from `words-a.md` are used where the need is the same.

## Words that change what the pilot can do

| Proposed word | Says | Cards |
|---|---|---|
| `Filter.max_value` takes any `Amount`, with `Value("power", plus=-1)` | a bound read from the asking permanent or the sacrificed one | **Sisay** (less than her power), Transmute Artifact, Mockingbird (mana spent) |
| `Colours(what)` (an amount) | number of colours among permanents that match | **Sisay**'s size, and so her search |
| `RevealTop(what, then, otherwise)` (effect) | the top card decides what happens | **Thrasios** |
| `ActsAsHasty(what)` (static) | abilities with {T} without summoning sickness; no attack | **Tyvar**, **Shang-Chi** |
| `BecomeCopy(what, zone, lasts)` (effect) | a permanent becomes a copy for a time | Shifting Woodland (graveyard), Mirage Mirror |
| `Return(top=True, keywords=("haste",), until="end step")` | no choice, haste, exiled later | **Shallow Grave** |
| `Greatest("power", what)` (an amount) | the greatest value among those that match | Selvala. Now `Value("power")`, her own: never too much, often too little |
| `AddMana(only_abilities=True)` | mana for abilities only, the mirror of `only_spells` | Shang-Chi. **Now the model could spend it on a creature spell** |
| `Grant(NoCounter(), lasts="next spell")` | one spell is protected | Mistrise Village |
| `PlayFrom(zone, whose, what, any_mana, lasts)` | cards of others that we may cast or play | Mnemonic Betrayal, Praetor's Grasp, Ragavan |
| `Search(library=OPPONENT)` | whose library is searched (`who` is the one who searches) | Praetor's Grasp |
| `Bounce(zone=STACK)`, `to=TOP` or `BOTTOM` | a spell leaves the stack without being countered | Sink into Stupor, Subtlety |
| `Card.back = "name"` | the other side, which may be played instead | Sink into Stupor (Soporific Springs is in the table), Invasion of Ikoria |
| `CopySpell(what=SELF)` | a copy of the spell itself, a second object on the stack | Sevinne's Reclamation |
| `UnlessPaid(cost, who, effects)` | effects that a payment of another player prevents | Smothering Tithe |
| `Minus(amount)`, `Half(amount)` | -X; X/2 rounded down | Toxic Deluge; Wan Shi Tong |
| `May(..., otherwise=())` | what happens if we do not | Springheart Nantuko (copy, else Insect) |
| `GrantKeyword(keyword, what)` for spells | split second for our spells | Samut, Tyrant of Naktamun |

## Small ones

- `up_to=True` on `Bounce`, `ExileObject`: no target is needed. Teferi, Time Raveler; This Town Ain't Big Enough; Touch the Spirit Realm.
- `OthersEnterTapped(what, who)`: Spider-Woman, and Archon of Emeria in `locks.py`.
- `Protection(colours=)`: Veil of Summer (hexproof from blue and black). `Protection` also promises "not hurt"; hexproof does not (Marwyn).
- `Filter.not_colours`: Snuff Out. `Filter.costs=("{0}", "{1}")`: chapter 3 of Urza's Saga.
- Keyword `devoid` must make `Card.colours` empty: Prophet of Distortion, Sowing Mycospawn. Until then they read as blue and green, and
  Prophet would wrongly be offered as the blue card for Force of Will.
- `MakeToken(tapped, attacking, until)`: Tataru Taru, Voice of Victory. `EitherCost`: Redirect Lightning.
- `Forbid(during=...)` "only at sorcery speed": Teferi, Time Raveler. Now "not in turns of others" and the rest in words.
- An amount "opponents dealt combat damage this turn": Tymna. A help in paying by tapping one creature: Nature's Rhythm (harmonize).
- `Emblem(static or trigger)`: Teferi, Who Slows the Sunset; Tezzeret, Cruel Captain. `Animate`: Tezzeret the Seeker.
- `PhaseOut(what)`: Talon Gates of Madara. "Discarded card was no land": The Queen of Dale.
- `CastFromGraveyard` only for cards there now: Will of the Jeskai.

## For the owner of `model/`

- **Loyalty.** `EntersWith("loyalty", n)`; the cost is `AddCounters` or `RemoveCounters("loyalty", n)`; `per_turn=1` and sorcery speed. The limit
  is one loyalty ability a turn for the **whole permanent**, not one of each: the model must know that for a planeswalker.
- Loyalty abilities with a minus or 0 stand as `HasAbility(SELF, Ability(...))` in `static`, not in `abilities`: see "The test".
- New plain texts. `Trigger.when`: `"sacrificed"`, `"untap step"` (Seedborn Muse; in truth no trigger, it never uses the stack), `"second main
  phase"`, `"hits us"`, `"chapter 1"` to `"chapter 3"`. `Trigger.what` and `Boost.what`: `"enchanted"`; `Filter(name="enchanted")` for the copy.
- `Was`: `"kicked"`, `"cast from a graveyard"` (any way, Underworld Breach too), `"a target is ours"`, `"not in their own turn"`,
  `"{R}{R} spent"`, `"{G}{G} spent"`.
- The cost of an option (`kicked`) is the **whole** cost, as `rules.spell_cost` reads it: Orim's Chant {W}{W}, Sowing Mycospawn {4}{G}{C}.
- `SPELL_CAST` with the default `what` is "when you cast this spell" (Sowing Mycospawn): it works even if the spell is countered.
- Redirect Lightning: the way `pay` replaces the 5 life, as with Louisoix's Sacrifice.
- `rules._count` for "cast this turn" does not look at `what`: Veil of Summer would draw after any spell of an opponent.
- `rules.amount` reads every `Value` other than "power" as the mana value of the permanent itself: wrong for `of="target"` (Reanimate,
  Swords to Plowshares).

## The test

`_activated` strips a leading "-" and does not know "0:", so it counts only the plus abilities of a planeswalker; it does not count
`transmute` (Tolaria West, `Unsaid` as Drift of Phantasms). Once it does, `_less` in `b_permanents.py` can go and its entries move to `abilities`.
