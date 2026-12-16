"""infra/state: the app resource graph — dynamic attribute access all the way down.

Shape is created by referencing it: `state.providers.store = SqliteDriver()`, even
`state.buses.events.sinks = []` from zero — reading an unset node auto-vivifies an empty child
`State` that stays in the tree. After `seal()` (the lifespan chain's last act) the graph is
strict: no writes anywhere, and a typo on read raises instead of silently growing a node. The
seal freezes the graph's shape; each leaf (stores, engines, lists) keeps its ordinary Python life.

A `State` is also a full `MutableMapping` — dict-compatible wherever a host framework (litestar)
expects one. Attribute names that collide with mapping methods (`keys`, `items`) are read via
`state["keys"]`.

A typed root is the other shape: it declares one `Branch[T]` per layer, read typed, mounted once by its lifespan and
refused after it seals. The root is any class that meets `Sealable`; none is named here."""

from collections.abc import Iterator, MutableMapping
from typing import Any, Protocol, overload, runtime_checkable

from e_infra.infra.errors import SealedError, UnmountedError

### a leaf of the graph: stores, engines, lists — anything at all is what the tree holds.
type Leaf = object  # law: ignore[symbolon.no-object]


##### TYPES #####
class State(MutableMapping[str, Leaf]):
    """A node of the graph: attribute- and item-access to a dict that deepens on demand while open.

    The attribute surface (`__getattr__`) stays dynamic `Any` — auto-vivification is its contract;
    the mapping surface yields `object`, and consumers cast or narrow at the use site."""

    __slots__ = ("_nodes", "_sealed")

    def __init__(self, **nodes: Leaf) -> None:
        object.__setattr__(self, "_nodes", dict(nodes))
        object.__setattr__(self, "_sealed", False)

    ##### PRIVATE #####

    def _common_check_writable(self) -> None:
        match self._sealed:
            case True:
                msg = "Sealed state: the graph is built at startup, mutated never"
                raise RuntimeError(msg)
            case _:
                pass

    ############################################################

    ##### PUBLIC #####

    ##### MAPPING CORE #####
    def __getitem__(self, name: str) -> Leaf:
        return self._nodes[name]

    def __setitem__(self, name: str, value: Leaf) -> None:
        self._common_check_writable()
        self._nodes[name] = value

    def __delitem__(self, name: str) -> None:
        self._common_check_writable()
        del self._nodes[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._nodes)

    def __len__(self) -> int:
        return len(self._nodes)

    ##### ATTRIBUTE SURFACE #####
    def __getattr__(self, name: str) -> Any:  # noqa: ANN401 — auto-vivification: any node, any leaf
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._nodes[name]
        except KeyError:
            match self._sealed:
                case True:
                    msg = f"Sealed state has no node {name!r}: {sorted(self._nodes)}"
                    raise AttributeError(msg) from None
                case _:
                    child = self._nodes[name] = State()
                    return child

    def __setattr__(self, name: str, value: object) -> None:
        self._common_check_writable()
        self._nodes[name] = value

    def __delattr__(self, name: str) -> None:
        self._common_check_writable()
        self._nodes.pop(name, None)

    def __repr__(self) -> str:
        return f"State({', '.join(sorted(self._nodes))})"

    ##### LIFECYCLE #####
    def copy(self) -> State:
        """Shallow snapshot: same nodes and leaves, independent dict — what a host framework may expect."""
        clone = State(**self._nodes)
        object.__setattr__(clone, "_sealed", self._sealed)
        return clone

    def seal(self) -> None:
        """Close the whole subtree: from now on, reads of declared nodes only."""
        object.__setattr__(self, "_sealed", True)
        _ = [child.seal() for child in self._nodes.values() if isinstance(child, State)]


@runtime_checkable
class Sealable(Protocol):
    """What a root answers to the branches it holds: whether it is sealed. Open while the lifespans mount."""

    @property
    def sealed(self) -> bool:
        """Whether the root is closed to writes."""
        ...


class Branch[T]:
    """A layer's branch on a typed root: typed on read, written only while the root is open."""

    __slots__ = ("_slot", "name")

    ##### PRIVATE #####

    def _get_mounted(self, root: Sealable) -> T:
        match getattr(root, self._slot, None):
            case None:
                raise UnmountedError(self.name)
            case mounted:
                return mounted

    ############################################################

    ##### PUBLIC #####

    def __init__(self) -> None:
        self.name, self._slot = "", ""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name, self._slot = name, f"_{name}"

    @overload
    def __get__(self, root: None, owner: type) -> Branch[T]: ...
    @overload
    def __get__(self, root: Sealable, owner: type | None = None) -> T: ...
    def __get__(self, root: Sealable | None, owner: type | None = None) -> Branch[T] | T:
        match root:
            case None:
                return self
            case _:
                return self._get_mounted(root)

    def __set__(self, root: Sealable, value: T) -> None:
        match root.sealed:
            case True:
                raise SealedError(self.name)
            case False:
                object.__setattr__(root, self._slot, value)

    def mounted(self, root: Sealable) -> bool:
        """Whether the branch's lifespan mounted it on `root`, sealed or not."""
        return getattr(root, self._slot, None) is not None
