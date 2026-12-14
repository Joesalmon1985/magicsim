# Benchmark decks `cedh-pod-v1`

Four tournament-winning cEDH lists chosen in the owner's brief
([docs/briefs/competitive-commander-agent-v1.md](../../../docs/briefs/competitive-commander-agent-v1.md)). Each
file is the list exactly as published on its source page, retrieved 13 December 2026. No card has been
added, removed or substituted. Every file names its source in its header comment.

| File | Commander(s) | Event | Date | Players | Pilot | Place | Source |
|---|---|---|---|---|---|---|---|
| `bluefarm.txt` | Kraum, Ludevic's Opus + Tymna the Weaver | Brainstorm: Tacoma's cEDH Open 10k$ | 21 Nov 2026 | 108 | Isaiah Wright | 1st ("Winning list", 5-1-3) | [TopDeck Society](https://topdecksociety.com/tournaments/brainstorm-tacomas-cedh-open-10k) |
| `kinnan.txt` | Kinnan, Bonder Prodigy | Bonfire Presents The Feast | 21 Nov 2026 | 71 | Jesse Musick | 1st (4-1-2) | [EDHTop16](https://www.edhtop16.com/tournament/bonfire-presents-the-feast/decklist/QKH3EZmEmjXlhAgdLnlj1OWhc4g2) |
| `sisay.txt` | Sisay, Weatherlight Captain | Chimera Gaming $1K (Kitchener) | 22 Nov 2026 | 45 | Joseph Hynes | 1st | [YesTCG](https://yestcg.com/decks/mtg/cedh/event/94354?d=916165) |
| `rogthras.txt` | Rograkh, Son of Rohgahh + Thrasios, Triton Hero | Mulligan Championship Series – November (Warminster PA) | 1 Nov 2026 | 74 | Phelan Reedy | 1st | [YesTCG](https://yestcg.com/decks/mtg/cedh/event/93331?d=909117) |

Source caveats:
- **Kinnan.** The EDHTop16 page mirrors the TopDeck.gg submission. The original TopDeck.gg page needs
  JavaScript and could not be read. EDHTop16 lists every card once, and its section totals add up to 100.
- **Sisay and RogThras.** These come from YesTCG, an aggregator. The tournament organiser's own standings
  were not checked independently.

## Validation (pinned XMage `cbc30e40` + engine patches, `lab deck check`)

| Deck | Cards | Engine verdict |
|---|---|---|
| Blue Farm | 100 | **legal** (all 100 recognised; partner pair accepted) |
| Kinnan | 100 | **legal** (all 100 recognised) |
| Sisay | 100 | **legal** (all 100 recognised) |
| RogThras | 100 | **legal** (all 100 recognised; partner pair accepted) |

All four checked on 14 December 2026 on branch `cedh-agent-v1`. The pinned engine alone lacked five cards:
Deadpool, Trading Card and Samut, Hazoret's Champion (Sisay), and Marwyn, the Preserver, Pia, Aether Ascetic,
Samut, Hazoret's Champion and Samut, Tyrant of Naktamun (RogThras). Engine patch
[`0007-cedh-pod-v1-missing-cards.patch`](../../../patches/mage-bench/README.md) adds them: the four Reality
Fracture cards are ported unchanged from upstream XMage (`magefree/mage` master), and Deadpool, Trading Card,
which upstream does not implement, is written from its Oracle text with four engine tests. No card was
substituted. `scripts/setup.ps1` applies the patch and rebuilds the card sets.

No card in any of the four lists is on the Commander banned list as XMage enforces it (the engine reports all
four legal).

## Who pilots them

* **CCA-001**, the Competitive Commander Agent (`configs/agents/cca-001.toml`), is the deck-aware pilot. It knows
  each list's win lines, tutors, interaction and mana: [docs/agents/competitive-v1.md](../../../docs/agents/competitive-v1.md),
  [docs/cedh/strategy-guides.md](../../../docs/cedh/strategy-guides.md).
* **GCA-001**, the Generalist (`configs/agents/generalist-v1-play.toml`, a catalogue covering all eight decks),
  plays them as ordinary midrange decks. It is the baseline.

Benchmark: [docs/benchmarks/cedh-pod-v1.md](../../../docs/benchmarks/cedh-pod-v1.md). To play against them:
[docs/cedh/playing-against-cedh.md](../../../docs/cedh/playing-against-cedh.md).
