# Review A: card knowledge and card valuation (26 Dec 2026)
Read-only, on wip/arch-mig. Files are in `commander_lab/agents/csi` unless a folder is given. "Proven" means both readers were
called on the real catalogue (`data/catalogue/lab-decks-v1.json`, the 304 different cards of the six decks). "Recorded" means a decision in
the round 22 logs (`runs/tr-r22-*`, 929 card-pick prompts). "Read" means from the code only. No game or test was run, so no design here has
a measured effect on results.

## 0. Short answer
1. The same fact is read in up to seven ways, and the readers disagree on real cards. The one with a clear cost is **colour**: RogSi's Chrome
   Mox does not see a Phyrexian-mana card as blue, so it exiles Demonic Tutor and keeps Mental Misstep.
2. There are about 20 rules for what to give up and 15 for what to search for, in six units that cannot be compared (turns, planner points,
   tiers, 0..1, mana short, line distance). One Chrome Mox can be valued twice, by two rules, in a single cast.
3. Where a deck's planner says nothing, the decision falls to a frozen rule that prices a card by its **mana value**
   (`generalist/specialists.py:1025`). It discards the cheapest cards first, which are the counterspells, and it bottoms nearly anything on
   a scry. It explains much of F-106 for RogThras and part of F-130, and is the cheapest large thing to displace.
4. The right move is one facts record and one worth question **on top of** the good readers and planners that exist. No rewrite.

## 1. Readers of the same fact, and where they disagree
### 1.1 Colour (is this card blue, can it be exiled for a Mox or a Force): seven forms
| Reader | How it tests |
|---|---|
| `cardfacts.is_blue` 24 | colours, Phyrexian pips and colour indicator: **right** |
| `modules.card_colours` 586 | pips with Phyrexian, devoid handled; misses Pact of Negation ({0}, blue by indicator) |
| `model.colours_of` 427 | **drops Phyrexian pips**, misses Pact |
| `specialist.py` 1144 (`_pitch_guard`) | pips U > 0; misses Pact |
| `specialist.py` 4082 (`_of_no_use`), `refill.py` 124 | "{U}" in the cost; misses Phyrexian and Pact |
| `bf_shields.py` 48, `interact/answers.py` 411 | "U" in the cost; misses Pact |
| `turbo._fuel` 438 | through `colours_of`: misses Phyrexian and Pact |

**Proven 1. Force of Will with Pact of Negation in hand.** `own_pieces.fuel` (81) names Pact as the fuel. The test inside `_pitch_guard` says
there is no blue card, and that guard vetoes the cast at -1000 when mana is short. (I evaluated its test, not the whole guard.)

**Proven 2. Chrome Mox.** I called the real `turbo.imprint` (493) with a stub for the planner value:
- hand Mental Misstep + Demonic Tutor: it exiles **Demonic Tutor**;
- hand Pact of Negation + Gitaxian Probe + Vampiric Tutor: it exiles **Vampiric Tutor**;
- `nothing_to_imprint` (443) is True with only Mental Misstep and Oracle considered, so the Mox waits for nothing.
Cards affected: Mental Misstep, Gitaxian Probe, Dismember, Phyrexian Metamorph, Pact of Negation.
Recorded, RogSi: ia-fresh-17 s3 r85 gave Dramatic Reversal with Misstep on offer; ia-fresh-02 s3 r254 gave Hexing Squelcher and ia-seen-08 s0
r203 Ragavan, both with Pact on offer.

**Proven 3. The four imprint choosers on one hand** (Misstep, Pact, Force of Will, Demonic Tutor, Probe, Dark Ritual):
`win_enters._hand_imprint` (605) gives Force of Will, `win_search.imprint` (1484) Dark Ritual, `handplan._spare` (569) Mental Misstep;
`turbo._fuel` can see only three of the six cards. In round 22, 23 imprints were recorded: the card named when saying "yes" was not
the card then exiled in 9, and `win_search`'s own pick differed from the real one in 17 (replayed on the offered hand). So a search
may plan its win with a card in hand that the pilot then exiles.

### 1.2 What a tutor finds: seven readers
`model.tutor_can_find` 689, `modules.Tutor.finds` 568, `specialist._searchable` 4376, `advisers._tutor_allows` 321, `rogthras.tutor_finds` 133,
`handplan.finds` 347, `interact/resolve.Search.finds` 42.

| Proven 4. Tutor | Disagreement | Right |
|---|---|---|
| Invasion of Ikoria (non-Human creature) | model, `_searchable`, `_tutor_allows` allow 30 Humans, e.g. Kinnan, Eternal Witness, Spellseeker | modules, rogthras, handplan |
| Trophy Mage (artifact of value 3) | `_searchable`, `_tutor_allows` ignore the value: 34 wrong artifacts, e.g. Chrome Mox | model, modules, handplan |
| Green Sun's Zenith | `_searchable`, `_tutor_allows` ignore green: 56 wrong cards | the others |
| Zenith for Dryad Arbor | model, modules say no | rogthras, handplan (it is green) |
| Zenith for Sowing Mycospawn (devoid) | model, rogthras, handplan say yes | modules |

The engine offers only legal cards, so the pick itself stays legal. The harm is earlier: a plan counts on a target that cannot be found.

### 1.3 Free answers, answers, tutors
- **Proven 5. Free.** `turbo._free` (548) is False for Force of Negation, Daze, Snapback, Flare of Denial, Deadly Rollick and Snuff Out.
  `_keep_tier` (4097) gives Force of Negation and Fierce Guardianship 3, but Daze, Snapback, Flare of Denial and Deadly Rollick 0 (first to go).
  `cardfacts.FREE_ANSWERS` (41) has no Force of Will. The frozen role table has Daze as not free.
- **Proven 6. Answer.** `given_up.ANSWERS` (31) leaves out Deflecting Swat, Misdirection, Swords to Plowshares, Strix Serenade and Deadly
  Rollick; `interact/spare.is_answer` (49) has them all. So a Mox in the first turns sees no worth in them as answers.
- **Proven 7. Tutor.** About half of the 40 searching cards are read as tutors by all seven readers asked. Live examples: `_keep_tier` puts Drift
  of Phantasms, Crop Rotation, Moonsilver Key (Kinnan) and Wishclaw Talisman (RogSi) in its lowest tier. `role_worth` (4110) gives Demonic
  Tutor 8, an Island 3, and Spellseeker, Grim Tutor, Eladamri's Call 0.

### 1.4 Mana
- **Proven 8. Land colours.** Exotic Orchard: handplan any colour, `resources` none, model "opponents". Talon Gates: handplan colourless,
  `resources` any colour. Phyrexian Tower: handplan black and colourless, `resources` black only. Some gaps are meant (each asks a different question), but no
  reader says which question it answers.
- **Proven 9. Sources.** `win_chain.fact` (603) says no mana for Cryptolith Rite, Enduring Vitality, Deathrite Shaman, Paradise Mantle. The
  role table says no for Bloom Tender, Selvala, Shang-Chi, Loki's Scepter.
- Good news: every fetch-land reader agrees on every fetch land.

### 1.5 Coverage by name
`knowledge.py` is keyed by name and was written for the first decks. Cards of 100 without an entry: Blue Farm 0, RogSi 17, Kinnan 25,
Hashaton 36, RogThras 41, Sisay 42. For Sisay, RogThras and Hashaton a name table is not a base to build on; rules text is.

## 2. All valuations
Failure ids in the last column: what the rule explains. BF Blue Farm, Kin Kinnan, RS RogSi, RT RogThras, Sis Sisay, Hash Hashaton.

### 2.1 What to give up
| Rule | Decks, when | Scale | Counts | Ignores | Explains |
|---|---|---|---|---|---|
| `given_up.answer` ~110 | BF Kin RT Sis; Mox, Diamond, Caverns; turns 1-2 | turns to the deck's goal, 120 shared draws | the plan, colour, +0.25 turn per answer | turn 3 on, redirects, pieces of the later win when the goal is the commander | F-103 |
| `turbo.imprint` 493 | RS, against opponents | planner points | win now and next, upkeep win | Phyrexian and Pact as fuel | F-103 |
| `turbo.give_up` 339 | RS, sacrifices | fixed table by name | kind | the board, the plan | |
| `turbo.cleanup` 527 + `bf_keep.keep` | BF RS, end of turn | units, seven chosen together | mana, answers, win as a set | how close an opponent is | |
| `_lose_from` 3902 | BF Kin RS, fallback | 0..1, then tier, then name | planner, idle copies | free answers outside its list | F-130 |
| `interact/spare.py` 126, 237, 305 | all, interactive | turns of an opponent's clock x chance | what each card stops, fuel for a Force, our loss | acts only when the rest is above level 3 | (repairs F-130) |
| `own_pieces.guard` ~270 | all | turns our win moves | near win only (4 turns, `NEAR` 36) | cards while the win is further | |
| `sis_ahead._keep_rank` 661 | Sis | rank 0-4 | loop, tutor | free counterspells are rank 0 | F-130 |
| `sis_ahead.imprint` 669 | Sis goldfish | turns | the search | interactive: falls to the usual ranking | F-103 |
| `rogthras.discard_keep` 5802 | RT | veto | line pieces and tutors | everything else goes to the frozen rule | F-130 |
| `rog_setup.given` 581 | RT set-up | distance | the set-up line | ties go by name | F-103 |
| `hashaton_dev._missed/_given/_discarded` 735-779 | Hash | mana short | distance of the win | an opponent's clock, except through `_discarded` | F-103 |
| `win_enters._hand_imprint`, `win_search.imprint`, `handplan._spare` | inside searches | colour, then value | colour first | the worth of the card | F-103 |
| frozen `SacrificeSpecialist` generalist 996-1030 | all, level 6 fallback | **1 + 0.4 x mana value**; land 4.0 or 0.5 | mana value, lands | what the card does | F-130, F-106 |

**The frozen fallback, in the records.**
- RT ia-seen-13 s2 r199-200: Swan Song (1.4), then Wild Growth (1.4), kept Phantasmal Image.
- RT ia-fresh-05 s3 r84-86: Veil of Summer (1.4), Biomancer's Familiar, then Flare of Denial.
- Sis ia-fresh-16 s2 r230: Flusterstorm (1.4), kept Touch the Spirit Realm.
- All 6 RogThras clean-up discards and 5 of 5 of Sisay's in round 22 were settled at level 6 (this rule leads 9 of the 11).

**Bottom of the library (F-106).**
- The frozen rule scores "bottom" as 10 - value and "keep" as a flat 5.0 (1028, 1030). A land is never above 4.0 and a spell needs mana value 10
  (or a catalogue bonus) to reach 5, so its own answer is in practice "bottom", whatever the card.
- RogThras: 35 looks, 27 to the bottom; 21 by this rule, 6 by `rogthras._scry` (4072), whose dig keeps only seven named cards. Among the 27:
  Spellseeker (ia-seen-13 s2 r190), Formidable Speaker (ia-seen-05 s1 r163), Sylvan Scrying, Enduring Vitality, and 8 lands. In 8 looks "keep"
  won although this rule asked for the bottom; I did not trace who outvoted it.
- Kinnan: `specialist.py:440-448` bottoms everything except Finale at level 1, whatever Thrasios was used for. It looks dangerous but
  mattered little in round 22: 91 of 94 looks were kept, nearly all by a committed plan that draws every card. It ran 3 times and
  bottomed Nyxbloom Ancient once. Fix it, but do not expect much.

**Mox records worth fixing first (F-103).**
- RS ia-fresh-15 s0 r24: Wheel of Fortune exiled, Infernal Plunge and Brain Freeze kept.
- RS ia-fresh-18 s1 r28: Cabal Ritual exiled on one land.
- Kin ia-fresh-14 s3 r6: **Nyxbloom Ancient, a combination piece**, "2.98 turns away (the others 2.98 or more)". The goal was the
  commander, every card tied, and the tie was not broken by what the card is.
- BF ia-seen-03 s1 r132: after turn 2 `given_up` is off and the frozen reference gave Grand Abolisher.

### 2.2 What to search for
| Rule | Decks | Scale | Counts | Ignores | Explains |
|---|---|---|---|---|---|
| `_library_pick` 3647, `turbo.search/take` 869/898 | BF Kin RS | planner points now and next turn | win, a committed target | that the card may be the only fuel; opponents' wins | F-272, F-089 |
| `kinnan_dev` search ~1003-1080 | Kin | name order: missing piece, Thrasios, Packbeast | pieces | mana to use it, locks | |
| `sis_ahead.tutor_pick` 608, `sisay_dev.best_fetch`, `sisay_loops.search_pick` | Sis | turns over sampled draws | mana, the loop | opponents' wins | F-089 |
| `rogthras.search_pick` 5680, `land_search` | RT | line distance | pieces, mana | same | F-089 |
| `hashaton_dev._pick/ranked` 803/132 | Hash | mana short, else "the piece every line needs" | own distance | **a lock that forbids the piece** | F-248 |
| `interact/fetch.fetch_answer` 223 | all, interactive | turns bought against our loss | an opponent's win | asked only when that win is near and no answer is held | F-089 |
| `bf_board.tutor_land`, `fetch_colours.pick`, `interact/aim.searched_for`, `handplan._tutor_target` 621, `win_enters.piles`, `win_search._targets` 1694 | narrow uses | own | own purpose | | |
| frozen `_tutor_target` competitive 1198 | level 6 | points by role | missing pieces | rest | |

- **F-248**: `win_enters` knows artifacts are off (351, 406, 414, 422). `hashaton_dev` never reads that flag; when no line is in sight its
  fallback asks for any outlet, so it fetches The Underworld Cookbook under Collector Ouphe. (Edit script exists, never run: RESUME.md 62-76.)
- **F-272**: no chooser asks "will this card be the only blue card for my Force?". `own_pieces` and `spare._feeds` ask it later, when paying.
- **F-089**: only `fetch_answer` weighs an opponent's win against our own card. Everything else answers "what helps me most".
- F-272 and F-089 are read from the code and the status notes; I did not replay their positions.

## 3. One capability record per card
New `csi/capability.py`. It calls the readers that exist; it does not read text itself unless no reader does.

```python
@dataclass(frozen=True)
class Capability:
    kind: str        # mana, filter, untap, search, draw, dig, recur, stop, remove, redirect, copy, outlet, lock, win
    zone: str        # where it works from: hand, battlefield, graveyard, command, library
    timing: str      # instant, sorcery, trigger, static; plus "their turn only" (Force of Negation)
    needs: tuple     # what must be true: ("commander",), ("creature",), ("legend",), ("blue_card", 1)
    costs: tuple     # Cost(kind, amount, what): mana, life, tap, sacrifice, discard, exile_from_hand
    outputs: tuple   # Output(kind, amount, colours): mana, cards, tokens, card to hand / top / battlefield
    targets: Filter | None   # types, value (at most, equal), colour, "not Human"; the same Filter for search and stop
    limits: tuple    # once a turn, named card, enters tapped, delayed cost next upkeep
    source: str      # "text", or "override: <reason>"

@dataclass(frozen=True)
class CardFacts:
    name: str; types: frozenset; mana_value: int
    colours: frozenset           # the card's colours: Phyrexian counted, devoid none, {0} by indicator
    pay_colours: frozenset       # what the mana must be: a different question, left to card_cost
    capabilities: tuple[Capability, ...]
    def can(self, kind, **want) -> tuple[Capability, ...]: ...
    def free_ways(self) -> tuple[Capability, ...]: ...    # costs without mana, each with what it needs
def facts(name, catalogue) -> CardFacts                   # cached per catalogue, not by name alone
```

Fed by: `modules` 380-846 (abilities, tutors, untap_rock, converter, draw_outlet, digger, finisher, clone, outlet), `win_enters.role`,
`cardfacts.COUNTERS/can_counter`, `interact/resolve.read_spell`, `resources.mana_lines`, `own_pieces` pitch texts, `given_up.BODY_PAYS`.

Examples: Force of Will = stop(any spell) + a free way needing one other blue card and 1 life. Daze = stop(tax 1) + a free way that returns an
Island. Trophy Mage = search(artifact, value equal 3, to hand) on entering. Cryptolith Rite = static mana, needs creatures.

**Retire (keep the function, make it one line that asks `facts`)**, in this order:
1. The seven colour tests, to `facts().colours`.
2. The seven tutor-reach readers, to one `Filter.allows`.
3. The free lists: `FREE_ANSWERS`, `COMMANDER_FREE`, `FREE_PROTECTION`, `turbo._free`, `cushion.FREE_SPELLS`.
4. `given_up.ANSWERS` and tutor name lists (`kinnan.py` 395, `kinnan_dev.py` 50, `sisay_dev.py` 98, `handplan.TUTORS` 108).
5. `role_worth`, once section 4 answers.

**Stays special-cased**: each deck's piece and line tables; Lion's Eye Diamond, Underworld Breach, Tainted Pact, Consultation, Gifts and
Intuition piles, Necropotence, Ad Nauseam, Kinnan and Nyxbloom mana, Caverns, Gamble. The frozen `roles.py` is wrapped, never edited. The
`COUNTERS` table stays as the override list, because a test already checks it against the text.

**Test that makes it safe**: for all 582 cards, compare each old reader with `facts` and list every difference. Each is either a named fix or
an override with a reason. Section 1 is the first such list. Then print CARD-CAPABILITIES.md from the records.

## 4. One question: what is this card worth here
New `csi/card_worth.py`, beside `CardEvaluation` (`evaluation.py`), which already has possession, use_now, reserve and discard_ok, but is
filled only by the planner of Blue Farm, Kinnan and RogSi.

```python
def worth(ctx, card, *, zone="hand", purpose, planner, among=()) -> Worth
# purpose: "give_up" | "discard" | "bottom" | "fetch" | "hold"
@dataclass
class Worth:              # all in TURNS: how much later we win, or how much sooner an opponent does
    possess: float        # our win without it, less our win with it
    use_now: float        # turns gained by using it this turn; 0 if it cannot be paid
    reserve: float        # what it stops until our next turn x the chance; includes being fuel for a free answer
    in_sequence: float    # it is a step of the committed plan: a veto, not a price
    opportunity: float    # what else the same mana, land drop or card slot would do
    future: float         # after the next turn, discounted
    why: str
```

- **Unit**: turns. `given_up`, `sis_ahead`, `own_pieces` and `interact/spare` already use it, so four of the six scales need no conversion.
- **What a deck planner supplies** (a small protocol, not a new agent): `loss(card)`, `gain(card)`, `pieces()`, `plan_steps()`.
  Blue Farm, Kinnan, RogThras: `given_up`/`handplan` turns. Sisay: `sis_ahead._values`. Hashaton: `distance`, one turn's mana per turn.
  RogSi: planner points used only to order cards until a conversion is checked. A planner with no answer returns None, never 0.
- **What interaction supplies**, interactive games only: `_answer_worth` and `_feeds` for reserve. In goldfish reserve is 0, so goldfish keeps
  "interaction goes first". This respects the siloed-interaction rule.
- **What the shared part adds once for all**: plan steps, last fuel for a free answer, castable before our next turn, useless here (locked,
  second legend, spare rock).
- **Ties** (within 0.1 turn): not a piece, then not a tutor, then not a free answer, then fewest colours we need. Never the name.
- **One question per event**: "will I imprint" and "which card" share one stored answer, and the win searches ask the same function.

**First three consumers**

| # | Switch | Expected effect | Risk | Proof before a round |
|---|---|---|---|---|
| 1a | Colour fix in `turbo._fuel`, `_pitch_guard`, `_of_no_use` | RogSi Mox (F-103), wrongly vetoed Forces | very low; do not touch payment colours | the hands of proven 1 and 2 |
| 1b | Card given as a cost: ties by what the card is, `given_up` past turn 2, one answer for yes and which | F-103: 20 seen cases, five decks, the most frequent of this group | low to middle: `win_search` must use the same card | the 23 recorded imprints, tests/test_given_up.py |
| 2 | Discard and bottom for RogThras and Sisay (and the Kinnan catch-all): answer at level 4-5 so the mana-value rule no longer decides | F-106, F-130 | low: nothing good is replaced there | the 35 + 94 looks and 11 discards above |
| 3 | Tutor target: only **vetoes and tie-breaks** (locked piece, only fuel, an opponent's win nearer than ours) | F-248, F-272, F-089 | highest: a tutor pick decides the game and commits a plan | pilot_replay on every recorded search; unchanged unless one of the three reasons is named |

Order: 1a, 2, 1b, 3. 1a and 2 are small and need neither new module; do them first and measure, then build sections 3 and 4 under 1b.
Do not replace `_library_pick`'s own value with `worth` until 1 and 2 are shown to be no worse.

## 5. What works: leave alone
- `bf_keep` and `turbo.cleanup`: seven cards chosen **together**. Single-card worth cannot do this; `worth` must not replace it.
- `given_up.answer`: real plan simulation on shared draws, independent of hand order, tested on positions from rounds 10-18.
- `_library_pick` with the full planner value and a committed target.
- The win searches (`win_enters`, `win_search`, `win_chain`) and the text readers in `modules.py`: the best readers in the code.
- `interact/spare.py` and the clock: already in turns, already interactive only, and it already repairs some of the bad discards above
  (Hash ia-fresh-07 s2 r84: Spell Snare went, Misdirection stayed, 0.04 against 0.25).
- `own_pieces.Reading` as the guard of a near win.
- The `COUNTERS` table with its text test, and all fetch-land readers.
- Goldfish: interaction goes first (Kin gf-fresh-06 s3 r9 exiled Force of Will, rightly).
- The frozen reference layers: displace them by answering at a better level, never by editing them.

## 6. Limits of this review
- "Right" and "wrong" in section 1 are my reading of the rules text, not an engine check.
- Recorded choices were judged from the offered cards and the stated reason, not by replaying the game.
- The scratch scripts are outside the repository and will not last; the proofs should become tests with step 1a.
