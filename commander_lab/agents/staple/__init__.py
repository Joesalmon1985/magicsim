"""SCS-001, the Staple Card Specialist: reusable, card-specific strategic advisers for any Commander agent.

Docs: docs/staple/README.md. Enable with ``scs_enabled = 1`` in an agent config's [params].
"""

from .registry import VERSION, build_registry, coverage
from .specialist import StapleCardSpecialist, install

__all__ = ["VERSION", "StapleCardSpecialist", "build_registry", "coverage", "install"]
