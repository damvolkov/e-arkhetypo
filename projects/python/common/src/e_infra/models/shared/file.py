"""models/shared/file: a file's identity (`File`: who, where, what it is — known before it is read) and what reading it
returns (`ParsedFile`: pages, text items, tables, pictures, formulas, sections), with the reading policies.

Interior data built by code: frozen, slotted dataclasses, never a boundary model. Every extracted object keeps its
`ref` (`docling:110-119#/tables/3`, `liteparse:p44/b7`, `anytomd:b0`) and its 1-based `page` number so parts
produced separately (markdown vs disassembled objects, or spans across engines) recompose cleanly into one `ParsedFile`.
Labels follow docling's vocabulary (`section_header`, `text`, `list_item`, `formula`, ...): liteparse blocks and
anytomd headings are mapped onto it.

Serves 4 entities: infra, ops, processors, providers/adapters."""

from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path, PurePath
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

import polars as pl

if TYPE_CHECKING:
    from collections.abc import Mapping

HEADINGS: Final[frozenset[str]] = frozenset({"title", "section_header"})
BODY: Final[frozenset[str]] = frozenset({"text", "list_item", "paragraph"})
ITEMS: Final[Mapping[str, pl.DataType]] = MappingProxyType(
    {
        "ref": pl.String(),
        "page": pl.Int64(),
        "label": pl.String(),
        "text": pl.String(),
        "level": pl.Int64(),
        "backend": pl.String(),
        "group": pl.String(),
        "hyperlink": pl.String(),
    }
)


##### ENUMS #####


class Backend(StrEnum):
    """The backend that read a page: liteparse and docling a PDF's, anytomd any other document's, whole."""

    LITEPARSE = auto()
    DOCLING = auto()
    ANYTOMD = auto()


class Element(StrEnum):
    """What a reading is asked for: each decides which pages docling reads and what it runs on them."""

    TEXT = auto()
    TABLES = auto()
    PICTURES = auto()
    FORMULAS = auto()


class FileMode(StrEnum):
    """Who reads a document: liteparse alone (`lite`), docling alone (`deep`), or each page by its signals (`hybrid`)."""

    LITE = auto()
    DEEP = auto()
    HYBRID = auto()


class FileSignal(StrEnum):
    """What liteparse sees on a page, in its fast pass, that sends the page to docling in hybrid mode.

    `table` — a table block or table-like layout (TableFormer reads structure liteparse may fuse or split);
    `graphics` — figures or dense vector graphics (docling crops, captions and classifies pictures);
    `scanned` — no usable text layer: a scan, vector-drawn or garbled text (docling's OCR keeps tables);
    `images` — embedded raster images beside the text; `columns` — more than one text column."""

    TABLE = auto()
    GRAPHICS = auto()
    SCANNED = auto()
    IMAGES = auto()
    COLUMNS = auto()


class FileSource(StrEnum):
    """Who handed the file over: a client's upload, a bucket's object, the local disk, or a fetched page."""

    UPLOAD = auto()
    BLOB = auto()
    DISK = auto()
    WEB = auto()


EVERY: Final[frozenset[Element]] = frozenset(Element)


##### LOCATION #####


@dataclass(frozen=True, slots=True)
class FilePath:
    """A file on a disk the process reads."""

    path: Path


@dataclass(frozen=True, slots=True)
class FileBlob:
    """An object in a bucket: the reader never fetches it, whoever holds the store hands its bytes over as `FileMemory`."""

    key: str


@dataclass(frozen=True, slots=True)
class FileMemory:
    """A file whose bytes are already in hand: an upload, or an object a caller fetched."""

    data: bytes = field(repr=False)


type FileLocation = FilePath | FileBlob | FileMemory


##### MODELS #####


@dataclass(frozen=True, slots=True)
class File:
    """What a file is before anyone reads it: `id` (a content hash for bytes in hand), who handed it over, the name it
    carries, its MIME type when detection names one, and where its bytes are."""

    id: str
    source: FileSource
    filename: str
    mime_type: str | None
    location: FileLocation


@dataclass(frozen=True, slots=True)
class Page:
    """One page: who read it, the signals that decided it, its markdown — and, when the primary backend was asked
    and failed, why the fallback reading stands instead (`fallback`)."""

    number: int
    backend: Backend
    signals: tuple[FileSignal, ...]
    markdown: str
    fallback: str | None = None


@dataclass(frozen=True, slots=True)
class Table:
    """One table: its body as a frame of text cells (header rows folded into unique column names)."""

    ref: str
    page: int
    caption: str
    frame: pl.DataFrame
    backend: Backend

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, columns) of the body."""
        return self.frame.shape


@dataclass(frozen=True, slots=True)
class Picture:
    """One picture: its bytes when embedded (empty otherwise), caption, size in pixels, classes most likely first."""

    ref: str
    page: int
    caption: str
    mimetype: str
    data: bytes
    width: int
    height: int
    classes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Formula:
    """One formula as read: LaTeX when docling's formula enrichment ran, the PDF's own glyphs otherwise."""

    ref: str
    page: int
    text: str


@dataclass(frozen=True, slots=True)
class Section:
    """One heading with the body text under it, up to the next heading."""

    ref: str
    title: str
    level: int
    page: int
    text: str


@dataclass(frozen=True, slots=True)
class ParsedFile:
    """A file read page by page: the pages, every text item as one frame in reading order (`ref`, `page`,
    `label`, `text`, `level`, `backend`, `group`, `hyperlink`), the tables, pictures and formulas found on them, and
    any non-fatal converter notes (`warnings`)."""

    file: File
    pages: tuple[Page, ...]
    items: pl.DataFrame
    tables: tuple[Table, ...]
    pictures: tuple[Picture, ...]
    formulas: tuple[Formula, ...]
    warnings: tuple[str, ...] = ()

    ##### PUBLIC #####

    @property
    def markdown(self) -> str:
        """The whole file as markdown, page after page."""
        return "\n\n".join(page.markdown for page in self.pages)

    @property
    def deep(self) -> tuple[int, ...]:
        """The pages docling read."""
        return tuple(page.number for page in self.pages if page.backend is Backend.DOCLING)

    @property
    def sections(self) -> list[Section]:
        """Every heading with the body text under it, up to the next heading — one pass over the items frame.

        Text before the first heading is the document's own section, titled by its file's name and read first: a page
        or a note with no heading is all preamble, and leaving it out would leave the file empty."""
        frame = (
            self.items.with_columns(section=pl.col("label").is_in(HEADINGS).cum_sum())
            .group_by("section", maintain_order=True)
            .agg(
                ref=pl.col("ref").first(),
                title=pl.col("text").first(),
                level=pl.col("level").first().fill_null(1),
                page=pl.col("page").first(),
                text=pl.col("text").filter(pl.col("label").is_in(BODY)).str.join("\n"),
            )
        )
        stem = PurePath(self.file.filename).stem
        return [
            Section(**{**row, "title": stem, "level": 1} if opening == 0 else row)
            for opening, row in zip(frame["section"], frame.drop("section").iter_rows(named=True), strict=True)
            if opening > 0 or row["text"]
        ]
