# Staple knowledge catalogue v1: methodology

Built 2026-12-14 by `scripts/staple_catalogue.py` (SCS-001, Agent A). Outputs: `data/staple/staple-knowledge-v1.toml` and `.csv`. Raw snapshots in `data/staple/raw/`.

## Counts

| Item | Count |
|---|---|
| Official Game Changers (WotC, 14 Dec 2026) | 59 |
| cEDH top-100 after exclusions | 100 |
| In both lists (`game_changer+cedh_top100`) | 26 |
| Lists combined (59 + 100 - 26) | 133 |
| Existing advisers added (section 3, item 3) | 3 |
| Final catalogue | 136 |
| Game Changers only / top-100 only | 33 / 74 |
| Decks sampled for the cEDH ranking | 1694 |
| XMage: implemented / implemented-by-patch-0007 / missing | 133 / 0 / 0 |
| All 133 Commander-legal per Scryfall | yes |
| Cards with an existing roles.py adviser / in a cedh-pod-v1 list | 73 / 105 |

## 1. Game Changers

- Source: WotC "Commander Brackets Beta Update", 14 December 2026, https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026 . It is the newest update found (previous: 9 Feb 2026, 53 cards). Fetched directly from magic.wizards.com; the page's "all the Game Changers" list is parsed (`fetch-wotc`) into `raw/wotc-gamechangers-2026-12-14.txt`. The HTML is kept in `raw/`.
- Changes in this update: added Griselbrand, Sylvan Primordial (unbans) plus eight others (Entomb, Demonic Consultation, Tainted Pact, Displacer Kitten, Mana Drain, Mox Opal, Mox Amber, Gemstone Caverns, per the page); removed Biorhythm, Coalition Victory, Consecrated Sphinx, Panoptic Mirror. 53 + 10 - 4 = 59, matching the page list.
- The page also adds five categories (Disruption, Tutors, Resource Advantage, Permanent Fast Mana, Combo Pieces) and Bracket changes; these are not recorded per card in v1.
- **Discrepancy with Scryfall.** `is:gamechanger` (https://api.scryfall.com/cards/search?q=is%3Agamechanger, queried 2026-12-14, `raw/scryfall-gamechanger.json`) returned 53 cards, i.e. the Feb 2026 list: it lacked the 10 additions (Demonic Consultation, Displacer Kitten, Entomb, Gemstone Caverns, Griselbrand, Mana Drain, Mox Amber, Mox Opal, Sylvan Primordial, Tainted Pact) and still flagged the 4 removals (Biorhythm, Coalition Victory, Consecrated Sphinx, Panoptic Mirror). Scryfall also names Tergrid by its double-faced name ("Tergrid, God of Fright // Tergrid's Lantern"); same card. WotC is treated as authoritative, so `game_changer` in the catalogue follows WotC. Consecrated Sphinx is therefore not a Game Changer, and is in the catalogue only if it made the top 100 (it did not).

## 2. cEDH top-100 inclusion ranking

- Source: EDHTop16 (edhtop16.com). The site has no card-inclusion ranking for a chosen window: its Staples page uses "playRateLastYear" only (a one-year rate), and the GraphQL endpoint rejects plain-text queries (persisted queries only). So the ranking was derived from decklists.
- Method (`fetch-edhtop16`): called the site's own persisted GraphQL queries (the ids the site's JavaScript sends in `extensions.pastoria-id`): `AllTournamentsQuery` (tournaments, `timePeriod=THREE_MONTHS`, `minSize=50`, sorted by date), `standings_TournamentStandingsQuery` (entries with standing and decklist link), `page_TournamentDecklistQuery` (the decklist the site shows; the card list, with the commander(s) already excluded). Requests: 4 parallel workers, ~100 ms spacing, User-Agent `magicsim-research/1.0`.
- Window: tournaments dated 2026-09-15 to 2026-12-14. Result: 117 tournaments with 50+ players (earliest deck 2026-09-19, latest 2026-12-13), top-16 finishers of each, 1694 decks, 0 failed fetches. Decks are in `raw/edhtop16-decks.json` (card table plus index lists).
- Why 50+ players and top 16: the window has 1545 tournaments of 16+ players (about 41,000 entries); fetching every decklist was not proportionate. 50+ players gives 117 events and 8182 entries; top-16 (typical top cut) gives well-built, tournament-tested lists. This is a sampling choice, not the site's default. The list is therefore biased to large events and strong finishers.
- Inclusion count = number of sampled decks containing the card (once per deck, ignoring copy count); rate = count / 1694. Rank by count, ties broken alphabetically. Rank 100 (Plateau, 510) is tied with no other card on the boundary: rank 99 has 512 and rank 101 has 507.
- Exclusions: basic lands including Snow-Covered (type line contains "Basic"). Commanders are not in the returned decklist (checked: 98 non-commander cards per 100-card deck), so a command-zone-only commander cannot appear. Nonbasic lands are kept (fetches, duals, Mana Confluence, Ancient Tomb, and so on).
- Note: companion/partner commanders that also appear in 99 would be counted; none reached the top 100.

## 3. Card data

- Scryfall collection API (POST https://api.scryfall.com/cards/collection, 75 identifiers per request, 150 ms spacing; `fetch-scryfall`) -> `raw/scryfall-cards.json`: mana cost, type line, Oracle text, Commander legality, Scryfall URL. 133 of 133 found. Two-faced cards join face texts with `//`.

## 4. XMage status (`xmage_status` in the script)

- Pinned engine: `upstream/mage-bench` at commit cbc30e403a6795b3da2ebca4b250f80774afad1a. A card is "implemented" when `Mage.Sets/src/mage/cards/<letter>/<ClassName>.java` exists (class name = words capitalised, spaces, punctuation and apostrophes dropped) AND the card name appears in a `SetCardInfo("...")` entry in `Mage.Sets/src/mage/sets/*.java`. "implemented-by-patch-0007" when the repo patch `0007-cedh-pod-v1-missing-cards.patch` adds a SetCardInfo for it. No card was substituted.
- Result: all 133 implemented in the pinned engine; none needs patch 0007 (the patch adds Deadpool Trading Card, Marwyn the Preserver, Pia Aether Ascetic and the two Samuts, none of which is in this catalogue). Limit: this is a presence check on the class and registration, not proof that the implementation is correct or complete (for example, rules text implemented by an AI-hostile approximation).

## 5. Existing repo coverage

- `existing_adviser`: parsed from the `_r("<adviser>", ...)` table entries in `commander_lab/agents/competitive/roles.py` (BESPOKE tables and COMMANDERS), plus the COPIES and UNTAP comprehensions and the post-table overrides (Snap, Earthcraft, Oboro Breezecaller). Cards not in those tables (derived by `derive_role`/generic defaults) have an empty adviser. Lookup by case/diacritic-folded name; for double-faced names the front face is used.
- `in_cedh_pod`: the deck files in `decks/benchmark/cedh-pod-v1/` (bluefarm, kinnan, rogthras, sisay) whose card list (commander or main) contains the card.

## Assumptions and caveats

- Dates and numbers are as served on 2026-12-14; EDHTop16 data for the last day or two may still be incomplete (latest sampled deck is 2026-12-13).
- Window boundaries use the tournament date as stored by EDHTop16 (UTC date).
- Top-100 includes strong lands and rituals; many are not Game Changers and are included only on inclusion rate.
- Rebuild: `python scripts/staple_catalogue.py build` (offline, from the raw snapshots); the `fetch-*` subcommands redo the network steps.


## Existing advisers added by the lead (section 3, item 3)

Three cards are in neither list but are named by the brief's required behaviours and already have CCA-001
advisers in `roles.py`: **Basalt Monolith** (Kinnan's infinite-mana partner; opponent recognition example),
**Collector Ouphe** (required behaviour example) and **Grand Abolisher** (opponent recognition example). They are
tagged `selection = ["existing_adviser"]`, fetched from Scryfall like the rest (all implemented in XMage), and
listed in `EXISTING_ADVISERS` in `scripts/staple_catalogue.py`. Final total: **136**.

The WotC article HTML is not committed (it is the publisher's text); `fetch-wotc` re-downloads it and the
extracted 59-name list is kept in `raw/wotc-gamechangers-2026-12-14.txt`. Verified by the lead on 2026-12-14
against the live page: title "Commander Brackets Beta Update – December 14, 2026"; additions and removals as above;
the same update unbans Griselbrand and Sylvan Primordial.
