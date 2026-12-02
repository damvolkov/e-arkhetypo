"""e_infra/providers/drivers/documents/docling: the task lifecycle, every source kind, options, failure and deadline — offline."""

import base64
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest
import wreq

from e_infra.infra.config.providers import (
    DoclingBackend,
    DoclingFormat,
    DoclingImages,
    DoclingPipeline,
    DoclingTables,
)
from e_infra.infra.errors import DocumentError, HTTPError, HTTPTimeoutError, ProviderError
from e_infra.ports.documents import DocumentConversion, DocumentPort
from e_infra.providers.drivers.documents.docling import DoclingDriver
from unit.e_infra.conftest import docling_args
from unit.e_infra.providers.drivers.conftest import DOWN

if TYPE_CHECKING:
    from pathlib import Path

    from e_infra.ports.http import HTTPPort
    from unit.e_infra.conftest import Logs


async def test_port_shape(http: HTTPPort) -> None:
    assert isinstance(DoclingDriver(http, **docling_args(url="http://docling:5001")), DocumentPort)
    assert DoclingDriver.spec.name == "docling-serve"


async def test_no_url_no_driver(http: HTTPPort) -> None:
    """DOCLING_URL unset names no docling: the driver refuses to exist, the root never builds one."""
    with pytest.raises(DocumentError, match="DOCLING_URL"):
        DoclingDriver(http, **docling_args())


async def test_url_converted_as_a_task(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        conversion = await adapter.convert("https://example.org/paper")
    assert conversion == DocumentConversion(
        filename="paper.pdf", status="success", markdown="# Title", document={"tables": []}, seconds=1.5
    )
    assert docling_server.sent["sources"] == [{"kind": "http", "url": "https://example.org/paper"}]
    assert docling_server.sent["target"] == {"kind": "inbody"}
    assert docling_server.handler.polls["paper"] == 2


async def test_bytes_and_paths_sent_inline(docling_server: Any, tmp_path: Path, http: HTTPPort) -> None:
    file = tmp_path / "report.pdf"
    file.write_bytes(b"%PDF-1.7 report")
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        await adapter.convert(b"%PDF-1.7 raw")
        raw = docling_server.sent["sources"][0]
        await adapter.convert(b"<html/>", filename="page.html")
        named = docling_server.sent["sources"][0]
        await adapter.convert(file)
        local = docling_server.sent["sources"][0]
    assert (raw["kind"], raw["filename"], base64.b64decode(raw["base64_string"])) == (
        "file",
        "document",
        b"%PDF-1.7 raw",
    )
    assert named["filename"] == "page.html"
    assert (local["filename"], base64.b64decode(local["base64_string"])) == ("report.pdf", b"%PDF-1.7 report")


async def test_options_follow_settings_then_the_call(docling_server: Any, http: HTTPPort) -> None:
    conf = docling_args(
        url=docling_server.url,
        formats=(DoclingFormat.JSON, DoclingFormat.TEXT),
        images=DoclingImages.PLACEHOLDER,
        tables=DoclingTables.FAST,
        backend=DoclingBackend.PYPDFIUM2,
        force_ocr=True,
        ocr_lang=("en", "es"),
        formulas=True,
        page_timeout=timedelta(minutes=2),
    )
    async with DoclingDriver(http, **conf) as adapter:
        await adapter.convert("https://example.org/a", options={"table_mode": "accurate", "page_range": [1, 3]})
    options = docling_server.sent["options"]
    assert options["to_formats"] == ["json", "text"]
    assert (options["image_export_mode"], options["include_images"], options["pdf_backend"]) == (
        "placeholder",
        False,
        "pypdfium2",
    )
    assert (options["force_ocr"], options["ocr_lang"], options["do_formula_enrichment"]) == (True, ["en", "es"], True)
    assert (options["document_timeout"], options["table_mode"], options["page_range"]) == (120.0, "accurate", [1, 3])


async def test_defaults_ask_markdown_json_and_embedded_pictures(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        await adapter.convert("https://example.org/a")
    options = docling_server.sent["options"]
    assert (options["to_formats"], options["image_export_mode"], options["include_images"]) == (
        ["md", "json"],
        "embedded",
        True,
    )
    assert "ocr_lang" not in options
    assert options["document_timeout"] is None


async def test_a_failed_task_raises_with_its_reason(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        with pytest.raises(DocumentError, match="docling task fail failure: bad pdf"):
            await adapter.convert("https://example.org/fail")


async def test_a_task_past_the_deadline_is_abandoned(docling_server: Any, http: HTTPPort) -> None:
    ### a task that never settles: the deadline, not the server, ends the wait — whatever the load on the machine.
    async with DoclingDriver(
        http, **docling_args(url=docling_server.url, deadline=timedelta(milliseconds=300))
    ) as adapter:
        with pytest.raises(TimeoutError):
            await adapter.convert("https://example.org/slow")
    assert docling_server.sent["sources"] == [{"kind": "http", "url": "https://example.org/slow"}]


async def test_a_body_past_the_deadline_times_out(docling_server: Any, http: HTTPPort) -> None:
    ### headers in time, body too late: the cut lands on the body read and still surfaces as a TimeoutError.
    async with DoclingDriver(
        http, **docling_args(url=docling_server.url, deadline=timedelta(milliseconds=300))
    ) as adapter:
        with pytest.raises(HTTPTimeoutError, match="timed out after"):
            await adapter.convert("https://example.org/stall")


async def test_a_body_error_that_is_no_timeout_stays_an_http_error(
    docling_server: Any, monkeypatch: Any, http: HTTPPort
) -> None:
    async def broken(self: Any) -> None:
        msg = "is_body error: connection reset"
        raise wreq.BodyError(msg)

    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        monkeypatch.setattr(wreq.Response, "json", broken)
        with pytest.raises(HTTPError, match="connection reset") as caught:
            await adapter._common_call("GET", "/ready")
    assert not isinstance(caught.value, TimeoutError)


async def test_health_reflects_the_server(docling_server: Any, http: HTTPPort) -> None:
    """docling-serve's readiness route: answered, unready (503), or nobody listening."""
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        assert await adapter.health()
        docling_server.handler.ready = False
        with pytest.raises(ProviderError):
            await adapter.health()
    async with DoclingDriver(http, **docling_args(url=DOWN)) as gone:
        with pytest.raises(ProviderError):
            await gone.health()


async def test_a_server_error_surfaces_as_an_http_error(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        with pytest.raises(HTTPError) as caught:
            await adapter._common_call("GET", "/nowhere")
    assert caught.value.status == 404


async def test_an_unknown_source_kind_is_refused(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        with pytest.raises(TypeError, match="not int"):
            await adapter.convert(42)  # ty: ignore[invalid-argument-type]


async def test_a_request_past_the_deadline_times_out_never_cancels(docling_server: Any, http: HTTPPort) -> None:
    ### the bound is the request's own timeout: a TimeoutError, never a CancelledError leaking into the caller's group.
    async with DoclingDriver(
        http, **docling_args(url=docling_server.url, deadline=timedelta(milliseconds=300))
    ) as adapter:
        with pytest.raises(TimeoutError, match="timed out after"):
            await adapter.convert("https://example.org/hang")


async def test_lifecycle_and_the_failures_are_logged(docling_server: Any, http: HTTPPort, logs: Logs) -> None:
    async with DoclingDriver(http, **docling_args(url=docling_server.url)) as adapter:
        with pytest.raises(DocumentError):
            await adapter.convert("https://example.org/fail")
        docling_server.handler.ready = False
        with pytest.raises(ProviderError):
            await adapter.health()
    assert logs.at("info", "docling") == ["docling opened", "docling closed"]
    assert logs.at("error", "docling") == ["docling task failed"]
    assert logs.at("warning", "docling") == ["docling unhealthy"]
    assert "docling submitted" in logs.at("debug")


async def test_a_request_past_the_deadline_is_logged_where_it_is_translated(
    docling_server: Any, http: HTTPPort, logs: Logs
) -> None:
    async with DoclingDriver(
        http, **docling_args(url=docling_server.url, deadline=timedelta(milliseconds=300))
    ) as adapter:
        with pytest.raises(HTTPTimeoutError):
            await adapter.convert("https://example.org/hang")
    assert logs.at("error", "docling") == ["docling timed out"]


##### PRESENCE — the driver a composition root opens only when docling answers #####
def absent(logs: Logs) -> list[str]:
    """The reasons docling was said absent, in order."""
    return [
        str(fields["reason"]) for level, event, fields in logs.events if (level, event) == ("warning", "docling absent")
    ]


async def test_present_without_a_url_is_none_and_says_why_once(http: HTTPPort, logs: Logs) -> None:
    async with AsyncExitStack() as stack:
        assert await DoclingDriver.present(stack, http, **docling_args()) is None
    assert absent(logs) == ["DOCLING_URL unset"]


async def test_present_with_a_server_down_is_none_and_says_why_once(http: HTTPPort, logs: Logs) -> None:
    async with AsyncExitStack() as stack:
        assert await DoclingDriver.present(stack, http, **docling_args(url=DOWN)) is None
    [reason] = absent(logs)
    assert (reason.startswith(f"{DOWN} unanswered: "), logs.at("warning", "docling")) == (True, ["docling absent"])


async def test_present_with_a_server_up_is_the_driver_open_on_the_stack(
    docling_server: Any, http: HTTPPort, logs: Logs
) -> None:
    async with AsyncExitStack() as stack:
        driver = await DoclingDriver.present(stack, http, **docling_args(url=docling_server.url))
        assert isinstance(driver, DoclingDriver)
        assert await driver.health()
    assert (absent(logs), logs.at("info", "docling")) == ([], ["docling opened", "docling closed"])


async def test_vlm_pipeline_and_presets_flow_when_configured(docling_server: Any, http: HTTPPort) -> None:
    async with DoclingDriver(
        http,
        **docling_args(
            url=docling_server.url,
            pipeline=DoclingPipeline.VLM,
            vlm_preset="granite_docling_v2_500m",
            heading_hierarchy=True,
            picture_description=True,
            picture_preset="gemma",
            table_preset="tableformer_v2",
        ),
    ) as adapter:
        await adapter.convert("https://example.org/scan.pdf")
    opts = docling_server.sent["options"]
    assert (
        opts["pipeline"],
        opts["vlm_pipeline_preset"],
        opts["do_pdf_heading_hierarchy"],
        opts["do_picture_description"],
        opts["picture_description_preset"],
        opts["table_structure_preset"],
    ) == ("vlm", "granite_docling_v2_500m", True, True, "gemma", "tableformer_v2")
