# Decks: Hashaton and Sisay

Files: `commander_lab/pilot/decks/hashaton.py`, `sisay.py`; tests `tests/pilot/test_deck_hashaton.py`, `test_deck_sisay.py`.

Sources of the lines: `data/csi/six-lines.toml`, `data/cedh/lines.toml`, `docs/cedh/combination-catalogue.md`, the training notes of both decks, and the
won seats of round 24 (13 of Hashaton, 27 of Sisay). Every card named here is in the deck's list; the engine's own words for the main pieces
were read from the records of round 24.

"Proved" means: the planner finds the plan from a made position; each step is legal in the model; the desk's own payer (`desk.carry_out`, not the pilot's)
carries out each payment; the model ends in `won`. It does **not** mean played in XMage. Only the line marked "desk" was also played prompt by
prompt with the whole pilot, because the desk has no prompts yet for Reanimate's target, "may pay", a discard as a cost, or a blink.

## Hashaton

Dack enters and reveals creatures until there are as many as opponents. The list has three besides him: Grand Abolisher, Leveler, Thassa's Oracle. Leveler exiles
the library, the Oracle looks at nothing: won. With Leveler or the Oracle elsewhere the line changes, and the planner sees it.

| Way to win | Mana, besides what is there | Status |
|---|---|---|
| Lion's Eye Diamond discards Dack, token for {2}{U} from the Diamond | 0 | proved; recorded |
| the same with Hashaton still in the command zone | {W}{B} | proved |
| The Underworld Cookbook discards Dack | {2}{U}, +{1} if the Cookbook is in hand | proved |
| Oracle in hand: Dack by an outlet brings Leveler, then the Oracle is cast | {2}{U} + {U}{U} | proved |
| Leveler discarded, token exiles the library, Oracle cast | {2}{U} + {U}{U} | proved |
| Entomb for Dack, Reanimate | {B} + {B}, more than 6 life | proved; recorded |
| Dack in the graveyard, Reanimate | {B}, more than 6 life | proved; recorded |
| Dack cast | {4}{W}{W} | proved |
| Demonic Consultation, Oracle | {B} + {U}{U} | proved; recorded; a tutor for the Consultation also at the desk |
| a tutor for the outlet: Demonic Tutor, Grim Tutor, Wishclaw Talisman, Tolaria West, Tezzeret | tutor + line | proved; Talisman recorded |
| Entomb or graveyard, Shallow Grave | {1}{B} | proved; recorded |
| Tainted Pact, Oracle | {1}{B} + {U}{U} | proved |
| Leveler cast, Oracle | {5} + {U}{U} | proved |
| Demonic Tutor for the Consultation from Ancient Tomb and four lands | {1}{B} + {B} + {U}{U} | proved |
| Cookbook, with two or more cards in hand that are worth less than Dack | {2}{U} | proved |
| Careful Study discards Dack | {U} + {2}{U} | **no**: wish 8 |
| Discard to hand size at the end of our turn, or an outlet in another player's turn | {2}{U} | **no**: wish 7 |
| Twincast on our own tutor | | **no**: wish 7 |
| Intuition for three ways to go on | | **no**: wish 9 |
| Praetor's Grasp, a tutor to the top, Urza's Saga, Necropotence | | later turns: valued, not proved |

Near misses, none of which is taken for a win: no blue for the token; one mana short of the token, of Hashaton, of Dack, of the Oracle; {U}{U} not there; no outlet;
Leveler or the Oracle in exile; Null Rod; Rule of Law; Opposition Agent; Reanimate at 6 life.

## Sisay

She searches for a legend whose mana value is below her power: 2, and 1 for each colour among our other legends.

| Way to win | Engine put together | Loop turns in the model | Win proved |
|---|---|---|---|
| Emiel blinks Derevi, who untaps Gaea's Cradle | yes | yes | yes; at the desk |
| the same with Bloom Tender | yes; recorded | yes | yes; at the desk |
| the same with Selvala | yes | yes | yes |
| Emiel blinks Selvala or Bloom Tender, haste from Samut, Tyvar or Shang-Chi | yes; recorded | yes | yes; at the desk |
| Ioreth and Marvin untap each other and Relic of Legends or Selvala | yes; recorded | yes | yes, both; at the desk |
| end of all of these: Mount Doom, untapped by Derevi or Ioreth, once for each life | Doom is found by her search | yes | yes |
| Derevi, Emiel, Mana Vault | endless blinks without mana (catalogue): no recipe | | |
| Agatha's Soul Cauldron lends the abilities of Emiel or Ioreth from a graveyard | no recipe: a piece in a graveyard or exile cannot be named (wish 10) | not tested | **no** |

"At the desk" here means `tests/pilot/test_table.py`: every prompt of the line in the words of recorded games (target, order of triggers, "Untap that
permanent?", "Pay {G/W}?", distribution of mana), 1000 to 3300 prompts, one plan from the first to the last. In XMage one set-up position and one full game were played and won.
A win that is broken off after any of its first steps is found again (`test_a_win_begun_is_still_a_win`).
The recipes are therefore engines only; the pilot brings the pieces together and does not know that it has won.

Near misses, no engine: her power too low for Emiel, no red, one mana short, Cursed Totem, Opposition Agent, Emiel in exile.

## Measured on the recorded prompts of round 24

Ten seats for each deck, the first five won and the first five lost. The pilot answers the recorded prompt; the game then goes on as the old pilot played it.

| | Hashaton | Sisay |
|---|---|---|
| prompts | 1437 | 6361 |
| time per decision: mean, median | 2.7 ms, 1.3 ms | 46 ms, 1.3 ms |
| 90%, 99%, longest | 2.0, 31, 307 ms | 201, 572, 2315 ms |
| answers that are not legal | 0 | 0 |
| errors | 0 | 0 |
| unplanned prompts | 136 (9.5%) | 1457 (22.9%) |

Unplanned is an upper bound: most belong to plays of the old pilot that the new one had not begun (88 are one Tainted Pact; for Sisay 820 targets and 435
"may" are nearly all its Mount Doom loop). A true figure needs games of the new pilot.

**Hashaton: a proven win no later than the old pilot's winning turn in 12 of 13 won games**, a turn or more earlier in three (`ia-fresh-13` 2 for 3, `ia-fresh-20` 4 for 6, `ia-fresh-24` 2 for 3).
Missed: `ia-seen-06`, Entomb and Shallow Grave (wish 5). In 4 of the 51 lost seats the pilot shows a win on turn 3 that was not
played (`ia-fresh-02` row 70 Reanimate, `ia-fresh-15` row 59 Talisman for the Consultation, `ia-fresh-17` row 96 the Diamond, `ia-seen-11` row 59 Grim Tutor for the Diamond);
each payment was carried out by the desk's payer. The opponents' answers are not part of a proof.

**Sisay: a proven win in 25 of the 27 won games, none later than the old pilot's turn.** The positions are the recorded ones, so this is what the planner sees and not yet games
played. In 23 of them the proof is a loop of her own with its finish, 293 to 2500 steps; in `ia-fresh-22` and `ia-seen-07` only the last play or attack of the game. None in `gf-fresh-20`
and `ia-fresh-21` (wish 7). Before the loops it was 0 of 27, and only the engine could be measured: a plan that puts all pieces of one recipe into play this turn is there no later than
the old pilot's winning turn in 25 of 27, a turn or more earlier in three (`ia-fresh-18` 4 for 7, `ia-seen-07` 5 for 6, `ia-seen-09` 5 for 7). Not in `gf-fresh-20` and `ia-fresh-21`: there
the old pilot attacked first, Derevi's trigger on damage untapped lands or Cradle, and the pieces were fetched during combat; the planner thinks in our main phases only (wish 7).
