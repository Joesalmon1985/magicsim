# Every failure by type

Data: `data/training/failure-types.json`, one object for each of the 324 entries of `failures.json`, by the test in `../architecture/TACTICS-AND-STRATEGY.md`. Type 1: the tactic could not work, was carried out otherwise than meant, was plainly beaten by another way to the same end, or was never proposed. Type 2: both options were open and each had something for it. Mixed: the entry holds both, and each half has its own title and sightings. A lost game is not used as evidence. The register itself is unchanged.

## Counts

| | Type 1 | Type 2 | Mixed | All |
|---|---|---|---|---|
| **All entries** | 288 | 20 | 16 | 324 |
| Fixed | 265 | 11 | 10 | 286 |
| Open | 19 | 1 | 6 | 26 |
| No mistake | 4 | 7 | 0 | 11 |
| Accepted limit | 0 | 1 | 0 | 1 |
| RogThras | 69 | 3 | 6 | 78 |
| Kinnan | 55 | 5 | 6 | 66 |
| Sisay | 61 | 1 | 4 | 66 |
| BlueFarm | 71 | 7 | 6 | 84 |
| RogSi | 90 | 8 | 10 | 108 |
| Hashaton | 67 | 11 | 5 | 83 |

An entry seen with several decks counts for each. Type 1 by flaw: dominated 126, not found 58, misread 36, impossible 26, execution 24, pointless 18.

By capability (Type 1 / Type 2 / mixed): answer_choice 33/5/2; development 33/4/2; win_planning 32/0/3; reserve_means 22/2/2; mana_payment 26/0/0; validate_action 24/0/0; complete_combination 18/0/0; win_protection 15/2/0; bind_execution 16/0/0; threat_clock 11/1/4; combat_and_life 11/3/1; card_given_up 13/0/1; card_role 11/0/0; tutor_choice 8/2/0; table_politics 4/1/1; engine_bridge 5/0/0; find_answer 4/0/0; borrowed_cards 2/0/0.

## Mixed entries

| Entry | Type 1 half (sightings) | Type 2 half (sightings) |
|---|---|---|
| F-030 | The finisher is cast for X = 0 in passing though it is castable large next turn (2) | The finisher is used as a search now or kept (1) |
| F-039 | Ad Nauseam is refused for a reason that is false (seven cards stay, or no cleanup comes before our turn) (9) | Ad Nauseam for cards at the life left, or held for a surer turn (1) |
| F-043 | Wishclaw Talisman is counted twice in one line (2) | Wishclaw Talisman is used for a win next turn, and an opponent has it meanwhile (1) |
| F-065 | The card exiled for a free answer is a better one than another at hand (3) | A free answer is spent early and costs a second answer (2) |
| F-071 | The last piece of a complete win is not read as such (3) | One of several pieces is countered, or the answer is kept for a later one (4) |
| F-074 (open) | A play takes the held mana though it is not priced, both would fit, or it brings nothing (16) | Our own play or the mana of the answer in hand (19) |
| F-077 | A wheel is cast without reading our own hand or what stands on the table (3) | New hands for the whole table, or wait (5) |
| F-107 (open) | The offer is refused as a cost though it is free or the hand is full of spare cards (3) | A hand with pieces, or five new cards (1) |
| F-131 | The opponents' draw engine is not on the clock (2) | Payable removal for the engine now, or our own play (2) |
| F-150 (open) | Rograkh for {2} does nothing this turn while a payable draw waits (1) | The commander, or a new hand for all (1) |
| F-197 | The opponents' whole power counts as damage, blockers ignored (1) | Cards from The One Ring, or the life it takes later (1) |
| F-249 (open) | No part offers an answer to the tax that shuts every answer (2) | Answer the tax now, or keep the card and live with it (1) |
| F-256 (open) | The spell that returns the engine is not read as the engine (2) | Silence at the engine, or at the finisher (1) |
| F-261 | The ritual and the draw-five it pays for are never offered together (1) | A poor hand kept, or exchanged while the others draw too (1) |
| F-270 | A set-up holds the turn, so the answer in hand is never weighed (2) | Finish our set-up, or answer their board (1) |
| F-301 (open) | The cost of a failed attempt is not counted (2) | A win at about four in ten now, or build on (1) |

Where the two numbers add up to more than the sightings of the entry, both halves are in the same row (F-131, F-197, F-270).

## Type 2 by trade-off

Whole entries and the Type 2 halves of mixed ones (m). In brackets the attributes that should weigh in; `sharing` is proposed, see below.

- **Spend an answer now, or keep it for a nearer or greater threat** (39 sightings): F-065m two answers for one early threat now, or both kept [expenditure, disruption, proactivity]; F-067 a counter at the mana engine now, or at the spell that wins later [disruption, expenditure, proactivity]; F-071m an answer at this piece, or at the one that wins [disruption, expenditure, proactivity]; F-072 the only answer at this threat, or kept for the fastest opponent [disruption, expenditure, interaction, proactivity]; F-083 an early answer at a first rock or commander, or kept for the win [disruption, proactivity, expenditure]; F-131m removal of the draw engine on our turn, or development [proactivity, disruption]; F-142 the bounce on our own turn, or in reply on its owner's turn [proactivity, disruption]; F-228 Red Elemental Blast at the commander now, or kept as a counterspell [proactivity, disruption, expenditure]; F-249m the answer at Defense Grid now, or kept though it will cost three more [disruption, interaction, expenditure]; F-256m Silence now, or when the winning spell is cast [proactivity, disruption].
- **Develop our own board, or keep the mana of an answer** (20 sightings): F-074m a play that builds the board, or the mana for the answer through the round [interaction, acceleration, disruption, immediacy]; F-270m our engine a turn sooner, or their winning board gone [commitment, interaction, immediacy].
- **Which engine, commander, land or upkeep comes first** (16 sightings): F-036 the outlet first or the larger rock first; the plans end 0.01 turns apart [acceleration, immediacy]; F-110 a card now for the land, or its mana for later turns [acceleration, expenditure]; F-150m Silas Renn on the table, or Windfall [expenditure, sharing]; F-164 Necropotence first, or the commander first [acceleration, life]; F-218 the rising upkeep of Mystic Remora, or the plays its mana would pay [expenditure, acceleration, interaction].
- **New cards for the hand, or the hand we hold (and what the others draw)** (8 sightings): F-077m a new hand for us and for three opponents, or the hands as they are [expenditure, interaction, sharing]; F-107m the pieces held, or five unknown cards [expenditure, commitment]; F-261m the hand held, or five new cards with cards for the others [expenditure, daring, sharing]; F-319 five new cards, or the pieces held [expenditure, commitment, daring].
- **Life for cards or for a permanent** (7 sightings): F-039m cards now at the life left, or a surer cast later [life, daring, immediacy]; F-088 cards at 4 life each beside Orcish Bowmasters, or the life [life, expenditure]; F-197m cards for growing life loss, or the life [life]; F-235 the next card of Ad Nauseam, or the life it may cost [life, daring]; F-299 the creature that draws, or five life at 13 [life, expenditure].
- **Search for an answer, or for our own win** (7 sightings): F-089 the tutor for an answer, or for our own next piece [interaction, disruption, immediacy].
- **Use a card that also serves the opponents now, or wait for our win** (6 sightings): F-043m the piece now and the Talisman to an opponent, or wait until it wins at once [immediacy, daring, sharing]; F-141 the tax on answers now, which also shelters the opponents, or only with our win [interaction, daring, sharing].
- **Stop their play, or guard our own win with the same card** (3 sightings): F-129 the counter at their tutor, or for our own win [disruption, interaction, daring]; F-134 the counterspell at a draw engine, or kept for our line [disruption, expenditure]; F-304 the free counterspell at their tutor, or for our win next turn [disruption, interaction, daring].
- **Go for the win now, or build on** (3 sightings): F-202 a set-up protected with a debt for next upkeep, or let go [daring, expenditure, commitment]; F-215 dig on for a win now at about one in three, or take a near sure tutor [daring, immediacy]; F-301m the attempt now, or a later and surer one [daring, immediacy].
- **Use the finisher as a search now, or keep it** (1 sighting): F-030m the finisher as a mana creature now, or kept to finish [commitment, expenditure].

**Proposed attribute `sharing`.** How far we accept that a play of ours gives the other players cards, a search or shelter (wheels, Wishclaw Talisman, Defense Grid). None of the eleven covers what the others gain: expenditure is about our own cards and disruption about stopping theirs. Entries: F-043, F-077, F-141, F-150, F-261.

## Type 2 choices that a fixed rule now makes

These rules must become alternatives with the attributes above. "Partly": an attribute already moves one of the numbers, the rest is fixed. Commits marked * are not in the register's list for the entry.

| Entry | Function | Attributes act | Commits |
|---|---|---|---|
| F-030 | rogthras.py (the last finisher is kept at every priority) | no | b1a43f3 |
| F-039 | nauseam.py worth (GAIN, RISK, EASY); it reads life.floor | partly | abfdeb7b* |
| F-043 | hashaton_dev.py _priority, turbo.py fill (only for a win this turn) | no | 80ffa70 |
| F-065 | interact/spare.py and interact/aim.py _exiles (PITCHED) | partly | 6785441a, f33ac57 |
| F-067 | interact/counters.py counter_by_clock (LATER, still_to_come) | partly | b5fe3795* |
| F-071 | interact/counters.py counter_by_clock (still_to_come, past_countering) | partly | b5fe3795* |
| F-072 | interact/counters.py only_stop, interact/moment.py no_slower | partly | 79cf2d4, cc7bd81 |
| F-074 | interact/keep.py keep_mana (constants lives, PLANNED, DEVELOPS), flash_waits, body_waits | partly | 1566639, 4d49670, 680dfe4, 6d953fe, 66d5a6f7, 21e97f56, aa2c05f2, 8145563a* |
| F-077 | interact/keep.py dear_hand | no | 7af40de, cc7bd81, aa2c05f2, cb2ce53d* |
| F-089 | interact/fetch.py fetch_answer, _loses | no | 52c402e, 8c7b224, 64dfe04b, 1566639 |
| F-107 | refill.py compare, answer | no | 130b152 |
| F-110 | kinnan_dev.py _land_for_a_card | no | a81baa1 |
| F-131 | interact/moment.py engine_out | no | 5a6f627 |
| F-141 | interact/table.py shuts_all | no | 087659f, 668233c |
| F-142 | interact/moment.py not_yet, no_slower | no | 1e4fc9c, 5a6f627, 66d5a6f7, 77ccf72c |
| F-150 | the general rule for commanders and dear_hand | no | ba5ddc60* |
| F-164 | hashaton_dev.py _engine_first, _commander_waits (parameter csi_engine_commander) | no | 2d707d6 |
| F-197 | interact/table.py draws_for_life | no | 68aa6ad |
| F-218 | specialist.py _upkeep_takes_plays, _upkeep_takes_engine | no | d9248b4, e136324, 21e97f56, a1068b79* |
| F-235 | turbo.py reveal (DEATH, and the opponents' damage as a fixed floor); life.py nauseam reads life | partly | 492935a |
| F-249 | interact/shut.py shut_out, refill_now (OURS 4/3, THEIRS 2/3) | no | 78daea8b, adbd1f22* |
| F-256 | interact/moment.py hush, strike | no | adbd1f22* |
| F-261 | exchange.py _worth (GAIN .05) | no | 5c54b23f, cb2ce53d |
| F-270 | the switch plan_rank of plan.py (a set-up gives way at level 1 or 2), interact/moment.py before_theirs | no | 7d438a16 |
| F-299 | blocks.py spare (DEAR 1.5) | no | b2d289f0 |
| F-301 | attempt.py left, planner.py _better_later (RISKY .35, LATER, LOST, GO_MARGIN) | no | f24fa0ba* |
| F-304 | interact/counters.py counter_by_clock and _sure_next (scales the price by our next-turn win) | partly | adbd1f22*, d8e2a810* |
| F-319 | refill.py compare | no | 7a9961da |

Also fixed, with no repair behind it: F-036 the order in the development value of the Hashaton planner; acceleration is read by nothing; F-083 interact/counters.py counter_by_clock; F-088 csi/life.py floor reads life; staple/categories/cards.py life_budget adds a fixed 3 beside Bowmasters; F-129 interact/counters.py counter_by_clock; F-134 interact/counters.py counter_by_clock; F-202 interact/hold.py pact_guard; F-215 the pick of the Tainted Pact dig for Hashaton; F-228 specialist.py _hold_interaction (it reads the card as a counterspell only).

## Open Type 1 entries, most sightings first

A commit in brackets touched the entry after its last sighting; the register still has it open.

- F-074m (16) A play takes the held mana though it is not priced, both would fit, or it brings nothing [8145563a]
- F-112 (13) Lands go down in the wrong order: a tapped one late, an untapped one on a turn that spends nothing [no repair seen]
- F-047 (5) Mnemonic Betrayal is cast as a board wipe, without a plan or the mana to cast what it brings [no repair seen]
- F-025 (3) An ability that untaps the best land is not counted as mana (Oboro Breezecaller with Gaea's Cradle) [e1f0fac6]
- F-107m (3) The offer is refused as a cost though it is free or the hand is full of spare cards [0ddbf22a]
- F-178 (3) A line of creature abilities is planned and paid for while an opponent's permanent forbids them (Cursed Totem) [1a6ab83c]
- F-163 (2) While our own spell or trigger waits on the stack, life, mana or cards are spent as if the turn held nothing more [0ddbf22a]
- F-210 (2) The general attack taps the last creatures whose mana pays for the answer the seat is holding [8145563a]
- F-249m (2) No part offers an answer to the tax that shuts every answer [adbd1f22]
- F-256m (2) The spell that returns the engine is not read as the engine [adbd1f22]
- F-296 (2) While the deck is drawn to protect a win, the scry still puts the protection on the bottom, so it comes last and the … [0ddbf22a]
- F-301m (2) The cost of a failed attempt is not counted [f24fa0ba]
- F-320 (2) A second counterspell is cast at a spell that only guards the one our first answer on the stack already takes (Force … [adbd1f22]
- F-150m (1) Rograkh for {2} does nothing this turn while a payable draw waits [ba5ddc60]
- F-289 (1) A free redirect is not used to defend our own answer on the stack: only the opponents' spells are weighed as threats … [adbd1f22]
- F-290 (1) An answer remembers its target by name and takes the wrong one of two spells of the same name on the stack … [adbd1f22]
- F-291 (1) A land that destroys the winning engine's land is kept because few of our lands are in play, although the clock has … [adbd1f22]
- F-292 (1) Mana goes into a look for a creature while the spell that multiplies mana, castable with the same mana, stays in hand … [973b0b61]
- F-293 (1) A win is proved with a condition on the graveyard that the line's own escape cost removes (delirium for an escaped … [a8441178]
- F-294 (1) A search offers cards it cannot take and the refused pick is named again until the loop guard stops it [a8441178]
- F-295 (1) The win search counts a tutor as finding its card while an opponent's permanent takes the searched card, though … [ea222e98]
- F-303 (1) A tutor stays in hand for the rest of the game because no card it finds brings the win nearer, though a draw engine … [0ddbf22a]
- F-305 (1) The target of a planned tutor stays noted after the tutor is countered, and answers the next card prompt of the turn … [e1f0fac6]
- F-306 (1) A general card rule spends a bounce on a creature whose enter ability its owner uses again, against the target the … [no repair seen]
- F-322 (1) A removal goes to the permanent whose loss takes the most pressure away, not to the opponent whose line is in play … [no repair seen]

Open and Type 2 only: F-304 [adbd1f22].

## Unsure

The likelier type is recorded; this is what would change it.

- **Type 1.** F-022: Type 2 (taxes) against opponents, where the card we give them matters. F-026: The review found no mistake; typed as it was alleged. F-076: Type 2 (interaction, expenditure) if the new hand was worth more than the answer. F-090: The review found no mistake; typed as it was alleged. F-101: No tactic was named that would have helped. F-114: Type 2 (acceleration) if the tutored card was needed that turn. F-165: The review showed that the clock did list the commander. F-207: Type 2 (expenditure) if the hand held pieces worth keeping. F-253: Type 2 (commitment, expenditure) if Finale was kept as the finisher. F-292: Type 2 (acceleration) if the look had to come first to find a land or piece. F-306: Type 2 (disruption) if both targets slowed a win. F-322: Type 2 (disruption) if the removed creature delayed the nearer win as well.
- **Type 2.** F-036: The round 18 and 19 rows with Fellwar Stone before a payable Necropotence may be a dominated order. F-067: In the round 17 row the engine was already running, so the counter added little: Type 1 there if it added nothing. F-110: Type 1 if the hand had no use for a card and the land drop was certain to be missed. F-299: Type 1 if the reviewer is right that nothing on the table could use the five life. F-319: Part of the margin came from a search in hand that was not counted, which would be Type 1.
- **Mixed.** F-030: The two early sightings are one deal, and their large cast next turn was likely, not certain. F-131: Both sightings are one position; it may be plain Type 1. F-150: Since the owner's ruling Silas Renn is never cast, so the Type 2 half is out of date. F-197: One sighting, and with the right count the draw may have been free of risk. F-256: Early may be plainly better, as Underworld Breach leaves at the end of the turn. F-270: If their win came for certain before our next turn, the second half is Type 1 as well.
