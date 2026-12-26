# Strategic trade-offs that fixed rules settle today

Written 26 Dec 2026 for brief v10 (sections 5, 6, 8). A reading of the code at `9de970de`; nothing was changed. It feeds steps 3-5 of TACTICS-AND-STRATEGY.md.
A rule is listed when it closes a question of type 2 (both ways can be carried out, neither beats the other for the same objective) before any attribute is asked.
Payment, target choice inside a committed tactic, rules of the game and dominated choices are left out; the ones that merely look strategic are in part 5.

**In one paragraph.** The posture reaches the pilot at a dozen places and moves a price by at most x1.41. The large questions are settled before or beside those places: a win or
set-up that is found *starts* (nobody asks whether to wait), and where the card model names nothing the scores of the frozen generalist advisers decide (level 6: 74 % of
the arbitrated decisions in the sample). Most vetoes silence the same nonsense again and again: many decisions, few occasions. So the first gain is not a finer number but a question asked once.

## How it was counted
* **R** = the round tr-v9 (48 games: 36 interactive, 12 goldfish; 70,319 decisions), interactive part, from its `rules.csv`: decisions whose recorded reason is this rule.
  A veto count (**Rv**) is a lower bound: the record keeps at most four vetoes a decision.
* **T** = distinct turns (seat and turn, own or other) of the 144 interactive seats of that round in which the recorded reason shows the rule; the seats had 670 own turns.
* **S** = replay of 55 interactive seats of the same round (16,222 decisions, 9,091 arbitrated, 242 own turns): *alone* = the answer changes when this rule's recommendations are
  taken away, *times* = how often that happened counting a card once a turn. Patterns on text miss rules that write no reason, so T and S can be too low, not too high.
* "-" = not seen or no reason recorded. No count says which option is *better*.

## The table, most influential first
Paths are under `commander_lab/agents/`; `i/` = `csi/interact/`, others without a directory = `csi/`. Decks: BF Blue Farm, Ha Hashaton, Ki Kinnan, RS RogSi, RT RogThras, Si Sisay.
"Other option": is the second option computed at that spot today? Size: S small, M middle, L large.

| # | where | trade-off, options | settled today by | decks | attribute | how often | other option; what must be built | size |
|---|---|---|---|---|---|---|---|---|
| 1 | `player.py:1088` `_plan_start`; `coordinator.py:553` `win_step` | a win is found: **now / behind a shield / wait** for mana, cards, a tapped-out table | order of the code: the first proven win is committed at level 1 and no other part is asked; `turnplan.committable` refuses only risky ones | all | daring, immediacy | T: wins began on 35 turns (Ki, Si, Ha), BF and RS more through `planned verified win` (R 216 steps) | shield yes, **wait no** for Ki, Si, RT: needs a chance of the same win next turn against the answers opponents may hold | L |
| 2 | `coordinator.py:587` `look`; `kinnan_dev.py:1709` `setup_route`, `:1236` `_worth` | a set-up is found: **set-up now / hold the mana for an answer / plain development** | starts when worth >= ENGINE_NEXT 60 (before Kinnan is out and in goldfish: idle +0.3), and always above idle +0.05; constants OUTS 120, WIN_NEXT 1000, ENGINE_UP 100, DRAW 1.2 (`:1166-1170`); an answer stays payable only among set-ups that win next turn | Ki (Si by #14) | immediacy, interaction, commitment | T 72 of Kinnan's 106 own turns; R 495 steps | worth of idling yes, worth of a held answer no: put `keep_mana`'s chance x buys beside it | M |
| 3 | `generalist/specialists.py:389, 420, 472, 909, 1053` (ramp, creature, draw, commander, pass); `staple/categories/cards.py:343` (tax engines) | what to build with spare mana: **mana now / lasting cards / commander / body / pass** | scores: ramp 6 early, 2 late; creature 4 + 0.6 a mana; draw 3; commander 7 - 0.6 a tax; pass 1; staple tax engines 7 early, 3 late; level 6 | all, most Ha, Ki, BF, RS | acceleration (now idle), proactivity | S 451 times of 9,091 for the whole layer, of these some 110 builds, 162 passes, 80 attacks | each card's score yes, a common unit no: group the proposals by kind, choose the kind, keep the layer's order inside it | L |
| 4 | `planner.py:979` `_better_later`; `turbo.py:213` `Table.waits`; `enters_exec.py:212` `_waits` | a **risky win now / the better one next turn** | RISKY .35, LATER 2, GO_MARGIN .15, LOST 4, NO_LANDS .3; ROUND .9, SHARE .4, SURER .02, OPEN .15 | BF, RS, Ha | daring, immediacy | first win attempts in 34 of these decks' 72 seats; the comparison writes no reason: its frequency is not in the record | **both computed**: only the comparison has to ask | S |
| 5 | `i/protect.py:62` `win_mode`, `:319` `shield_first` | **bare / behind the shield / wait** | forced "protected" when all is staked or somebody can answer and speed <= protected; SHIELD_RESIDUAL .15, SHIELD_COST .05, WAIT_COST .10 | all with a shield | daring, immediacy (reach it) | T 1-2; S 1 | yes for bare and shield; "wait" only where the shield cannot go with the win. Merge with #1 | S |
| 6 | `i/keep.py:298` `keep_mana` (with `flash_waits:406`, `body_waits:440`, `_keep_card:490`) | **our play / an answer payable** on the others' turns | only if an opponent's win is nearer than NEAR 1.0 turn; gains x f < chance x buys; PLANNED 1.0, DEVELOPS .45; level 3 or 4 | all | interaction (reaches it) | S fired 246, alone 6, 3 times; flash and body waits Rv 234 | **both computed**, but only inside the window of one turn; widen the window for the question, not for the baseline | M |
| 7 | `i/counters.py:288` `counter_by_clock` | **spend the answer on this spell / keep it** | gain < cost; WINS_NOW 1/3, COMES .5, STEP 1, FIRM .2, PRICE .5, PITCHED .25; level 2, 3 or 6 | all | expenditure = price of the card; disruption = weight of theirs against ours | T a counter cast on 109 turns; "let resolve" R 559; S alone 37 for, 8 against | **both computed** | S |
| 8 | `rogthras.py:5476` `develop`, `:5351` `target_line` | **stay on the line / switch / rush**; and piece, mana, outlet or dig first | SWITCH_MARGIN 1.0 turn (`:4561`); fixed order land, free rocks, piece, tutor, mana, Rograkh, Thrasios, draw; `rog_setup.py:1431` RUSH .6 | RT | commitment (now idle), acceleration | T 85 of 109 own turns; R 1,306; S 68 times | distances of all lines yes; the order inside a line no (each step returns the first that fits) | S margin, L order |
| 9 | `specialist.py:2979` `_priority` (3159, 3174, 3256) | **progress step / wait**, and mana or cards among steps | gain > 1.0 (x f); veto below -4.0 (x f); level 3 from p_next .6, else 5; `planner.progress:890` one sum for mana and cards | BF, RS, part Ki, Ha | proactivity (reaches it), acceleration (no) | S alone 25 for in 22 times; the plan-value veto Rv 134 | **yes** (all valued); split the sum in a mana and a cards part | S margin, M split |
| 10 | `generalist/combat.py:224` `plan_attack`; `engine_guard.py:101`; `i/keep.py:598` `keep_home` | **attack / stay home / attack without some** | threshold .5, blockers kept from life 12, crack-back 1.0 (x f), from turn 6 +.15 a turn; the guard's level 4 | all | aggression (one of the numbers) | T attack on 303 turns, none on 59, engine guard on 26; S 80 + 10 | **yes** (the split without the attack is valued) | S-M |
| 11 | `specialist.py:3680` `_library_pick`; `bf_mana.py`; `i/fetch.py:226` `fetch_answer`; `sis_ahead.py:608`; `hashaton_dev.py:460` | what a tutor takes: **piece / engine / mana / answer** | highest value; SOONER .75, STEADY .2; an answer only when buys > loses and their win is within AHEAD 2.0 turns (level 2) | all | acceleration, interaction | T 90 (BF 42, RS 37); S 73 times (RS 62, many as good as equal) | value of every card yes, of an answer only near a loss: classes and the best of each | M |
| 12 | `i/aim.py:433` `small_target_vetoes` | **remove this now / keep it for something bigger** | danger < WORTH .25 (ELSEWHERE .5), or "all we hold"; veto level 4 | all, most Si, Ha | disruption (reaches it); expenditure should | S alone 188 but 21 times; removal spent on 93 turns (T) | **both** (danger known) | S |
| 13 | `specialist.py:3237-3242`; `nauseam.py:71` `worth`, `:50`, `:104` `waits`; `turbo.py:428` | **Ad Nauseam for its cards now / wait for a win or a shield** | GAIN 4 cards, RISK .1, EASY 20, p .6 / DUG_ENOUGH .5; veto level 4 | BF, RS | life (whether), daring | T 3; waits Rv 122; S 9 decisions, once | yes (both figures); depth stays the owner's limit | S |
| 14 | `sisay_dev.py:1213` `evaluate`; `sis_ahead.py:437, 712, 721` | **shortest plan / a safer or cheaper one / hold up an answer** | always the fewest turns; horizon 4 and 3; "would cost the line" veto level 4 | Si | commitment, interaction | T progress on 94 turns; S 39 times | the search keeps one best plan: it must keep the best with an answer payable too | L |
| 15 | `i/moment.py:261` `not_yet`, `:286` `no_slower`, `:387`, `:231` | bounce or removal **now / on its owner's turn / at the last moment** | veto until the owner's turn, unless DEAR 5; level 4 | all with bounce | disruption, expenditure | Rv 465; S alone 48, 9 times | yes, mostly dominated by waiting; strategic only when our own win is what the card clears the way for | S |
| 16 | `hashaton_dev.py:555, 572, 589, 661`; `specialist.py:2846` `_necro` | **life engine first / commander or set-up first** | `csi_engine_first` 0, `csi_engine_commander` 1, ENGINE_LIFE 15, ritual for it +10 at level 4 | Ha, BF, RS | life (whether), proactivity | T Necropotence paid on 6 turns; S `_priority` alone 351 against in 17 times (mostly part 5) | no common value: the class choice of #3 | M |
| 17 | `i/keep.py:566` `dear_hand`, `:534`; `exchange.py:23`; `refill.py:37` | **wheel or exchange / keep the hand** | their summed gain > ours; GAIN .05, SETTLED .1; MARGIN .1 a card | BF, RS, Ha, RT | new use: expenditure (what we throw away), disruption (what they get) | Rv 18 | **both computed** | S |
| 18 | `i/hold.py:93` `conserve`, `:124` `shelter` | under attack or near a loss: **develop / answers and blockers only** | gates of `strategy.choose`, level 4 / 3 | all | interaction, life | - | yes | S |
| 19 | `specialist.py:2269, 2303`; `staple/categories/cards.py:418` `_upkeep` | an engine's upkeep: **pay / let it go and develop** | no from {3} on or with a full hand; rate .7, a card 2.5 | BF, RS, RT, Ha | acceleration | T 78 (both answers); S 3 | **both** in the staple rule | S |
| 20 | `own_pieces.py:268` `guard`; `i/spare.py:148`; `card_worth.py`; `given_up.py:26` | which card is given up: **a piece / an answer / mana** | NEAR 4.0, LOSS 1.0; LIKE .05, WHOLE 1.0; ANSWER .25 turn | all | commitment (pieces), interaction (answers) | S 26 + 17 + 15 + 6 decisions, some 45 times | yes, in turns; the .25 for an answer is the only opinion | S |
| 21 | `i/table.py:37` `shuts_all`; `i/shut.py:22` | a card that shuts the whole table (Defense Grid, Vexing Bauble): **now / when our win is at hand** | OURS 4/3, THEIRS 2/3; veto level 4 | RS, BF, Ki, Ha | disruption, daring | S 2 | yes | S |
| 22 | `rogthras.py:3305` `_answers_held`, `:3624` `offturn_dig` | Thrasios at an end of turn: **dig / keep mana for the answer** | dig only when no answer in hand is castable | RT | interaction, proactivity | T 1 | no value for the answer there: use #6's | S |
| 23 | `turbo.py:547` `mox_waits`; `specialist.py:2947` `_deploy_rock`; `sis_ahead.py:702` | a **rock now at a card's price / later** | fixed order and margin | RS, BF, Si | acceleration, expenditure | - | yes | S |
| 24 | `upkeep_tutor.py:188, 213`; `bf_go.py:115` | tutor **in our upkeep / after the draw / after combat** | MARGIN 1.0 | BF, RS, Ha | proactivity | S 4 | both computed | S |
| 25 | `vault.py:15`; `competitive/specialists.py:1402` (Tymna) | **life for a look or a card / keep the life** | floors 10 and 20, LIFE 1.5 | BF, RS | life | R Tymna's draw 49; S 2 | yes | S |
| 26 | `card_use.py:159` `channel_vetoes`; `kinnan_dev.py:704` `_kept_for_the_win` | a land with a channel, a piece with a second use: **use now / keep** | veto level 4 | Ki, RT, Si | expenditure, commitment | Rv 497; S alone 357, **once** | no | M |
| 27 | `player.py:912` `_answer_first`, `:940` `_turn_owner` | a set-up under way: **go on / answer first** | the answer only at level <= 2 | all | commitment | S 2 | yes | S |
| - | `tax_ways.py:329` `begins` | optional taxes: **pay / play on** | the owner's rule; asked once a turn, held, recorded | all | taxes (reaches it) | R paid 43, not 143 | **the only question already built the way this page proposes** | done |

**The goldfish switches** (`csi_goldfish`, 108 lines, and the players' `goldfish` flags) mostly say "nobody answers": competence. Three carry an opinion that
belongs to a question: Kinnan's lower set-up threshold (#2), RogThras keeping its pieces out of blocks (`rogthras.py:3198`, only there; near #10), Hashaton's engine before the commander (#16). A policy other than
`baseline` need not be offered in goldfish except for `line`, `build` and `find`: there is no one to answer.
**Parameters** in `configs/agents/csi-001*.toml` that are strategic constants: `csi_progress_margin` 1.0, `csi_veto_margin` 4.0, `csi_next_turn_execution` .6, `csi_adn_dig_p`, the `sw_<deck>_*` weights,
`aggression_*`, `tymna_life_floor` 20, `scs_draw_engine_*`. Life floors of Necropotence and Ad Nauseam are the owner's.

## 1. The questions these fold into
A policy (`baseline`, `explore` = an even coin, `posture`) answers each once at a planning point; the answer is held until the point is new.

| name | options | rules |
|---|---|---|
| `win` | now · behind a shield · wait | 1, 4, 5, 21 |
| `set_up` | set-up now · hold mana · plain development | 2, 14, 27 |
| `open_mana` | our own play · keep an answer payable | 6, 18, 22 |
| `answer` | spend it on this spell · keep it | 7 |
| `removal` | now · on its owner's turn · keep it for more | 12, 15 |
| `reserve` | our answers wait for our own win · are for anybody's | 7 (`case.ours`), 20, 21 |
| `build` | mana · a card engine · the commander · a body | 3, 9, 16, 19, 23 |
| `find` | piece · engine · mana · answer | 11, 24 |
| `line` | stay · switch · rush | 8, 14, 20, 26 |
| `life` | pay life for cards now · later (how deep stays the owner's) | 13, 16, 25 |
| `attack` | attack · stay home · attack without the bodies an answer or engine needs | 10 |
| `new_hand` | wheel or exchange · keep the hand | 17 |
| `taxes` | pay · play on | built; outside exploration |

`win`, `set_up`, `build`, `open_mana` and `line` are questions of the turn. `answer`, `removal`, `find` and `new_hand` are asked by an object or a prompt: the key is that object, not the turn.
`reserve` is a stance for the whole game rather than a question of one turn: draw it once a game under `explore`, or two answers a turn apart contradict each other.
"A certain win" (dominated against waiting) must mean *nobody can answer*. The model's "certain" leaves opponents' open mana and cards out; with a possible answer, `win` is a true question.

## 2. Where the choosing place stands
One function, `choice.ask(ctx, question, options)` in the planned `choice.py`, called from three places that exist already:
1. **`player.decide`, before `_committed_win` (`player.py:408`)**, where `posture.before_a_win` stands. `win_step` commits inside `_committed_win`, so a later place is too late for
   `win` and `set_up`. The place only *arms* the question; `win_step`, `_plan_start` and `setup_route` ask it when they hold a proven route, before they commit.
2. **Inside a rule that already holds both figures** (4-7, 9, 12, 13, 17): the comparison `a < b` becomes `ask("answer", spend=a, keep=b)`. The rule stays where it is and keeps its level.
3. **Just before `controller.choose` (`player.py:530`)**, over the proposals by kind (`controller.proposals`): `build`, `attack`, `find`. The choice takes the other kinds' proposals away; levels
   and scores inside the kind stay.

How the baseline stays the same row for row:
* `baseline` returns the answer of the rule that stands there now, **before** any second option is worked out. A second option that costs a search is a function, called only by another policy.
* The search budgets, memo tables and valuer caches are part of the behaviour: a search more at a baseline row changes later answers. Record "not computed" instead.
* The answer is held in memory as in `tax_ways.MEM`: key = question, turn, active player, object on the stack, or the route; dropped with the plan. Under `baseline` nothing is
  held, since today's rules answer anew at every row.
* Asking a part "what would you do" leaves notes (`intent.NOTES`, `memory.csi_*`); `_answer_first` shows how to put them back.
* The random number of `explore` comes from the game's seed, the seat and the key, never from a shared generator (mulligans and the engine would shift).
* Check: `scripts/pilot_replay.py` over tr-v9 with 0 changed rows after each rule moved, one rule a commit.

## 3. Order of moving
1. **Both figures are there** (4, 5, 7, 12, 9's margins, 8's SWITCH_MARGIN, 17, 6 inside its window): small commits that try out the choosing place, the record and `explore`.
2. **A veto that declines a legal alternative becomes one** (13, 16, 15, 19, 21, 22, 27): the veto stays for `baseline`; for another policy the declined card is offered as an option. Take
   the veto away only for the card asked about: where all is vetoed the arbiter opens everything, and the frozen layers' nonsense returns.
3. **`set_up` against `open_mana`** (2, then 14): Kinnan first, since 72 of its 106 own turns pass there; needs the worth of a held answer in the set-up's unit (turns).
4. **`win: wait`** for the loop decks (1): a next-turn chance from `prove` on the untapped board, with opponents' answers from `clock` and `Table`. Offered only within the owner's
   rule (chance of at least one in four now, or nothing better expected).
5. **`build`, `find`, `attack`** (3, 11, 10): the most decisions, and the least known about their options. First a label of the kind on every level-6 proposal, then the question.
6. Leave to the end or out: 18, 20, 23-26. Seldom, or close to competence.

A rule should have a forced test for each of its options before `explore` may offer it.

## 4. Attributes that act nowhere, or twice
| attribute | today | proposal |
|---|---|---|
| commitment | nowhere | `line` (SWITCH_MARGIN `rogthras.py:4561`), `_answer_first`'s level, pieces kept in `own_pieces` |
| acceleration | nowhere | `build` and `find`: mana against cards; first the split of `planner.progress` |
| daring | only `win_mode`, met once or twice a round | `win` in all decks: 4 first, then 1 |
| immediacy | `win_mode` and `planner.win_next` (also in the valuer's key) | keep both; add `set_up`. Beside daring it moves the same comparison in `win_mode`: daring = the price of failing, immediacy = the price of a turn, and no other use |
| interaction | three rules of `keep.py`, all inside the one-turn window | `open_mana` and `set_up` with a window it may widen |
| expenditure | **twice with opposite sense**: price of an answer (`counters.py:357`), and tolerance for a plan's loss (`specialist.py:3174`) | keep the first; give the second to proactivity |
| disruption | `counters.py:357` multiplied with expenditure, and `aim.py:467` | their part of `reserve` and `removal`; in `counters.py` as a weight on *whose* plan, so that the two numbers can be told apart; expenditure also in `aim.py` |
| proactivity | one margin (`specialist.py:3159`) | also the veto margin, `build` against pass, `offturn_dig` |
| life | moves the floors by up to 5 | the floors are the owner's: move *whether* and *when* (`life`), not how deep |
| aggression | one weight of `plan_attack`, 2 answers of 7,443 moved | the question `attack`; the weight stays for the split |
| taxes | acts | stays |

`strategy.choose` (`strategy.py:107`) has six weights of its own (protect 3, disrupt 2, win 1.5, conserve 1, mana .45, cards .4) that hardly anything reads beside three gates. It is a
second, hidden posture: let it report the answers given by `choice`, or drop the weights.

A new number is not needed for the first three steps. If `new_hand` proves frequent, "symmetry" (how much we mind that opponents gain too) would be the one that no present attribute holds.

## 5. Looks strategic, is dominated: never for a coin
* Holding an answer with no counter, removal or shield that could be paid; mana held with nothing to use it on.
* Waiting with a win that nobody at the table can answer; not answering a win about to resolve when our only answer stops it.
* A shield before the win where it costs nothing the win needs (`shield_found`); a bare win then is a mistake, not courage.
* Temporary mana with no use this turn (Rv 721); a land or rock tapped before a search of ours shows what is found (`waiting.guard`, Rv 853).
* Lion's Eye Diamond, Final Fortune, Tainted Pact, Demonic Consultation or Culling the Weak outside a line that uses them (Rv 1,719 for the first, 675 for the last).
* Protection on the creature it would fizzle on (Rv 690); a copy that dies at once; X = 0; removal without a target that matters to anybody; a card evoked for nothing (`evoke_vetoes`).
* Searching under Opposition Agent (Rv 354); a tutor when no card it finds is castable or useful (Rv 338).
* A Pact whose upkeep cannot be paid, unless the game ends first; drawing from an empty library; life to zero.
* Finishers and combo pieces cast alone; a treasure or outlet given up for X without the mana (Rv 445).
* An engine or piece attacking into a blocker that kills it, for damage that ends nobody (`engine_guard`): `attack` offers the split without it, never the split with it.
* Goldfish: counters, removal, bounce. Silas Renn. Everything the owner has fixed (life and card limits, draw first, taxes).
* The step after a commitment: loop steps, payment, targets. A coin may answer *whether*, never *how*.

These vetoes also cost no choice: `card_use` was decisive 357 times in one turn of one game, `evoke_vetoes` 70 in five, `_priority` of Blue Farm 477 in some ten. They hold back frozen advisers that
repeat a bad score. Better to stop the proposal at its source; until then they must stay outside every question.

## What stays unknown
* Which option is better anywhere: only that a rule decides.
* How often `wait` would have been a real option for Kinnan, Sisay and RogThras: nothing computes it.
* How often `_better_later` and `Table.waits` hold a win back: they leave no reason. Recording it is the cheapest first step.
* True veto counts (four a decision are kept). The sample of 55 seats holds one `win_mode` event and three times `keep_mana` alone: too few for a frequency by deck.
* A sampled seat follows the recorded game: what would have come after the other option is not seen.
