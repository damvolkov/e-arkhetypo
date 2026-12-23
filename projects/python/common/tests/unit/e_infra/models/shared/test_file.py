"""tests/unit/e_infra/models/shared/file: neutral file models, sections preamble and immutability."""

import dataclasses
from pathlib import Path

import polars as pl
import pytest

from e_infra.models.shared.file import ITEMS, Backend, FileBlob, FileMemory, FilePath, Page, ParsedFile
from e_infra.ops.file import file_identify


async def test_a_file_defaults_to_no_warnings_and_names_its_deep_pages() -> None:
    pages = (Page(1, Backend.ANYTOMD, (), "# a"), Page(2, Backend.DOCLING, (), "b"))
    file = ParsedFile(
        file=file_identify(b"", "d"), pages=pages, items=pl.DataFrame(), tables=(), pictures=(), formulas=()
    )
    assert (file.warnings, file.deep, file.markdown) == ((), (2,), "# a\n\nb")


async def test_a_page_is_immutable_and_holds_no_dict() -> None:
    page = Page(1, Backend.ANYTOMD, (), "x")
    assert not hasattr(page, "__dict__")
    frozen = "markdown"
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(page, frozen, "y")


@pytest.mark.parametrize(
    ("name", "rows", "expected"),
    [
        (
            "notes.txt",
            [
                ("anytomd:b0", 1, "text", "Lead one.", None),
                ("anytomd:b1", 1, "text", "Lead two.", None),
                ("anytomd:b2", 1, "section_header", "After", 2),
                ("anytomd:b3", 1, "text", "Body.", None),
            ],
            [("notes", 1, "Lead one.\nLead two."), ("After", 2, "Body.")],
        ),
        (
            "plain.md",
            [
                ("anytomd:b0", 1, "text", "Only body.", None),
                ("anytomd:b1", 1, "list_item", "Item.", None),
            ],
            [("plain", 1, "Only body.\nItem.")],
        ),
        (
            "titled.md",
            [
                ("anytomd:b0", 1, "section_header", "First", 1),
                ("anytomd:b1", 1, "text", "Body.", None),
            ],
            [("First", 1, "Body.")],
        ),
    ],
    ids=["preamble-before-heading", "no-heading-at-all", "heading-first"],
)
async def test_sections_keep_the_text_before_the_first_heading(
    name: str, rows: list[tuple[str, int, str, str, int | None]], expected: list[tuple[str, int, str]]
) -> None:
    items = pl.DataFrame(
        [
            {
                "ref": ref,
                "page": page,
                "label": label,
                "text": text,
                "level": level,
                "backend": Backend.ANYTOMD,
                "group": "",
                "hyperlink": "",
            }
            for ref, page, label, text, level in rows
        ],
        schema=ITEMS,
    )
    file = ParsedFile(file=file_identify(b"", name), pages=(), items=items, tables=(), pictures=(), formulas=())
    assert [(s.title, s.level, s.text) for s in file.sections] == expected


async def test_a_file_names_where_its_bytes_are_and_never_prints_them() -> None:
    memory = file_identify(b"secret payload", "a.txt")
    assert "secret" not in repr(memory)
    assert [type(where) for where in (memory.location, FilePath(Path("a.txt")), FileBlob("raw/ab"))] == [
        FileMemory,
        FilePath,
        FileBlob,
    ]
    frozen = "filename"
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(memory, frozen, "b.txt")
