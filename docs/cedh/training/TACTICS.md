# Tactics of the six decks: what is covered, what is missing, and tests by force

The catalogue is `data/training/tactics.json` (167 tactics): cards, mana, prerequisites, the code that finds and the code that carries out each one, tests, positions, coverage and gap.
Read from the code, tests and positions of 26 December 2026. **No engine game was run for this page** (but RogSi's scenarios/rogsi/betrayal-consultation.toml, won); that a position exists does not say it passes today. Card facts are the catalogue's.

**Full**: found, carried out, with a unit test and a position for the engine. **Partial**: in part of its cases, or without a position. **Recognised**: some code names it, none does it. **Missing**: only the general rules.

| deck | tactics | full | partial | recognised | missing |
|---|---|---|---|---|---|
| Blue Farm | 36 | 13 | 19 | 1 | 3 |
| Kinnan | 25 | 14 | 10 | 0 | 1 |
| Sisay | 23 | 9 | 11 | 0 | 3 |
| RogThras | 27 | 7 | 15 | 1 | 4 |
| RogSi | 28 | 9 | 17 | 0 | 2 |
| Hashaton | 28 | 18 | 9 | 0 | 1 |

## Gaps of every deck, most important first

1. **No tactic takes an amount of mana as its goal.** Mana is made on the way to a win or a named spell. `win_loops` and `win_exec.tick` count towards a sum inside their own lines, nothing else does.
2. **Removing a lock and winning are two plans** except in Kinnan's search (`win_search._clear_the_way`) and, for one card, Sisay's (`sis_ahead.unlock`).
3. **The counterspell that stays payable cannot be named.** `interact/keep.py` chooses it by its worth against the nearest win, and our own plays still take its mana (F-074).
4. **"No" carries no reason.** Only RogThras says why (`Plan.kind == "none"` with its reasons); Hashaton and Blue Farm know the mana that lacks (`hashaton_dev.distance`, `bf_model.mana_short_of`).
5. A counter war for our own win has no position that is fought to its end; a second counter goes at the wrong spell (F-320).

## Blue Farm

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | oracle consultation, oracle pact, photo oracle, breach station, goes on | consult and pact, breach freeze, breach petal, breach opponents, fortune, betrayal | wheel kill, wheel punish |
| mana | rain of filth | rituals, rocks, diamond, land drop | own counter, chain rocks |
| find | tutor for a win, beseech, piles, breach tutors | top | - |
| recover | reclamation | oracle again, escape | - |
| remove | - | lock | - |
| protect | shield first | counter for win | - |
| develop | - | keep counter | - |
| draw | ad nauseam | necropotence, wheel, creatures | - |

1. **A lock and a win are never one plan.** The card model has no action that removes an opposing permanent. With Thassa's Oracle, Demonic Tutor and Snapback and
   seven lands under Opposition Agent the pilot passes (bf-w25); under Lavinia it casts Lion's Eye Diamond for nothing and loses it, Chain of Vapor in hand (bf-w24).
2. **Two wins were claimed that are not there**, and begun (mended in 4b1ee452): the Breach loop under Collector Ouphe (`model._breach_loop` did not ask `artifact_lock`), and any line that puts Simian
   Spirit Guide under Chrome Mox and then takes its mana as well (`model._move` left it among the sources). Both were in RogSi's games too: same code.
3. Under Underworld Breach win pieces, rituals and tutors escape, Ad Nauseam and Necropotence do not, and the Diamond makes blue only (bf-m08, bf-m15).
4. The opponents, milled out, are left to draw on their own turns; Wheel of Fortune, Gleaming Splendor or Faerie Mastermind end it at once.
5. Mnemonic Betrayal wins this turn with what the graveyards of the others offer (F-047, csi/borrowed.py); it is not tutored for, nor counted for the next turn.
6. Lion's Eye Diamond under Necropotence at the end step; An Offer You Can't Refuse and Chain of Vapor on our own cheap cards for mana; City of Traitors tapped before the next land.

## Kinnan

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | basalt finale, basalt draw, kinnan dig, nyxbloom, hullbreaker, goes on | deckout, army | tezzeret |
| mana | basalt, colours, start | untaps, multiplier | - |
| find | monolith, creature | land | - |
| recover | clones | graveyard | - |
| remove | lock | - | - |
| protect | - | counter for win, shield first | - |
| develop | - | keep counter | - |
| draw | dig | engines | - |

1. What multiplies mana comes after what spends it (F-292: a look for a creature with Nyxbloom Ancient castable).
2. Seedborn Muse's mana on the opponents' turns, and Dramatic Reversal outside a win, are in no plan.
3. An engine without Kinnan: Tezzeret's last ability with Badgermole Cub and Basalt Monolith.
4. A piece in the graveyard comes back only once mana is endless (`win_search`, Colossal Skyturtle); a countered Monolith is otherwise replaced, never returned.
5. "Cannot" has no reason: `win_search.prove` gives a route or None.

## Sisay

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | derevi emiel, sisay chain, haste, cauldron | ioreth marvin, splendor, goes on | army |
| mana | creatures, endless | graveyard, treasure | sunset |
| find | sisay, tutors | - | - |
| recover | - | doom | pieces |
| remove | - | lock | - |
| protect | shield first | counter for win | - |
| develop | - | hate, keep counter | - |
| draw | - | draw | - |

1. Under Cursed Totem a line of creature abilities is still planned and paid for (F-178); what lifts the lock is looked for only where the win is there this turn (`sis_ahead.unlock`).
2. Derevi or Emiel in the graveyard is given up; only Mount Doom is fetched back.
3. Teferi, Who Slows the Sunset is no mana: Bloom Tender or Selvala a second time is not seen.
4. No plan builds a lethal attack; without Emiel, Derevi and Splendor the deck has no aim.
5. Tataru Taru under Emiel's blink is no way of drawing; three holders of Ioreth's ability are not modelled.
6. The general attack taps the creatures that pay for the answer held (F-210).

## RogThras

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | squirrels, witness snap, finale, samut army | oboro cradle, town, nantuko, goes on | mastermind, vibrance, after combat |
| mana | - | cradle, earthcraft, reducers, army | - |
| find | creatures | spells | - |
| recover | woodland | witness | - |
| remove | - | lock | blockers |
| protect | - | counter for win, shield first | - |
| develop | - | keep counter | - |
| draw | off turn | thrasios | other outlets |

1. Without Thrasios endless mana draws nothing: Wan Shi Tong and Faerie Mastermind are no outlets, nor do Mastermind or Vibrance finish.
2. Oboro's untap of Gaea's Cradle is not counted as mana outside the loop (F-025).
3. Cyclonic Rift for {6}{U} is not used to open the attack; no finisher is played at instant speed after blocks.
4. Lines of creature abilities under Cursed Totem (F-178).
5. The Town loop is one step of the set-up search, not an engine; Springheart Nantuko on Dryad Arbor is not read.
6. A tutor's target outlives the countered tutor (F-305); the scry sends the protection to the bottom (F-296).

## RogSi

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | oracle consultation, oracle pact | breach freeze, breach petal, breach opponents, fortune, end step, goes on, betrayal | - |
| mana | rograkh, untap, diamond | rituals | flare |
| find | top | hand, beseech, vault | - |
| recover | flashback | escape | - |
| remove | - | lock | - |
| protect | - | counter for win, shield first | - |
| develop | - | keep counter | - |
| draw | ad nauseam, necropotence | wheels | one ring |

1. The missing removal of Blue Farm (1 there): same model. The two false wins are mended, each with a RogSi position.
2. Tutors are counted under Opposition Agent, and delirium after the escape has taken it (F-295, F-293).
3. Mnemonic Betrayal is planned for a win of this turn alone; Flare of Duplication on our own ritual or tutor, for which Rograkh is the price, has no code.
4. After a failed attempt nothing is left (F-301): no part prices the second attempt before the first is made.
5. The One Ring's turn of protection and Jeska's Will's three cards are not counted.
6. The opponents milled out are not made to draw, with Windfall, Timetwister and Wheel of Fortune in the deck.

## Hashaton

| for | full | partial | recognised or missing |
|---|---|---|---|
| win | dack discard, dack reanimate, dack cast, hand size, leveler token, oracle consultation, their turn, goes on | flash sorcery | army |
| mana | - | fund | - |
| find | dack, pile, pact, shared, saga | outlet, vault | - |
| recover | regain | exiled | - |
| remove | - | lock | - |
| protect | split second, shield first | counter for win | - |
| develop | develop | keep counter | - |
| draw | necropotence | engines | - |

1. `win_enters` closes a step under a lock and does not ask which card in hand lifts it. (Collector Ouphe over the Diamond, Chain of Vapor in hand: the interactive pilot casts it, for a general reason.)
2. With Thassa's Oracle out of reach the deck has no aim at all: no tokens of other creatures, no attack.
3. Rituals pay for a win only, not for Hashaton or a draw engine a turn earlier.
4. A tutor waits all game although a draw engine it finds could be cast with unused mana (F-303).
5. Sorcery lines under Borne Upon a Wind, Tezzeret, Tolaria West and Lim-Dûl's Vault have never been played from a position.

## Forced tests

A forced test gives the pilot the objective and takes the choice away. It asks one thing: is it done, or is it said, rightly and with the reason, that it cannot be done?

**Where an objective can be given today**

| entry | takes | says no by |
|---|---|---|
| `planner.search_win`, `Valuer.win` (Blue Farm, RogSi, Kinnan's model) | a state; no goal. `SearchResult.won` names the line; `turbo.directed` goes for one finish at a time | an empty result; `exhausted` tells "searched out" from "out of nodes" |
| `win_search.prove` (every deck without the card model, Kinnan) | a position, steps to follow (`hint`), steps forbidden (`banned`) | None |
| `win_search.reach` | a position and **cards wanted**: the one real goal parameter there is | None |
| `win_loops.solve`, `win_enters.solve`, `rogthras.simulate` | a position, steps forbidden | None; None; a plan of kind "none" with reasons |
| `turnplan.make_plan` | a state and **the steps**: any line can be given and is then carried out by `next_action`, `prompt_pick` | None where a step cannot be scripted or paid; `coordinator.abandon` keeps the reason |
| the interact port (`protect_win`, `lock_target`, `aim`, `keeps`, `for_the_win`, `shield_first`) | the prompt; the port decides what for | an empty list |

**Proposed**: one function, `csi/force.py: attempt(ctx, goal) -> Tactic | Refusal`, used by tests alone. `goal` is an objective of `csi/tactics.py` and an aim: a line, an amount, a card, a lock, a counterspell to keep.
It calls the searches above with that goal and nothing else to choose from; `turnplan` or the deck's executor carries the steps out. `Refusal` holds a kind (`mana` with how much, `colour`, `lock` with the card, `exiled`,
`missing`, `timing`, `unproved` when the nodes ran out) and is found as `forced_tactics.why_not` does it: one thing at a time is granted (the lock away, one to three mana, any colour, one card), and the first that opens the way is the reason.

**Cases** are data (`data/training/forced-<deck>.toml`): a position in line_bench's words, a goal, `can` or `cannot` with the reason. Six kinds for each tactic: plain; short of mana; a lock in play; an answer from an opponent;
another card for the same job; impossible. A case that must be refused is as important as one that must be done: both false wins above came from those. One changed card turns a case into its neighbour, so each has a twin.

**Checks, in this order**

1. *The pilot's search and its first play*, offline: the whole pilot is asked at a made priority prompt (`forced_tactics.ask`). Does it see the win, and does its play begin it?
2. *The forced search*: the pilot's own actions, that goal alone. Found here and not in 1: the search misses it. Not found here: an action is missing.
3. *The referee*: the steps played by rules that share no code with the model (zones, every way to pay, timing, locks, the count of the library). It finds what the model only believes.
4. *Row by row*, not built yet: after each step the board is written as the next prompt and the pilot asked again, and at one step the opponent's answer is put on the stack (`scenario_rows.change`, `stack_add`).
5. *XMage*: `forced_tactics.py --toml runs/forced`, then `line_bench.py --deck bluefarm --dir runs/forced --label f1`. The coordinator runs it. A position cannot hold tokens, counters, a commander's tax or a stack,
   and only a win or a named check is judged: mana cases need a spell to pay for, refusals a check that nothing was thrown away.

**The slice** (`scripts/forced_tactics.py`, `tests/test_forced_tactics.py`): Blue Farm, wins and mana, 43 cases: 20 pass, 14 rightly refused with the right reason, 9 fail. The nine are marked `known` in the data and stay visible:

| case | what is wrong (Type 1) | where |
|---|---|---|
| w16 | the Breach loop is a "verified win" under Collector Ouphe, and Breach is cast | `model._breach_loop` |
| w23, m12, m18 | Simian Spirit Guide goes under Chrome Mox and pays as well: a win one mana short is begun | `model._move`, `_resolve_cast` |
| w24, w25 | no removal inside a line: certain wins behind Lavinia and Opposition Agent are not seen; the Diamond is cast into Lavinia, in goldfish and interactive mode alike | `model.actions` |
| m08, m15 | the Diamond makes blue alone; Ad Nauseam never escapes | `model._apply`, `model.actions` |
| m16 | City of Traitors' mana is lost to the land that follows | `model._apply` |

## The first ten cases for each deck

What each should end in is a reading of the cards; the referee or a count by hand settles it before the case is kept.

**Blue Farm.** (43 are written; next) 1 Ad Nauseam with a ritual left over, plain. 2 The same one mana short. 3 Beseech the Mirror with nothing to give, a rock castable. 4 The Breach loop on Lotus Petal. 5 Final Fortune with the win of the next turn in hand. 6 Swan Song of an opponent at Demonic Consultation, Pact of Negation in hand. 7 The Oracle countered, Sevinne's Reclamation in hand. 8 Silence, then the win, one mana short of both. 9 Rhystic Study cast with Swan Song kept payable. 10 Impossible: the Oracle exiled, no Breach.

**Kinnan.** 1 Kinnan and Basalt Monolith in play, Finale in hand, two green lands. 2 One green source: no, for the colour. 3 Collector Ouphe: no, a lock. 4 The same with Otawara and its mana. 5 Prophet of Distortion instead of Finale. 6 Stonework Packbeast alone, Kinnan's look finds the rest. 7 Impossible: Kinnan and Grim Monolith, four for four. 8 Twenty colourless, then stop. 9 Swan Song of an opponent at Finale, Pact of Negation in hand. 10 Basalt Monolith countered, Nyxbloom Ancient and Grim Monolith left.

**Sisay.** 1 Emiel, Derevi and Bloom Tender of four colours, Mount Doom in the library, Sisay in play. 2 Bloom Tender of two colours: no, for the mana. 3 Cursed Totem: no, a lock. 4 The same with Boseiju and its mana. 5 Selvala with a power of four instead of the Tender. 6 Mount Doom exiled, Gleaming Splendor in play. 7 Impossible: Doom and Splendor exiled. 8 {W}{U}{B}{R}{G} from creatures, and only that. 9 Derevi countered, Samut in the library. 10 A mana creature cast with Swan Song kept payable.

**RogThras.** 1 Eternal Witness, Snap and Gaea's Cradle with five creatures and a blue land. 2 Four creatures: no, for the mana. 3 Deafening Silence: no, a lock. 4 The same with Boseiju and its mana. 5 Oboro and Talon Gates with six creatures. 6 Squirrel Girl with Earthcraft and Forest. 7 Impossible: the same with Island alone. 8 Eight green from the Cradle and Magus of the Candelabra. 9 Endless mana, Thrasios gone, Wan Shi Tong in hand. 10 The tutor countered: the next prompt is not answered for its target (F-305).

**RogSi.** 1 The Oracle and Consultation off Rograkh and Infernal Plunge. 2 Rograkh taxed by {2}, one mana short. 3 Collector Ouphe over the Breach loop. 4 The same with Chain of Vapor and {U}. 5 Demonic Tutor under Opposition Agent. 6 Phyrexian Tower without a body: no. 7 Impossible: a Spirit Guide under Chrome Mox and for its mana. 8 {3}{B}{B} from Rograkh and Culling the Weak. 9 Force of Will at the Oracle, Flusterstorm in hand. 10 Demonic Counsel with exactly four card types and an escape.

**Hashaton.** 1 Hashaton in play, Dack in hand, The Underworld Cookbook, {2}{U}. 2 One mana short. 3 Collector Ouphe: no, a lock. 4 The same with Chain of Vapor and {U}. 5 Entomb and Reanimate for the Cookbook. 6 Leveler in hand: his token, then the Oracle. 7 Impossible: the Oracle exiled. 8 {2}{U} from Dark Ritual, a black and a blue land. 9 Trickbind at Dack's trigger, Reanimate in hand. 10 Silence first, with the mana for both and one short of both.
