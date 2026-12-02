"""providers/drivers/store/sqlite: a store over aiosqlite (stdlib sqlite3 is sync-only on 3.14) — one kv table in one file."""

from contextlib import contextmanager
from typing import TYPE_CHECKING, ClassVar, Self

import aiosqlite
import anyio

from e_infra.infra.errors import ProviderError, StoreError
from e_infra.infra.logger import logger
from e_infra.infra.query import SqliteQuery
from e_infra.ports.provider import Isolation, Locality, Opened, ProviderSpec, Workload

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Generator
    from datetime import timedelta
    from pathlib import Path


##### TYPES #####
class SqliteDriver:
    """Same KV contract as redis, backed by one embedded database: a file with the semantics of a service."""

    spec: ClassVar[ProviderSpec] = ProviderSpec("sqlite", Locality.FILESYSTEM, Workload.IO_BOUND, Isolation.THREAD)
    db = Opened[aiosqlite.Connection](StoreError)

    def __init__(self, *, path: Path, timeout: timedelta) -> None:
        self._path, self._timeout = path, timeout
        self._db: aiosqlite.Connection | None = None

    ##### PRIVATE #####

    @staticmethod
    @contextmanager
    def _common_guard() -> Generator[None]:
        """aiosqlite's own error, as the tree's `StoreError`."""
        try:
            yield
        except aiosqlite.Error as error:
            logger.error("sqlite failed", error=str(error))
            raise StoreError(str(error)) from error

    @staticmethod
    def _enter_mkdir(path: Path) -> None:
        """Build the whole parent chain of the database file — sync disk I/O, kept off the loop by __aenter__."""
        path.parent.mkdir(parents=True, exist_ok=True)

    ############################################################

    ##### PUBLIC #####

    async def __aenter__(self) -> Self:
        ### mkdir is blocking filesystem work inside a coroutine: off-thread or it freezes every task.
        await anyio.to_thread.run_sync(self._enter_mkdir, self._path)
        with self._common_guard():
            self._db = await aiosqlite.connect(self._path, timeout=self._timeout.total_seconds())
            await self._db.executescript(SqliteQuery.SCHEMA.sql)
            await self._db.commit()
        logger.info("sqlite opened", path=str(self._path))
        return self

    async def __aexit__(self, *exc: object) -> None:
        match self._db:
            case None:
                return
            case db:
                await db.close()
                self._db = None
                logger.info("sqlite closed")

    async def health(self) -> bool:
        """One trivial statement on the open file."""
        try:
            with self._common_guard():
                async with self.db.execute(SqliteQuery.HEALTH.sql) as cursor:
                    await cursor.fetchone()
        except ProviderError as error:
            logger.warning("sqlite unhealthy", error=str(error))
            raise
        return True

    async def get(self, key: str) -> bytes | None:
        """The bytes stored under a key, or None when absent."""
        logger.debug("sqlite get", key=key)
        with self._common_guard():
            async with self.db.execute(SqliteQuery.GET.sql, (key,)) as cursor:
                row = await cursor.fetchone()
        return None if row is None else row[0]

    async def set(self, key: str, value: bytes) -> None:
        """Stores bytes under a key, committed at once."""
        logger.debug("sqlite set", key=key, size=len(value))
        with self._common_guard():
            await self.db.execute(SqliteQuery.SET.sql, (key, value))
            await self.db.commit()

    async def delete(self, key: str) -> None:
        """Removes a key, committed at once."""
        logger.debug("sqlite delete", key=key)
        with self._common_guard():
            await self.db.execute(SqliteQuery.DELETE.sql, (key,))
            await self.db.commit()

    async def keys(self, prefix: str | None = None) -> AsyncIterator[str]:
        """Keys starting with `prefix`, streamed row by row in key order — no fetchall, no materialization."""
        logger.debug("sqlite keys", prefix=prefix)
        with self._common_guard():
            async with self.db.execute(SqliteQuery.KEYS.sql, ("%" if prefix is None else f"{prefix}%",)) as cursor:
                async for row in cursor:
                    yield row[0]
