"""ops/module: agnostic discovery over an installed package — modules, classes, functions.

The sweep is single-level and import-based: files of the package directory, subpackages excluded — unless
``recursive``, which walks every folder below it too (a namespace tree, no ``__init__`` needed) and names a module by
its dotted path under the package; discovery means importing, so a module that fails on import fails the sweep. Symbols are *own* only:
re-exported names never count. A leading underscore is private at file level too: ``_helpers.py`` is
imported never and seen never. ``discover`` dispatches on the target's type: a ``KindModule`` sweeps a
category, a base class selects its subclasses (never itself), a module reads that module alone, a
predicate decides freely; ``pattern`` filters the resulting names. ``adiscover``/``asummaries``
offload the import walk to a thread."""

import functools
import importlib
import inspect
import pkgutil
from enum import StrEnum, auto
from pathlib import Path
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING, TypeIs

import anyio

from e_infra.infra.errors import ModuleError

if TYPE_CHECKING:
    import re
    from collections.abc import Callable, Mapping

##### TYPES #####
type Owned = type | FunctionType
type Member = Owned | ModuleType


class KindModule(StrEnum):
    """The kinds of symbol a package's sweep lists: modules, classes and functions."""

    MODULES = auto()
    CLASSES = auto()
    FUNCTIONS = auto()


##### FINDER #####
class FinderModule:
    """Walk a package once; ``discover`` answers whatever ``target`` asks and nothing else."""

    __slots__ = ("_package", "_recursive", "_skip")

    def __init__(self, package: str, *, skip: frozenset[str] = frozenset(), recursive: bool = False) -> None:
        self._package = package
        self._skip = skip
        self._recursive = recursive

    ##### PRIVATE #####

    def _common_names(self, package: ModuleType) -> list[str]:
        """The module names to sweep: the directory's own files, or every file below it as a dotted path."""
        match self._recursive:
            case True:
                return sorted(
                    {
                        ".".join(path.relative_to(root).with_suffix("").parts)
                        for root in map(Path, package.__path__)
                        for path in root.rglob("*.py")
                        if not any(part.startswith("_") for part in path.relative_to(root).parts)
                    }
                )
            case _:
                return [info.name for info in pkgutil.iter_modules(package.__path__) if not info.ispkg]

    def _common_modules(self) -> dict[str, ModuleType]:
        package = importlib.import_module(self._package)
        return {
            name: importlib.import_module(f"{self._package}.{name}")
            for name in self._common_names(package)
            if not name.startswith("_") and name not in self._skip
        }

    @staticmethod
    def _common_own[M: Owned](mod: ModuleType, predicate: Callable[[Owned], TypeIs[M]]) -> dict[str, M]:
        return {
            name: obj
            for name, obj in vars(mod).items()
            if not name.startswith("_") and predicate(obj) and obj.__module__ == mod.__name__
        }

    def _common_classes(self, modules: dict[str, ModuleType], of_base: type | None = None) -> dict[str, type]:
        return {
            name: obj
            for module in modules.values()
            for name, obj in self._common_own(module, inspect.isclass).items()
            ### a base selects its subclasses, never itself — even when it lives in the swept package.
            if of_base is None or (issubclass(obj, of_base) and obj is not of_base)
        }

    def _common_functions(self, modules: dict[str, ModuleType]) -> dict[str, FunctionType]:
        return {
            name: obj
            for module in modules.values()
            for name, obj in self._common_own(module, inspect.isfunction).items()
        }

    def _common_select(
        self,
        target: KindModule | type | ModuleType | Callable[[Owned], bool],
        modules: dict[str, ModuleType],
        pattern: re.Pattern[str] | None,
    ) -> dict[str, Member]:
        match target:
            case KindModule.MODULES:
                found: Mapping[str, Member] = modules
            case KindModule.CLASSES:
                found = self._common_classes(modules)
            case KindModule.FUNCTIONS:
                found = self._common_functions(modules)
            case ModuleType() as module:
                found = {**self._common_own(module, inspect.isclass), **self._common_own(module, inspect.isfunction)}
            case type() as base:
                found = self._common_classes(modules, base)
            case predicate if callable(predicate):
                found = {
                    k: v
                    for k, v in {**self._common_classes(modules), **self._common_functions(modules)}.items()
                    if predicate(v)
                }
            case unknown:
                msg = f"Unsupported discover target: {unknown!r}"
                raise ModuleError(msg)
        match pattern:
            case None:
                return dict(found)
            case rx:
                return {name: obj for name, obj in found.items() if rx.search(name)}

    ############################################################

    ##### PUBLIC #####

    @staticmethod
    def summary(module: ModuleType) -> str:
        """The module's top description — its first docstring line, ``<path>: <summary>.`` by contract."""
        return lines[0] if (lines := (inspect.getdoc(module) or "").splitlines()) else ""

    def discover(
        self,
        target: KindModule | type | ModuleType | Callable[[Owned], bool],
        *,
        pattern: re.Pattern[str] | None = None,
    ) -> dict[str, Member]:
        """Return ``{name: object}`` for whatever ``target`` selects across the package's modules."""
        return self._common_select(target, self._common_modules(), pattern)

    def summaries(self) -> dict[str, str]:
        """One-line description per module of the package — what a display surface renders."""
        return {name: self.summary(mod) for name, mod in self._common_modules().items()}

    async def asummaries(self) -> dict[str, str]:
        """``summaries`` off the event loop, for the display surfaces that live inside a running app."""
        return await anyio.to_thread.run_sync(self.summaries)

    async def adiscover(
        self,
        target: KindModule | type | ModuleType | Callable[[Owned], bool],
        *,
        pattern: re.Pattern[str] | None = None,
    ) -> dict[str, Member]:
        """``discover`` off the event loop: the import walk is CPU/IO work, not async I/O."""
        return await anyio.to_thread.run_sync(functools.partial(self.discover, target, pattern=pattern))
