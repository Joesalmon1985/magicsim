# Round 23: the round before the strategy calls are drawn (seed 1740)

96 games, 24 each of goldfish and interactive on seen and fresh deals, played on 26 and 27 Dec 2026: 59 on dd413ee7 and 37 on 5a64a1e8 (the same pilots with one crash repaired).
All 96 finished; one game that the crash had ended was played again. Strategy still followed the fixed rules, so the round is the measure "before" for round 24, where near calls are
drawn from the game's seed. Every game is reviewed. Tactical mistakes (Type 1) are in `FAILURES.md`; matters of judgement (Type 2) are listed below and are not repaired.
Sources: `runs/tr-r23/` (not in the repository). Reports of four interactive games, drawn with the seed of the round: `reports/r23-ia-{seen-23,fresh-16,seen-17,seen-22}.md`.

## Figures

| wins | goldfish seen, of 16 | goldfish fresh, of 16 | goldfish, of 32 | interactive seen, of 16 | interactive fresh, of 16 | interactive, of 32 |
|---|---|---|---|---|---|---|
| Blue Farm | 2 | 5 | 7 | 2 | 4 | 6 |
| Kinnan | 6 | 5 | 11 | 4 | 3 | 7 |
| RogThras | 1 | 0 | 1 | 5 | 2 | 7 |
| Sisay | 4 | 4 | 8 | 6 | 8 | 14 |
| RogSi | 3 | 7 | 10 | 3 | 1 | 4 |
| Hashaton | 8 | 3 | 11 | 4 | 6 | 10 |

Mean winning round: goldfish 3.50 (3.67 in round 22), interactive 4.83 (4.89). With 32 seats a deck, a difference of four or five wins is no proof of anything.

The win audit names 99 certain wins, 88 of them taken: Kinnan 18 of 22, Sisay 20 of 22, Blue Farm 12 of 13, RogThras 8 of 10, RogSi 12 of 14, Hashaton 18 of 18. An audit miss is a lead,
not a verdict: the one of Kinnan in ia-seen-24 is wrong (Kinnan had the text of another card). An answer in hand that would have stopped an opponent's win was used 54 times and missed
three times, all by Blue Farm.

**RogThras won one goldfish game of 32.** Two certain wins were thrown away while they were carried out, about five games ended one turn too soon for it, and in most of the rest a piece was
missing (Oboro, Talon Gates) or the others were faster.

## Type 1: tactical mistakes

191 findings of the reviewers: 87 new entries of the register, and 53 entries that had been repaired and were seen again.

| findings | goldfish | interactive |
|---|---|---|
| Blue Farm | 7 | 21 |
| Kinnan | 9 | 28 |
| RogThras | 10 | 18 |
| Sisay | 8 | 16 |
| RogSi | 22 | 31 |
| Hashaton | 7 | 14 |

Most open entries at the end of the review: development 22, mana payment 15, win planning 14, bind execution 12, reserve means 12, answer choice 11, complete combination 10.

## Type 2: matters of judgement

66 notes: RogSi 19, Hashaton 14, Blue Farm 11, RogThras 9, Sisay 7, Kinnan 6. Those with a question that can come back:

- RogSi, ia-fresh-01: Which tutor goes first: the one an opponent may counter or the one that hands an opponent a tutor (Imperial Seal, Wishclaw Talisman)
- RogSi, ia-fresh-02: Demonic Consultation for a draw engine now, or kept for the win with Thassa's Oracle
- RogSi, ia-fresh-06: Necropotence at 7 life with nine cards in the library: cards now, or life kept
- Blue Farm, ia-fresh-07: Life paid for cards, everything tapped and the only blocker attacking, before a board of ten power
- RogThras, ia-fresh-08: The first land makes mana for a creature, or blue for a one-mana counterspell with a turbo deck still to act
- Blue Farm, ia-fresh-11: Silence with spare mana before our own draw engine, or kept for the opponents' turns
- Kinnan, ia-fresh-11: A win attempt with all mana now, or a turn later with the mana of the protection held
- Blue Farm, ia-fresh-12: A verified win of this turn, or a shield first and the win next turn, with three opponents holding open blue mana
- Kinnan, ia-fresh-18: Removal at the commander that comes back or at the lasting engine piece of the slightly nearer opponent
- Blue Farm, ia-fresh-18: Win in round 2 without protection or wait for it
- RogSi, ia-seen-06: Two free answers and a land drop to force a tutor through in round 2, or keep them for the win
- Hashaton, ia-seen-07: A Pact that cannot be paid for, against a win this turn: use it or hope for another seat
- Hashaton, ia-seen-07: Commander or card engine first with three lands
- RogThras, gf-fresh-06: A cheap search takes another search for a combination piece, or the land that makes more than the whole board this turn (Green Sun Zenith or Crop Rotation for Gaea Cradle)
- Hashaton, gf-fresh-17: The dig that wins now one time in three, or the search that wins next turn (Tainted Pact for Lion's Eye Diamond, Wishclaw Talisman)
- RogSi, gf-seen-20: The missing colour now by a consultation that exiles much of the library, or the win a round later with a land (Demonic Consultation for Lotus Petal, Underworld Breach)
- RogSi, gf-fresh-11: Three mana on round 2: the tutor for next turn or the draw engine now (Wishclaw Talisman, Rhystic Study)
- RogSi, ia-seen-13: A wheel for everyone, or a search for our own payoff, with the same mana
- Hashaton, ia-fresh-21: A draw engine with all mana, or one mana open for a Silence effect against the next big draw or win turn
- RogThras, ia-fresh-24: A free counterspell at an early search for two opponents, or held for a spell of a win (Mental Misstep at Scheming Symmetry)

How such calls are drawn from round 24 on: `docs/cedh/architecture/TACTICS-AND-STRATEGY.md`, pages "Wiring" and the pace of a win (`csi/pace.py`).
