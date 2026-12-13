# How the Generalist agent plays each deck

All four seats run the **same code**: `commander_lab/agents/generalist/`. Its architecture is described in
[generalist-v1.md](generalist-v1.md). The decks differ in exactly three places:

1. **The deck profile** (`data/profiles/core-combat-pod-v1/<deck>.toml`). This sets mulligan rules, tribe,
   colours, commander timing, aggression, per-card cast preferences, and optional weight or parameter
   overrides.
2. **The card catalogue** (`data/catalogue/core-combat-pod-v1.json`). This records what each card in the
   list is: its classes, target intent and keywords. `data/catalogue/overrides.toml` corrects cards the
   generic classifier reads wrongly.
3. **What the engine offers.** The agent only ever scores the legal choices XMage lists.

This guide describes the code as it stands at this commit. Where something was wrong in the first
genuine game (`runs/ccp-dev1`, report in `examples/ccp-dev1-report.md`) and has since been fixed, that is
said. Weaknesses that remain are listed as such.

## What the profile fields actually do

| Profile field | Read by | Effect |
|---|---|---|
| `tribes` | tribal, valuation | +0.8 when casting a tribe member; payoffs that name the tribe get +1.5 × (0.5 + members on board / 4, members capped at 6); our tribe is named when a card asks for a creature type |
| `colors` | mana | Breaks ties when choosing which colour to produce |
| `[mulligan] min_lands`, `max_lands` | mulligan | Hands outside this range are shipped. One land short is kept with a cheap ramp spell on 6 cards. On a "down to 5" prompt the minimum drops by one (never below 2) |
| `[mulligan] require_colors` | mulligan | −3 per missing colour while the hand has 3 or fewer lands |
| `[commander_plan] min_lands` | commander | −2 to casting the commander with fewer lands than this |
| `[commander_plan] needs_tribe_on_board` | commander | −3 to casting the commander with no other member of that tribe on the battlefield |
| `[combat] aggression` | attack | Starting aggression. Expected damage is multiplied by (1 + aggression) |
| `[cast_bonus]` | sequencing | Added to that spell's total whenever it can be cast, in any phase and for any card type |
| `[params]`, `[weights]` | all | Override or multiply the shared values in `configs/agents/generalist-v1.toml` (none of the four profiles uses them yet) |
| `key_cards`, `[strategy]` | nothing | Human-readable notes from the deck research. **Not read by the code** |

How these numbers compare: an action is taken only if its total beats passing priority. The pass
baseline is 1.0, +1.0 on other players' turns and +0.5 while the stack is non-empty. Typical totals:

| Action | Typical total |
|---|---|
| Land drop | ≈ 10 |
| Early ramp | 6–9 |
| Creature | 4 + 0.6 × mana value, plus tribal and sequencing bonuses |
| Commander | 7, −0.6 for each earlier cast |
| Lathril's drain | 40 |

## Shared behaviour (identical for every deck)

- **Lands:** plays the land that covers the colours the hand still needs. Prefers untapped lands when
  something is castable this turn. Avoids bounce lands before the third land. Cracks fetch lands
  (Terramorphic Expanse, Myriad Landscape, Evolving Wilds). Before the first game's fix this failed:
  the bridge truncates ability text, and the full text is now recovered from the catalogue.
- **Ramp:** non-land ramp scores 6 during the first 5 rounds, or while we have 5 or fewer lands, and 2
  after that. Artifacts get +3 early. Catalogue `cast_priority` adds a little (Sol Ring +5, Arcane
  Signet +3, Commander's Sphere +2).
- **Removal:** cast only when an opposing permanent of a type the spell can hit is worth at least 3 to
  the valuer. Threats get +3: a commander, power 5 or more, a finisher, or value 9 or more. Instants
  are held on our own turn unless the target is a threat. The target is the highest-value opposing
  permanent and never our own.
- **Wipes:** cast when (opponents' creature value lost) − (ours lost) ≥ 8. One-sided wipes count only
  what dies.
- **Combat:** see "Combat" in [generalist-v1.md](generalist-v1.md). With two or more opponents alive,
  crack-back is assumed to be 60 % of the strongest opponent's power. That share was 100 % in the first
  game, which froze every deck except Lathril.
- **Yes/no prompts:**
  - Optional beneficial triggers: yes.
  - "Pay N life": only above 10 life (12 for draw effects).
  - "Pay {mana} and create/draw": yes when enough untapped mana is available.
  - "Sacrifice … and draw/create": yes only when a token or decayed creature can be spared.
  - Other costs that hurt us: no.
- **Alternative costs (Dash and similar):** the normal cost is preferred. In the first game Éowyn chose
  Dash, which her mana could not pay, and the cast was cancelled.
- **Loop guard:** a spell chosen twice in one turn without resolving is not chosen again that turn, and
  X costs shrink after a failed payment.

## Pantlaza, Sun-Favored — Veloci-Ramp-Tor (G R W)

**Plan the agent follows: ramp hard, then land big Dinosaurs and swing.**

| Setting | Value |
|---|---|
| Tribe | Dinosaur (35 Dinosaurs in the list) |
| Mulligan | 3–5 lands, a green source required |
| Commander | Needs 4 lands; otherwise the base score of 7 |
| Aggression | 0.2 (the most patient of the four) |
| Cast preferences | Wayta +1.5, Xenagos +1.5, Ixalli's Lorekeeper +1, Drover of the Mighty +1, Rhythm of the Wild +1, Regisaur Alpha +1, Marauding Raptor −1 (it pings our own small creatures) |

- **Early game:** 14 non-land ramp cards (Farseek and Cultivate among them), each scoring 6–9 in the
  first rounds. The land specialist fetches whichever basic covers the missing colour.
- **Commander:** scores 7 from round 1 once there are 4 lands. A big Dinosaur in hand can outscore it
  (a 7-drop Dinosaur ≈ 4 + 4.2 + 0.8 tribal). So the agent does **not** reliably cast Pantlaza first to
  make every later Dinosaur discover. Discover and "cast without paying" prompts are answered yes.
- **Wipes:**
  - *Wakening Sun's Avatar* is one-sided (spares Dinosaurs), so the wipe specialist counts only the
    opponents' non-Dinosaurs.
  - *Chandra's Ignition*: the targeting specialist picks our highest-power creature (catalogue hint
    `pick = highest_power`).
  - *Fiery Confluence*: modes are scored generically ("each opponent", "deals" score well).
    The `mode_preference` field in the overrides is **not read yet**.
- **Removal:** Path to Exile, Generous Gift and Savage Stomp, plus seven creatures with removal attached
  (Apex Altisaur, Bronzebeak Foragers and others), which get a bonus when a worthwhile target exists.
- **Akroma's Will:** cast before combat when 3 or more of our creatures could attack, or in response to
  an opponent's removal or wipe while our board is worth 8 or more.
- **First game:**
  - Mulliganed to 6.
  - Stalled on mana because it never cracked its fetch lands (now fixed).
  - Cast Pantlaza only in round 11, and attacked only twice in 13 rounds (the crack-back setting, now fixed).
  - Still knocked Wilhelt out in round 10, and was the last player eliminated, by Lathril in round 13.

## Lathril, Blade of the Elves — Elven Empire (B G)

**Plan the agent follows: go wide with Elves and mana Elves, attack, then drain with Lathril.**

| Setting | Value |
|---|---|
| Tribe | Elf (42 Elves in the list) |
| Mulligan | 2–5 lands, a green source required |
| Commander | Needs 3 lands |
| Aggression | 0.3 |
| Cast preferences | Elvish Archdruid +1.5, Imperious Perfect +1.5, Dwynen +1, Elvish Mystic +1, Llanowar Tribe +1, Beast Whisperer +1, Pact of the Serpent +0.5, Crown of Skemfar −0.5 |

- **Early game:** 16 ramp cards, mostly mana Elves, all counting as tribe members too. That makes this
  the deck the shared rules suit best. "Whenever you cast an Elf spell, you may create a token" is
  answered yes.
- **Commander:** eligible from 3 lands. In the first game she arrived only in round 7 (see "Commanders
  arrive late" below). When she dies, the agent always moves her to the command zone.
- **Finisher:** XMage offers Lathril's "{T}, tap ten untapped Elves: each opponent loses 10 life" only
  when it is payable. The activated specialist then scores it 40, which beats every other action.
- **Removal and wipes:**
  - Putrefy, Poison the Cup, Casualties of War, Binding the Old Gods, Skemfar Elderhall.
  - Casualties of War now picks only modes that have an opposing target. In the first game it chose
    "destroy target enchantment" with none on the table, and the cast was cancelled and retried.
  - *Eyeblight Massacre* is one-sided (spares Elves).
  - *Tergrid's Shadow* is scored as an edict (each player sacrifices two creatures): good when we have
    cheap spares.
- **First game:**
  - **Won.**
  - Dealt 100 combat damage to opponents.
  - Activated the drain 4 times (60 life lost by opponents, 40 life gained).
  - Cast Lathril twice and created 20 tokens.
  - This deck benefits most from the agent's simple go-wide attack scoring.

## Wilhelt, the Rotcleaver — Undead Unleashed (U B)

**Plan the agent follows: Zombie lords and a swarm of decayed tokens; trade bodies for cards.**

| Setting | Value |
|---|---|
| Tribe | Zombie |
| Mulligan | 2–4 lands (the list runs 40 lands and floods), a black source required |
| Commander | Needs 3 lands |
| Aggression | 0.4 (the highest) |
| Cast preferences | Death Baron +1.5, Cemetery Reaper +1.5, Diregraf Captain +1, Lord of the Accursed +1, Midnight Reaper +1, Curse of Unbinding −1, Empty the Laboratory −6 (also `never_cast` in the catalogue) |

- **Engine:** Wilhelt's end-step "Sacrifice a Zombie and draw a card?" is answered yes when a token or
  decayed Zombie can be spared. "Pay {1}{B} and create a 2/2 Zombie?" is answered yes when the mana is
  untapped. **Both were declined in the first game** (the generic "decline costs" rule); both are now
  fixed and covered by a test.
- **Sacrifice choices:** the lowest-value creature, with tokens and decayed creatures counted lower still.
- **Combat:** the model now knows decayed creatures can't block. In the first game, blocks using them
  were rejected by the engine. Attacks with decayed tokens get no special preference yet, although
  they are sacrificed after attacking anyway.
- **Wipes:**
  - *Liliana, Death's Majesty* and *Zombie Apocalypse* are one-sided (spare Zombies).
  - *Aetherspouts* is cast only while combat is in progress (catalogue hint `cast_when = opponent_attacking`).
- **X spells:** Dread Summons, Hour of Eternity, Drown in Dreams and Dark Salvation take the largest X
  the untapped mana allows (counted colourlessly). X is lowered after a failed payment.
- **First game:**
  - Kept its opening hand and cast Death Baron in round 4, but Wilhelt only in round 9.
  - Declared only one attack (the crack-back setting, now fixed).
  - Never used its card-draw engine (now fixed).
  - Eliminated by Pantlaza in round 10 after taking two Lathril drains.

## Éowyn, Shieldmaiden — Riders of Rohan (W U R)

**Plan the agent follows: Humans on curve, Éowyn once another Human is out, then wide attacks.**

| Setting | Value |
|---|---|
| Tribe | Human (29 Humans in the list) |
| Mulligan | 3–5 lands, a white source required |
| Commander | Needs 4 lands; −3 with no other Human on the battlefield |
| Aggression | 0.3 |
| Cast preferences | Aragorn +1.5, Lossarnach Captain +1, Erkenbrand +1, Prince Imrahil +0.5, Humble Defector −1, Call for Aid −3 |

- **Commander timing:** an approximation. The real card wants another Human to *enter this turn*
  before combat. The agent only checks that another Human is on the battlefield, and it does not
  deliberately cast a Human first in the same turn.
- **Never activated:** Humble Defector (it hands the card to an opponent) and Field of Ruin.
- **Supreme Verdict:** a symmetrical wipe, cast when the opponents lose at least 8 more creature value
  than we do.
- **Earthquake** (weakest spot):
  - The wipe evaluation treats it as hitting every creature on the opponents' side, but spares our
    flyers.
  - It ignores the damage Earthquake also deals to every player, ourselves included.
  - X is the largest payable amount, not the smallest X that kills the important creatures.
- **Monarch:** "becomes the monarch" activations score 2.5. Nothing else tracks or defends the monarchy.
- **Fixed after the first game:**
  - Secluded Courtyard asks for a creature type; the agent now names Human.
  - Flamerush Rider's Dash is no longer chosen.
- **First game:**
  - Mulliganed to 6 and drew few creatures.
  - Wasted two turns on casts that were cancelled (Dash, then an over-large Earthquake).
  - Never cast Éowyn.
  - First out, in round 8, to Lathril's Elf tokens.

## Fixes after the first benchmark runs

- Removal never targets an indestructible permanent with a destroy or damage effect (Putrefy had been
  spent on a Théoden carrying an indestructible counter).
- On a paid mulligan the agent keeps a hand one land over the profile maximum rather than go down a card,
  and it counts surplus lands that London-mulligan bottoming would remove (Wilhelt had shipped 5 lands + 2
  spells and kept six cards with two lands).
- No lone blocker on a menace attacker, plus a guard against block prompts that keep returning (one game
  stalled when Wilhelt blocked menace Lathril with one creature 2,695 times).
- One block per blocker even if the engine lists a creature twice.

## Known limitations that apply to every deck

- **Commanders arrive late.** In the first game the commanders were cast in rounds 7 (Lathril),
  9 (Wilhelt) and 11 (Pantlaza), and Éowyn never was. The 20-game benchmarks confirm it: commander
  casts per deck over 20 games were 12–24, and that count includes recasts, so in many games a
  commander never came down. Each priority decision takes the single best
  action. Land drops (≈ 10), early ramp (6–9) and mid-sized creatures (5–8 with bonuses) often outscore
  the commander's 7 and spend the mana first. This is the clearest tuning target for the next cycle,
  either through `commander_base` or a "hold mana for the commander" rule. It has deliberately not been
  changed yet, so the benchmark measures the current rules.
- Affordability counts mana colourlessly. The engine's auto-payer decides how to pay, so a cast the
  agent thinks it can afford may be cancelled. The loop guard then stops the agent repeating it.
- No planeswalker strategy (Liliana's abilities are chosen generically). Nothing tracks the monarchy,
  and commander damage is used only inside valuation.
- Combat planning uses one defender model for everyone and sees one turn ahead.
- Some catalogue hints are recorded but not read yet: `mode_preference`,
  `cast_when = lethal_with_stolen_creatures` (Call for Aid), `graveyard_target`, `player_target`,
  `sacrifice_prefers`, `x_spell`.
- The generic classifier has a few quirks that the overrides do not yet correct. Putrefy and Eater
  of Hope carry a `protection` class, and Bojuka Bog counts as targeted removal. These change scores
  slightly, never legality.

To change how a deck plays, edit its profile or the overrides, not the code. Rebuild the catalogue
after editing overrides (see the README) and rerun the benchmark.
