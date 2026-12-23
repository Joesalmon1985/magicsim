"""Old name of the interaction rules, kept for the scripts that read it. The facts are csi/cardfacts.py's, the reading of the stack
csi/stackread.py's and csi/interact/'s. No winning or developing module may import this (it brings csi/interact in)."""

from .cardfacts import COUNTERS, can_counter, combo_lines                                           # noqa: F401
from .interact.answers import answer_options                                                         # noqa: F401
from .interact.threats import completes_combo, opposing_combo_on_stack                               # noqa: F401
from .stackread import names_target                                                                  # noqa: F401
