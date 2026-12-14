# Control cards (Agent D2)

Implemented in `commander_lab/agents/staple/categories/control.py`; tests in `tests/test_staple_control.py` (mocked).
Shared heuristics: `grade_perm` / `opp_targets` rank opposing permanents on one 0-10 danger scale (the staple
`threat` hooks first, CCA-001 `danger_of` and the valuer otherwise); `removal_score` spends removal only on
imminent / remove_now targets, on `useful` ones, or on danger >= `scs_removal_threshold` (default 5.0), holds
otherwise (spare removal only when ahead). Stax pieces scale with `scs_stax_value` (default 1.0). Sections list
the hooks that implement each point.

## Cyclonic Rift
Cheapest answer to any nonland permanent; overload is a one-sided Armageddon for the stack-free window. Normal: bounce the top-graded
opposing permanent now if imminent/remove_now, hold otherwise (an instant waits for their end step). Overload ({6}{U}):
value = sum(1 + danger/3) over opposing nonland permanents (ours untouched); bar 9 (halved if an imminent engine is out).
Best at the opposing end step (+), in response to an imminent engine, or on our turn right before a ready line; mid-turn it waits.
The normal cast is discounted when overload is affordable and worth more. Mistakes: overloading into one permanent;
overloading main phase when the end step is available. Opponents answer with counters or recast tempo. Late game overload
dominates. Hooks: `cast` (normal and overload choices separately, detected by `is_overload`), `target` (permanent prompt, and
ability-choice prompt when its choices mention overload), mulligan +0.6.

## Chain of Vapor
One-mana bounce of any nonland permanent (also tokens: a real kill). Same grading as Rift's normal mode; the opponent may
sacrifice a land to copy it (-0.3, low concern). Hold for stax pieces, engines and blockers on the combo turn. Hooks: `cast`, `target`
(never our own permanent).

## Into the Flood Maw
Gift a tapped Fish: unpromised it bounces a creature, promised any opposing nonland permanent. `ask` answers the gift prompt:
promise only when the best non-creature target outranks the best creature by `gift_margin` (1.5 danger) or by threat level;
the cast is -0.8 when gifting. Answers Collector Ouphe on the turn we go off (Ouphe is graded 6.2-9 when we run artifact mana).
Hooks: `cast`, `ask`, `target`.

## Aura Shards
Enchantment engine, Game Changer: each creature entering under our control destroys an artifact or enchantment. Deploy when an
opposing artifact/enchantment is worth killing and we hold creatures (score rises with both); hold with no targets. The optional trigger
says yes only for an opposing target (danger >= 2), never our own. Opposing Aura Shards: useful when we control 2+ artifacts/enchantments
(restricts `artifact_mana` when we have artifact mana). Hooks: `cast`, `ask`, `target`, `threat`.

## Farewell
Exile all of any chosen types; score by net value per mode (their permanents' value minus 1.3x ours, +6 per own live line piece of that type;
graveyards: 0.25 per opposing card minus 0.4 per ours, 6 per wanted graveyard piece). Cast only when the chosen modes net at least
1.2 x `scs_removal_threshold`; never exile our own artifact/creature line. Mode prompt: take modes with net >= 1.5, "Done" once one is chosen.
Hooks: `cast`, `target` (mode prompt).

## Humility
Blanks creature abilities and makes all 1/1. Good against creature-engine decks (>= 3 opposing creatures, net >= 3 where ability creatures
count triple); never when a live line piece is a creature or our commander is a creature (-3). Opposing Humility: useful when we run
>= 2 creatures with abilities (restricts activated, etb), imminent when a line piece is a creature. Hooks: `cast`, `threat`.

## Sylvan Primordial
7-mana reach body: ETB destroys one noncreature permanent per opponent and ramps Forests. Value = best noncreature grade per opponent plus 0.4 per
Forest still in the library (`sylvan_primordial_value`, reusable by Natural Order). ETB target: highest-grade engine, lands last.
Hooks: `cast`, `target`.

## Collector Ouphe
Stops artifact activated abilities for everyone, mana abilities included. Cast only when opponent dependence (2 per artifact mana source, 1.2 per
artifact engine) exceeds 1.6 x ours (artifact mana on board, rocks in hand, line pieces such as Basalt/Grim Monolith/LED at 4 each); with
a live artifact line piece of ours it is blocked unless opposing dependence >= 9. Fixes CCA-001 P1: no Ouphe over our own Sol Ring and moxen.
Opposing Ouphe: restricts `artifact_mana`; useful (danger 6.2, above the removal threshold) if we use artifact mana, imminent / remove_now when an
artifact line piece is live or ready (so Chain of Vapor / Flood Maw / Rift target it). Hooks: `cast`, `threat`.

## Opposition Agent
Flash. Flash it in response to an opposing tutor or fetchland activation on the stack (+5); otherwise at their end step when tutors were seen in
graveyards or fetchlands are out; not in our main phase with nothing to restrict. Opposing Opposition Agent: useful (danger 7) when we hold tutors
or our line needs one (restricts search, tutor_reveal). Hooks: `cast` (stack inspection), `threat`.

## Orcish Bowmasters
Flash. Best in response to an opposing wheel or multi-card draw (each extra draw pings and amasses); the ETB alone can kill an x/1 dork. Held on quiet tables, flashed
at the end step otherwise. Opposing Bowmasters: useful (danger 6) when we hold draw effects (restricts extra_draw, draw). Hooks: `cast`, `threat`.

## Drannith Magistrate
Stops opponents casting from anywhere but hand. Worth most while opposing commanders still wait in the command zone (3.2 each) and with visible flashback cards.
Opposing: useful when our commander is not yet out (restricts commander, cast). Hooks: `cast`, `threat`.

## Grand Arbiter Augustin IV
Opponents' spells cost {1} more, our white and blue spells {1} less. Deploy when opponents hold cards, more with W/U in hand. Opposing: useful if we hold
2+ spells with tight mana (restricts cast). Hooks: `cast`, `threat`.

## Narset, Parter of Veils
Caps opposing draws at one extra card per turn; -2 digs four for a noncreature spell. Deploy against draw engines; -2 only with loyalty >= 2 on an empty stack in
our main phase. Opposing Narset: useful when we hold draw effects (restricts extra_draw, draw). Hooks: `cast`, `activate`, `threat`.

## Notion Thief
Flash: opposing extra draws become ours. Flash it in response to an opposing wheel or draw spell (+2 + 1.3 per draw), before our own wheel, or at the end step against draw
engines. Opposing: useful when we hold draw effects (restricts extra_draw). Hooks: `cast` (stack inspection), `threat`.

## Tergrid, God of Fright
4/5 menace that steals opposing sacrificed and discarded permanents. Better against fetchlands (1.2 each), big hands, and with our Braids. Opposing: useful when we have fetchlands/LED, remove_now
alongside Braids (restricts graveyard). Hooks: `cast`, `threat`. (The Lantern face is not a separate catalogue card.)

## Braids, Cabal Minion
Each player sacrifices an artifact, creature or land every upkeep. Only with fodder (tokens, cheap non-line creatures, spare lands); with none, hold. Sacrifice prompt: cheapest permanent,
never the commander or a line piece. Opposing: useful when we lack fodder, remove_now with Tergrid; restricts nothing in the vocabulary. Hooks: `cast`, `target`, `threat`.

## The Tabernacle at Pendrell Vale
Land that gives every creature an upkeep tax. Play it as the land drop when opposing creatures outweigh ours (0.9 per creature; our own and line-critical creatures cost double), otherwise keep it in hand. Opposing: useful when
we run 2+ creatures (restricts attack). Hooks: `cast`, `ask` (pay the upkeep only with spare mana), `threat`.
