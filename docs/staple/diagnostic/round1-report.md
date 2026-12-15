# SCS-001 diagnostic round 1: results, decision review, pilot feedback

One diagnostic cEDH round (brief section 14): four games, rotating seats, all four CCA-001 pilots with the Staple
Card Specialist enabled. **This is a diagnostic round, not a controlled measurement.** No comparable baseline
exists (see "Historical comparison"), and four games support no claims about win rates.

## Setup (exact versions)

| Item | Value |
|---|---|
| Run | `runs/scs-round1` (gitignored; recordings kept on this machine), played 15 Dec 2026 07:34-07:41 |
| SCS code as played | `staple-card-specialist` at **ba6f032** (registry SCS-001, 136 advisers) |
| CCA-001 pilots | `cedh-agent-v1` at **dda320e**, merged into the SCS branch (iterations 01-03 plus the iteration 04 Deadpool fix); recorded as the baseline by agreement with the cEDH lead |
| Engine | XMage mage-bench fork pinned at cbc30e40 with patches 0001-0009, simulation mode, `engine_seed = true`, seed 1 |
| Pod config | `configs/staple/cedh-pod-scs.toml` sha256 `9c747493…67e2` (4 games, `rotate_seats`, `recording = "full"`) |
| Agent config | `configs/agents/cca-001-scs.toml` sha256 `27f06edb…c140` = `cca-001.toml` (sha256 `256a18a1…2f17`) + `scs_enabled = 1` + `configs/agents/staple-v1.toml` (sha256 `504b259b…c5ad`) |
| Decks | `decks/benchmark/cedh-pod-v1/{bluefarm,kinnan,sisay,rogthras}.txt` (unchanged) |
| Analysis | `scripts/staple_round_report.py`, run in a detached worktree at ba6f032, so every decision is replayed with the code that played it |

> **Stack-order caveat (found by the cEDH lead after the round, e1d35a7):** the engine lists the stack top first,
> but every specialist, SCS included, read the last item as the top. In round 1, SCS's stack-dependent advice
> (counters, redirects, responses) therefore weighed the bottom object whenever more than one object was on the
> stack. Example: g01 BlueFarm's Pact had Rhystic Study on top, not Earthcraft. Single-object stacks, including
> g03 Kinnan's Pact, were unaffected. CCA now flips the view once when it builds it, and SCS reads that view, so
> the merged code is correct. The SCS test helpers send stacks top first, as the engine does.

## Results (brief section 17)

| Game | Seats (0-3) | Winner | Turns | Mechanism | Eliminations | Duration |
|---|---|---|---|---|---|---|
| g01-d796 | BlueFarm, Kinnan, Sisay, RogThras | RogThras | 33 | Combat: Squirrel tokens (The Unbeatable Squirrel Girl) | BlueFarm (**own Pact of Negation, upkeep**), Sisay, Kinnan | 176.6 s |
| g02-2744 | Kinnan, Sisay, RogThras, BlueFarm | RogThras | 39 | Combat: Squirrel Girl, tokens, Badgermole Cub | BlueFarm, Kinnan, Sisay | 105.7 s |
| g03-15d3 | Sisay, RogThras, BlueFarm, Kinnan | RogThras | 25 | Combat; Sisay's Mount Doom pinged BlueFarm out, and Sisay's last life went to her own Mount Doom | Kinnan (**own Pact of Negation, upkeep**), BlueFarm, Sisay | 147.2 s |
| g04-537f | RogThras, BlueFarm, Kinnan, Sisay | BlueFarm | 27 | **Thassa's Oracle + Demonic Consultation**, turn 8 (BlueFarm's eighth turn) | Sisay, RogThras, Kinnan | 97.2 s |

| Measure | Value |
|---|---|
| Games attempted / completed | 4 / 4 (no failures, stalls or timeouts) |
| Decisions | 6,546 (4,384 by the agents, 2,162 resolved deterministically) |
| Replay reproduction | **4,384 / 4,384 (100%)**: the analysis sees exactly the decisions that were played |
| SCS activations (it made at least one recommendation) | 1,853 decisions (42% of agent decisions), 4,487 recommendations |
| Bands used | card 3,470, reservation 976, general 40, victory 1 (combo band: 0) |
| SCS's preferred action chosen ("accepted") | 204; not chosen: 1,649 (most are holds on actions nobody wanted, and score 0 either way) |
| Decisions **materially changed** by SCS (the SCS-off agent chooses differently on the same request) | **226 (5.2%)** |
| Disagreements (SCS ≥ +3 where another specialist ≤ −3, or the reverse) | 298 decisions |
| Superseded recommendations dropped (no double counting) | 2,003 |
| Reservations created / released / honoured / overridden | 19 / 3 / 806 / 561 (see "Reservations") |
| Opposing threats graded (distinct card × controller per game) | powerful 27, useful 22, imminent 8, remove_now 6 |
| Successful interruptions by SCS advice | none that decided a game (see the review) |
| Missed combo opportunities | none found: g04's Oracle line went off the first turn all pieces and mana were present |
| Invalid decisions | **0** (no invalid attempts recorded) |
| SCS errors (exceptions in advisers) | **0** |
| Unsupported cards / decision types | none attributable to SCS (the agents' `unsupported` memory is empty for SCS kinds) |
| LLM requests | **0** (run_result.json `llm_requests: 0`; SCS has no network or model code) |
| Mean decision latency (all agents, SCS on) | 3.9 ms mean, 3.7 ms median, 6.2 ms p95 (report.md) |
| SCS time | 2.4 s across 4 games, 0.55 ms per agent decision; one-off maximum 106 ms on a seat's first call (registry build) |

### Hidden-information audit

* SCS reads only `DecisionRequest.observation`, the bridge's seat-visible view: our hand, library size, all
  battlefields, graveyards, exiles, command zones, the stack, opponents' hand **sizes** and life totals.
* Every opposing-hand reference in `commander_lab/agents/staple` is `StapleState.opp_hand_cards()`, a sum of hand
  sizes (checked with a grep of the package). Library contents come only from our own decklist minus visible cards.
* No adviser reads `privileged/` logs, other seats' decision files or the engine's game state.

### Historical comparison

The only full cEDH pod run without SCS is `runs/cedh4-cca` (20 games, CCA-001 at daf6778, benchmark recording,
which keeps outcomes only). There: BlueFarm 11 wins, Kinnan 4, Sisay 3, RogThras 1, mean 27.9 turns. Since then CCA
has had four goldfish iterations, several aimed at RogThras (Thrasios bounds, attacks), so the pilots differ. The
cards SCS changed are not the cause of RogThras's three wins here. **No comparison of win shares is meaningful.**

## Decision review (brief section 15)

Format: game · turn (the pilot's own turn number) · pilot · card. In each, the first paragraph gives the relevant state, SCS's
recommendation, the other specialists' scores and the final action. "Assessment" says whether it was sound, and
"Change" gives the improvement made or proposed. All decisions are in `round1-decisions.md`, and every changed
decision is in `round1.json` (`games[].changed`).

### Correct because of SCS

1. **g02 · T1 · Kinnan · Mox Amber.** Hand: Mox Amber, Mox Opal, Basalt Monolith, Otawara, no legend in play.
   SCS held Amber at −2 ("no legendary permanent yet: cast the commander first"). CCA alone (SCS off) would cast
   Amber, which taps for nothing. Final action: Otawara as the land drop, then Mox Opal; Amber followed on turn 2
   with Kinnan out (+5.5). *Assessment:* sound. Engine-prompt test `mox_amber_waits_for_a_legend`.
2. **g02 · T5 · Kinnan · Chord of Calling X.** SCS: X = 2, exactly Thrasios's mana value (+9); no other specialist
   scored the amount prompt; CCA alone announced X = 4 (two mana wasted). The same happened for RogThras (X = 2 for
   Oboro Breezecaller, a missing piece) and for Sisay in g03 (X = 3 for Selvala; SCS-off would announce 9).
   *Assessment:* sound. Test `chord_exact_x`.
3. **Mox Diamond with no land to discard** (17 decisions: Kinnan g02 T9-10, Sisay g03 T7-8, BlueFarm, RogThras).
   SCS −5 ("would go to the graveyard"); CCA alone casts it. *Assessment:* sound. Test `mox_diamond_without_land`.
4. **g04 · T7 · RogThras · Polluted Delta at 2 life.** SCS −12 on cracking; CCA alone cracks it.
   *Assessment:* sound. Test `fetch_held_at_two_life`.
5. **g02 · T5 · BlueFarm · Verdant Catacombs after a top tutor** (29 decisions). Vampiric/Imperial Seal had put a
   card on top; SCS held the fetch (−12, "cracking would shuffle it away") through the turn; CCA alone cracks it.
   *Assessment:* sound.
6. **BlueFarm · Lotus Petal held for the Oracle line** (g02 T5-9, −15 reservation "needed by
   oracle_consultation"). CCA alone casts Petal for nothing. In g04 the same deck won with Oracle + Consultation.
   *Assessment:* sound.
7. **Sisay · Elvish Spirit Guide not hard-cast** (g01 T5-8): CCA alone casts it as a 2/2 for {2}{G}. SCS keeps it as
   the planner's hand mana. *Assessment:* sound.
8. **Crop Rotation, Springleaf Drum, Gamble held** (RogThras T1-4, Kinnan T1-3, BlueFarm g01 T2-5): no land worth
   sacrificing, no creature to tap, and Gamble for Ancient Tomb with key cards in hand. *Assessment:* sound.
9. **BlueFarm · Necropotence.** Cast early at high life (g02 T7, +9), held at life 10 and 4 in g03 ("floor 22/25").
   *Assessment:* sound.
10. **Mystic Remora upkeep** (BlueFarm g04 T3-6, Sisay g02 T2): paid 1-4 ("expected draws worth more"); CCA alone
    declines and loses the engine. *Assessment:* sound up to 4. Paying 4 on turn 6 is at the edge; the cap is
    `scs_remora_max_upkeep`.
11. **Threats graded.** Kinnan + Basalt Monolith went to `remove_now` the turn the pair landed (g01, g02).
    BlueFarm's Oracle + Consultation went to `remove_now` on the stack (g04); Grand Abolisher was flagged as a
    protected win window. Sisay's Cyclonic Rift was recommended at Basalt (+11.4, g02 T6) but **not selected**: CCA's
    priority specialist scored −20, so Sisay cast Teferi. *Assessment:* grading sound. The disagreement stands
    (CCA's sorcery-speed Rift rule); see the backlog.

### Incorrect, now fixed (each fix has a test replaying the real engine request)

12. **g01 · T4 · BlueFarm and g03 · T2 · Kinnan · Pact of Negation (game-losing).** BlueFarm countered Earthcraft
    with Pact holding one land; Kinnan countered Faerie Mastermind with an Elf. SCS held Pact at −15 ("could not pay
    {3}{U}{U} next upkeep"), but CCA's stack specialist scored the counter +31, and both pilots **lost at their next
    upkeep**. *Change:* a self-inflicted loss is −150 in the victory band, except when Pact stops an opposing win
    (we lose either way). Payability now counts moxen, Monoliths, Cradle and the Kinnan bonus. The g02 Kinnan Pact,
    which was paid, stays legal. CCA fixed its own side independently (ce7f274).
    Tests `pact_unpayable_bluefarm`, `pact_unpayable_kinnan`.
13. **g03 · T1-2 · Sisay · Sol Ring.** SCS +10.5 for Sol Ring, but supersession dropped CCA's larger ramp and
    card_adviser scores. Sisay cast Ignoble Hierarch, then Noble Hierarch and Ragavan, and Sol Ring only fourth.
    *Change:* supersession without loss. SCS against an action keeps its veto. SCS silent restores the displaced
    value. SCS clearly for it (≥ `scs_restore_min` 3) counts the larger value once. Lukewarm SCS advice ("Mox Opal
    after the other artifacts") keeps its own sequencing value. Test `sol_ring_over_hierarch`.
14. **g03 · T3-5 · BlueFarm · Force of Will** pitched at Smothering Tithe, Bloom Tender and Marvin (CCA public
    danger 6.4-7.5). SCS alone caused it (SCS off: pass). BlueFarm then fell from 38 life (T4) to 6 (T7) and
    2 (T8). *Change:* a pitched counter needs an imminent/remove_now threat, or importance above tolerance
    + `scs_pitch_bar` (2.5). Tests `fow_not_pitched_at_tithe`, `fow_not_pitched_at_bloom_tender`.
15. **g02 · T1 · BlueFarm · Imperial Seal for Arcane Signet** (+7.65, accepted). A premium tutor and 2 life for a
    plain rock. *Change:* tutor targets value nonland mana by immediate acceleration. Fast mana (Sol Ring, Mana
    Vault, moxen) scores 8; a plain rock or dork 4, below an early draw engine. Mocked test
    `test_premium_tutor_prefers_fast_mana_or_an_engine_to_a_plain_rock`.
16. **Pain lands** fixing one missing colour scored 0 (from the mana agent's tests). They now score 0.5, below
    Command Tower.

Replaying round 1 with the fixed code (`scripts/staple_replay_diff.py runs/scs-round1`) changes 26 recorded
decisions: the two fatal Pacts, the three Force of Will pitches and mana sequencing. Later decisions in those games
are counterfactual, so their outcomes are not claimed.

### Conflicts and conservative or noisy advice (not fixed; in the backlog)

17. **Opposing tax engines penalise our spells** (Mystic Remora 21 disagreements, Orcish Bowmasters 14, Gleaming
    Splendor 17). Examples: RogThras's Snap (−3 vs removal +10), Thrasios activations (−3.2 to −6.4 under an opposing
    Gleaming Splendor or Bowmasters), BlueFarm's Tymna. Small, and loops override them (loop +30), but over several
    turns they suppressed Thrasios draws (RogThras g02 T9-11). *Assessment:* too conservative for mana-sink
    activations. Draw engines that refill their own mana should be exempt.
18. **Reservation counters inflate.** In Sisay g03, 774 "honoured" holds were one Deflecting Swat reservation
    re-applied on every priority pass of a long Sisay activation sequence. In g01, 515 "overridden" were suspensions
    re-counted per decision. Behaviour is harmless (holding Swat cost nothing), but the statistics should count
    reservations, not decisions.
19. **Kinnan + Basalt graded imminent with no outlet on board.** The grading led SCS to Rift Basalt (not selected).
    CCA's own analysis says an engine without an outlet is not a win. *Proposal:* imminent only with a visible
    outlet or a full hand; `useful` otherwise.
20. **floodcaller_birds graded imminent for RogThras** (g01 T3, T6): an engine, not a win. Same fix as 19.

## Pilot feedback (brief section 16)

**BlueFarm (Tymna + Kraum).** *Deck-independent improvements:*
- Necropotence life floors.
- Remora upkeep payments.
- Held Lotus Petal and fetch lands while a tutored card is on top.
- The Oracle + Consultation win in g04 (Oracle first, Consultation in response, line flagged as the turn's win).

*Weaknesses:*
- Two losses came from interaction choices: Pact in g01, and three pitched Forces in g03. Both are fixed.
- Imperial Seal for a Signet: fixed.

*Missing commander-specific intelligence:* Tymna's draw and Kraum's trigger are not valued against opposing
draw-punishers (Bowmasters, Splendor) as engines worth the risk. Belongs to CCA (commander rules).

**Kinnan.** *Deck-independent improvements:* Mox Amber and Springleaf Drum sequencing, exact Chord X, Mox Diamond
holds, Mana Vault untap paid when the burst enables a spell (g04 T7).

*Weaknesses:*
- Lost g03 to its own Pact: fixed.
- Rarely converted mana into a win: no game reached a Kinnan kill.

*Missing commander-specific intelligence:* outlet selection for infinite mana and Kinnan activations as tutoring.
Both are CCA's (`docs/cedh/cards/kinnan.md` covers them); SCS only values Basalt and Grim Monolith with a partner.

**Sisay.** *Deck-independent improvements:* Elvish Spirit Guide kept as mana, Remora upkeep paid, exact Chord X
(Selvala), fetch-land fixing.

*Weaknesses:*
- Turn-one Sol Ring lost to supersession: fixed.
- A Rift on Kinnan's Basalt was overruled by CCA.

*Missing commander-specific intelligence:* Sisay's legend tutoring tiers are CCA's (unchanged). The long Sisay
activation chains made SCS re-apply holds hundreds of times (cost about 0.5 ms each, no effect). A per-turn cache of
SCS verdicts for unchanged states would remove most of that time.

**RogThras (Rograkh + Thrasios).** *Deck-independent improvements:*
- Crop Rotation and Mox Diamond holds.
- Fetch lands held at low life.
- Chord for a missing piece (Oboro Breezecaller) at X = 2.

*Weaknesses:* opposing-engine penalties slowed Thrasios activations (backlog 17).

*Missing commander-specific intelligence:* Thrasios as a mana sink and Rograkh's free-cast sequencing are CCA's.
RogThras won three games by combat, which no SCS change explains.

## Representative timelines

**g04 (BlueFarm wins with Oracle).** BlueFarm opened turn 1 with Scalding Tarn, Sol Ring, Mox Diamond and
Gleaming Splendor, then Mystic Remora on turn 2, paid
Mystic Remora for four upkeeps, and cast Smothering Tithe (+6.5) on turn 6. Kinnan took out RogThras with a 7/7 Wan
Shi Tong on combat. Sisay fell to combat from Kraum, Formidable Speaker and Samut. On BlueFarm's turn 8 Thassa's
Oracle resolved and Demonic Consultation went in response, naming a card not in the library and exiling it.
Kinnan, the last opponent, had no response offered (no priority decision with the pieces on the stack).

**g03 (RogThras wins at turn 25).** Sisay cast Ignoble and Noble Hierarch ahead of Sol Ring (fixed). BlueFarm
pitched Force of Will on three consecutive turns at value spells (fixed) and dropped from 38 to 6 life by turn 7.
Kinnan cast Pact of Negation on turn 2 against Faerie Mastermind and lost at turn 3's upkeep (fixed). Sisay's
Mount Doom pings finished BlueFarm; RogThras won when Sisay, the last opponent, paid her last life to her own Mount Doom.

## Prioritised backlog

1. **Opposing draw-punisher penalties** (backlog 17): exempt activations that pay for themselves or are part of a
   line, and cap the per-turn penalty. Highest decision volume.
2. **Combination grading needs an outlet** (19, 20): Kinnan + Basalt and Floodcaller + Birds should be imminent
   only with a visible outlet or enough cards in hand.
3. **Reservation statistics per reservation, not per decision** (18), and a per-turn verdict cache for repeated
   identical priority passes (Sisay loops).
4. **Rift timing disagreement with CCA** (11): agree with the lead whether an imminent-combo answer may break CCA's
   end-step-only Rift rule.
5. **A second diagnostic round** with the fixes (the replay shows what changes, not how games end). Run only with
   the lead's slot agreement, and from the merged commit.
6. **More engine-prompt tests.** Pick further real requests (Breach loops, Gifts piles, Necropotence exile prompts)
   from future full recordings with `scripts/staple_engine_fixtures.py`.
7. **Remora cumulative cap** tuned against game length (`scs_remora_max_upkeep`).
8. **Unmodelled prompts** reported by the agents: Intuition and Gifts opponent-pile choice, Nature's Rhythm's
   Harmonize, cards that Citadel offers from the top of the library.
