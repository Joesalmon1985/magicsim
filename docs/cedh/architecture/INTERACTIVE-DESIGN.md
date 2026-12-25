# Interactive play: design

Status: being built. The owner's brief of 23 Dec 2026 (`docs/briefs/mixed-rounds-v6.md`) starts interactive training
alongside goldfish training, without waiting for a goldfish round with nothing faster.

The owner's rule (22 Dec 2026): keep the interaction logic almost siloed from the winning and developing logic, with a
master controller that balances which aspect is in charge at any point.

## Today

* `csi/controller.py` takes every recommendation, gives each part's best action as a proposal and picks one, in the order of
  precedence of `csi/arbiter.py`: a committed line's step, a win or the answer to an opposing win, a verified win, what protects a
  line, progress, the rest. Each decision's record (`plan["controller"]`) holds every proposal and why the others were not taken.
* The interaction part is the package `csi/interact/`. The other parts reach it only through the questions of `csi/port.py`, whose
  default answers are "nothing" (`tests/test_interact_separate.py`).
* The reference advisers' interaction (removal, targeting) still scores beside ours at the lowest level. It is switched off group by
  group as ours takes over; aiming is ours where the clock names a target. The stack adviser is off in interactive games
  (`port.replaces`): `counters.py` and `protect.py` answer its question.

| Module | Does |
|---|---|
| `lines.py` | the known winning lines of both tables as slots, and which card fills a slot by its rules text |
| `clock.py` | how many turns each opponent is from winning, and what the loss of each permanent costs them |
| `aim.py` | where our removal, bounce, theft and damage go, and an instant answer kept while nothing it can hit matters |
| `resolve.py` | what a spell on the stack brings its caster when it resolves, in the clock's pressure |
| `counters.py` | which of those spells is worth an answer, and which answer |
| `abilities.py` | the same for an ability on the stack, and which one our answer is aimed at |
| `redirects.py` | a new target for an opposing ability that is a step of a line |
| `graves.py` | a card exiled from a graveyard in answer to the spell that wins with it; a graveyard put back against a win with an empty library |
| `tonight.py` | the clock for the turn under way: what its player still wins with, from the mana that is left |
| `moment.py` | removal on the turn an opponent wins, once every piece of its line is there; Silence while a spell is still to come; no attack when it would kill us |
| `fetch.py` | a search of ours that brings an answer instead of a piece |
| `reply.py` | a search at instant speed that brings the answer to what is on the stack now |
| `rescue.py` | the turn an opponent wins with nothing in our hand to stop it: every instant tutor, pile and draw, by the chance of an answer in time |
| `overload.py` | Cyclonic Rift for its overload cost: all their nonland permanents instead of one |
| `keep.py` | the mana an answer in hand needs, against what a play of ours brings |
| `spare.py` | an answer discarded, exiled for a free spell or played as a land |
| `locks.py` | what a lock on the table costs a spell of ours |
| `departs.py` | a lock that holds an opponent, and who is released when it or its player leaves |
| `seen.py` | what an opponent's spells have shown: a searched card still held, a commander cast before |
| `open_hand.py` | cards everybody saw go to an opponent's hand |
| `threats.py` | opposing wins on the stack, the board and in combat: the score that calls for an answer |
| `answers.py` | which card stops a win, and its target |
| `protect.py`, `hold.py` | protecting our win; answers kept payable |

**The clock.** For every line of an opponent's colours: what is missing, and whether it comes from the command zone, from a permanent
that searches the library again and again, or has to be found with a hand of that size. The answer is in turns after their next one;
below 0 the line is in play. `pressure` adds the lines up, a turn further off weighing half, and a permanent's `danger` is the pressure
that goes with it. So Sisay with five mana counts before any piece shows. It reads only what everyone sees. Every interactive decision's
record holds it (`plan["controller"]["clock"]`). `scripts/threat_clock.py` measures it on recorded games.

It also reads what was shown and what else a board can do. A card an opponent searched for is in the hand until one the search could
have found is cast (`seen.py`; a round later it counts as unknown again), at half the wait of an unknown card, since it may be an
answer. A commander cast is not that card. The card of a pile (Intuition) is waited for three rounds, since it was chosen for what went to the
graveyard with it. A card seen going to the hand is known until it is seen again (`open_hand.py`): a permanent returned there, a card taken
back from the graveyard, and the card of a pile we chose from ourselves. A known card, or a spell on the stack, that takes a permanent back
from the graveyard counts as a search among what lies there, for its mana. For the next engine build: the engine shows a pile only to the
player who chooses from it, although the search reveals it to all, so the other two players know that one card is held but not which.
A spell with flashback or harmonize counts while its mana is there. A permanent that untaps others gives their mana once more,
abilities made cheaper cost less, and a commander seen cast before costs its tax. Underworld Breach in the graveyard does not bring
itself back. `turns` says when a win may come; `rank`, all lines together, says who is the most dangerous. An endless engine in play
ranks as one that still has to find its outlet: Kinnan with Basalt Monolith stood through 33 looks without a win and 8 with one.

A commander another player holds is not castable for its owner; for the holder it is a card of the board like any other, not a sign of
which deck they play. A deck's colours are its commanders' identities, a colour indicator included (`cardfacts.identity`): without it
Rograkh brought no red, and no red line of RogSi was ever read. The engine says how often a commander was cast, so a second copy of the card is not mistaken for it. A deck
counts lines as foreign to it only once a line of its own is known (`csi/decks.py` names the decks).

**Aim.** A win named by the strategy, an artifact lock or a shield names the target first. Otherwise the answer goes to the permanent
with the greatest danger for what it does: a bounced artifact that makes mana only costs its price again, a stolen commander does not
come back, a Mana Vault back in hand is mana for them, damage counts by the hits still needed and the chance they come. Below a small danger the reference advisers still choose.
Damage counts within one player's turn. A committed set-up leaves its target to `aim` unless its step names one.
What is good for its target by the card's own words (`cardfacts.helps_target`: an untap, a keyword, a counter; Snap's second half) goes
to a permanent of ours or to nobody, and is no removal.
An instant or a channelled land waits when nothing it can hit is worth it (`aim.WORTH`), unless a line of ours or the defence asks.
Announcement and aim agree: where an adviser names one target and our aim would take another, the cast has to be worth it at the
one it gets (`aim.ELSEWHERE`). Where the clock names no target, removal goes to the permanent its reason named (`aim.note_removal`), or
to the piece whose loss breaks the engine it named. The mode of an answer cast for a spell is the one that reaches a spell
(`answers.answer_mode`): in round 16 three Red Elemental Blasts were cast at a spell and all three took "destroy". A permanent that draws counts for the cards it still brings, in its danger only: in `turns` they made
the warnings of round 14 worse (16 wrong of 27 instead of 14 of 25; round 15 did not change).

**The two new decks.** `data/csi/six-lines.toml` holds the lines of RogSi and Hashaton for the clock alone, each for its own deck, and
which of the older lines are theirs as well. Hashaton's Dack is discarded, so he costs nothing and no counterspell waits for him; once
the Diamond, the Cookbook or Dack in the graveyard is there, the win is one card away, at instant speed. Spells count in their order:
Reanimate before Entomb is spent. RogSi wins from one card, Ad
Nauseam, and an unknown card of its hand counts for the fast mana the list holds on average. Not measured on games yet.

On round 13 (12 interactive games) and one older game the clock said "about to win" before the winning turn in 10 of 13 and was wrong
12 of the 29 times it said so; the score in `threats.py` (0.5 and over): 6 of 13, wrong 41 of 51. The numbers in it were set on
these same games. On round 14, the first games it had not seen: 5 of 12, wrong 12 of 21 times; the score 8 of 12, wrong 38 of 52.
With what was shown added, set on rounds 12 and 13 only: 7 of 12 on round 14, wrong 14 of 25; the winner ranked first among the four
seats in 6 of 12 at the last look and in 7 a round earlier (5 and 6 before; the score 6 and 5). Adding the score to the clock ranked worse.

**The finder of the last piece.** A spell that finds or pays for a win is worth an answer though the clock calls the line won already,
also when that line still counts on a search: the search may be this very spell.

**One answer to one threat.** `stackread.open_threats` names the opposing spells aimed at a spell of ours that no answer of ours
stands against; an answer that is itself countered does not stand. Only those are answered, a win under way with free answers
first; else the answers wait (`Protection.covered_vetoes`, level 4) and a committed win waits too. A redirect takes a target of
theirs, else one whose loss costs nothing, such as the redirect itself.

**Our own attempt.** A counterspell aimed at a spell of ours is worth what our spell brings us, and at least half a win (`counters.STEP`)
when that spell carries out a line under way this turn (levels 1 and 3 of the decision that cast it). Mana that floats pays for the
answer. A copy of an instant or sorcery (`cardfacts.COPIES`: Flare of Duplication, Twincast) stops a counterspell that can hit itself.

**What stops a spell.** One table (`cardfacts.COUNTERS`, `COUNTER_BODIES`, `REDIRECTS`) for our answers and for what opponents answer
us with, checked against every card's own words (`tests/test_counter_table.py`). The table decides what an answer can be aimed at;
the frozen roles are asked only about cards it does not hold. `ABILITY_COUNTERS` (Trickbind, Louisoix's Sacrifice, Ertai Resurrected as it enters) stop an ability,
`LAND_COST` names an answer paid with a land of ours (Daze: its price has the Island in it).

**Which spell to answer.** The clock is read twice, with the spell resolved and with it countered; the difference in pressure is what
an answer buys. A search brings the card of its caster's choice, cards drawn make the pieces likelier, mana alone counts half (a search may bring mana instead). A permanent
that draws whenever an opponent does (Consecrated Sphinx) counts for its cards over the three other draw steps of a round. A spell
that sets them back by less than half a turn counts only in that part. A spell
aimed at ours counts by what we would lose. The price of the answer: how much it could still stop, the cards or the upkeep paid for it,
Treasures given away, and for our last broad answer a part of the nearest other opponent's pressure. An answer waits when the spell is
worth less, or when another player's answer stands against it. A tax its caster can pay counts by the part of their open mana it takes. Reserved for our own line, it stays so only
while that line wins no later than theirs. A spell that wins or completes a line is `stop_win`'s: one answer too, and a second only for
a spell that wins as it resolves while an opponent could counter our first. An attack to come is never answered with a counterspell.

**The last useful moment.** On its caster's own turn a spell is read with the mana that is left (`tonight.py`): untapped sources, what
floats, and what a permanent that can still be used untaps. A win now is below 0, one that waits for the next turn 0, so a spell a win
runs through is worth that turn however near its caster already stood. An endless engine wins only through an outlet: an ability it can
pay for (mana without colour does not pay for one that asks for colours), a commander still castable with one, or the spell itself when
it takes the mana or finds a card; with an outlet there, another such spell is worth nothing. An answer's price shrinks when nothing
the line still needs could be stopped with it: to a third when the caster wins this turn and would not without the spell, else by the chance such a clock comes true.
Pact of Negation goes to such a spell when our upkeep pays for it. A commander counts only by what casting it again costs.
An opposing counter aimed at an answer, ours or another player's, is worth what the spell it guards is worth, and a redirect may take it.
Subtlety and Ertai are among the counters. When the clock says they win without the spell as well, and still they cast the one that
finds or pays for a win, the answer goes there for the doubt about our reading: it has no later use. A permanent that is gone at the
end of the turn (Underworld Breach) is cast to win on it, and valued so. With Breach in play a countered spell comes back, so only an
answer that exiles it, or a graveyard without three other cards, is worth one. Removal strikes on the turn an opponent wins, once every piece of the line is there and no
other answer stands, in answer to the first thing they do with it, at the piece without which they do not win this turn; if they can
cast that piece again, or have another way, it waits.

**Abilities and graveyards.** With Trickbind or Louisoix's Sacrifice in hand an ability on the stack is asked the same question from its
own words (`abilities.py`): does its win condition hold now (Thassa's Oracle), what does its search find, which creature does it bring
(Hashaton's trigger, and only if the mana it asks for is there), is it a step of a line in play. Trickbind also shuts the permanent's
abilities for the turn. An instant that exiles a card from a graveyard waits for the spell that wins with that card (`graves.py`).
A redirect that says "spell or ability" (Deflecting Swat, Redirect Lightning) is such an answer too (`redirects.py`), when the ability is
aimed at one permanent of its controller's and another legal target leaves the line without the step: an untap goes to what is untapped or
makes no mana, a blink to a creature without an ability as it enters, which cannot tap this turn. Two abilities of the same source on the
stack are left alone, as the prompt does not tell them apart.
A tax with storm (Flusterstorm) counts the spells of the turn that this seat saw, not only those still on the stack. Deflecting Swat also takes a spell with several targets: only ours are changed, to the opposing permanent the clock values most. A piece of our own line is exiled for Force of Will only when the spell wins now and nothing else answers it (`answers._pitches_a_piece`).
Endurance answers Thassa's Oracle's trigger once the library is gone, when the graveyard it puts back is larger than the devotion; while
the spell that exiles the library is still on the stack it waits, as those cards would go too (`graves.emptied`).

**Silence.** Silence, Orim's Chant and Ranger-Captain's sacrifice stop nothing that is on the stack. They are cast in the active
opponent's main phase when the clock says it wins this turn with the spells it can still cast, and does not with what is in play
and on the stack (`moment.hush`). In 56 recorded turns with one of them at hand it fires in 3: one is the win it would have stopped. Endless mana that runs on
abilities is met too, when its outlet only draws (Thrasios): the card that kills is still to be cast. An outlet that puts what it finds
into play (Sisay), or creatures that may attack at once, needs no spell, and Silence stops nothing there (`tonight.quiet_outlet`). Seen
in one played position (`scenarios/skip/ia-silence-dig.toml`): Silence on the first untap of the Monolith, Kinnan dug on, cast nothing
more that turn and did not win by the limit two turns later. A card cast from the graveyard is a cast like any other: under Underworld Breach every step of the line is one, also when all its pieces
are in play. A search of a permanent on the stack (Wishclaw Talisman) brings its card like a tutor's. Thassa's Oracle on the stack is met before the spell that exiles the library; once that one is
cast too, nothing is left to stop. Orim's Chant with its kicker is also cast when the active opponent's untapped creatures would kill
us, at the last look before attackers (`moment.calm`).

**What is still to come.** A spell that does not win this turn has to be worth more than the answer's price: 1.0 for one that hits nearly
everything, 0.8 with four of them in the hand, 0.5 to 0.8 for a narrow one (`answers.still_to_come`). Read from every opposing spell of
74 recorded games (rounds 13 to 15): a seat with one broad answer that takes the first spell worth 0.5 stops spells worth 0.85 on
average and a winning one in 4 of 100 cases; at 1.0 it is 1.39 and 39 of 100. That count leaves out what a stopped spell changes later.

**One spell a turn.** Deafening Silence taxes nothing: its price is the turn's one noncreature spell, which goes to the one that
brings our win nearest. While a line of ours runs (`coordinator.live_step`) it is the line's own: an answer takes it only when a spell
of ours or a piece is aimed at, or against a spell that wins as it resolves.

**Fetching an answer.** When the clock has an opponent winning on their next turn and nothing in our hand moves that, a search that
puts a card into the hand now takes the answer that does, if it can be paid from what is left. It must buy more turns, until anybody
wins, than our own plan loses without the piece. Not when we win this turn: verified, or our own line in play or payable with the piece.
A committed plan or set-up of ours is not interrupted. A permanent of ours that searches into play (Sisay) does the same with a creature
that removes something as it enters; whether we win this turn without it is read from the mana left after its price. X searches (Green
Sun's Zenith, Chord of Calling) are not weighed.

**Fetching it in reply.** At instant speed a search answers what is on the stack now, a spell or an ability (`reply.py`): an opposing answer aimed at our winning
spell, or a spell that wins for an opponent on this turn. Wishclaw Talisman and Eladamri's Call bring a card that is free or payable from
what is left, Sisay one that counters as it enters (Ertai Resurrected). Only with nothing in the hand that does it, and only once the spell is on
top of the stack. The answer it finds is then cast by the protection rules, or picks its own target as it enters.

**What a search finds.** Its words are read with the creature type ("a Demon card"). Demonic Counsel finds any card only with four card types in
its caster's graveyard, for our searches and for the opponents' clocks.

**A new hand.** Windfall and the like throw our hand away. With an opponent about to win and an answer in the hand that buys turns, such a
spell waits, unless it brings our own win nearer by more than that. A step of a line (levels 1 to 3) is not held.

**An answer we can pay for.** Louisoix's Sacrifice costs {U} and a legendary creature or {2}: with such a creature it is payable for {U}, and
the price counts what our own clock loses with that creature, unless the spell wins the game now. Removal that is paid for by exiling another
answer must be worth both cards.

**The attack that kills us.** Removal counts an attacker as a win of theirs (2.0; 1.0 where that player's turn is still to come before ours) if
the next attack takes our last life with it and does not without it, with flying and our untapped blockers counted (`aim.killers`).

**A spell that cannot be countered.** The ledger (`seen.py`) notes a spell whose colours could not be paid without Delighted Halfling or
Cavern of Souls; plain counters are not aimed at it, exiling or bouncing ones are. It says so only when it was the caster's one new spell since
the last look and the other sources tapped since then, or gone, cannot have made the colour.

**What is not a win.** A second mana engine beside one that runs already adds nothing (`runs_already`): the answer is for the spell they win
with. A fetch land finds no spell, and Entomb's card is in the graveyard, not in the hand. A graveyard card is exiled only if the win fails
without it, so never "against" the spell that guards the win.

**An answer in time.** On the turn an opponent wins, by a spell on the stack or with a line complete in play (an Underworld Breach loop
counts as one), and with nothing in the hand that stops it, `rescue.py` looks at every instant tutor and draw we can use: a pile counts when
every card of it would do (Intuition: three), a card on top when a draw follows at once, a draw by the share of answers in our library. The
answer must be payable from what is then left. A line of ours with a next step goes first, and each threat gets one search. Removal that
does not stop the winner is not spent on somebody else in that moment. Not covered: Chord of Calling, Lim-Dul's Vault, Kinnan's
ability, and Demonic Consultation and Tainted Pact, which `specialist.py` keeps for the Oracle. A card of our hand is not spent on a
chance below 0.2 (one in three of these wins is not one). Ad Nauseam is not one of these draws: it goes on down to the cost of the next card
and does not look at the damage that can come before our next turn.

**What a departure releases.** Collector Ouphe and Null Rod stop the abilities of artifacts, Cursed Totem those of creatures (`clock.locks_of`). While
one is in play the clock leaves out the mana, the searches and the untapping that such permanents have to be activated for (`clock.stilled`), and
a line with a piece that must be activated is two turns further off. The lock leaves with its permanent or with its player. Removal of a lock is worth what our
own lines gain by it, less what the others gain (`departs.frees`); below zero it is left alone. An attack that would knock a player out
goes to another one when that one, freed of the lock, would win before us and before the player knocked out would have (`departs.spare_player`).
A second lock of the same kind holds on, and then nothing is released. We gave up no lock of our own in rounds 14 to 18, so there is no rule for it.

**Removal before our turn.** In the end step before our own turn our mana comes back before anyone else acts, so removal costs its card alone. It
goes to the permanent the clock prices highest, where that is worth more than the card (`moment.last_call`).

**Whom the answer is for.** Removal at a shield (Grand Abolisher) before its owner's turn stops nothing by itself. While another opponent is
about to win and comes before that owner, it is not spent there (`answers.beaten_to_it`), and `aim` finds its target.

**The gift.** Into the Flood Maw reaches creatures, and any nonland permanent when an opponent gets a Fish. The Fish is given where the clock prices
what only the gift reaches above the best creature (`aim.gift`).

**Overload.** The engine lists Cyclonic Rift once, for {1}{U}, and asks which cast is meant; with a payment the bridge takes the first unless the
action names the other (`"text": "overload"`). The large cast is used when the active opponent wins this turn and no single permanent stops
it; instead of a small one that is cast anyway, if the mana is there and no held answer needs it; and at the end of the turn before ours
with an opponent about to win. On our own turn it must slow them by 0.5 more than the best single target.

**A search in play.** A permanent whose ability puts a card into its holder's hand (Wishclaw Talisman, while it has a wish counter) counts in the
clock as a search with the ability's price, on the turn under way only while it is untapped. It makes a win likelier, it is no attempt: a spell
is worth no less than it would be without that search, and a Silence waits until the ability is used (`resolve._worth`, `moment.hush`).
Removal has one last moment, before its owner's first priority: in that turn's upkeep if we are asked there, or as the turn before it ends. Whose
turn that is the ledger learns from the turns played so far (`seen.Ledger.after`). It fires when a win is near and at least half a turn further
off without the permanent (`moment.early`).

**The last spell of a line.** A missing piece that an ability in play puts onto the battlefield (Sisay's) is never on the stack, so no counter waits
for it (`clock.Fetched`). Mana that is a piece of the line read (Lion's Eye Diamond in Hashaton's) is worth a piece, not half of one. Where
nothing the line still needs can be countered, what an answer could stop later counts for less, by the share of such clocks that did win on the
next turn (`counters.COMES`). A permanent that wins as it enters (Thassa's Oracle) is no piece once a turn of its own has begun (`Piece.spent`).

**Any number of spells.** Mindbreak Trap takes every opposing spell but another player's answer to a spell that is not ours (`answers.more_spells`).

**What pays for an answer.** The frozen mana plan, and beside it (`answers.pool_pays`) the mana in our pool and the abilities that tap several
other permanents of ours (`answers.crowd_mana`, The Cabbage Merchant: two Foods). The engine pays a cast from the Foods: seen in
one played position, `scenarios/skip/ia-food-mana.toml`.

**Mana for an answer we hold.** A cast or an ability that would leave no useful answer payable waits, or an attack goes without the
creatures whose mana it needs, when the clock has an opponent winning on their next turn. Both sides are counted in turns: what the play
brings our own win nearer (a step of the deck's own plan: at least the turn it would lose, while our clock is nearer than theirs; at the same count
their turn comes first), against what the answer takes from theirs times the chance that their win comes (a half at 0 turns, a quarter
at 1; on rounds 12 and 13 22 of 50 such looks were followed by the win, and none of 37 between 1 and 1.5 turns). Nothing waits when an
answer that works is free, or when we win first. `port.keeps` names the answers for the payment. Mana kept against an attack is still
`conserve`'s. Where their win comes first the veto stands at level 3, that of a step to a win on
our next turn. An answer that is free with a card to exile (Force of Will) keeps its last such card in the same way. A commander is priced with its tax, though the engine offers it as an ability. A veto marked `any_payment` holds for every payment of the cast (`arbiter.py`); one
without the mark leaves the paid cast open to a plan that has a use of its own for the card.

**A counter that changes nothing.** The original of a storm spell is one of several: with its trigger or its copies on the stack
(`answers.storm_share`) a counter of ours is worth one part of them all; of a tax (Flusterstorm) everything, if we can pay what the copies ask, and else
nothing. A copy of a creature ({X}, Mockingbird) is no spell that endless mana wins with (`resolve.pays_out`).

**A card for an opponent too.** `port.helped` says who of the named opponents gains least from one more card of its choice (Wishclaw Talisman,
Scheming Symmetry): each one's clock with that search, the furthest from winning first.

**Set-ups of equal length.** `port.worth_keeping` lists the held answers payable now against a win within so many turns, with their mana,
taxes included, and their worth: a search among set-ups that win on the same turn can take the one that leaves the best of them payable.

**The answer as a card.** When a card has to go (a discard, a free spell's price, an imprint), every card in the hand has a price in
turns by the same clock: what our own win loses without it (a search or a draw: what it brings), and what it takes from the nearest opposing win by the chance that it comes,
a second answer for half. The planners' pick stands unless it is an answer and another card costs less (`spare.py`: `LESS` 0.1 turns, `LIKE` 0.05 between two answers), is no redirect and nobody asks to keep it.
A planned payment, a win and opening hands are left alone. Boseiju and Otawara wait as the land drop while another land in the hand taps
at once for the same colours; that land takes over the proposal. A creature or planeswalker cast that also answers is not weighed.

What it does not see: a win from the hand
(Thassa's Oracle with Demonic Consultation shows as a waiting time only). What wins at once still goes by `threats.py`.

## Target

| Part | Answers | Must not |
|---|---|---|
| Winning | Is there a win now or next turn, by which steps, how sure | know about opponents' plans |
| Developing | The fastest line to a win, and what each delay costs in turns | hold cards back for interaction |
| Interacting | What threatens us or is about to win, what can answer it, at what cost | choose our own line |
| Controller | Which proposal acts at this decision, and why | invent moves of its own |

* Winning and Developing are the goldfish pilot as it stands. They propose exactly what they propose today.
* Interacting is a new package, `csi/interact/`. It reads the public board, the stack and our own hand. It never reads
  hidden information.
* Each part returns a proposal: the action, its purpose, the turns gained or lost, the cards and mana used, confidence.
* The controller logs every proposal and its reason for choosing, so that a review can tell a wrong proposal from a
  wrong choice.

## Questions the controller settles

1. An opponent's win is on the stack or one step away: answer it, unless we win first or another seat must act first.
2. We can win now: go, or wait for protection, by the chance of being stopped against the turns that waiting costs.
3. Neither: develop. Hold mana or a card for interaction only when the threat is worth more than the measured delay.
4. Our win attempt meets an answer: protect it, or stop and keep the pieces.

## Checks

* **Import test:** the winning and developing modules never import `csi/interact/`.
* **Goldfish unchanged:** with Interacting off, every recorded decision in the replay set is identical.
* **Speed:** the goldfish deals are replayed after every interactive change; none may win later.
* **Interactive reviews** look at the losing seats only: could they have stopped the win, protected their own attempt,
  or waited for a better moment.

## Order of work

1. Put the controller in front of the existing arbiter with Interacting off, and prove that no decision changes.
2. Move the CSI interaction code behind the new package, and turn off the frozen advisers' interaction in interactive
   mode by configuration. Their files stay as they are.
3. Threat reading: who can win, and when, from public information.
4. Counters on the stack, then protecting our own win, then holding back.
5. Interactive rounds, reviewed by losing seat.
