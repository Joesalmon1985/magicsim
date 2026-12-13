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

## Validation (pinned XMage `cbc30e40`, `lab deck check`)

| Deck | Cards | Engine verdict | Cards the pinned engine does not implement |
|---|---|---|---|
| Blue Farm | 100 | **legal** (all 100 recognised; partner pair accepted) | none |
| Kinnan | 100 | **legal** (all 100 recognised) | none |
| Sisay | 100 | **not playable** (98 recognised) | Deadpool, Trading Card; Samut, Hazoret's Champion |
| RogThras | 100 | **not playable** (96 recognised) | Marwyn, the Preserver; Pia, Aether Ascetic; Samut, Hazoret's Champion; Samut, Tyrant of Naktamun |

Upstream XMage (`magefree/mage`, master, checked 13 Dec 2026) implements Samut, Hazoret's Champion, Samut,
Tyrant of Naktamun, Marwyn, the Preserver and Pia, Aether Ascetic. Those four can be ported into the
mage-bench fork as an engine patch (`patches/mage-bench/`), the same way as the existing bridge fix. Deadpool,
Trading Card appears only in a set listing upstream and has no implementation, so Sisay also needs that card
written by hand. Until then, `lab play` and the launcher refuse these two decks, and nothing is substituted.

No card in Blue Farm or Kinnan is on the Commander banned list as XMage enforces it (the engine reports
both decks legal). Curves, card types, colour requirements and mana production: still to do (cEDH brief, step 4).

## Who pilots them today

Only the Generalist Combat Agent exists so far: GCA-001 code, with `configs/agents/generalist-v1-play.toml`
adding a catalogue that covers all eight decks. It plays these lists as ordinary midrange decks. It
has no combo knowledge, no counter-magic logic beyond generic targeting, and no tutor strategy. The
Competitive Commander Agent (CCA-001) in the brief is not built yet.
