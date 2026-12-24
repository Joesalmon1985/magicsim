# Round 16: mixed round (seed 1733; goldfish on 850a5c8, interactive on 762fc89)

The first six-deck round that is complete: 24 of 24 games finished, 12 goldfish and 12 interactive, 6 fresh and 6 seen deals of each. Each game
has four of the six decks (Blue Farm, Kinnan, RogThras, Sisay, RogSi, Hashaton), so each deck has 8 seats in goldfish and 8 in interactive play.
Seen deals are earlier game seeds with new pods. The goldfish half was played on 23 Dec and the interactive half on 24 Dec (one game, ia-seen-05,
late on 23 Dec), so the two halves are on different builds. Both ran before engine patch 0022.

Sources: `runs/tr-r16/{stats,audit}` and the game folders `runs/tr-r16-*` (not in the repository). Turn by turn accounts of four interactive games:
`reports/`.

## Figures

Winning round is the table round, median (mean).

| mode | seeds | games (won) | wins BF / Kinnan / RogThras / Sisay / RogSi / Hashaton | winning round |
|---|---|---|---|---|
| goldfish | fresh | 6 (6) | 2 / 0 / 1 / 0 / 2 / 1 | 3.5 (3.17) |
| goldfish | seen | 6 (6) | 2 / 1 / 0 / 2 / 1 / 0 | 4 (4.33) |
| goldfish | all | 12 (12) | 4 / 1 / 1 / 2 / 3 / 1 | 4 (3.75) |
| interactive | fresh | 6 (6) | 1 / 2 / 0 / 0 / 1 / 2 | 5 (5.83) |
| interactive | seen | 6 (6) | 1 / 2 / 2 / 0 / 1 / 0 | 8 (8.33) |
| interactive | all | 12 (12) | 2 / 4 / 2 / 0 / 2 / 2 | 7 (7.08) |

Mean game length in player turns: goldfish 13.17, interactive 24.5 (longest 54).

By deck, wins out of 8 seats and winning round (wins only; small numbers):

| deck | goldfish: wins, median (mean) | interactive: wins, median (mean) |
|---|---|---|
| Blue Farm | 4, 4 (4.25) | 2, 5.5 (5.5) |
| Kinnan | 1, 3 (3.0) | 4, 9.5 (9.75) |
| RogThras | 1, 4 (4.0) | 2, 9 (9.0) |
| Sisay | 2, 4.5 (4.5) | 0 |
| RogSi | 3, 2 (2.67) | 2, 2.5 (2.5) |
| Hashaton | 1, 4 (4.0) | 2, 6 (6.0) |

Round 15 had four decks, so these figures do not compare with it deck by deck.

## Missed wins, promises, undone casts

| | goldfish | interactive |
|---|---|---|
| missed wins, certain (audit) | 1 (Hashaton, gf-seen-02) | 9 (Kinnan 4, Sisay 3, Blue Farm 1, Hashaton 1) |
| wins attempted and stopped (audit) | 0 | 4 |
| promised wins kept / broken by us / stopped | 12 / 0 / 0 | 9 / 6 / 9 |
| undone casts and activations | 0 | 24 |
| missed disruption candidates | n/a | 2 (1 against the winning turn) |

* The audit's figures are a lower bound on some things and an upper bound on others: it assumes goldfish play, and its mana is approximate. Of the
  interactive misses, only Sisay's on turn 33 of ia-seen-03 was checked by hand (the loop was on the battlefield and unused). The Hashaton one
  (ia-fresh-04) is marked weak by the audit: finite mana decides it. The Blue Farm one (ia-seen-05, round 9) is wrong by its reviewer: Damping
  Sphere made the line cost more than Blue Farm had, and the audit does not price taxes.
* Hashaton's goldfish miss is a win by the discard to hand size (Dack in the cleanup step of round 5), which its reviewer had found by hand.
* Broken by us: RogSi 5 (ia-fresh-01, three in ia-fresh-02, ia-seen-05), Blue Farm 1 (ia-seen-05).
* Stopped promises: by Force of Will (2), Trickbind, Flusterstorm, Fierce Guardianship, Mindbreak Trap, Strix Serenade, Commandeer and Swan Song.
* Undone casts (payment did not go through): RogSi 10 (Chord of Calling 3, Snapback 3, Demonic Consultation 2, Silas Renn 1, Wishclaw Talisman 1;
  the Chord and Snapback casts are of cards from exile), Kinnan's commander 6, Hashaton 6 (commander 2, Grand Abolisher 2, Smothering Tithe 1,
  Orim's Chant 1), RogThras 1 (Chord of Calling), Sisay 1 (commander).
* Missed disruption candidates: Blue Farm passed Force of Negation on Kinnan's Basalt Monolith (ia-seen-01), and RogThras passed it on Grim
  Monolith in a winning turn (ia-seen-04).
* Two self-inflicted losses to an unpaid Pact of Negation of their own: Kinnan (ia-seen-01) and Hashaton (ia-seen-04).

These figures were counted again on 24 Dec with corrected tools. **The tools changed, not the games.** Before, by deck:

| | before | now | why |
|---|---|---|---|
| goldfish missed wins | RogSi 1 | Hashaton 1 | Gemstone Caverns without its luck counter makes only {C}; the discard to hand size is now read |
| interactive missed wins | Kinnan 3, Sisay 3, Blue Farm 1, Hashaton 1 | Kinnan 4, the rest the same | removal that was itself countered no longer counts as a stop (ia-seen-04, round 6) |
| wins attempted and stopped (audit) | 5 | 4 | the same countered removal: Kinnan's in ia-seen-04 is a missed win now |
| promises broken by us | RogSi 3, Sisay 1, Blue Farm 1, Hashaton 1 | RogSi 5, Blue Farm 1 | Sisay's was stopped by Trickbind; Hashaton's was a remark about RogSi; two of RogSi's had words the tool did not know |
| lost to its own Pact | Kinnan 1 | Kinnan 1, Hashaton 1 | Hashaton cast two more spells while the Pact's trigger waited (ia-seen-04) |
| promises stopped | 7 | 9 | that Trickbind, and Blue Farm's Intuition in ia-fresh-01 (Force of Will) |
| casts counted, goldfish / interactive | 229 / 516 | 307 / 574 | casts with a target, for free or by escape were left out, and 89 more interactive ones stood under a wrong name |

Commits: `569e53e`, `16f5f58`, `e34afe5`, `9d8b576`, `42b4626`, `6d85699`, `90edfc3`. The message of `9d8b576` says a quarter of all interactive casts were
missing; exactly, 58 of 574 were missing and 89 misnamed.

## Scorecard by deck

Tables: `SCOREBOARD.md` (i3) and `runs/tr-r16/stats/summary.md`. Checked by hand against the twelve interactive verdicts. Every answer the reviewers
call certain and missed at the win is there. What the scorecard does not see, and why:

* Answers outside a win attempt: Hashaton's early Mental Misstep and Strix Serenade (ia-seen-04), Sisay's Deflecting Swat (ia-seen-02), Orim's Chant
  against a lethal attack (ia-seen-05), Cyclonic Rift's overload and other sweepers (ia-fresh-01).
* Protection that must be fetched: Hashaton's Wishclaw Talisman under Swan Song (ia-seen-05) reads as "nothing held".
* Answers that are not cards in hand to be cast: a land's channel ability (Boseiju, ia-fresh-03).
* Whether mana spent earlier should have been kept: RogSi's Mindbreak Trap (ia-fresh-04) reads as "tapped out in its own turn", which is a fact, not a fault.
* A line that resolves without winning and without the pilot saying it wins: Kinnan's Basalt Monolith in round 7 of ia-seen-04. It is a certain missed win.
* Why an own attempt broke off: Blue Farm's and RogSi's under Damping Sphere (ia-seen-05, round 9) are "broken off" or "stopped" only.

### Why most seats had no answer

Of the 77 opposing attempts met, 18 found a seat with an answer that would have stopped them. The other 59:

* 38 did not need this seat: another seat stopped 21, and 17 ended by themselves. In 3 of the 38 the seat could have paid for an answer as well.
* 1 used an answer that did not stop it (Blue Farm's Red Elemental Blast at Kinnan, Bonder Prodigy, ia-fresh-05), and 20 won with nothing done.
* What the seats had in those 20: no such card 6, a card that does not fit 4, removal only 3, tapped out in its own turn 3, shut out by Grand Abolisher
  or the like 2, no moment for it 1, payable but undecidable 1.

So mana was the reason in 3 of the 20, and the hand in 13. Over all 58 without an answer the seat held no answer in 26, one that does not fit in 11, and was
tapped out in 7. One round of eight seats a deck is little, but round 15b says the same: of 33 wins with nothing done, the hand in 24 and mana in 6
(`SCOREBOARD.md`, i4). Holding mana back would therefore have reached few of these wins; having or finding an answer is the larger part.

## Sisay in interactive games: no win in 8 seats

"Turns" are Sisay's own turns. "Best estimate" is the pilot's own "wins in N turns". "Last plan" is the planner's last answer on how far the
loop board was. Rounds are table rounds.

| game | won by, game turns | Sisay turns | best estimate | last plan | other |
|---|---|---|---|---|---|
| ia-fresh-02 | Hashaton, 29 | 7 | 2 turns (round 3) | no loop board within 4 turns | commander cast 3 times, searched twice |
| ia-fresh-04 | Hashaton, 15 | 4 | 1 turn (round 4) | 3 turns (Derevi, Emiel, Gaea's Cradle) | commander cast once, searched once |
| ia-fresh-05 | Kinnan, 15 | 4 | none | no loop board within 4 turns | commander cast twice, no search |
| ia-fresh-06 | RogSi, 5 | 1 | none | no loop board within 4 turns | commander never cast |
| ia-seen-01 | RogThras, 28 | 7 | 1 turn (round 7) | 2 turns (Selvala, Derevi) | commander cast twice, no search |
| ia-seen-02 | Blue Farm, 18 | 5 | said it was winning in rounds 4 and 5 | 2 turns | Chord of Calling countered by Force of Will; then the search countered by Trickbind |
| ia-seen-03 | RogThras, 34 | 9 | 1 turn (round 4) | no loop board within 4 turns | audit: a certain win in three rounds, not taken; the loop (Selvala, Emiel, Tyvar) was there on turn 33 |
| ia-seen-06 | RogSi, 10 | 2 | none | no loop board within 4 turns | commander cast once, no search |

## Commits between the two halves (850a5c8 to 762fc89)

- `8f88206` Blue Farm: a pile holds mana when only mana and the loop's outlet are missing
- `3fbfeb6` A step that names an ability picks that ability from the list, by its text
- `f8d4a47` Win search: Hullbreaker Horror still in hand returns Orcish Bowmasters before the deck is drawn
- `f002fbe` A committed win keeps its own step when an answer of ours goes above it
- `cea124a` race.cmd deal: a recorded training game again with a person in one deck's seat
- `8bb51dd` Hashaton: the one-short position names the land it draws instead of relying on the seed
- `a04195f` Harmonize and flashback count as casts for every deck, once, where the player counts its casts
- `512fdd1` HASHATON.md: opening hands measured, kept against sent back
- `03c3753` Hashaton: Chrome Mox never exiles a piece of the line: the cards the engine lists without a name are left out of the choice
- `226e233` Every deck: a card given up for Chrome Mox is one of our hand, and the keep rule speaks for it
- `c801720` Interaction: an answer is not the card we give up while another costs us less
- `f832cde` Interaction: what is good for its target goes to a permanent of ours or to nobody
- `b8a3dbb` Interaction: protecting our own win attempt is worth what stopping one of theirs is
- `5f35a06` Interaction: Silence in an opponent's main phase, while the winning spell is still to be cast
- `b5fe379` Interaction: a counterspell is priced by the spells still to come from three opponents
- `18d3c92` Interaction: a search or a draw is given up at what it brings our own win, not as a blank card
- `222e1cf` RogSi against opponents who play: Ad Nauseam is planned in interactive games as in goldfish
- `762fc89` Interaction: an answer is paid with the mana of an ability that taps several other permanents (The Cabbage Merchant's Foods)

## After the round

* Correction to the message of `b192557`, which says that no goldfish answer changes: two do, both Sisay's in tr-r13-gf-seen-04 (rows 31 and 32,
  round 3). She keeps a Treasure instead of casting Deathrite Shaman as a third spell. With the next turn's position changed to match she still
  finds the win of round 4, so she is not slower. In all, 33,536 prompts of rounds 13 to 16 were answered with both counts: these two and four
  interactive ones of Blue Farm differ.
* Commits since 762fc89 (17 at the time of writing, `git log 762fc89..HEAD`) have not been played in a round.
* Engine patch 0022 (the Lim-Dul's Vault question shows the cards) was installed at 09:22 on 24 Dec. Checked on the same commit, 762fc89:
  * ia-fresh-03 played again (`chk22-ia-fresh-03`) gives the same game answer for answer: 896 rows over the four seats.
  * ia-fresh-02 played again (`chk22-ia-fresh-02`) is the same until its first Lim-Dul's Vault question (seat 0, row 57). "These cards stay: the
    question does not show them" became "none of [five names] is the piece", so Hashaton digs on. It is then another game, which Sisay won on turn 35.
* Also on 762fc89, on the deal (game seed 817603829) of a game a person played and won as Sisay on game turn 17 (by their own note), the AI's Sisay won
  on turn 16 with Shang-Chi, Ioreth, Marvin, Mount Doom, Emiel and Derevi. This is not a round game and is not counted.

## Not summarised here

Per-game reviews of the 12 goldfish games are in `runs/tr-r16/verdicts/`. Per-card casts, searches and activations are in
`runs/tr-r16/stats/cards.md`.
