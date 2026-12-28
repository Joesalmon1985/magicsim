# How to describe a card

A card is one call of `card(name, cost, type line, ...)` in the file of its group (`mana`, `search`, `draw`, `answers`,
`wins`, `locks`; add a file per new group and name it in `__init__.py`). Everything else about the card is **derived**:
what mana it can make, whether it is an answer and to what, what it may find, what it forbids. Never add a second list.

```python
card("Diabolic Intent", "{1}{B}", "Sorcery", extra=[Sacrifice(of(CREATURE))], cast=[Search()])
card("Force of Will", "{3}{U}{U}", "Instant", cast=[Counter()],
     ways=[Way("pitch", extra=(PayLife(1), ExileCost(Filter(colours="U", other=True))))])
card("Drannith Magistrate", "{1}{W}", "Creature - Human Wizard", pt="1/3", static=[Forbid(CAST_FROM_ELSEWHERE, who=OPPONENTS)])
```

| Field | Says |
|---|---|
| type line | supertypes, types, ` - `, subtypes, as printed; `pt="1/3"` for creatures |
| `cast` | what an instant or sorcery does, in order; or `modes=[[...], [...]]` with `choose` and `choose_all_if` |
| `extra` | additional costs that must be paid; `optional`: those we may add (bargain, kicker) as `Way` |
| `ways` | other ways to cast it: pitch, free, flashback, dash |
| `abilities` | activated ones, `Ability(key, "{1}", extra=(TAP,), effects=(...))`. **Mana abilities in the printed order**: the engine counts them. The key names the ability in a plan and must be unique on the card |
| `triggers` | `Trigger(when, (effects), what=, who=)` |
| `static` | what is true while it is in play: locks, taxes, more mana, flash for others |
| `enters` | tapped, with counters, imprint, "discard a land or it dies" |
| `keywords` | one text, spaces between: `"flash haste convoke storm delve uncounterable"`; two words are joined: `first_strike` |
| `extra_colours` | colours the cost does not show |

Rules
1. Read the engine's text, not your memory: `python -m commander_lab.pilot.cards "Card Name"` prints it. Without a name it lists the cards of the six decks that are still missing.
2. Use the words in `vocabulary.py`. Add a word only when a card cannot be said otherwise; keep it general, and tell the
   owner of `model/`, for an unknown word stops a plan there.
3. A part that cannot matter to our play, or that has no word yet, is written `Unsaid("in short words")`. Leaving it out
   silently is an error: the model would believe the card does nothing more.
4. `Filter` fields are all required together; a tuple holds if one entry does. `either(a, b)` for "or".
5. `who` and `whose` are seen from the controller of the card. An amount is a number, `"X"`, or `Count(...)`, `Devotion(...)`.
6. Reminder text and keywords without effect on play need no word.

Tests (`tests/pilot/test_cards.py`) compare every card in the table with the engine's cost, types, colours, power and
number of activated abilities. Give each card whose effect the model applies one worked example in `test_model_cards.py`.
