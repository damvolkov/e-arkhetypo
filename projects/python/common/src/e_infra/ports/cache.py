"""ports/cache: values of one type kept by key — a cache may forget, so a miss is never an error."""

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from e_infra.ports.provider import Provider

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@runtime_checkable
class CachePort[T](Provider, Protocol):
    """`get` a value or None (absent or expired), `many` the values of the keys found, `put` one, `put_many` several.
    A value is never trusted past its time to live."""

    ##### PUBLIC #####

    async def get(self, key: str) -> T | None:
        """The value held under a key, or None when absent."""

    async def many(self, keys: Sequence[str]) -> dict[str, T]:
        """The values held for the keys that are present, by key."""

    async def put(self, key: str, value: T) -> None:
        """Holds a value under a key, replacing any earlier one."""

    async def put_many(self, items: Mapping[str, T]) -> None:
        """Holds every item of the mapping under its key."""
