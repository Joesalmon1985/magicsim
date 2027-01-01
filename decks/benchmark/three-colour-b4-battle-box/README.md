# Three-colour B4 battle box

Twenty distinct 100-card decks: one upper and one lower B4 design for every three-colour identity.

| Colour identity | Upper B4 | Lower B4 |
|---|---|---|
| WUG | Chulane, Teller of Tales | Estrid, the Masked |
| WUB | Tivit, Seller of Secrets | Oloro, Ageless Ascetic |
| UBR | Kess, Dissident Mage | Nekusar, the Mindrazer |
| BRG | Korvold, Fae-Cursed King | Lord Windgrace |
| WRG | Rocco, Cabaretti Caterer | Jetmir, Nexus of Revels |
| WBG | Tayam, Luminous Enigma | Nethroi, Apex of Death |
| WUR | Hinata, Dawn-Crowned | Narset, Enlightened Master |
| UBG | Tasigur, the Golden Fang | Yarok, the Desecrated |
| WBR | Dihada, Binder of Wills | Kaalia of the Vast |
| UGR | Animar, Soul of Elements | Maelstrom Wanderer |

## Import into magicsim

Extract the archive at the repo root. The namespaced paths will not overwrite the previous mono-B2 pack.

- `decks/benchmark/three-colour-b4-battle-box/`: 20 canonical Commander / Deck text lists.
- `xmage_dck/three-colour-b4-battle-box/`: same 20 decks as native XMage .dck files, made using the repository's converter. The converter uses [XXX:0] where printings have not been specified, so the installed XMage engine resolves by name. These are alternative representations, not 40 distinct decks.
- Manifest JSON: 20 decks, power tiers, Game Changers, win lines and optional pod configs.
- Validation JSON: 40 local parser checks and card counts.
- `configs/three-colour-b4-battle-box/`: 10 upper, 10 lower and 20 mixed 4-player sample configs, each deck appears 4 times per relevant group using generalist pilots. This is a balanced appearance schedule, not all possible matchups. Adjust seat type/config for your deck-specific pilots.

Run the engine validation before training (PowerShell, from repository root):

```powershell
$decks = Get-ChildItem .\decks\benchmark\three-colour-b4-battle-box -Recurse -Filter '*.txt'
foreach ($deck in $decks) {
    & .\lab.cmd deck check $deck.FullName
    if ($LASTEXITCODE -ne 0) { throw "Deck validation failed: $($deck.FullName)" }
}
.\lab.cmd sim --config configs\three-colour-b4-battle-box\upper-01.toml --games 24 --concurrency 3 --seed 20261228
```

## Design constraints

These are original deck builds, not imported cEDH tournament lists. Upper B4 aims for turns 5–6, lower B4 for turns 6–8. They use the December 14, 2026 Commander Game Changer list: at most six total and at most three from permanent fast mana. No deliberate mass land denial. Two-card combos and extra-turn loops are allowed in B4. The exact win turns and relative power are not measured.

All 40 deck files passed the repository parser's count, commander, singleton and round-trip consistency checks. The current Game Changer caps were checked programmatically. All 40 TOML files parse and resolve deck paths. An XMage installation was unavailable here, so full rules legality, supported card implementations, color identity and actual game balance remain to be confirmed by the engine. Card choices and combo lines underwent manual design review, not exhaustive verification. Printings are unresolved; use the engine resolver and then pick normal Universes Within frames where available.

## Winning lines

- **Estrid, the Masked** (lower): Enchant mana permanents. The Chain Veil + Estrid + an enchanted Veil and enough enchanted mana sources can repeatedly add loyalty activations; Sanctum Weaver + Freed from the Real can make infinite blue when the Weaver produces at least two mana. Ballista, Helix Pinnacle (with green filtering/land mana) or Approach are finishers.
- **Chulane, Teller of Tales** (upper): Aluren + Shrieking Drake + Chulane draws through the deck with a laboratory win; Food Chain + exile creature generates creature-only mana for Ballista. Finale provides combat backup.
- **Tivit, Seller of Secrets** (upper): Time Sieve + Tivit repeatedly trades five voting artifacts for turns when Tivit connects in a four-player game; Thopter Foundry + Sword + KCI generates infinite mana/life and artifact-death triggers.
- **Oloro, Ageless Ascetic** (lower): Exquisite Blood + Sanguine Bond/Vito/Guildmage chains life changes; Heliod + Ballista yields lethal damage with lifelink. Reservoir and alternate life-total wins are backups.
- **Nekusar, the Mindrazer** (lower): Wheel spells deal repeated draw and discard damage. Bloodchief Ascension + Mindcrank loops once Ascension is active; Niv-Mizzet + Curiosity/Ophidian Eye is another draw-damage loop.
- **Kess, Dissident Mage** (upper): Underworld Breach + Lion's Eye Diamond + Brain Freeze forms the escape engine; rituals plus Past in Flames/Yawgmoth's Will build storm for Tendrils, Grapeshot or Reservoir.
- **Korvold, Fae-Cursed King** (upper): Chatterfang + Plunderer + a free sac outlet loops creatures and Treasures; Soultrader + Gravecrawler + death-trigger life gain/damage loops; Mikaeus + Triskelion provides a compact backup.
- **Lord Windgrace** (lower): Dark Depths + Thespian's Stage or Hexmage creates Marit Lage; Scapeshift + Valakut + Dryad/Prismatic Omen turns lands into lethal damage. Gitrog/Dakmor/discard outlet + shuffle effect is a more intricate draw engine.
- **Rocco, Cabaretti Caterer** (upper): Food Chain + Squee/Scourge makes infinite creature mana; Rocco tutors Purphoros, then repeat creature casts. Kiki-Jiki + Bell-Ringer/Restoration Angel/Conscripts produces hasty tokens; Devoted Druid + Vizier funds a Ballista via Recruiter. With a sacrifice outlet, Natural Order into Protean Hulk can fetch Devoted Druid, Vizier and Duskwatch Recruiter (six total mana value).
- **Jetmir, Nexus of Revels** (lower): Jetmir turns nine creatures into a lethal combat army. Dualcaster Mage + Twinflame/Heat Shimmer makes hasty tokens; Presence of Gond + Midnight Guard creates tokens, with Purphoros/Impact Tremors as a damage payoff.
- **Tayam, Luminous Enigma** (upper): Saffi + Rallier + Altar mills the table; Yawgmoth with two undying creatures and a life-gaining death payoff loops. Devoted Druid + Vizier gives infinite green, Earthcraft + Squirrel Nest creates tokens and Tayam gives them vigilance counters.
- **Nethroi, Apex of Death** (lower): Nethroi mutates onto a non-Human and returns up to ten total power; Mikaeus + Triskelion, Guide + Reveillark + sacrifice outlet and zero-power Ballista packages supply wins. Self-mill stocks the graveyard.
- **Hinata, Dawn-Crowned** (upper): Scepter + Dramatic Reversal with three or more rock mana creates infinite mana for Comet Storm or Blue Sun. Hinata's per-target discount enables large multi-target tempo swings and lethal scalable burn.
- **Narset, Enlightened Master** (lower): Attack with Narset to cast top-deck noncreature spells; chain extra turns and extra combats. Aggravated Assault + Sword of Feast and Famine repeats combat with sufficient land mana; Omniscience + Enter the Infinite + Jace wins via empty library.
- **Tasigur, the Golden Fang** (upper): Bloom Tender + Freed/Pemmin's Aura can generate infinite mana with blue production and another colour. Kinnan + Basalt Monolith makes infinite colourless, filtered with Energy Refractor. Tasigur recurs instants/sorceries and can win via scalable drain or Beast Within/Reality Shift.
- **Yarok, the Desecrated** (lower): Deadeye Navigator + Peregrine Drake/Palinchron yields infinite mana with enough lands; Ghostly Flicker + Archaeomancer + Drake generates repeated ETBs and mana. Yarok doubles ETB payoff triggers; Altar of the Brood, Ballista and Gray Merchant finish.
- **Dihada, Binder of Wills** (upper): Dihada -3 puts four cards into the graveyard for treasures; Underworld Breach + Flicker repeatedly resets Dihada while enough library remains, making mana/storm for Tendrils. Ratadrabik + Boromir + a death payoff loops with the ring bearer; Kiki + Felidar/Bell-Ringer produces hasty tokens.
- **Kaalia of the Vast** (lower): Kaalia puts Master of Cruelties into combat for an individual knockout. Hellkite Charger + Sword of Feast and Famine can repeat combats when lands produce at least seven mana. Razaketh/Sneak Attack/reanimation provide backup threat access.
- **Animar, Soul of Elements** (upper): Animar with four counters lets Ancestral Statue recast itself, growing Animar arbitrarily; Ballista, Impact Tremors or Purphoros finishes. Aluren + Drake and a creature-cast/ETB payoff supplies a second loop.
- **Maelstrom Wanderer** (lower): Food Chain + cast-from-exile creature generates infinite creature-only mana; repeatedly casting Wanderer cascades through the deck to payoffs, or cast an oversized Ballista directly. Hasty large threats and free extra-turn spells are alternative wins.
