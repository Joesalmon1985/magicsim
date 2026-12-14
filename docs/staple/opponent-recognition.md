# Opponent recognition and threat assessment (SCS-001, Agent F)

Code: `commander_lab/agents/staple/threat.py` (grading), `categories/opponent.py` (restriction advice).
Brief section 9: grade opposing cards from the actual game state, never assume unseen pieces, never answer a card
only because it is a Game Changer.

## Levels

| Level | Meaning | Typical response |
|---|---|---|
| `powerful` | strong card, idle now (Rhystic Study while nobody casts; Oracle already on the battlefield) | do not spend removal or a counter by reflex |
| `useful` | working now, or constraining something we hold (Opposition Agent while we hold a tutor; Drannith while our commander waits; Collector Ouphe while we run artifact mana) | answer with spare interaction |
| `imminent` | every piece of a combination is visible but not yet running, or a card that wins given public facts (Oracle into a library above devotion) | hold interaction for it |
| `remove_now` | combination assembled, or the stack object wins on resolution | stop it at the first opportunity; `opponent_win_imminent` returns it and suspends our own reservations |

Public facts used: library size, devotion (our own computation from visible mana costs), graveyard size, untapped
mana, hand size, active player, zone of each piece (battlefield / stack / command zone / graveyard / exile), storm count
when the observation exposes `storm_count` / `spells_cast_this_turn`, else the stack depth. A combination with a
piece that is not visible is at most `useful` ("not assumed"). Pieces in the command zone or on the stack count as
`coming` (`imminent`), only pieces in the zone the combination needs count as `ready` (`remove_now`). Cards' own
`threat` hooks win; `threat.py` completes an empty `restricts` from its profile table and still lets an assembled
combination outrank the hook's grade.

## API

`assess`, `threat_for`, `worst`, `opponent_win_imminent` (unchanged); `priority_targets(s, min_level="powerful")`
(sorted by level then danger; control.py / interaction.py should pass `"useful"` or higher); `answer_worthy(t,
spare_removal=False)` (remove_now and imminent always, useful only with spare interaction, powerful never).

## Restriction vocabulary and the advice it produces (band `card`, features name `restricted_by`, `controller`)

| Restriction | Cards | Advice on our choice |
|---|---|---|
| `search`, `tutor_reveal` | Opposition Agent, Aven Mindcensor, Archivist of Oghma | tutor -7 (-8.5 with reveal), fetch -2; -1 when a ready win exists |
| `extra_draw` | Orcish Bowmasters, Narset, Leovold, Notion Thief, Spirit of the Labyrinth | -(2 + 1.2 per card) up to -10; wheels count seven; Notion Thief x1.5 |
| `commander` | Drannith Magistrate | the engine does not offer the cast; removal that can hit it gets +3 while our commander waits |
| `cast`, `noncreature` | Rhystic Study, Mystic Remora (tax 4), Esper Sentinel, Grand Arbiter, Thalia, Sphere | +0.5 when spare mana pays the tax; otherwise -3 for a low-value spell, -1 else; none for a line piece when a win is ready |
| `second_spell` | Lotho, Deafening Silence (noncreature), Archon, Rule of Law | -2.5 if we already cast a spell this turn |
| `artifact_mana` | Collector Ouphe, Null Rod, Stony Silence | -5 for casting artifact mana into it |
| `counter_our_spells` | Grand Abolisher | +1.5 to cast instants in our own main phase (they are dead on its controller's turn) |
| `graveyard` | Rest in Peace, Leyline of the Void, Dauthi Voidwalker | -4 for escape / flashback / recursion / Underworld Breach |
| `etb`, `lifegain`, `activated` | Torpor Orb, Hushbringer, Sulfuric Vortex, Cursed Totem, Null Rod | -4, -3, -4 for cards whose value depends on it |
| `attack` | Propaganda, Ghostly Prison | graded only; attack declarations are not priority choices |

## Examples

* Thassa's Oracle on the stack: `remove_now` if library <= devotion + 2 or a Consultation/Pact is visible; `imminent`
  into a 50-card library with no visible partner; `powerful` on the battlefield.
* Underworld Breach: `imminent` with Lion's Eye Diamond visible, or 8+ graveyard cards with 3+ open mana, or storm 3+;
  `remove_now` once LED and a finisher (Brain Freeze, Wheel) are visible; otherwise `powerful`.
* Opposition Agent / Bowmasters / Drannith: grades above plus the restrictions in the table.
* Grand Abolisher: `imminent` on its controller's turn with a near-complete visible combination or 4+ cards and 5+
  open mana; `useful` on their turn otherwise; `powerful` on ours.
* Basalt Monolith: `remove_now` with Rings of Brighthearth, Forsaken Monument, Power Artifact or Kinnan in play;
  `imminent` with Kinnan in the command zone; `powerful` alone.

## CCA-001 gap analysis cross-reference (docs/cedh/cards on `cedh-agent-v1`)

Closed here: Collector Ouphe sat below the removal threshold (danger 4.5) although it blanks our rocks and every Basalt
line; it is now `useful` (6.0) when we run artifact mana. Wheel of Fortune cast into Bowmasters/Notion Thief and tutors
into Opposition Agent are now penalised by `restriction_advice`. Grand Abolisher, Opposition Agent and Bowmasters are
recognised by profile instead of by `danger_of` names. Not closed (other scopes): flash timing of Agent/Bowmasters,
Mental Misstep's danger floor, copy-target legend checks, channel lands.
