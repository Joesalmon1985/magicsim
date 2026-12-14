# Joe's Sisay design checked against the pinned list and XMage

Design: [docs/briefs/cca-001-sisay-design.md](../briefs/cca-001-sisay-design.md).

The checks used:
* List: [decks/benchmark/cedh-pod-v1/sisay.txt](../../decks/benchmark/cedh-pod-v1/sisay.txt) (Joseph Hynes, unchanged).
* Rules text: XMage's own, from `data/catalogue/lab-decks-v1.json`.
* Engine checks: the scripted scenarios in patch 0009 (`SisayLinesTest`, 5 tests, all passing).

## Cards: all present

Every card the design names is in the list:
* Birds of Paradise, Bloom Tender, Kinnan, Selvala, Relic of Legends, Gaea's Cradle, Mox Amber, Agatha's Soul Cauldron;
* Lotho, Derevi, Emiel, Ioreth, Marvin, Shang-Chi, Tyvar, Mount Doom, Deadpool;
* Silence, Teferi (Time Raveler), Force of Will, Deflecting Swat, Fierce Guardianship, Legolas's Quick Reflexes,
  Pact of Negation, Ertai Resurrected;
* Demonic, Vampiric and Worldly Tutor, Chord of Calling.

Search effects the design doesn't name but the list has: Eladamri's Call, Enlightened Tutor, Green Sun's Zenith.

## Sisay's tutor table: correct

Sisay is {2}{W}, 2/2, and gets +1/+1 per colour among *other legendary permanents*. Her ability is
{W}{U}{B}{R}{G}: find a legendary permanent with mana value *less than* her power.

The mana values in the list match the design's table:
* 0: Mount Doom, Gaea's Cradle (also Boseiju, Otawara, Gemstone Caverns, Mox Amber);
* 2: Marvin, Kinnan, Lotho, Shang-Chi (also Samut, Magda, Lavinia, Spider-Woman, Tataru, The Queen of Dale,
  Agatha's Soul Cauldron);
* 3: Derevi, Selvala, Ioreth, Tyvar (also Teferi, Time Raveler, The Cabbage Merchant, Loki's Scepter);
* 4: Emiel, Deadpool (also Ertai, Teferi, Who Slows the Sunset).

Verified in XMage:
* at 2/2 she finds Mount Doom but not Marvin;
* Lotho (white and black) makes her 4/4, and Derevi becomes legal;
* Derevi then makes her 6/6.

Marvin is colourless: he adds no power.

## Combination A (Derevi + Emiel + Bloom Tender): works, with a caveat for the finish

Verified in XMage. With five colours among our permanents (Derevi G/W/U, Lotho W/B, Samut R), Bloom Tender taps for
five. Emiel's {3} blinks Derevi, and Derevi's enters trigger untaps Bloom Tender. That is +2 mana a cycle; three cycles
were paid by Bloom Tender alone.

Discrepancies and details:
* **Bloom Tender needs four or more colours to net mana.** Derevi + Emiel + Bloom Tender alone give three colours
  (G, W, U): 3 mana for a 3-mana blink, a break-even loop. Black and red need other permanents (Lotho, Samut, Magda,
  Ragavan, Deadpool, Ertai, Tyvar). The design says "if Bloom Tender can produce five mana", which is right; the agent
  must check the colour count, not assume it.
* **Derevi untaps one permanent per blink.** The design says Emiel and Derevi "can repeatedly untap the land" (Mount
  Doom). True, but each Mount Doom activation then costs a blink of its own: {3} for Emiel plus {1}{B}{R} for Mount Doom
  = 6 mana per point of damage. The Bloom Tender loop nets only +2 per blink, so the loop must first bank mana: about 3
  Bloom cycles per point of damage. Killing three opponents at 40 life is about 120 cycles plus 40 pings. That is
  finite but long, hundreds of decisions, which matters for the owner's performance concern. Combination B's mana makes
  the finish far shorter.
* Each blink also triggers Emiel's own "pay {G/W}: +1/+1 counter" (decline it inside the loop) and The Queen of
  Dale-style triggers. These are extra prompts the loop must answer.
* Derevi's trigger is "you may tap **or** untap target permanent". XMage asks "Untap that permanent?" only if the
  target is tapped; otherwise it asks "Tap that permanent?". The loop must tap Bloom Tender for mana *before* the blink
  resolves. (The first scenario test got this wrong and tapped it instead.)
* Variants: Selvala needs X > 4 (greatest power among our creatures) to net mana against {G} + {3}. Gaea's Cradle
  needs four or more creatures.

## Combination B (Ioreth + Marvin + a third legend): works

Verified in XMage. Marvin gains Ioreth's "{T}: Untap two other target legendary creatures". Ioreth and Marvin are both
legendary, so each untaps the other plus a third legendary creature. With Selvala as the third, every Selvala
activation is {G} for X, so the loop gives unbounded mana of any colours when X ≥ 2.

Marvin also gains Selvala's and Bloom Tender's mana abilities (any creature's activated abilities). XMage implements
that; the agent should know Marvin can be a second Selvala.

Summoning sickness: the creatures need haste to tap. The design names Shang-Chi and Tyvar. **Samut, Hazoret's
Champion** ("Creatures you control have haste", mana value 2, red) is also in the list. She enables the same lines and
adds red to Sisay's power.

## Combination C (the tutor chain): plausible, needs a mana budget

Sisay needs 4 power to fetch the mana-value-3 pieces and 5 for Emiel. Shang-Chi (G), Selvala (G), Ioreth (U) and
Derevi (G/W/U) take her from 2 to 4-5 as they arrive (green, then blue, then white).

Each activation costs WUBRG: a five-piece chain is 25 mana before the engine runs. Mana that helps:
* Shang-Chi's mana is restricted to creature abilities, which **does** include Sisay's.
* Agatha's Soul Cauldron lets any mana pay creature abilities as any colour.

The agent plans the chain from the pieces already out rather than a fixed order, as the design asks.

## Mount Doom: as described

{1}{B}{R}, {T}: 1 damage to each opponent (verified). Its other modes:
* {T}, pay 1 life: add {B} or {R};
* {5}{B}{R}, {T}, sacrifice it and a legendary artifact: a sorcery-speed wipe.

The repetitions needed are the highest opposing life total, as the design says.

## Deadpool line: not found; needs a source

The design lists a "Deadpool agent: alternative library-depletion win". The XMage text (from our patch 0007, written
from the Oracle text):
* As he enters, you may exchange his text box with another creature's;
* upkeep: lose 3 life;
* {3}, sacrifice: each other player draws a card.

None of the catalogued Commander Spellbook lines for this list uses him for library depletion. We have not found how the
line works. **Owner question: which combination is the Deadpool win?** Until answered he is treated as a value and
text-swap piece only, not a win line.

## Protection notes

All named cards are present. Ertai Resurrected (a flash 4-drop) can counter an ability, so it answers opposing
activated combos as well as spells. The design's point that Sisay's ability dodges spell-only counterspells is right:
it is an activated ability.
