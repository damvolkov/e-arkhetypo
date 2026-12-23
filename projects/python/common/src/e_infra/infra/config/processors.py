"""infra/config/processors: the processors' knobs — a block per processor."""

from typing import Annotated

from pydantic import ByteSize, Field, NonNegativeInt, PositiveInt

from e_infra.infra.config.base import BaseSettings
from e_infra.infra.config.providers import DoclingTables
from e_infra.models.shared.file import FileMode, FileSignal


##### SETTINGS #####
class ProcessorSettings(BaseSettings):
    """The processors: how a file is read, page by page, and how hard to push. Defaults measured on the 10-K corpus,
    2026-10-13."""

    ### FILE
    ### docling requests in flight; more spans run in parallel when the server has the workers.
    FILE_CONCURRENCY: PositiveInt = 2
    ### most pages one docling request carries.
    FILE_SPAN: PositiveInt = 64
    ### pages between two docling spans merged into one request: a request costs more than a page.
    FILE_GAP: NonNegativeInt = 1
    FILE_MODE: FileMode = FileMode.HYBRID
    ### the signals that send a page to docling.
    FILE_ROUTE: tuple[FileSignal, ...] = (FileSignal.TABLE, FileSignal.GRAPHICS, FileSignal.SCANNED, FileSignal.IMAGES)
    FILE_TABLES: DoclingTables = DoclingTables.ACCURATE
    ### a file over this is refused before any engine reads it.
    FILE_MAX_INPUT_BYTES: Annotated[ByteSize, Field(ge=1)] = ByteSize(100 * 1024 * 1024)
