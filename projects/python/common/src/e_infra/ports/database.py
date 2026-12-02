"""ports/database: a SQL database — `$n` statements, rows as dicts, scopes — and LISTEN beside it.

Two capabilities, two ports: `DatabasePort` (the provider) and `ListenPort`, which a driver may meet as well; a consumer
needing both — the durable queue — is handed the same provider typed as each."""

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from e_infra.ports.provider import Provider

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from contextlib import AbstractAsyncContextManager
    from datetime import date, datetime, time, timedelta
    from decimal import Decimal
    from uuid import UUID

    from e_infra.infra.query import Query, Script

### what a statement binds and a row holds, as the drivers carry it; a `Vector` is a `Sequence[float]`, a JSON column a
### mapping or a sequence.
type Cell = (
    str
    | int
    | float
    | bool
    | bytes
    | datetime
    | date
    | time
    | timedelta
    | UUID
    | Decimal
    | Mapping[str, Cell]
    | Sequence[Cell]
    | None
)
type Row = Mapping[str, Cell]
### a NOTIFY's payload, handed to whoever listens on its channel.
type Notify = Callable[[str], None]


class Vector(tuple[float, ...]):
    """An embedding as a SQL parameter: a tuple of floats the driver binds as its database's vector type
    (a plain list would bind as a float array)."""

    __slots__ = ()


@runtime_checkable
class QueryPort(Protocol):
    """Statements, each a bank's `Query`: `execute` runs without returning rows; `fetch` returns every row, `row` the
    first (None when none), `many` runs one statement for each parameter set, `script` a `Script` of several statements
    without parameters in one round trip. Inside `transaction()` every call shares one connection and commits on a
    clean exit, rolls back on a raise; inside `connection()` every call shares one connection, each statement its own
    commit — what a session-level lock needs. A scope opened inside a scope is that scope. Every refusal is a
    `DatabaseError`; a vector column reads back as a list of floats through `::real[]`, on every driver."""

    ##### PUBLIC #####

    async def execute(self, query: Query, params: Sequence[Cell] = ()) -> None:
        """Runs a statement for its effect, discarding any rows."""

    async def fetch(self, query: Query, params: Sequence[Cell] = ()) -> Sequence[Row]:
        """The rows a statement returns."""

    async def row(self, query: Query, params: Sequence[Cell] = ()) -> Row | None:
        """The first row a statement returns, or None when it returns none."""

    async def many(self, query: Query, params: Sequence[Sequence[Cell]]) -> None:
        """Runs a statement once per parameter set."""

    async def script(self, sql: Script) -> None:
        """Runs a multi-statement script with no parameters."""

    def transaction(self) -> AbstractAsyncContextManager[QueryPort]:
        """A scope whose statements commit together or roll back together."""

    def connection(self) -> AbstractAsyncContextManager[QueryPort]:
        """A scope on one connection held for its whole duration."""


@runtime_checkable
class DatabasePort(Provider, QueryPort, Protocol):
    """A SQL database: the statements and scopes of `QueryPort`, on a pool the provider owns."""


@runtime_checkable
class ListenPort(Protocol):
    """LISTEN on a database: each NOTIFY's payload on `channel` handed to every callback listening there, on one
    connection the driver holds; `unlisten` removes one callback, the channel released with its last."""

    async def listen(self, channel: str, callback: Notify) -> None:
        """Calls the callback with the payload of each NOTIFY on the channel."""

    async def unlisten(self, channel: str, callback: Notify) -> None:
        """Removes the callback from the channel; the channel is released with its last callback."""
