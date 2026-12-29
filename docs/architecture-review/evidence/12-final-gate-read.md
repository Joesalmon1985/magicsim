# The final gate a998cb72 -> 07cc8fd4, read by the judge

225 decisions changed. 143 were changed the same way by a single branch or are among the judge's 60; 82 only by the combination. Read: all 82, and 25 of the 143 (`random.Random(225).sample`, sorted ids). Boards, plans with their values, and steps of both versions were compared; no game was played on. For the 26 questions about an alternative cost only the question and the two answers were compared, not the whole board.

| | better | equal | worse |
|---|---|---|---|
| only the combination (82) | 62 | 11 | 9 |
| drawn from the others (25) | 14 | 10 | 1 |

The authors' readings hold: 24 of the 25 are at least as good as before, and the other was wrong before too. No proved win and no survival is lost. Nothing here has to wait for round A.

**Better, mostly:** the price that the plan meant is chosen (26 times "alternative cost"); Beseech the Mirror with its price finds Necropotence and casts it; a tutor finds the missing half (Reanimate beside Entomb, Demonic Consultation beside Thassa's Oracle); Kinnan finds Basalt Monolith; no copy of a mana source for a turn that has no use for the mana.

**Worse, one cause (9, all of one game, r24:gf-seen-17 seat 0):** *Mirage Mirror is never cast any more.* A copy for one turn is rightly not counted as lasting now. But that was the only reason to cast it: in play it is worth as much as in hand (`board_card` = `hand_card` = 1), so casting it gains 0, the same as waiting. In 572 decisions of round 24 in which it could be cast, the old version cast it 16 times, the new one never. Even with four floating mana and nothing else to do it stays in hand. What to repair is general: a permanent that stays, cast with mana that is lost otherwise, is worth more than the same card in hand. Two cases, one held back.

**Worse, from before (1):** Gamble looks for a card while Lion's Eye Diamond and Brain Freeze are here. Old: Ad Nauseam; new: Demonic Tutor; right: Underworld Breach, which wins this turn if it is not discarded. When a search is answered without a plan of ours behind it, a win this turn that chance may spoil does not count enough. One case.

**A matter of strategy, not counted as worse:** r24:ia-fresh-08 seat 0 rows 126 and 127: Tymna first, instead of a win at once that Gamble's discard spoils in a quarter to a third of the cases, and that an answer of three opponents may stop (risk 0.77). The hope for the next turn went from 0.09 to 0.35, and that decided. Left to the owner's ruling on boldness.

**Mystic Remora's price** was looked at apart, since four answers went from "pay" to "do not pay": over round 24 the new version pays {1} 33 times of 44, and refuses where the mana buys a stronger turn. It holds.

**Five new proved wins** were checked by hand, mana and cards in the graveyard counted; all are real. They are in `tests/laws/wins.jsonl`.
