# The decks RogThras and Blue Farm: every way they win, and what the new pilot proves

28 December. Files: `decks/rogthras.py`, `decks/bluefarm.py` and their tests in `tests/pilot`. The lines come from `docs/cedh/combos/`, `strategy-guides.md`, `training/`, `data/csi/`, `data/cedh/lines.toml`,
the combination catalogue and the won games of round 24. Each piece is in the 100-card list of its deck; what a card does was compared with the description in `cards/`.

"Proved": from a made position the planner offers a plan that is certain and ends in a win. "Desk": the pilot then plays it out prompt by prompt with one plan and nothing undone. Numbers in
the last column are the wishes under "Decks RogThras and Blue Farm" in [wishes.md](wishes.md).

## Blue Farm

Each proved line has a near miss with a piece missing, one with less mana and (all but the small library) one with a lock in play (Rule of Law or Collector Ouphe); none is taken for a win.

| Line | Needs | Proved | Desk | Waits for |
|---|---|---|---|---|
| Consultation, then Oracle | {U}{U}{B} | yes | yes | |
| Pact, then Oracle | {U}{U}{1}{B}; no card twice in the list | yes | yes | |
| the same, paid by a ritual | | yes | yes | |
| the same, Oracle found by Demonic Tutor | {1}{B} more | yes | yes | |
| Oracle first, the exiler in answer to its trigger | same mana, safer | no | | 8 |
| Consultation and Pact, Pact takes the Oracle | {U}{U}{B}{B}{1} | yes | not tried: the desk's Pact takes nothing | |
| Oracle with devotion for a small library | library no larger than devotion | yes | yes | |
| Oracle in play, exiler, Flash Photography on it | {2}{U}{U} | yes | not tried: no recorded prompt | |
| Oracle in the graveyard, exiler, Sevinne's Reclamation | {2}{W} | yes | yes | |
| Oracle or exiler or both out of the graveyard under Breach | {1}{R}, 3 other cards each | yes | yes | |
| Demonic Tutor out of the graveyard under Breach | {1}{B}, 3 other cards | yes | yes | |
| Breach, Diamond, Brain Freeze | {1}{R}, 3 other cards | yes | yes | |
| the same, Breach found by Demonic Tutor | mana that just suffices | yes | yes | |
| the same with lands to spare | | yes | yes | |
| Breach, Station, Petal | {1}{R}, {2}, {U}{U} | yes | yes | |
| Breach, Station, Diamond | {1}{R}, {2} | yes | yes | |
| Breach, Station, Petal, another artifact in play | the same | yes | yes | |
| Breach, Station, another Mox | | no | | 10 |
| Breach, Brain Freeze with Petal or rituals as mana | | no | | 10 |
| a tutor for the top and a draw this turn | | yes | yes | |
| Beseech for the missing half | {1}{B}{B}{B} and something to give up | in one recorded game (Breach) | | |
| cover first (Silence, Grand Abolisher, Voice of Victory) | | the win is found, the cover is not put before it | | 11 |
| Intuition, Gifts Ungiven, Final Fortune, Mnemonic Betrayal, Tymna's cards | | no | | 17 |
| Brain Freeze on all opponents, then Wheel of Fortune | | no | | 17 |
| Wheel with Orcish Bowmasters (and Delney) | 6 wheels, 3 with Delney | not tried: only with a loop | | |

Cards, not wins (recipes that draw): Ad Nauseam, Necropotence, Wheel of Fortune, Rhystic Study and Mystic Remora. Kraum and Tymna are cast by "a good turn"; that their attacks bring cards is not planned.

From recorded games, proved from the made copy of the position: `gf-fresh-12` and `ia-seen-04` (Pact), `ia-fresh-08` and `ia-seen-12` (Breach, Diamond, Freeze). `gf-fresh-08` (Beseech for Breach) and `gf-seen-15`
(Pact with lands given up). Waiting: `ia-fresh-17` (a long search; proved in the replay of the game after the first plays) and `gf-seen-01` (10).

## RogThras

| Line | Needs | Engine put together | Win proved | Waits for |
|---|---|---|---|---|
| Finale of Devastation, X at least 10, and attack | 12 mana, creatures enough | | yes | |
| an army with Samut, Hazoret's Champion attacks | haste | | yes | |
| Squirrel Girl, Vitality or Rite, Shang-Chi or Samut | {1}{G}{G}{G} and two Squirrels | yes, also through Green Sun's Zenith | no | 2, then 3 or 4 |
| Squirrel Girl, Earthcraft, Forest | the same | yes | no | 2, then 3 or 4 |
| Witness, Snap, Cradle | Cradle for 5 and a blue land | yes | no | 2, 5, then 3 |
| Oboro, Talon Gates, Cradle | Cradle for 6 | the pieces are data, no test yet | no | 2, then 3 |
| Witness, This Town Ain't Big Enough, Cloud of Faeries, Cradle | Cradle for 7 | no recipe: a play with two targets | no | 2, 10 |
| Springheart Nantuko on Dryad Arbor | each new Arbor gives 2 mana at once | no recipe | no | 16 |
| Thrasios with endless mana | {4} a card | | no: stops at the top card | 3 |
| Wan Shi Tong with a large X; Faerie Mastermind again and again | endless mana with blue | | no | 3, 17 |
| Vibrance again and again | 14 casts for 40 life | | no recipe | 2 |
| Chatterstorm with many spells, then haste | | | no | 4 |

A look at the top card, one at a time, stays an ordinary play worth its chance; no line is proved on it.
Near misses that hold: too few creatures, no haste, mana short, no Cradle, too much life, Cursed Totem on the Squirrels. Two that did not hold, haste for abilities only and a second
spell under Rule of Law, are repaired (wish 1).

Recorded: `ia-fresh-04` (Finale) is proved. `ia-seen-18` waits for 4.

## Measured on recorded prompts, ten seats of round 24 a deck

The seats were won by the old pilot; the new one answers each recorded prompt, and is shown the old one's plays. "Unplanned" is therefore high: many prompts belong to plays the new pilot did not choose.

| | Blue Farm | RogThras |
|---|---|---|
| prompts answered | 2619 | 3218 of 9 seats |
| time a decision: mean, median, 99 %, longest | 17 ms, 1.2 ms, 276 ms, 3.7 s | 86 ms, 1.9 ms, 1.5 s, 15.5 s |
| crashes, answers that are not legal | 0, 0 | 0, 0 |
| prompts without a plan's answer | 21.8 % | 13.3 % |
| a proven win no later than the old pilot's winning turn | 9 of 10 | 3 of 10; see below |

RogThras: positions with more than 30 permanents of ours were left out for their time (1418 prompts), and `ia-seen-14` was stopped: single decisions took up to 56 s there (wish 6). The mean of the table is without that seat.
The full planner proved `gf-seen-16` and `ia-fresh-04` (Finale) and `ia-seen-15` (attack). On the large positions only the check for an attack or a Finale was run, with haste counted rightly:
it finds the win in `gf-seen-10`, `ia-fresh-02`, `ia-fresh-15`, `ia-fresh-19`, `ia-seen-13`, `ia-seen-14` and `ia-seen-18` as well, but only after the old pilot had made the mana and the Squirrels
or dug for the Finale. **From the start of the turn the new pilot would have won few of them**: the engines do not run yet.

**Blue Farm again, 28 December in the evening** (6a1d1638, the machine shared with other work, so times are too long): 2619 prompts, none left out; mean 36 ms, median 0 ms, 99 % 1.27 s, longest 2.5 s; 3.9 %
without a plan's answer; a proven win no later than the old pilot's winning turn in 10 of 10, so the misses of Blue Farm below are met.

**Over the bridge** (goldfish, three deals each): Blue Farm won in its turns 4, 6 and 6, RogThras in 8, 6 and 8, Hashaton in 10 and 9 and once only after a repair of the link (see wishes.md).

The misses and their causes:

- Blue Farm `gf-seen-15`: the lands must pay the blue for the Oracle, then be given up for black mana for Pact; that is the exiler in answer to the trigger (8).
- `ia-fresh-17` is proved, but only after the first three plays of the turn; before that the payment that gives up the tapped land is not among those tried (9).
- `gf-seen-01` is proved only at the end of the old pilot's loop with Chrome Mox (10), `ia-fresh-08` only once Breach and the first Brain Freeze were played.
- RogThras, engine never started: `gf-seen-10`, `ia-fresh-19`, `ia-seen-13`, `ia-seen-18` (Squirrels: 2, 4), `ia-fresh-02`, `ia-fresh-15`, `ia-seen-14` (Talon Gates or Snap, then Thrasios: 2, 3).
