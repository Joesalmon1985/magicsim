# RogSi: cards, lines and what the pilot does with them

Deck: `decks/benchmark/cedh-six-v1/rogsi.txt` (Rograkh, Son of Rohgahh and Silas Renn, Seeker Adept). It shares 64 cards with Blue
Farm. The pilot is the same card model (`csi_model = 1`) with one shared module added, `commander_lab/agents/csi/turbo.py`: a
commander's body, rituals, one-turn mana. There is no RogSi module: what is special to the deck is the table `CARDS` in it.

`turbo.py` acts only where `AState.kit` is set (`state.build_state`, for the decks in `turbo.KITS`), so the answers of the four older
decks do not move. Nothing in it names a deal, a seed or a turn.

## Winning lines

"XMage" gives the scenario in `scenarios/rogsi/` and how its one game ended (`scripts/line_bench.py --deck rogsi --agent-config
configs/agents/csi-001-goldfish.toml`, three opponents that do nothing). A game with a set hand proves that the line is carried out to
the end, not how often the deck wins: `adn-l1` and `reversal-adn` depend on what Ad Nauseam finds.

| Line | Needs | Stopped by | Plans | Runs | XMage |
|---|---|---|---|---|---|
| Thassa's Oracle, Demonic Consultation over the trigger | {U}{U}{B} | Oracle exiled, a counter, Teferi | yes | yes | `oc-l1`: won on own turn 1 |
| Thassa's Oracle, Tainted Pact over the trigger | {U}{U}{1}{B} | the same | yes | yes | `op-l1`: won on own turn 1 |
| Underworld Breach, Lion's Eye Diamond, Brain Freeze on ourselves, then the Oracle | {1}{R}, 3 to 6 other cards of fuel | graveyard hate, an artifact lock, Necropotence in play | yes | yes | `breach-l1`: won on own turn 1 |
| The same with the copies on the opponents | {1}{R}, the Oracle gone | the same | yes | yes | `breach-opponents`: won on own turn 1 |
| Breach, Lotus Petal, Brain Freeze | {1}{R}, more storm | the same | yes | yes | no scenario yet |
| Ad Nauseam, then any of the above from the hand | {3}{B}{B}, life | a poor draw | odds dealt out | yes | `adn-l1`: won on own turn 2; `adn-ritual`: won on own turn 1 |
| Wheel of Fortune, Windfall, Timetwister | {2}{R}, {2}{U} | a poor draw | odds by formula | yes | none |
| Final Fortune | {R}{R} and a proved win in the extra turn | losing at its end | yes (Blue Farm's rule) | yes | none for this deck |
| Borne Upon a Wind, Valley Floodcaller: win at the end step | {1}{U} or {2}{U} | the same as the line used | yes (Blue Farm's) | yes | none for this deck |
| Mnemonic Betrayal | {1}{U}{B} and opponents' graveyards | empty graveyards (always so in goldfish) | no | no | none |
| Dramatic Reversal with Isochron Scepter | the list has no Scepter | | no line | | |

**Ways into them**

| Route | How the model counts it | XMage |
|---|---|---|
| Rograkh, Culling the Weak, Rograkh again for {2}, Diabolic Intent | each sacrifice takes one body, the next cast costs {2} more | `intent-rograkh`: won on own turn 1 |
| Rograkh, Infernal Plunge | {R} to {R}{R}{R} | `plunge-breach`: won on own turn 1 |
| Rograkh, Phyrexian Tower | {B}{B} for the body | `tower`: won on own turn 1 |
| Rograkh, Mox Amber, Springleaf Drum | Amber's red pays for the Drum, the Drum taps a summoning-sick Rograkh | `amber-drum`: won on own turn 1 |
| Tutor with Lion's Eye Diamond cracked in response | the hand goes to the graveyard, the card found arrives with three mana | `tutor-under-led`: won on own turn 1 |
| Wishclaw Talisman | {1}{B}, then {1} | `wishclaw`: won on own turn 1 |
| Jeska's Will | {R} for each card in the largest opposing hand | `jeska`: won on own turn 1 |
| Birgi | {R} for each spell after her | `birgi`: won on own turn 1 |
| Flashback | a binned partner cast again at its own cost | `flashback`: won on own turn 1 |
| Mystical Tutor (Vampiric Tutor, Imperial Seal), then Gitaxian Probe or Borne Upon a Wind | the card on top is drawn this turn | `mystical-probe`: won on own turn 1 |
| Dramatic Reversal | untaps Mana Vault, Grim Monolith and the other rocks | `reversal-adn`: won on own turn 1 or 2, by the library dealt |
| Beseech the Mirror, bargained | Blue Farm's rules; the card found is cast free up to mana value 4 | none for this deck |

**Positions that must not lose or must adapt:** `low-life-fetch` (one life: a fetch land would be the last of it) and `low-life-probe`
(two life: Gitaxian Probe for {U}): both won on own turn 1. `neg-short` (two mana: Consultation is not cast alone): did not lose.
`int-null-rod` (an opposing Null Rod: no artifact mana, Lion's Eye Diamond dead, the lands win): won on own turn 1.

## Every card

| Use | Cards | In the model |
|---|---|---|
| Win pieces | Thassa's Oracle, Demonic Consultation, Tainted Pact, Underworld Breach, Lion's Eye Diamond, Brain Freeze | yes, shared |
| Commanders | Rograkh, Silas Renn | bodies, colours for Mox Amber, commander tax. Silas's recursion (an artifact from the graveyard after combat damage) is **not** modelled |
| Bodies | Ragavan, Orcish Bowmasters (two bodies), Hexing Squelcher, Birgi, Valley Floodcaller | bodies; Birgi's {R} per spell; Floodcaller's flash |
| Rituals | Dark Ritual, Cabal Ritual, Rite of Flame, Culling the Weak, Infernal Plunge, Jeska's Will, Strike It Rich, Rain of Filth, Simian Spirit Guide | yes, with colours, threshold and storm. Jeska's Will's three exiled cards are not counted |
| Fast mana | Sol Ring, Mana Vault, Grim Monolith, Arcane Signet, Chrome Mox, Mox Diamond, Mox Opal, Mox Amber, Lotus Petal, Springleaf Drum, Paradise Mantle | yes; Paradise Mantle counts as an artifact and a spell only |
| Untap | Dramatic Reversal, Snap (Rograkh back to hand, two lands) | yes |
| Tutors to hand | Demonic Tutor, Diabolic Intent, Gamble, Beseech the Mirror, Wishclaw Talisman, Demonic Counsel (only with delirium) | yes |
| Tutors to the top | Vampiric Tutor, Imperial Seal, Mystical Tutor | yes |
| Lim-Dûl's Vault | | not as a tutor: XMage asks for the life before it shows the cards. The best of the five goes on top |
| Large draws | Ad Nauseam, Necropotence, Wheel of Fortune, Windfall, Timetwister | yes |
| The One Ring | | **not** modelled: the general rules cast it and draw with it |
| Second use | Flashback, Will of the Jeskai (its flashback half; the draw half is not counted), Mnemonic Betrayal (not modelled) | as noted |
| Cantrips | Gitaxian Probe, Borne Upon a Wind | yes |
| Extra turn | Final Fortune | only with a proved win in the extra turn |
| Interaction | Force of Will, Fierce Guardianship, Deflecting Swat, Pact of Negation, Flusterstorm, Mental Misstep, Mindbreak Trap, Misdirection, Commandeer, Daze, Pyroblast, Red Elemental Blast, An Offer You Can't Refuse, Chain of Vapor, Deadly Rollick, Flare of Duplication | the interaction part's; not cast in goldfish. Flare copying a ritual is not modelled |
| Slow cards | Mystic Remora, Rhystic Study, Defense Grid, Vexing Bauble | the general rules. Vexing Bauble counters our own free spells: not modelled |
| Lands | 22, of them 8 fetch lands; Phyrexian Tower | yes |

Mana values of the 98 cards of the library (a land counts 0): 31 of 0, 25 of 1, 18 of 2, 14 of 3, 5 of 4, 3 of 5, one of 6 or more
(Commandeer, 7). The mean over the 100-card list is 1.5; Blue Farm's is 1.3.

## Ad Nauseam: when to stop

`turbo.reveal`, from the life left and the mana values of the cards that can still come:

1. While no card left in the library costs as much as our life less two, reveal on. Nothing is searched, because one more card costs
   nothing that matters this turn.
2. From there on, stop once the hand wins, or wins at least one time in four, as soon as any card left could kill us.
3. Otherwise reveal on while at most 2% of the library would kill us: one card of about sixty (Commandeer), at 6 or 7 life.

The life a plan still pays is counted by the model: 1 for a fetch land, 2 for an untapped shockland or Gitaxian Probe, 1 a turn for a
tapped Mana Vault. The rule before this one (Blue Farm's) stops near 10.

**Stop at the first card that could kill, or take a small risk?** 80 dealt libraries in each of six positions (Rograkh in play; a land
drop, {B}{B} left, or two lands and a land drop; 40 and 25 life), the same libraries for every rule. A hand that wins stops in all of them.

| Reveal on while the share of the library that would kill is at most | Won this turn | Dead |
|---|---|---|
| 0 (stop at the first) | 20.3% | 0 |
| 2% | 21.6% | 0.8% |
| 4% | 22.3% | 2.1% |
| 8% | 23.0% | 3.7% |
| 12% | 23.8% | 6.9% |
| 20% | 23.9% | 8.3% |

2% wins 1.3 more turns in a hundred for 0.8 deaths: better than stopping as long as a game that goes on would be won less than about 6
times in 10. From 2% to 4% it is 0.7 for 1.3, which is worse from an even chance on. Most of the gain comes from the position with two
lands and 25 life (14% to 22%). The differences are small for 480 libraries.

How often the turn is won, by the life at which the reveals stop. 150 fixed orders of the library, Rograkh in play, 1,000 search nodes a
hand. Dying counts as not winning.

| Position | Life | 12 | 10 | 8 | 7 | 6 | 5 | 4 | 3 | cards seen at 6 | dead at 3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no mana left, a land drop | 40 | 12% | 14% | 18% | 20% | 21% | 20% | 20% | 22% | 24 | 9% |
| no mana left, a land drop | 30 | 5% | 5% | 5% | 5% | 9% | 8% | 9% | 10% | 17 | 15% |
| no mana left, a land drop | 20 | 0% | 0% | 1% | 1% | 1% | 3% | 3% | 3% | 10 | 11% |
| {B}{B} left | 40 | 18% | 19% | 23% | 23% | 25% | 23% | 22% | 22% | 24 | 9% |
| {B}{B} left | 30 | 5% | 6% | 7% | 7% | 10% | 11% | 11% | 13% | 17 | 15% |
| {B}{B} left | 20 | 0% | 1% | 2% | 2% | 2% | 3% | 3% | 3% | 10 | 11% |

Stopping at 6 instead of 10 wins 4 to 7 more turns in a hundred at 30 and 40 life. With 150 orders each number has an error of about
three in a hundred, so the direction is supported and the size is not. Below 5 life the deaths grow fast and the wins hardly do.
**Life matters more than the floor**: at 40 life
Ad Nauseam draws about 24 cards, at 20 life about 10 and it hardly ever wins that turn.

Necropotence keeps the owner's limits: at least 10 life left, at most 20 cards.

## Against opponents who play

The same planning runs with `configs/agents/csi-001.toml` (interactive games). What differs, all in `turbo.py`:

- **Go now or wait** (`Table.waits`). A win that likely fails, such as Ad Nauseam, is weighed against the next turn's chance. In a race
  only the two chances count. Here also: how near the opponents are to winning (the interaction part's threat clock), whether their mana
  is tapped now, and their attackers. Ad Nauseam leaves about 6 life, so a table with 4 or 5 power per opponent makes it wait more often.
  With opponents that do nothing the answer is close to the race's.
- **Its mana stays free.** The next step of that win is proposed as such, above Silas and every other ordinary cast. An answer that stops
  an opposing win still goes before it (`controller.py`). Rain of Filth keeps its fixed limit here: no lands for a long shot.
- **Chrome Mox** takes no win piece: with nothing else to exile it waits in hand, and if it is in play nothing is imprinted.
- **Cleanup** chooses the seven cards together, as in a race, and keeps one answer that costs no mana among them, unless the win next
  turn needs all seven.
- **When to stop revealing** is unchanged: a game that goes on after a failed Ad Nauseam is won less than 6 times in 10 (see above).

The share of games won later (0.4) and the value of a turn (0.9) in `Table.waits` are estimates, not measured.

All 21 positions pass with `csi-001.toml` too (bench rs10ia: 20 won, `neg-short` did not lose; `adn-l1` and `adn-ritual` on own turn 1,
`reversal-adn` on own turn 2). The opponents there do nothing, so this shows that the lines are played, not that the timing is right
against a table that answers and attacks.

## Not done

- Silas Renn's recursion, The One Ring, Mnemonic Betrayal, Flare of Duplication on a ritual, Paradise Mantle's mana, the cards Jeska's
  Will exiles, Will of the Jeskai's five cards.
- A wheel is priced by a formula, not dealt out as Ad Nauseam is; Lion's Eye Diamond is not cracked under a wheel.
- Mulligans use the general rules (`keep.py`): no calibrated table for this deck yet.
