"""tests/unit: FinderModule — agnostic dispatch over installed packages (the settings composer's engine)."""

import re
import types
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest

from e_infra.infra.config import infra as infra_mod
from e_infra.infra.config.base import BaseSettings
from e_infra.infra.errors import ModuleError
from e_infra.ops.module import FinderModule, KindModule

if TYPE_CHECKING:
    from pathlib import Path

INFRA = FinderModule("e_infra.infra")
CONFIG = FinderModule("e_infra.infra.config")


async def test_modules_skips_packages_and_declared_names() -> None:
    assert {"logger", "settings", "state"} <= set(INFRA.discover(KindModule.MODULES))
    ### `config` is a package: excluded.
    assert "config" not in INFRA.discover(KindModule.MODULES)
    assert "base" in CONFIG.discover(KindModule.MODULES)
    strict = FinderModule("e_infra.infra.config", skip=frozenset({"base"}))
    assert "base" not in strict.discover(KindModule.MODULES)


async def test_classes_and_functions_are_own_symbols_only() -> None:
    assert "State" in INFRA.discover(KindModule.CLASSES)
    assert "ELogger" in INFRA.discover(KindModule.CLASSES)
    ### `setup` lives on ELogger now, not in the module.
    assert {"encode_json"} <= set(INFRA.discover(KindModule.FUNCTIONS))


async def test_base_selects_subclasses_and_module_target_reads_one_file() -> None:
    assert {"InfraSettings", "ProviderSettings"} <= set(CONFIG.discover(BaseSettings))
    ### `base.py` is part of the sweep: the base itself is still never a result.
    assert "BaseSettings" not in CONFIG.discover(BaseSettings)
    assert set(CONFIG.discover(infra_mod)) == {"Env", "InfraSettings"}


async def test_predicate_and_pattern_filter_rejects_unknown_target() -> None:
    found = CONFIG.discover(lambda obj: isinstance(obj, type) and obj.__name__.endswith("Settings"))
    assert "InfraSettings" in found
    assert "Env" not in found
    assert set(CONFIG.discover(KindModule.CLASSES, pattern=re.compile("^Infra"))) == {"InfraSettings"}
    with pytest.raises(ModuleError, match="Unsupported discover target"):
        CONFIG.discover(cast("Any", 42))


async def test_private_modules_are_never_imported_nor_seen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "_hidden.py").write_text("class Hidden: ...")
    (tmp_path / "pkg" / "shown.py").write_text("class Shown: ...")
    monkeypatch.syspath_prepend(str(tmp_path))
    finder = FinderModule("pkg")
    assert set(finder.discover(KindModule.MODULES)) == {"shown"}
    assert "Hidden" not in finder.discover(KindModule.CLASSES)


async def test_adiscover_answers_like_discover() -> None:
    assert await INFRA.adiscover(KindModule.MODULES) == INFRA.discover(KindModule.MODULES)


async def test_summary_reads_the_top_description_line() -> None:
    summary = FinderModule.summary(infra_mod)
    assert (
        summary == "infra/config/infra: the process — its environment, where it listens, and the crypto it signs with."
    )
    assert "\n" not in summary


async def test_summaries_answers_every_module_with_its_description() -> None:
    found = CONFIG.summaries()
    assert set(found) == set(CONFIG.discover(KindModule.MODULES))
    assert all(desc.startswith(f"infra/config/{name}: ") for name, desc in found.items())


async def test_asummaries_answers_like_summaries() -> None:
    assert await CONFIG.asummaries() == CONFIG.summaries()


async def test_summary_survives_missing_and_blank_docstrings() -> None:
    assert FinderModule.summary(types.ModuleType("bare")) == ""
    blank = types.ModuleType("blank")
    blank.__doc__ = "   "
    assert FinderModule.summary(blank) == ""


async def test_recursive_names_every_module_below_by_its_dotted_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tree" / "deep" / "_private").mkdir(parents=True)
    (tmp_path / "tree" / "top.py").write_text("class Top: ...")
    (tmp_path / "tree" / "deep" / "leaf.py").write_text("class Leaf: ...")
    (tmp_path / "tree" / "deep" / "_private" / "hid.py").write_text("class Hid: ...")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert sorted(FinderModule("tree", recursive=True).discover(KindModule.MODULES)) == ["deep.leaf", "top"]
