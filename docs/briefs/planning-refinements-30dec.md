# Refinements of 30 December 2026 (afternoon), beside planning-engine-v12b.md

Continue the existing work; do not restart it or widen it.

1. **Plan repair and execution.** Tell apart discrepancies that invalidate a plan, that need a local repair, favourable changes that open more, and irrelevant ones. Keep the valid rest of the sequence where possible. Safeguards against choosing the same plan again and again without progress. State validation is not to be suppressed.
2. **Recover the old pilots' knowledge systematically.** Compare old and new pilots' tactical capabilities over all six decks in a coverage matrix: winning combinations, mana generation, tutors, recursion, activated abilities, protection, interaction, sequencing. Transfer into shared algorithms or declarative data, with positive and negative regression tests.
3. **Preparation apart from execution.** Finish the winning-turn handovers, then hand over one and two turns before. Can the new pilots recognise a win, execute it, prepare the position for it, and see that preparing is worth more than other development? This shows where deeper planning adds value.
4. **Independent verification.** A held-out position used for diagnosis or repair is development data from then on; fresh held-out positions before the final evaluation. Better recognition or valuation is not better play: show changed decisions and execution in XMage. Review the state-projection measure: an empty stack is no proof that opponents did not intervene.
5. **Direction without overengineering.** Demonstrated interface and tactical failures first. The shared parts must be able to carry branching TN to TN+2 planning and persistent, repairable plans later. Strategic preferences stay separately configurable for training.

Work on autonomously against the existing gates; measurable competence before completeness; commit and push verified improvements regularly.
