"""tests/unit: the resource graph — deep dynamic shape, named navigation, subtree seal."""

import pytest

from e_infra.infra.errors import SealedError, UnmountedError
from e_infra.infra.ports import SealablePort
from e_infra.infra.state import Branch, State


async def test_deep_dynamic_assignment_from_zero() -> None:
    state = State()
    state.buses.events.sinks = []
    state.buses.events.sinks.append("stdout")
    assert state.buses["events"].sinks == ["stdout"]
    assert sorted(state.buses) == ["events"]


async def test_open_reads_auto_vivify_and_stay_identity_stable() -> None:
    state = State()
    ### Created on first touch, same child ever after.
    assert state.adapters is state.adapters


async def test_navigation_is_attribute_first() -> None:
    crypto = object()
    state = State(adapters=State(sqlite=object()), crypto=crypto)
    assert state.crypto is crypto
    assert state["crypto"] is crypto
    assert "sqlite" in state.adapters
    assert sorted(state) == ["adapters", "crypto"]
    assert len(state) == 2


async def test_seal_freezes_the_whole_subtree() -> None:
    state = State()
    state.adapters.sqlite = object()
    state.crypto = object()
    state.seal()
    with pytest.raises(RuntimeError, match="Sealed"):
        state.extra = 1
    with pytest.raises(RuntimeError, match="Sealed"):
        state.adapters.redis = object()
    with pytest.raises(AttributeError, match="crypto"):
        ### After seal a typo raises; it does not silently create a node.
        _ = state.nope


async def test_is_a_mapping_for_the_host_framework() -> None:
    state = State()
    state.a.b = 1
    assert dict(state.a) == {"b": 1}
    snapshot = state.copy()
    assert snapshot.a["b"] == 1
    assert snapshot["a"] is state["a"]


async def test_item_surface_and_repr_while_open() -> None:
    state = State()
    state["crypto"] = object()
    assert "crypto" in state
    assert state.crypto is state["crypto"]
    assert state.setdefault("quota", 7) == 7
    assert repr(state) == "State(crypto, quota)"
    del state["crypto"]
    del state.quota
    assert list(state) == []


async def test_seal_freezes_the_item_surface_too() -> None:
    state = State()
    state.a = 1
    state.seal()
    with pytest.raises(RuntimeError, match="Sealed"):
        state["b"] = 2
    with pytest.raises(RuntimeError, match="Sealed"):
        del state["a"]


async def test_private_lookups_never_vivify() -> None:
    state = State()
    with pytest.raises(AttributeError, match="_skeleton"):
        _ = state._skeleton


##### BRANCH #####


class _Root:
    """A typed root: one declared branch per layer, sealed by its lifespan."""

    __slots__ = ("_engines", "_sealed")

    engines: Branch[list[str]] = Branch()

    def __init__(self) -> None:
        object.__setattr__(self, "_sealed", False)

    @property
    def sealed(self) -> bool:
        return self._sealed

    def seal(self) -> None:
        object.__setattr__(self, "_sealed", True)


async def test_branch_read_before_mount_names_the_branch() -> None:
    with pytest.raises(UnmountedError, match="engines"):
        _ = _Root().engines


async def test_branch_mounted_value_reads_back_typed() -> None:
    root, value = _Root(), ["queue"]
    root.engines = value
    assert root.engines is value


async def test_branch_write_after_seal_is_refused_and_keeps_the_mount() -> None:
    root = _Root()
    root.engines = ["queue"]
    root.seal()
    with pytest.raises(SealedError, match="engines"):
        root.engines = ["other"]
    assert root.engines == ["queue"]


async def test_branch_class_access_is_the_descriptor() -> None:
    assert _Root.engines.name == "engines"


async def test_branch_typed_root_meets_the_owner_protocol() -> None:
    assert isinstance(_Root(), SealablePort)


async def test_branch_mounted_flips_on_mount_and_ignores_the_seal() -> None:
    root = _Root()
    assert _Root.engines.mounted(root) is False
    root.engines = ["queue"]
    root.seal()
    assert _Root.engines.mounted(root) is True
