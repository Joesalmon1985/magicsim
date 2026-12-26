# One reading of a card (`csi/capability.py`)

Brief v9 section 3. Switch: `card_facts` in `configs/agents/parts.toml` (one run: `COMMANDER_LAB_PARTS="card_facts=on"`). Off, every reader
answers as before.

## What the record says
`facts(name, catalogue)` or `of(entry)` gives `CardFacts`, read once per catalogue entry from its rules text:

| Field | Meaning |
|---|---|
| `colours` | the card's own colour, for whatever exiles, finds or counters it. Phyrexian and hybrid mana count, devoid has none, a land has none, a spell for {0} by its identity |
| `ways` | ways to cast it without mana: `costs` (life, exile, sacrifice, return), `needs` ("commander", "their turn", "you control a swamp", "three spells of an opponent"), `fuel` (a `Filter`), `later` (mana owed at the next upkeep) |
| `capabilities` | what it does: `kind`, `zone`, `timing`, `needs`, `costs`, `targets`, `amount`, `colours`, `to`, `limits` |

Kinds read today: `mana`, `search`, `stop` (a spell), `stop_ability`, `redirect`, `silence`, `remove`. Not read yet: draw, dig, recursion, copy,
untap, outlets, locks, protection. Their readers in `modules.py` and `win_enters.role` stay in charge; a kind is added with its first user.

Questions: `can(kind, zone=..., timing=...)`, `finds(card, x, met)`, `stops(spell)`, `answers()` (from the hand, at any time), `land_colours()`,
and `reach(tutor, card, Same(catalogue))`, the cached form for a search. A `Filter` is the words for a card ("a green creature card with mana
value X or less") and is the same for a search, a counterspell and the card a Force exiles.

**It does not say** what the mana of a payment must be (`model.card_cost`: a Phyrexian pip can be life, a colour cannot), whether a need is met
on this board, or what a card is worth.

## Who asks it while the switch is on
| Question | Old readers that now ask |
|---|---|
| Is it blue, what colour is it | `cardfacts.is_blue`, `can_counter`, `modules.card_colours`, `model.colours_of`, `_pitch_guard`, `_of_no_use`, `refill._card`, `bf_shields`, `answers._blue`, `turbo._affords`, `handplan._spare` |
| What an exiled card gives Chrome Mox | `resources.imprint_colours` |
| What a tutor finds | `model.tutor_can_find`, `_searchable`, `advisers._tutor_allows`, `rogthras.tutor_finds`, `handplan.finds`, `resolve.Search.finds`; `modules.Tutor.finds` for the colour |
| Is it a free answer | `turbo._free`, `_keep_tier`; which cards pitch a blue one, in `_of_no_use` |

Left alone, on purpose:
- `FREE_ANSWERS`, `COMMANDER_FREE` (`interact/answers.py`): "one is held, so keep no mana". Right only when its need is met now; that belongs
  to the part that values a card.
- `cushion.FREE_SPELLS`, `bf_shields.FREE`, `given_up.ANSWERS`: these are values (tiers, ranks), not facts.
- The frozen layers (`agents/competitive`, `generalist`, `staple`) have their own readers. `competitive/mana.py` sees no colour in a Chrome Mox that
  exiled Pact of Negation.

## How to add to it
1. **A card reads wrong**: mend the pattern in `_ways`, `_searches`, `_mana` or `_removes`, so that every card with those words is right. Add the card
   to `tests/test_capability.py`.
2. **The data does not show the fact** (a printed colour indicator): one line in `INDICATOR` with its reason. The test fails if the data shows it.
3. **A new kind**: read it in `_capabilities` and compare it in the test with the reader that exists, for every card. Move that reader over
   with one line, `if parts.on("card_facts"): return ...`, once each difference is in the table with who is right.
4. **A counterspell**: `cardfacts.COUNTERS`, which `tests/test_counter_table.py` holds against the text.

`tests/test_capability.py` compares every old reader with the record for all cards of the catalogue. Its tables are the list of what the switch
changes in knowledge; what it changes in play is measured with `scripts/pilot_replay.py` (off against on).
