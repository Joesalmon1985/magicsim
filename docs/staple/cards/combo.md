# SCS-001 combo cards (Agent E)

Module: `commander_lab/agents/staple/categories/combo.py`. Tests: `tests/test_staple_combo.py`. Combinations:
`commander_lab/agents/staple/combos.py`. Reusable classes for future cards: `GraveyardRecursion`, `CopyEffect`,
`BlinkEffect`, `UntapEffect`, `AlternativeCost` (pitch / evoke / escape fuel ranking), `ModalSpell` (modes as
`(text, value_fn)` pairs).

Gaps from the cEDH session's per-card analysis that these advisers close: Breach, LED and Brain Freeze were
`documented` only (never executed) -> `breach_eval` + three advisers now play the loop; Final Fortune was a dead slot ->
cast only when a win is visible on the extra turn; Seedborn Muse, Valley Floodcaller and Mockingbird were generic
creatures (P2) -> engine valuation, flash timing and exact-X cloning.

## Thassa's Oracle
Wins the game when devotion to blue >= library size; with Demonic Consultation or Tainted Pact it is the cEDH win.
Hold it while a partner is in the library (hard reservation, released the moment no partner can be found); never a
mere 1/3. When a partner is in hand and affordable together with Oracle ({U}{U} + partner), and CCA-001's planner has
no line (unfamiliar decks), SCS plays the line itself: Oracle first at +100 (victory), unless opponents hold 4+ open mana
and we hold no protection. Oracle first, never the partner first: a counter on Oracle then costs us only the spell, not
our library. With the planner active SCS stays out (-20, planner +150). Library <= devotion is a +120 win with no
partner. Opponent: Oracle on their stack is `imminent` (remove_now when library <= devotion). Hooks: `cast`, `reserve`,
`target` (keep a missing piece on top), `threat`, `mulligan`. Mistake avoided: casting Oracle with 60 cards left.

## Demonic Consultation / Tainted Pact (OraclePartner)
Library-exiling spells: never card selection, never a "board wipe". Mode 1: in response to OUR Oracle ETB trigger
(+125 victory), not to the Oracle spell (a counter would strand us). Mode 2: held (-40) while Oracle is in hand. Mode 3
(rare): late, library >= 25, a line missing exactly one piece that is in the library: tutor it (+6). Mode 4: -60. The name
prompt names a commander, else a battlefield/graveyard/hand non-basic (mirrors CCA-001 so they never disagree), or the
needed card in tutor mode. Pact: declines every put-in-hand (45) in Oracle mode; stops at the needed card in tutor mode;
a library containing basic lands stops at the first duplicate so Pact is never the win there (-60). Opponents disrupt with
counterspells on Oracle, Stifle on the trigger, removal of Oracle in response. Hooks: `cast`, `target`, `ask`,
`mulligan`, `threat` (imminent on their stack).

## Underworld Breach
Each nonland graveyard card gains escape (its cost + exile three others); sacrificed at the end step, so it is only
played when it wins this turn. `breach_eval` simulates the Breach + LED + Brain Freeze loop (and the Wheel variant):
fuel = graveyard cards plus the rest of the hand LED discards, minus the loop pieces; mana: Breach from lands, LED pays
the first escape; each cycle escapes Brain Freeze (3 fuel) then LED (3 fuel, +1 mana, +2 storm) and spare Brain Freeze
copies refuel us without decking us. Verdicts: complete, incomplete, insufficient_mana, wrong_colours,
insufficient_fuel, disrupted (Rest in Peace, Leyline, Cage, Voidwalker), exposed (untapped Relic/Crypt or open mana with
no protection). Deploy +32 when complete and not exposed; wait when exposed (-6); hold -15 otherwise; +2.5 as value only
with 9+ nonland cards and a worthwhile target. Oracle + partner in hand beats the loop. Reservation: loop pieces in the
graveyard (soft) while the loop is incomplete. Fuel prompt (`target`): lands first, then cheap cards; never Brain Freeze,
LED, Wheel, Oracle, partners or live-line pieces. Recovery: the verdict is recomputed every decision, so removing the
hate or drawing the missing piece releases the hold. Opponent: Breach with LED/Brain Freeze visible is imminent;
all three visible is remove_now; a 10+ card graveyard is imminent.

## Lion's Eye Diamond
Discards our hand for three mana of one colour. Cast: +22 only inside a complete loop, else -8. Activate: +36 when
Breach is on our battlefield and the loop completes and we are not exposed; -60 with Oracle + partner in hand; -30
when fuel is short or outside a line; +3 last resort with an empty hand and a commander that three more mana casts.
Hooks: `cast`, `activate`, `target` (fuel), `threat` (imminent beside their Breach).

## Brain Freeze
Storm mill. +110 (victory) when storm + 1 copies cover every opponent's library (3 cards per copy, summed per
opponent); a +30 loop step when Breach is online and the loop completes; +8 self-mill to fuel Breach when Breach and
LED are in hand and fuel is short (library >= 25); otherwise held (-12). Targets: the smallest opponent library first;
ourselves only for Breach fuel. Storm is counted from the agent's own cast memory (or an observed `storm_count`).

## Displacer Kitten
`BlinkEffect`. Whenever we cast a noncreature spell, blink one nonland permanent: a tapped mana rock (returns
untapped), an ETB creature (Dockside, Eternal Witness); never tokens, nor permanents with counters. Cast at 6.5+ with a
blink target and noncreature spells in hand; ~0.5 without. `modify` adds a small bonus (general band) to our noncreature
casts. Blink prompt prefers the best target and declines when nothing improves. Loop: Kitten + Dockside + cheap
noncreature spells (`kitten_dockside`). Opponent: Kitten beside Dockside/Kinnan/Basalt is imminent.

## Final Fortune
Extra turn, then we lose at its end step. Never cast (-60) unless a win is visible on the extra turn: an executable
catalogued line with every piece present whose mana is short now but would suffice after the untap, with RR open and
opponents not holding six open mana. Never when a win is available now. (A Breach loop that completes now is played
now, never delayed.)

## Mockingbird
`CopyEffect`. {X}{U} clone with X = the copied creature's mana value, flying added. Ranks creatures on both sides by
size, mana production, ETB text and line pieces; never copies our own legendary (legend rule). Cast at 1 + 0.8 x value
(max 9) only when the best copy is worth 5+; the X prompt answers exactly the target's mana value (30, combo band).

## Seedborn Muse
`UntapEffect`. Untaps all our permanents in each opponent's untap step: our mana and counterspells work on every turn.
Value from the mana permanents refunded (nonland rocks and dorks in full, lands at 0.35), instant-speed plays in hand,
and engines on board (Kinnan, Selvala, Basalt, Grim, Vault). On the battlefield (`modify`, general band) it encourages
tapping out on our turn and acting at instant speed on theirs. Opponent: refunding 3+ mana sources is `useful`.

## Valley Floodcaller
Flash; our noncreature spells gain flash; each noncreature spell untaps and pumps Birds, Frogs, Otters and Rats.
With one of those tapped and 2+ noncreature spells in hand: cast now (6+). Otherwise a flash enabler for a win window:
flash it in at an opponent's end step (+2/+3) rather than in our main phase (-3 hold). `modify` adds +1.5 to noncreature
casts while a tapped Bird/Frog/Otter/Rat can be untapped. Combos: `floodcaller_birds`.
