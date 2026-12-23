# Benchmark decks `cedh-six-v1`

The two tournament-winning lists added by the owner's brief
([docs/briefs/six-deck-training-v7.md](../../../docs/briefs/six-deck-training-v7.md)). Together with the four lists of
[`cedh-pod-v1`](../cedh-pod-v1/README.md), which do not change, they make the six decks of the training rounds. Each file is
the list exactly as published on its source page, retrieved 23 December 2026. No card has been added, removed or
substituted. Every file names its source in its header comment.

| File | Commander(s) | Event | Date | Players | Pilot | Place | Source |
|---|---|---|---|---|---|---|---|
| `rogsi.txt` | Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept | Valley Forge 2026 - t/cEDH $10k-$25,000 | 15 Aug 2026 | 97 | Joseph Mekhail | 1st (5-1-1) | [EDHTop16](https://edhtop16.com/tournament/valley-forge-2026-tcedh-15k-25000/decklist/6n9Iqg1z5jTfKonotTLYy8ffrUn2) |
| `hashaton.txt` | Hashaton, Scarab's Fist (secret commander: Dack Fayden, Helping Hand) | The 16th God of Commander Tournament @ TC (Tokyo) | 28 Oct 2026 | 174 | Watanabe Taiga | 1st | [MTGTop8](https://www.mtgtop8.com/event?e=93295&d=908886&f=cEDH) |

Source caveats:
- **Hashaton.** The list was read on one site only, MTGTop8. metagame.info and mtgdecks refuse automated reading, so it was
  not checked against a second copy.
- **RogSi.** Four other winning lists were considered. Mekhail's was chosen because it holds every card the owner named.

  | Candidate | Result | Why not |
  |---|---|---|
  | The Doom of Fools | 1st of 87 | no Infernal Plunge |
  | Gage Speidel | 1st of 54 | reason not recorded |
  | Erik Carbonell | 1st of 53 | no Ad Nauseam, no Thassa's Oracle |
  | Zach Adler | 1st of 150 | the list could not be read |

## Validation (pinned XMage `cbc30e40` + engine patches 0001-0021, `lab deck check`)

| Deck | Cards | Engine verdict |
|---|---|---|
| RogSi | 100 | **legal** (all 100 recognised; partner pair accepted) |
| Hashaton | 100 | **legal** (all 100 recognised) |

Checked on 23 December 2026. The pinned engine lacked one card, Dack Fayden, Helping Hand. Engine patch
[`0020-hashaton-dack-fayden.patch`](../../../patches/mage-bench/README.md) adds it, ported unchanged from upstream XMage
(`magefree/mage` commit `3069ed8a`), with engine tests of the Hashaton line. `scripts/setup.ps1` applies the patch and
rebuilds the card sets.
