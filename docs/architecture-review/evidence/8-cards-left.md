# What the card descriptions still leave unsaid

All 327 descriptions in `cards/` (the 304 cards of the six decks, tokens, other sides) were gone through after the new words. 61 notes of
the kind `Unsaid` are left, on 54 cards. 54 are marked `trifle=True`: the model goes on. Seven are not: the model stops there and says why,
so no plan can count on what comes after. Three of the seven are statics, which stop nothing.

## Matters: the model stops, or the pilot cannot see the use

| Card | Unsaid | Why not yet |
|---|---|---|
| Tymna the Weaver | pay X life, draw X, X the opponents we hit | needs the fact who was hit this turn, which the prompt does not give |
| Mnemonic Betrayal | casting the opponents' cards from exile, with mana of any type | needs plays from a zone the state does not hold |
| Praetor's Grasp | a card of an opponent's library, castable by us | the same, and the library is unknown |
| Cavern of Souls | the coloured mana is for one creature type | the engine shows "Chosen type"; reading it needs a field of `Thing`. Until then only "creature spells" is enforced, so a creature of the wrong type is believed castable with it |
| Teferi, Who Slows the Sunset | emblem | needs seven loyalty, three turns after it enters at the earliest |
| Samut, Tyrant of Naktamun | our instants and sorceries have split second | protects a win. Can be said with `Forbid`, but the search asks for protection by another word (`NoCounter`): to settle with the tactics |
| Deadpool, Trading Card | exchanges its text box on entering | the only card that needs a word for it |

## Goes on, but has a use the pilot does not see

| Card | Unsaid | Use |
|---|---|---|
| Talon Gates of Madara | a creature phases out | takes a lock creature away for a turn, or saves ours |
| Endurance | a graveyard goes under the library | answers Underworld Breach |
| Extirpate | the other copies, in hand and library too | the graveyard part is said |
| Gitaxian Probe | we see a hand | knowing what may be answered |
| Trickbind | the permanent's abilities are off this turn | the countering is said |
| Spellskite | takes over one target | said as making the spell harmless to its first aim |
| Legolas's Quick Reflexes | hexproof for a turn | protects one creature |
| Nature's Rhythm | a creature's power pays for the second cast | the cast from the graveyard is said, dearer than it need be |
| Smothering Tithe, Chain of Vapor | what an opponent may pay or copy | their choice |
| Badgermole Cub | a land becomes a 0/0 creature | that land then also makes the extra mana, and can be killed |
| Phantasmal Image | dies when it becomes a target | we must not aim at it ourselves |
| Tezzeret the Seeker | artifacts become 5/5 | wins by attacking, which is not foreseen |
| Flash Photography | may be cast at instant speed if it aims at ours | timing only |
| Ragavan, Nimble Pilferer | the top card of the player hit may be cast | combat |
| Scheming Symmetry | both cards may go to opponents | never wanted |
| Silas Renn, Seeker Adept | casts an artifact from the graveyard after a hit | the deck does not cast this card |

## Does not matter

| What | Cards |
|---|---|
| cannot be regenerated | Snuff Out, Pongify |
| cannot be countered if paid with this mana (the model makes no use of it) | Delighted Halfling, Cavern of Souls |
| ward on our creatures | Colossal Skyturtle, Hexing Squelcher |
| looks at or orders the library: what comes next stays unknown | Hedge Maze |
| for combat only | Delney (blocking), Imposter Mech (crew), Sokenzan (haste), Tezzeret, Cruel Captain (both notes), Dack Fayden (goaded), Professional Face-Breaker (once for each player) |
| at the end of the turn or later | Flesh Duplicate (vanishing), Enduring Vitality (returns), Ragavan (dash), Mnemonic Betrayal (cards go back), Urza's Saga (counters and end) |
| said elsewhere in the description, this is the reminder | Urza's Saga (its two abilities) |
| small numbers | Emiel (two counters on a Unicorn), Esper Sentinel (its power), Gran-Gran (three Lessons), The Queen of Dale (a token), Tataru Taru (once a turn), Biomancer's Familiar (adapt) |
| the opponent's side of a spell | Boseiju, Gleaming Splendor, Into the Flood Maw, Force of Negation |
| where our own used card ends | Green Sun's Zenith, Will of the Jeskai |
| what we choose not to do | Mount Doom (nobody is spared), Teferi, Who Slows the Sunset (tapping theirs), Forbidden Orchard (tapped for something else than mana), Invasion of Ikoria (its other side) |

## What a rule leaves open although the words are there

- Opponents' choices (Intuition, Gifts Ungiven, taxes) end a plan or are taken as unpaid.
- Unknown top cards end a plan, with the number of cards to expect (`State.fresh`).
- What opponents draw, discard or search for is not foreseen.
- An effect that untaps "up to" some permanents picks the best by itself; the choice is not listed in the Action.
