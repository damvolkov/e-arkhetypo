"""providers/adapters/cache/theine: a cache in this process's memory — theine (Rust core, W-TinyLFU, per-key TTL).

Bounded by count: past `size` entries the least likely to be read again is evicted. Values are kept as they are, never
serialized: the fast layer in front of a durable one, and the whole cache when no durable one answers."""

from typing import TYPE_CHECKING, ClassVar, Self

from theine import Cache

from e_infra.infra.errors import CacheError, ProviderError
from e_infra.infra.logger import logger
from e_infra.ports.provider import Isolation, Locality, Opened, ProviderSpec, Workload

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import timedelta


##### ADAPTER #####
class TheineAdapter[T]:
    """Values of type T in memory, at most `size`, each kept `ttl` (None: until evicted)."""

    spec: ClassVar[ProviderSpec] = ProviderSpec("theine", Locality.EMBEDDED, Workload.CPU_BOUND, Isolation.LOOP)
    store = Opened[Cache[str, T]](CacheError)

    __slots__ = ("_size", "_store", "_ttl")

    def __init__(self, *, size: int, ttl: timedelta | None) -> None:
        self._size, self._ttl = size, ttl
        self._store: Cache[str, T] | None = None

    ##### PUBLIC #####

    async def __aenter__(self) -> Self:
        self._store = Cache(self._size)
        logger.info("theine opened", size=self._size, ttl=str(self._ttl))
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._store = None
        logger.info("theine closed")

    async def health(self) -> bool:
        """Whether the store is open."""
        try:
            _ = self.store
        except ProviderError as error:
            logger.warning("theine unhealthy", error=str(error))
            raise
        return True

    async def get(self, key: str) -> T | None:
        """The value held for a key, or None on a miss."""
        value, found = self.store.get(key)
        logger.debug("theine get", key=key, hit=found)
        return value if found else None

    async def many(self, keys: Sequence[str]) -> dict[str, T]:
        """The values held for the keys that hit."""
        store = self.store
        found = ((key, store.get(key)) for key in keys)
        hits = {key: value for key, (value, hit) in found if hit and value is not None}
        logger.debug("theine many", keys=len(keys), hits=len(hits))
        return hits

    async def put(self, key: str, value: T) -> None:
        """Stores a value under a key for the TTL."""
        logger.debug("theine put", key=key)
        self.store.set(key, value, self._ttl)

    async def put_many(self, items: Mapping[str, T]) -> None:
        """Stores every item for the TTL."""
        store = self.store
        logger.debug("theine put many", keys=len(items))
        _ = [store.set(key, value, self._ttl) for key, value in items.items()]
