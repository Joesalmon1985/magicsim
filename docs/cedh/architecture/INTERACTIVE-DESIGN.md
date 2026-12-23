# Interactive play: design

Status: being built. The owner's brief of 23 Dec 2026 (`docs/briefs/mixed-rounds-v6.md`) starts interactive training
alongside goldfish training, without waiting for a goldfish round with nothing faster.

The owner's rule (22 Dec 2026): keep the interaction logic almost siloed from the winning and developing logic, with a
master controller that balances which aspect is in charge at any point.

## Today

Interaction is not separate. The reference advisers score counters and removal in the same pool as development, and
`csi/arbiter.py` settles it by level. `csi/interaction.py` is imported by `goldfish.py`, `player.py`, `specialist.py`,
`strategy.py` and `turnplan.py`. Goldfish mode loads fewer components, then vetoes what still gets through
(`goldfish.py`).

## Target

| Part | Answers | Must not |
|---|---|---|
| Winning | Is there a win now or next turn, by which steps, how sure | know about opponents' plans |
| Developing | The fastest line to a win, and what each delay costs in turns | hold cards back for interaction |
| Interacting | What threatens us or is about to win, what can answer it, at what cost | choose our own line |
| Controller | Which proposal acts at this decision, and why | invent moves of its own |

* Winning and Developing are the goldfish pilot as it stands. They propose exactly what they propose today.
* Interacting is a new package, `csi/interact/`. It reads the public board, the stack and our own hand. It never reads
  hidden information.
* Each part returns a proposal: the action, its purpose, the turns gained or lost, the cards and mana used, confidence.
* The controller logs every proposal and its reason for choosing, so that a review can tell a wrong proposal from a
  wrong choice.

## Questions the controller settles

1. An opponent's win is on the stack or one step away: answer it, unless we win first or another seat must act first.
2. We can win now: go, or wait for protection, by the chance of being stopped against the turns that waiting costs.
3. Neither: develop. Hold mana or a card for interaction only when the threat is worth more than the measured delay.
4. Our win attempt meets an answer: protect it, or stop and keep the pieces.

## Checks

* **Import test:** the winning and developing modules never import `csi/interact/`.
* **Goldfish unchanged:** with Interacting off, every recorded decision in the replay set is identical.
* **Speed:** the goldfish deals are replayed after every interactive change; none may win later.
* **Interactive reviews** look at the losing seats only: could they have stopped the win, protected their own attempt,
  or waited for a better moment.

## Order of work

1. Put the controller in front of the existing arbiter with Interacting off, and prove that no decision changes.
2. Move the CSI interaction code behind the new package, and turn off the frozen advisers' interaction in interactive
   mode by configuration. Their files stay as they are.
3. Threat reading: who can win, and when, from public information.
4. Counters on the stack, then protecting our own win, then holding back.
5. Interactive rounds, reviewed by losing seat.
