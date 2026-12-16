"""CSI-001, card-centric strategic intelligence for Blue Farm (docs/briefs/csi-001-card-centric-intelligence.md).

Architecture: docs/cedh/bluefarm/csi/README.md. Enable with ``csi_enabled = 1`` in an agent config's [params].
"""

from .player import VERSION, CsiPlayer

__all__ = ["VERSION", "CsiPlayer"]
