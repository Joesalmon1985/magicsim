# Old pilot against new pilot: Blue Farm, RogSi, Hashaton

**Since this was measured, repaired:** gap 1 of the list at the end, for the end step before our turn. The table shows the state before.

Measured on the branch as it was around 13:00 on 30 Dec 2026 (files may have changed since). Every verdict comes from a
made position asked of the new model and planner: `probe_b.py` beside this file (all parts, about 80 seconds).
It asks the planner only; nothing was played on XMage.

Verdicts: **KNOWN** the planner finds it or the model lists and resolves it. **PARTLY** some of it. **GAP** it does not,
with a position checked. **NOT SURE** the probe cannot settle it.

Short names: `csi/` = `commander_lab/agents/csi/`. B-, S-, H- ids are rules in `data/combos/<deck>.json`.

## Blue Farm

| Capability | Category | Cards | Old source | Probe result | Verdict |
|---|---|---|---|---|---|
| Oracle and an empty library | win | Oracle, Consultation, Pact | B-W1 to W3 | certain, all three | KNOWN |
| Oracle on a small library; one Freeze on a small library | win | Oracle, Brain Freeze | B-W4, W9 | certain (W9 with a storm spell first) | KNOWN |
| Breach, Diamond, Freeze (hand or graveyard) | win | | B-W5; csi/bf_model.py:229 | certain | KNOWN |
| Breach, Freeze, Petal, no Diamond in hand | win | | B-W7 | certain (found the Diamond with Gamble) | KNOWN |
| Station loop with Petal, Diamond, Opal, Chrome Mox | win | Grinding Station | B-W6; csi/bf_station.py:78 | certain | KNOWN |
| Station loop with Sol Ring or Mana Vault | win | | B-W6 | no win, 3 positions | GAP |
| Station loop near misses (Mox Diamond, Signet); Oracle exiled | win | | near misses BN-1, 3, 4 | no win claimed | KNOWN |
| Reclamation on Oracle, from hand | recursion | Sevinne's Reclamation | B-R1 | certain | KNOWN |
| Reclamation flashed back from the graveyard | recursion | | csi/knowledge.py:162 | the play is listed and works; no plan uses it, 2 positions | GAP |
| Second Oracle by copy, hand or flashback | win | Flash Photography | csi/knowledge.py:159 | certain | KNOWN |
| Wheel with Bowmasters on a low table | win | Wheel, Bowmasters, Delney | B-F8 | chance 0.25 at 1, 3 and 7 life, the same without Bowmasters | GAP |
| Demonic Tutor, Intent, bargained Beseech, Pact as tutor | tutor | | B-T1 to T3, T5 | certain | KNOWN |
| Gamble, straight or under Breach | tutor | Gamble | B-T4 | 0.5 where one of two needed cards can be thrown; certain under Breach | KNOWN |
| Consultation as a tutor | tutor | | B-T6 | chance 0.93 | KNOWN |
| Top tutor, no draw: set up next turn | sequencing | Vampiric, Seal, Enlightened | near miss BN-6 | no false win; "next turn" plan | KNOWN |
| Intuition or Gifts piles under Breach | tutor | | B-T7; csi/bf_model.py:35, :90 | listed; no win, 4 positions (empty hand, Diamond held, Freeze held, Gifts) | GAP |
| Opponents' graveyards cast | recursion | Mnemonic Betrayal | csi/knowledge.py:161 | plan stops: effect not modelled | GAP |
| Rituals, Petal, moxen, Treasures, pain lands, fetches | mana | | csi/knowledge.py:100 | win found through each tried | KNOWN |
| Rain of Filth: tap a land, then sacrifice it | mana | Rain of Filth | csi/knowledge.py:114 | listed; no Ad Nauseam cast listed afterwards, 2 positions | GAP |
| Diamond cracked in answer to our own spell | sequencing | Lion's Eye Diamond | csi/bf_go.py:31 | tutor line found; listed under Ad Nauseam | KNOWN |
| Ad Nauseam, Necropotence, One Ring as draw | abilities | | csi/bf_dig.py | offered or resolves | KNOWN |
| Ad Nauseam played out to its win | win | | csi/bf_dig.py:85 | a flat 0.85 chance; the win after the draw is not played out | NOT SURE |
| Ranger-Captain sacrifice, Mayhem Devil fetch, Otawara channel | abilities | | csi/card_use.py | listed and resolve | KNOWN |
| Counters on an opponent's spell | interaction | FoW, FoN, Guardianship, Pact, Swan Song, Flusterstorm, Offer, Misstep, REB, Trap | csi/interact/answers.py:50 | all offered; Pact only when the upkeep can pay | KNOWN |
| Redirects | interaction | Swat, Redirect Lightning | csi/interact/redirects.py | offered | KNOWN |
| Counter a counter on our win | protection | | csi/interact/protect.py | offered | KNOWN |
| Silence, Abolisher and the like before going for the win | protection | Silence, Grand Abolisher, Voice, Ranger-Captain | csi/interact/protect.py, csi/bf_shields.py | opponents hold 4 cards: only the bare win is offered, 4 cards tried | GAP |
| Silence on an opponent's draw spell in their turn | interaction | Silence | csi/hush_one.py:16 | offered | KNOWN |
| Bowmasters in answer to their draw (Wheel) | interaction | Orcish Bowmasters | csi/knowledge.py:201 | no play | GAP |
| Opposition Agent in answer to their search | interaction | | csi/knowledge.py:200 | no play | GAP |
| Removal of a lock piece | interaction | Chain, Flood Maw, Snapback | csi/interact/aim.py | listed, resolve | KNOWN |
| Final Fortune in our turn, for a win next turn | sequencing | Final Fortune | csi/knowledge.py:158 | "another turn" offered, 3 positions; not offered with no win (2) | KNOWN |
| Final Fortune at an opponent's end step | sequencing | | csi/specialist.py:2989 | hold only | GAP |
| A win in another player's turn (end step, empty stack) | sequencing | Borne Upon a Wind, instants | csi/specialist.py:2957 | hold only | GAP |
| Draw engines that pay from opponents' play | mana, draw | Rhystic, Remora, Tithe, Lotho | csi/knowledge.py:115 | passive; not probed | NOT SURE |

## RogSi

The wins, tutors, counters and redirects shared with Blue Farm were asked again with this deck where marked.

| Capability | Category | Cards | Old source | Probe result | Verdict |
|---|---|---|---|---|---|
| Oracle lines, small library, one Freeze (asked again) | win | | S-W1 to W4, W9 | certain | KNOWN |
| Breach, Diamond, Freeze; Petal start (asked again) | win | | S-W5, W7 | certain | KNOWN |
| Freeze the opponents when Oracle is gone | win | Breach, Diamond, Freeze | S-W8 | "Freeze -> opponent" is listed; no plan, 2 positions (libraries 90 and 12) | GAP |
| Flashback on Consultation | recursion | Flashback | S-R1; csi/turbo.py:57 | certain | KNOWN |
| Will of the Jeskai | recursion | | csi/turbo.py:58 | certain with mana enough | KNOWN |
| Mystical or Seal, then Probe | tutor | Gitaxian Probe | S-R2 | certain | KNOWN |
| Wishclaw, Counsel with delirium, Intent on Rograkh | tutor | | S-T7, T8; csi/turbo.py | certain; no delirium, no win | KNOWN |
| Cabal threshold, Rite, Birgi, Culling and Plunge on Rograkh | mana | | csi/turbo.py:9 | pools right | KNOWN |
| Drum, Amber, Phyrexian Tower, Strike It Rich, Simian, Jeska | mana | | csi/turbo.py:44 | used in a win or draw plan | KNOWN |
| Snap untaps two lands, Dramatic Reversal | mana | | csi/turbo.py:50 | listed, untap as written (no win built on them tried) | KNOWN |
| Paradise Mantle: equip to make the colour | mana | | csi/turbo.py:46 | equipped already: certain. Unequipped: no plan, although equipping with the Mountain wins | GAP |
| Rain of Filth | mana | | csi/knowledge.py:114 | as in Blue Farm | GAP (counted there) |
| Wheels, One Ring, Ad Nauseam offered as draw | abilities | Timetwister, Windfall, Wheel | csi/turbo.py:76 | all offered | KNOWN |
| Deadly counters and redirects | interaction | Daze, Commandeer, Misdirection, Pyroblast, Swat | csi/interact/answers.py | offered | KNOWN |
| Flare of Duplication on a spell | interaction | | csi/cardfacts.py:85 | not probed | NOT SURE |
| Defense Grid, Hexing Squelcher before the win | protection | | csi/interact/protect.py | Grid: bare win only. Squelcher: not probed | GAP (counted in Blue Farm) |

## Hashaton

| Capability | Category | Cards | Old source | Probe result | Verdict |
|---|---|---|---|---|---|
| Dack discarded by Diamond, Cookbook, Careful Study | win | | H-D1 to D4 | certain; Study 0.94 | KNOWN |
| Dack dropped at our hand-size discard | win | | H-D5; csi/win_enters.py:914 | no plan, 8 and 9 cards | GAP |
| Dack raised: Reanimate, Entomb, Shallow Grave | recursion | | H-R1 to R4 | certain | KNOWN |
| Dack cast | win | | H-C1 | certain | KNOWN |
| Oracle lines, Cookbook tokens of Oracle, Leveler, Dack | win | | H-O1 to O3, L1, L2 | certain | KNOWN |
| Demonic, Grim, Wishclaw, Tezzeret, Tolaria West find the outlet | tutor, abilities | | H-T1 to T3 | certain | KNOWN |
| Intuition for the three outlets | tutor | Intuition | H-I1; csi/enters_exec.py:343 | picks Study, Demonic, Enlightened; no win, 2 positions | GAP |
| Intuition with Reanimate and Diamond | tutor | | H-I2 | no win, 2 positions | GAP |
| Twincast on Demonic Tutor | tutor | Twincast | H-W1; csi/win_enters.py:442 | no win, 2 positions (two real tutors do win) | GAP |
| Praetor's Grasp takes an opponent's Diamond | tutor | | H-G1; csi/enters_exec.py:124 | effect not modelled: plan stops | GAP |
| Tainted Pact digs for the Diamond, Dack in hand | tutor | | H-P1; csi/hashaton_dev.py:23 | search listed; no plan. The dig removes Leveler and Oracle from what the model believes is left; true odds about a third, and old asks 0.7 | NOT SURE |
| Top tutor plus Brainstorm | sequencing | Brainstorm | csi/hashaton_dev.py:380 | Brainstorm stops every plan ("which card is put down"), 2 positions | GAP |
| Urza's Saga, chapter III next turn | mana, tutor | | csi/hashaton_dev.py:682 | our next turn keeps 2 lore counters: no free Diamond foreseen | GAP |
| Kill at an opponent's end step (Cookbook, Diamond, Shallow Grave) | sequencing | | H-D1, D2, R3; proved on XMage by the old pilot | hold only, 3 positions | GAP (counted in Blue Farm) |
| Near misses: no outlet, Leveler exiled | win | | HN-1 | no win claimed | KNOWN |
| Counters, Spell Snare, Strix, Trickbind | interaction | | csi/interact/answers.py | offered | KNOWN |
| Silence, Orim's Chant on their draw spell | interaction | | csi/hush_one.py:16 | offered | KNOWN |
| Angel's Grace against a win on the stack or a killing attack | interaction | Angel's Grace | csi/interact/brink.py:67 | listed, never offered against a win; the card lacks "opponents can't win". Attack case not probed | GAP |
| Extirpate on their graveyard fuel | interaction | Extirpate | csi/interact/graves.py:27 | no play against Brain Freeze from their graveyard | GAP |
| Removal of a lock piece | interaction | Swords, Snuff Out, Rollick, Deluge | csi/interact/aim.py | listed, resolve | KNOWN |
| Silence or Abolisher before our kill | protection | | csi/interact/protect.py | as in Blue Farm | GAP (counted there) |

## The biggest gaps

Ranked by how often the old pilot would meet each. The order is judgement, not a count from games.

1. **Nothing is done in another player's turn unless something is on the stack.** `tactics/planner.py`, `plans`: an
   empty stack outside our main phase returns "wait". Position: their end step; Hashaton and The Underworld Cookbook on
   the field, three lands, Dack in hand. Also Entomb + Shallow Grave; Borne + Oracle + Consultation; Final Fortune.
2. **No shield before our own win.** Position: six or more lands; Oracle, Consultation, Silence (or Grand Abolisher) in
   hand; opponents hold 4 cards. Only the bare win is offered.
3. **Intuition and Gifts.** Blue Farm: Breach on the field, a filled graveyard, six lands, Intuition. Hashaton: Hashaton
   on the field, Intuition and Dack in hand, mana enough, no way to cast Dack.
4. **Bowmasters is not counted or used.** Wheel in hand, Bowmasters out, opponents at 1: chance 0.25. Their Wheel on the
   stack, Bowmasters in hand: no play.
5. **Rain of Filth.** Ad Nauseam + Rain of Filth, four lands: no Ad Nauseam cast after Rain.
6. **Station loop with Sol Ring or Mana Vault.** Breach, Station and Sol Ring out, eight lands, filled graveyard.
7. **Brainstorm ends the plan.** Vampiric Tutor, Brainstorm, Dack, Hashaton on the field, no white for Dack.
8. **Freeze the opponents** with the Oracle exiled: Breach, Diamond, Freeze, five lands.
9. **Reclamation from the graveyard**: Oracle and Reclamation there, Consultation or Pact in hand, nine mana.
10. **Paradise Mantle**: Island, Swamp, Mountain, Mantle, Rograkh; Oracle and Consultation in hand.
11. **Twincast** + Demonic Tutor; Underground Sea, Watery Grave, Morphic Pool, Ancient Tomb, Hashaton.
12. **Hand-size discard of Dack**: eight cards, Hashaton, three lands.
13. **Urza's Saga** chapter III is missing from the next turn.
14. **Cards not modelled**: Praetor's Grasp, Mnemonic Betrayal.
15. Smaller interaction: Opposition Agent, Extirpate, Angel's Grace.

## Note on Final Fortune

It was handed to this work as a known gap. Measured, the planner now offers it in our main phase ("another turn"), with
and without a real win behind it as it should. What is left is using it in another player's turn (gap 1). Carrying it
out in a game was not tested.
