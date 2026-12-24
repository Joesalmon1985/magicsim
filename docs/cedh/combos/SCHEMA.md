# Combo audit schema (v1)

One JSON file per deck (`kinnan.json`, `sisay.json`, `bluefarm.json`, `rogthras.json`). It describes what the *cards* can do,
derived from rules text and the engine source, never from the pilot. A script that knows only this schema answers, for a public
board plus own hand: is there an unbounded engine, which outlets are reachable, is a win available this turn, and why not.
`check_board.py` in this folder is the reference reader.

    {
      "deck": "kinnan", "commander": ["Kinnan, Bonder Prodigy"], "schema": 1,
      "cards":   { "<name>": Card },          every nonbasic card in the list
      "rules":   [ Rule, ... ],               engines, converters, draws, tutors, finishers
      "hate":    { "<name>": Hate },          permanents (any player's) that change the answers
      "near_misses": [ {"id","board","looks_like","why_not"} ],
      "facts":   { "<FACT>": "meaning" }
    }

**Card** `{mv, cost, types[], legendary, colors, haste, roles[], mana[]}`
- `roles`: list of `"<provider|consumer>:<operation>"`. Operations: `coloured_mana, colourless_mana, colour_conversion, untap, blink,
  draw, tutor, spell_recursion, tokens, clear_blockers, lethal, haste, board_presence`.
- `mana`: one entry per mana ability: `{"tap":bool, "out":"CCC", "cost":"{G}", "life":1, "note":""}`.
  `out` letters: W U B R G C, `*` = one mana of any colour, `P` = greatest power among own creatures, `N` = own creature count,
  `K` = number of colours among own permanents. `[GU]` = one of these. `restrict` = spending restriction if any.

**Rule** `{id, kind, name, req[], pay, gives[], timing, net, broken_by[], notes}`
- `kind`: `engine` (unbounded), `converter`, `draw`, `tutor`, `blink`, `clear`, `finisher`.
- `req`: AND of conditions. A condition is one atom string, or a list of atoms meaning OR. An atom that begins `!` is negated.
  | atom | true when |
  |---|---|
  | `bf:X` | X is on my battlefield (X may be the copy target of a clone: name the permanent by what it currently is) |
  | `untapped:X` | on my battlefield and untapped |
  | `refresh:X` | on my battlefield tapped, and its own untap cost (Basalt {3}, Grim {4}) is paid once from finite mana |
  | `ready:X` | on my battlefield, untapped, and able to use a {T} ability (not a creature, or not summoning sick, or fact `HASTE_ABIL`) |
  | `inplay_or_castable:X` | `bf:X`, or in hand/command zone and its cost is payable from current mana facts, or put there by a rule |
  | `hand:X` | in hand (or drawn/tutored by an earlier rule) |
  | `lib:X` | in my library: decklist minus every card I can see (the order is never assumed) |
  | `opp_bf:X` | an opponent controls X |
  | `fact:F` | fact F already derived |
  | `num:EXPR` | arithmetic over `creatures, untapped_creatures, legendary_creatures, power, colours, lands, artifacts, opponents, library, my_turn, main1` |
- `pay`: mana for one use, e.g. `"{3}{C}"`; payable from facts or from mana available now. Repeat uses are free once a fact covers them.
- `gives`: `fact:F`, `bf:X` (enters now, so summoning sick if a creature), `hand:X`, or `hand:*` (the whole library).
- `timing`: `instant`, `sorcery`, `main1` (needs a combat after it).
- `net`: text or `{colour: amount}` per iteration, after paying the loop's own costs.
- `broken_by`: tags matched against `hate[..].tags`.
- `max_uses` (optional): the rule is NOT unbounded, number of uses per turn.

Further atoms and fields used by `kinnan.json` and `sisay.json` (optional for other decks):
- `abil:X`: some own permanent has X's activated abilities (X itself, Marvin, or a +1/+1-countered creature while X is exiled by
  Agatha's Soul Cauldron). `holders_ready:X>=n`: n such legendary creatures, untapped and able to use {T}.
- `num:` also takes `mana, rock_loop, free_rocks, artifacts, lands, nyx_copies, attackers, blockers, opponents, library, library_lead,
  tezzeret_loyalty, hand_land:X, inf_gu, finale_in_graveyard, cycle, own_colour_sources, largest_is_blinkable`.
- Tutor rules: `finds` {types, mv_eq, mv_max (number or "X"), mv_below:"sisay_power", colors, legendary, permanent, nonhuman, mana_ability},
  `to` (battlefield, hand, library_top), `unlimited` (repeatable), `convoke`.
- Engines whose size depends on the board: `cycle` {pay, untaps, filter, refreshes, not_, alt}: one turn of the loop costs `pay`,
  untaps that many mana permanents and refreshes the named ones; `num:cycle` is its net mana and `gives_from_cycle` derives the colours.
  `table` lists what each rock nets in a Hullbreaker loop. `pay_is: creature_ability` marks costs the Cauldron and Shang-Chi mana can pay.
- Extra kinds: `haste`, `recursion`. Extra roles: `copy, timing, protection, hate, ability_copy, power`. Card extras: `keywords, human,
  grants, zone, sac, tap_other, restrict`.

Limits of `check_board.py`: finite mana counts each source once and leaves Signet filtering out; life payments, hand size and
interaction are not modelled; a `false` is therefore weaker evidence than a `true`. It does not produce step counts: see `prove.py`.

**Facts** used by all decks (add deck-specific ones in `facts`):
`INF_C` unbounded generic/colourless mana; `INF_ANY` unbounded mana of every colour (implies `INF_C`); `INF_<W|U|B|R|G>` unbounded mana
of one colour (implies generic, not {C}); `INF_ABIL` unbounded mana spendable only on creature abilities; `HASTE_ABIL` creatures may use {T}
abilities at once; `DRAW_ALL` the library can be drawn this turn; `TUTOR_ALL` every legendary permanent can be put into play;
`BOARD_CLEAR` every opposing blocker can be removed; `INF_STORM` unbounded spell casts; `WIN` the game is won this turn.

**Hate** `{tags[], effect, breaks, does_not_break}`. Common tags: `no_artifact_abilities, no_creature_abilities, one_noncreature_spell,
free_spells_countered, noncreature_mv_cap, enters_tapped, sorcery_speed_only, search_stolen, draw_punished, cant_cast`.

Position evidence is separate: `<deck>.md` holds step-by-step lines with the pool after each step.

## Notes added with the win audit (scripts/combo_reader.py, scripts/win_audit.py)

- The reader is `scripts/combo_reader.py`; it merges the two earlier readers (check_board.py and check_rt_bf.py). All numbers either one used are now in `S.num`
  (`over_hand_size`: the cards our own cleanup makes us discard, with only the mana that lasts until then left to pay)
  (squirrels, reducer, blue_lands, cradle*, sg_runs_*, arbor_yield, fodder, blue_devotion, loop_artifact, petal_loop, oracle_reachable, bargain, wheel_damage, life_sum, ...),
  and the `gy:` condition (cards in the graveyard) works in every catalogue.
- A card may carry `etb_tapped_after_turn: N` (Starting Town): it enters untapped only up to round N.
- `certain: false` on a rule marks a gamble; a win that uses one is reported as "likely", never "certain".
- A rule's `pay` is charged once, before the loop; a rule with `pay` therefore needs that much untapped mana on the board (win audit fix for K-E3).
- Flash creatures are castable on other players' turns; every other non-instant needs your own main phase (the list is `FLASH` in combo_reader.py).
- Finite-mana approximations: each source counted once, no Signet filtering, no life or pain-land damage, no rock casts from hand beyond the listed ones,
  no one-shot burst untaps (Cloud of Faeries, Snap, Oboro) unless a catalogue rule says so.

## RogSi and Hashaton (rogsi.json, hashaton.json)

Every rule carries `proof`: `XMage win: <bench> <scenario>` (the pilot won that position in the engine; the game folders are not in the
repository), `unit-tested only`, or `described`. Not read by these catalogues, so a missed win of this kind is not reported: Ad Nauseam,
wheels, Final Fortune and end-step wins (RogSi); Rograkh cast only to be sacrificed to a ritual, Phyrexian Tower's sacrifice, Jeska's
Will, a tutor under Lion's Eye Diamond, Dramatic Reversal; Hashaton's split-second outlets, Borne Upon a Wind, top-of-library tutors,
Tolaria West and Tezzeret, and wins that need a draw. `tests/test_combo_six.py` lists the bench positions the reader does not see.
