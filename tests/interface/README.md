# Interface tests

Scripted conversations with the bridge and the XMage server. No pilot takes part: every answer stands in the case, and the
server's own event log is the judge. A prompt that the case does not expect is a failure.

    python scripts/interface_test.py                          # all cases, one engine, about four minutes
    python scripts/interface_test.py --only 03,14             # some
    python scripts/interface_test.py --classes <folder>       # with the patched classes in that folder

It starts one engine (ports from 48000) and stops only that one; it does not start while a person plays or a race runs.
`results.json` and each case's `conversation.jsonl` go to the folder given by `--out`.

## A case (`cases/NN-name.toml`)

- `[position.SeatA]`: what lies where (engine patch 0011). `{Name}` in an answer stands for the id of that card, `{Name#2}` for the second.
- `[[step]]`: `expect` (the kind of prompt), `message` (words it must hold), `answer` (parameters of `choose_action`), `seat`, `when`
  (pass until that step, stack or turn), `offers` (words among the choices), `reply` (what the bridge must say), `repeat`.
- `loop = [first, last, times]`: those steps so many times.
- `[[check]]` after the last step: `tapped`, `untapped`, `stack`, `pool`, `life`, `zone` with `has` / `lacks` / `count`, `log`, `not_log`,
  `asked`, `not_asked`, `receipts`, `never`.

Results before and after the repairs: `docs/architecture-review/evidence/7-interface-tests.md`.
