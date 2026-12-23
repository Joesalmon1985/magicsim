# Could anyone have won sooner? Brief for reviewers of a goldfish round's unseen deals

Work in C:\Users\joesa\Documents\Cursor\CommanderAILab-mig. READ ONLY: no code changes, no commits, no engine, no games, no process
started or stopped, no file deleted. Write only your own verdict file and scratch files in your own new subfolder of
C:\Users\joesa\AppData\Local\Temp\claude\s\972078769291\scratchpad\ . Python: .venv/Scripts/python, one process at a time.

Goldfish = nobody tries to stop anybody. For EACH of the four seats of each of your games answer: could this seat have won on an
earlier table turn than the turn the game really ended on? That includes the winner itself.

Per seat, from the opening hand on (`scripts/rec_view.py <game folder> <seat name> --turn A-B [--full]`; decision rows in
`runs/<round>-<cell>/20*/decisions/seat<N>.jsonl`, one json per row with observation, legal choices, decision, rationale):
1. Mulligans (paused by the owner, 22 Dec 2026: skip this item, and judge each seat from the hand it kept): each hand kept or thrown back, the pilot's stated reason, and whether the other choice looks clearly faster.
2. Every own turn: land choice, mana order, unspent mana, cards left uncast, tutor target, what was fetched, dug or milled, attacks,
   card draw left unused. Build the fastest line you can from the seat's visible cards, backwards from the win: what was the first turn a
   win could be on, with which exact sequence?
3. Instant-speed and other players' turns count too.
4. Known hints, not verdicts: `runs/<round>/audit/win_audit_SPOILERS.md` (it can be wrong both ways); the pilots' own searches in
   `commander_lab/agents/csi/` (win_search, kinnan_dev, sisay_dev, rog_setup, bf_*) can be run offline on a recorded row.
Decklists: `decks/benchmark/cedh-pod-v1/`. Never assume a card that is not in the list. Card texts: use the repo's card data, not memory.
Lines: docs/cedh/combination-catalogue.md, data/cedh/lines.toml.

5. Where certain wins hid before (round 11, none seen by the audit): a tutor that finds a tutor; chains over two turns; lines of ten
   moves and more; mana makers and untappers the search does not know; clones and stolen creatures, on either side of the table; a
   payment that spends the colour a later card needs; what cleanup throws away; what a mulligan puts on the bottom.
6. Use the committed code of the round's build for every search (its snapshot checkout), not a tree somebody is editing.
7. Run the pilots' own win search offline on every seat's last turn or two before the game ended, with its quick gate open as well as
   shut (`may_win`, `near`). In round 12 three of four certain misses were wins the search finds once the gate lets it look.
8. An odd play is a finding, even when it cost no certain win: a copy card on a poor target, a card cast with nothing to do, mana
   thrown away. Compare it with the better play over the same shuffled libraries and give the odds. Round 12 fresh-09: a reviewer
   noted Metamorph copying Rograkh and dropped it; over 707 paired deals Sol Ring won by turn 4 in 110, the play made in 27.

Check every faster line step by step before you claim it: every cost by named source and colour, summoning sickness, tapped state,
land drop, timing, legend rule, life, One Ring protection, symmetrical effects. Then sort it:
- MISTAKE: with only what the seat could see (known cards, odds for unknown ones) the faster play was right. Give the rows, the exact
  sequence and mana, the winning turn, whether it is certain or its odds, and the general capability that is missing (no deal, seed or turn).
- HINDSIGHT: faster only because of cards nobody could know about.
- NONE: nothing faster; say in a line why (what was missing until when).
Do not invent mistakes and do not wave a doubt through: write "unsure" with what would settle it.

Verdict file: runs/<round>/verdicts/<cell>.md, one section per seat. Final message, at most 350 words: per game the winner and turn, then
every MISTAKE and unsure item (seat, row, sequence, by how many turns), then counts. Say what you checked by hand and what by a search.
