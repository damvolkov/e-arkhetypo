"""infra/ports: the shapes the floor's own mechanisms take — met by shape, never by inheritance."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SealablePort(Protocol):
    """What a root answers to the branches it holds: whether it is sealed. Open while the lifespans mount."""

    @property
    def sealed(self) -> bool:
        """Whether the root is closed to writes."""
        ...
