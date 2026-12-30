from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from typing import TYPE_CHECKING

from playwright.sync_api import expect, sync_playwright

if TYPE_CHECKING:
    from collections.abc import Iterator

    from playwright.sync_api import Browser, Locator, Page


def dashboard_url(value: str) -> str:
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d+(?:/_datathor)?/?", value):
        raise argparse.ArgumentTypeError("Provide a local starter URL such as http://127.0.0.1:18972/_datathor")
    return value.rstrip("/").removesuffix("/_datathor") + "/_datathor"


def wait_for_demo(process: subprocess.Popen, port: int) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Demo exited with status {process.returncode} before it was ready")
        connection = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/_datathor/api/summary")
            if json.load(connection.getresponse())["pid"] != process.pid:
                raise RuntimeError(f"Another server owns port {port}")
        except OSError:
            time.sleep(0.1)
        else:
            return
        finally:
            connection.close()
    raise TimeoutError(f"Demo on port {port} did not start within 20 seconds")


@contextmanager
def server(url: str | None = None, *spec: str, home: str, seed: int = 42) -> Iterator[str]:
    if url:
        yield url
        return

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [sys.executable, "-m", "datathor.main", "serve", *spec, "--host", "127.0.0.1", "--port", str(port), "--seed", str(seed)]
    with subprocess.Popen(command, env=os.environ | {"DATATHOR_HOME": home}) as process:
        try:
            wait_for_demo(process, port)
            yield f"http://127.0.0.1:{port}/_datathor"
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def require_starter(page: Page, url: str) -> None:
    summary = page.request.get(f"{url}/api/summary", fail_on_status_code=True, max_redirects=0).json()
    if not summary.get("runtime") or summary["runtime"]["modified"]:
        raise ValueError("Start a fresh demo on the loopback address before testing spec changes.")
    routes = [endpoint["url"] for endpoint in summary["endpoints"]]
    if summary["name"] != "demo" or summary["seed"] != 42 or routes != ["/api/v1/projects", "/api/v1/tasks", "/api/v1/tasks/{taskId}"]:
        raise ValueError("Start a dedicated demo with datathor serve --seed 42")
    if page.request.get(f"{url}/api/faults", fail_on_status_code=True, max_redirects=0).json()["faults"]:
        raise ValueError("The server already has faults. Use a fresh demo on a separate port.")


def check_width(page: Page) -> None:
    if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
        panel = page.locator("section[id^='tab-']:visible").first.get_attribute("id")
        raise ValueError(f"Horizontal overflow in {panel} at {page.viewport_size}")


def open_tab(page: Page, name: str) -> None:
    page.locator(f'button[data-tab="{name}"]').click()
    expect(page.locator(f"#tab-{name}")).to_be_visible()


def check_pagination(page: Page) -> None:
    expect(page.locator("#tab-endpoints")).to_be_visible()
    page.locator("#endpoints [data-hit='1']").click()
    page.locator("#page-size").fill("3")
    expect(page.locator("#response-tab")).to_be_disabled()
    expect(page.locator("#elapsed")).to_be_empty()
    page.locator("#page-size").press("Control+Enter")
    output = page.locator("#endpoint-out")
    expect(output).to_contain_text("task-0001")
    expect(output).not_to_contain_text("task-0004")
    page.locator("#next-page").press("Enter")
    expect(output).to_contain_text("task-0004")
    expect(output).not_to_contain_text("task-0001")
    expect(page.locator("#result-status")).to_contain_text("200")
    expect(page.locator("#elapsed")).to_have_text(re.compile(r"^\d+ ms$"))
    check_width(page)

    # Check the active page in both views without writing to the system clipboard.
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => {window.copied = text;}}})")
    response = output.inner_text()
    curl = page.locator("#curl-tab")
    body = page.locator("#response-tab")
    curl.press("Space")
    expect(curl).to_have_attribute("aria-pressed", "true")
    expect(body).to_have_attribute("aria-pressed", "false")
    expect(output).to_contain_text("page-cursor=")
    expect(output).to_contain_text(page.locator("#path").inner_text())
    page.locator("#copy-call").press("Enter")
    if page.evaluate("window.copied") != output.text_content():
        raise ValueError("Copy did not preserve the cURL command for the second page")
    check_width(page)
    body.press("Enter")
    expect(body).to_have_attribute("aria-pressed", "true")
    expect(curl).to_have_attribute("aria-pressed", "false")
    expect(output).to_have_text(response)
    page.locator("#copy-call").press("Space")
    if page.evaluate("window.copied") != response:
        raise ValueError("Copy did not preserve the response for the second page")


def check_records(page: Page) -> None:
    open_tab(page, "overview")
    expect(page.locator("#tab-overview")).to_contain_text("200")
    check_width(page)
    open_tab(page, "records")
    page.locator("#entity-pick").select_option("task")
    expect(page.locator("#records-out")).to_contain_text("task-0001")
    check_width(page)


def check_fault(page: Page) -> None:
    open_tab(page, "endpoints")
    current_path = page.locator("#path").inner_text()
    page.locator("#add-rule").click()
    expect(page.locator("#f-path")).to_have_value("/tasks")
    page.locator("#f-mode").select_option("status")
    page.locator("#f-status").fill("429")
    page.locator("#f-after").fill("0")
    page.locator("#f-times").fill("1")
    page.locator("#f-add").click()
    expect(page.locator("#faults-out")).to_contain_text("429")
    check_width(page)
    open_tab(page, "endpoints")
    expect(page.locator("#path")).to_have_text(current_path)
    send = page.locator("#send")
    status = page.locator("#result-status")
    send.click()
    expect(status).to_contain_text("429")
    check_width(page)
    send.click()
    expect(status).to_contain_text("200")
    expect(page.locator("#endpoint-out")).to_contain_text("task-0004")
    expect(page.locator("#path")).to_have_text(current_path)
    page.locator("#prev-page").press("Space")
    expect(page.locator("#endpoint-out")).to_contain_text("task-0001")
    page.locator("#endpoints [data-hit='2']").click()
    page.locator("#variables input").fill("task-0003")
    send.click()
    expect(page.locator("#endpoint-out")).to_contain_text("task-0003")
    page.locator("#curl-tab").click()
    expect(page.locator("#endpoint-out")).to_contain_text("/api/v1/tasks/task-0003")


def check_spec(page: Page) -> None:
    open_tab(page, "spec")
    page.locator("#spec-load-current").click()
    draft = page.locator("#spec-in")
    expect(draft).to_have_value(re.compile("/tasks"))
    validate = page.locator("#spec-check")
    output = page.locator("#spec-out")
    validate.click()
    expect(output).to_contain_text("3 endpoints")
    check_width(page)
    draft.fill("{bad")
    validate.click()
    expect(output).to_contain_text(re.compile("line 1|expecting property name", re.IGNORECASE))
    check_width(page)


def check_builder(page: Page, url: str, calls: list[str]) -> None:
    running = page.request.get(f"{url}/api/spec").json()
    builder = page.locator("#spec-builder-mode")
    builder.click()
    download = page.locator("#download-spec")
    edit = page.locator("#edit-spec")
    preview = page.locator("#spec-preview")
    sample = page.locator("#sample-response")
    expect(download).to_be_enabled()
    check_width(page)
    calls.clear()
    sample.fill('{"items": [')
    expect(page.locator("#builder-error")).to_contain_text("Line 1")
    expect(download).to_be_disabled()
    expect(edit).to_be_disabled()
    expect(page.locator("#run-spec")).to_be_disabled()
    expect(preview).to_be_empty()
    sample.fill('{"items":[{"id":5}],"data":{"results":[{"id":6,"label":"private-sample"}]}}')
    page.locator("#record-path").select_option("data.results")
    page.locator("#mock-path").fill("/v1/widgets")
    page.locator("#mock-count").fill("4")
    page.locator("#format-response").click()
    expect(download).to_be_enabled()
    check_width(page)
    with page.expect_download() as event:
        download.click()
    file = event.value
    assert file.suggested_filename == "spec.json"
    text = file.path().read_text()
    assert "private-sample" not in text
    spec = json.loads(text)
    assert spec == json.loads(preview.inner_text())
    assert spec["entities"][0]["count"] == 4
    assert spec["endpoints"][0]["path"] == "/v1/widgets"
    assert spec["endpoints"][0]["envelope"]["items"] == "data.results"
    assert not calls, f"Unexpected requests while inferring a spec: {calls}"

    # Keep the draft from check_spec until its replacement is confirmed.
    draft = page.locator("#spec-in")
    page.once("dialog", lambda dialog: dialog.dismiss())
    edit.click()
    expect(draft).to_have_value("{bad")
    page.once("dialog", lambda dialog: dialog.accept())
    edit.click()
    expect(draft).to_be_visible()
    assert json.loads(draft.input_value()) == spec
    page.locator("#spec-check").click()
    save = page.locator("#save-draft")
    expect(save).to_be_visible()
    with page.expect_download() as event:
        save.click()
    assert json.loads(event.value.path().read_text()) == spec
    draft.fill("{}")
    expect(save).to_be_hidden()
    builder.click()
    expect(page.locator("#record-path")).to_have_value("data.results")
    assert page.request.get(f"{url}/api/spec").json() == running


def check_live_spec(page: Page, url: str, calls: list[str]) -> None:
    origin = url.removesuffix("/_datathor")
    original = page.request.get(f"{url}/api/summary").json()
    preview = json.loads(page.locator("#spec-preview").inner_text())
    sample = page.locator("#sample-response").input_value()
    editor = page.locator("#spec-editor-mode")
    draft = page.locator("#spec-in")
    restore = page.locator("#restore-spec")

    editor.click()
    draft.fill("{}")
    page.locator("#run-draft").click()
    expect(page.locator("#problem")).to_be_visible()
    expect(draft).to_have_value("{}")
    assert page.request.get(f"{url}/api/summary").json() == original
    check_width(page)

    page.locator("#spec-builder-mode").click()
    calls.clear()
    with page.expect_request(f"{url}/api/run") as event:
        page.locator("#run-spec").click()
    expect(restore).to_be_visible()
    try:
        assert event.value.post_data_json == preview
        expect(page.locator("#tab-endpoints")).to_be_visible()
        expect(page.locator("#problem")).to_be_hidden()
        expect(page.locator("#mock")).to_have_text("widgets")
        expect(page.locator("#seed")).to_have_text("42")
        expect(page.locator("#base-url")).to_have_text(origin)
        expect(page.locator("#path")).to_have_text("/v1/widgets")
        expect(page.locator("#endpoints [data-hit]")).to_have_count(1)
        expect(page.locator("#endpoint-out")).to_contain_text("curl")
        assert f"{origin}/v1/widgets" not in calls
        check_width(page)

        page.locator("#send").click()
        expect(page.locator("#result-status")).to_contain_text("200")
        response = json.loads(page.locator("#endpoint-out").inner_text())
        assert response == page.request.get(f"{origin}/v1/widgets", fail_on_status_code=True).json()
        rows = response["data"]["results"]
        assert len(rows) == 4
        open_tab(page, "records")
        expect(page.locator("#entity-pick")).to_have_value("widgets")
        expect(page.locator("#records-out")).to_contain_text(rows[0]["label"])
        open_tab(page, "faults")
        expect(page.locator("#f-path")).to_have_value("/v1/widgets")
        open_tab(page, "overview")
        expect(page.locator("#entities")).to_contain_text("widgets")
        expect(page.locator("#auth")).not_to_contain_text("/oauth/token")
        check_width(page)

        open_tab(page, "spec")
        expect(page.locator("#sample-response")).to_have_value(sample)
        expect(draft).to_have_value("{}")
        editor.click()
        preview.update(name="edited", base_path="/mock")
        draft.fill(json.dumps(preview))
        page.locator("#run-draft").click()
        expect(page.locator("#mock")).to_have_text("edited")
        expect(page.locator("#base-url")).to_have_text(origin + "/mock")
        expect(page.locator("#path")).to_have_text("/mock/v1/widgets")
        page.locator("#send").click()
        expect(page.locator("#result-status")).to_contain_text("200")
        assert json.loads(page.locator("#endpoint-out").inner_text()) == response
    finally:
        restore.click()
        expect(page.locator("#mock")).to_have_text("demo")

    expect(restore).to_be_hidden()
    expect(page.locator("#base-url")).to_have_text(origin + "/api/v1")
    expect(page.locator("#endpoints [data-hit]")).to_have_count(3)
    require_starter(page, url)
    page.locator("#send").click()
    expect(page.locator("#endpoint-out")).to_contain_text("task-0001")
    check_width(page)


def save_as(page: Page, button: str, name: str) -> None:
    page.locator(button).click()
    page.locator("#saved-name").fill(name)
    check_width(page)
    page.locator("#confirm-save").click()
    expect(page.locator("#save-spec-dialog")).to_be_hidden()
    expect(page.locator("#saved-list [data-saved-id]").filter(has_text=name)).to_be_visible()


@contextmanager
def saved_dashboard(browser: Browser, width: int, home: str, seed: int) -> Iterator[tuple[Page, str]]:
    with server(home=home, seed=seed) as url, browser.new_page(reduced_motion="reduce", viewport={"width": width, "height": 844}) as page:
        page.goto(url)
        expect(page.locator("#seed")).to_have_text(str(seed))
        open_tab(page, "spec")
        page.locator("#spec-saved-mode").click()
        yield page, url
        assert not page.page_errors()


def cancel_then_confirm(page: Page, button: Locator, name: str) -> None:
    page.once("dialog", lambda dialog: dialog.dismiss())
    with page.expect_event("dialog") as prompt:
        button.click()
    assert prompt.value.type == "confirm"
    assert name in prompt.value.message
    expect(button).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    button.click()


def check_saved_specs(browser: Browser, width: int, home: str) -> None:
    with saved_dashboard(browser, width, home, seed=42) as (page, first):
        expect(page.locator("#saved-empty")).to_be_visible()
        save_as(page, "#save-current", "Task tracker")
        page.locator("#spec-builder-mode").click()
        page.locator("#sample-response").fill('[{"id":7,"label":"private-sample"}]')
        page.locator("#mock-path").fill("/widgets")
        page.locator("#mock-count").fill("4")
        preview = json.loads(page.locator("#spec-preview").inner_text())
        with page.expect_request(lambda request: request.url == f"{first}/api/specs" and request.method == "POST") as saved:
            save_as(page, "#save-preview", "Catalog")
        assert "private-sample" not in saved.value.post_data
        assert json.loads(saved.value.post_data_json["spec"]) == preview
        require_starter(page, first)
        page.locator("#saved-list [data-saved-id]").filter(has_text="Catalog").locator("[data-action=run]").click()
        expect(page.locator("#path")).to_have_text("/widgets")
        page.locator("#send").click()
        expect(page.locator("#result-status")).to_contain_text("200")
        rows = json.loads(page.locator("#endpoint-out").inner_text())
        assert len(rows) == 4

    with saved_dashboard(browser, width, home, seed=17) as (page, second):
        assert first != second
        entries = page.locator("#saved-list [data-saved-id]")
        expect(entries).to_have_count(2)
        catalog = entries.filter(has_text="Catalog")
        tracker = entries.filter(has_text="Task tracker")
        check_width(page)
        catalog.locator("[data-action=run]").click()
        expect(page.locator("#tab-endpoints")).to_be_visible()
        expect(page.locator("#seed")).to_have_text("42")
        origin = second.removesuffix("/_datathor")
        expect(page.locator("#base-url")).to_have_text(origin)
        assert page.request.get(f"{origin}/widgets", fail_on_status_code=True).json() == rows

        open_tab(page, "spec")
        tracker.locator("[data-action=run]").click()
        expect(page.locator("#mock")).to_have_text("demo")
        expect(page.locator("#seed")).to_have_text("42")
        expect(page.locator("#base-url")).to_have_text(origin + "/api/v1")
        assert page.request.get(f"{origin}/widgets").status == 404

        open_tab(page, "spec")
        catalog.locator("[data-action=edit]").click()
        draft = page.locator("#spec-in")
        expect(draft).to_be_visible()
        assert json.loads(draft.input_value()) == preview
        preview["entities"][0]["count"] = 2
        draft.fill(json.dumps(preview))
        page.locator("#save-editor").click()
        expect(page.locator("#saved-name")).to_have_value("Catalog")
        cancel_then_confirm(page, page.locator("#confirm-save"), "Catalog")
        expect(page.locator("#save-spec-dialog")).to_be_hidden()
        expect(entries).to_have_count(2)
        catalog.locator("[data-action=run]").click()
        expect(page.locator("#path")).to_have_text("/widgets")
        assert page.request.get(f"{origin}/widgets", fail_on_status_code=True).json() == rows[:2]

        open_tab(page, "spec")
        expect(catalog.get_by_text("Running", exact=True)).to_be_visible()
        cancel_then_confirm(page, catalog.locator("[data-action=delete]"), "Catalog")
        expect(entries).to_have_count(1)
        expect(tracker).to_be_visible()
        assert page.request.get(f"{origin}/widgets", fail_on_status_code=True).json() == rows[:2]
        page.locator("#restore-spec").click()
        expect(page.locator("#seed")).to_have_text("17")


def check_paging_styles(page: Page, url: str) -> None:
    page.goto(url)
    routes = page.request.get(f"{url}/api/summary").json()["endpoints"]
    reference = page.request.get(f"{url}/api/records/event").json()["rows"]
    if len(reference) != 47:
        raise ValueError("Expected 47 events in pagination-styles.json")
    for index, route in enumerate(routes):
        if "{" in route["url"]:
            continue  # The next_route response links to this continuation endpoint.
        page.locator(f"#endpoints [data-hit='{index}']").click()
        if route["style"] != "none":
            page.locator("#page-size").fill("10")
        rows = []
        for number in range(6):
            page.locator("#next-page" if number else "#send").click()
            expect(page.locator("#result-status")).to_contain_text("200")
            if number == 1 and route["style"] == "next_route":
                page.locator("#add-rule").click()
                expect(page.locator("#f-path")).to_have_value("/events/query/{cursor}")
                open_tab(page, "endpoints")
            batch = json.loads(page.locator("#endpoint-out").inner_text())
            if not isinstance(batch, list):
                for key in route["items_path"].split("."):
                    batch = batch[key]
            rows.extend(batch)
            if not page.locator("#next-page").is_visible():
                break
        else:
            raise ValueError(f"{route['url']} still has a next page")
        if rows != reference:
            raise ValueError(f"{route['url']} returned different records or a different order")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the dashboard in Chrome. This adds a one-shot rate limit, runs temporary specs and restores the demo.")
    parser.add_argument("url", nargs="?", type=dashboard_url, help="Reuse a dedicated local datathor serve --seed 42 instance. By default the check starts and stops its own demo.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as home, server(args.url, home=home) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for width in (390, 1440):
            page = browser.new_page(reduced_motion="reduce", viewport={"width": width, "height": 844})
            errors: list[Exception] = []
            page.on("pageerror", errors.append)
            require_starter(page, url)
            calls: list[str] = []
            page.on("request", lambda request, log=calls: log.append(request.url))
            page.goto(url)
            expect(page.locator("#endpoint-out")).to_contain_text("curl")
            if any("/api/v1/" in call or "/api/records/" in call or "/oauth/token" in call for call in calls):
                raise ValueError("Opening the dashboard must not read records or consume a mock response")
            check_pagination(page)
            check_records(page)
            check_fault(page)
            check_spec(page)
            check_builder(page, url, calls)
            check_live_spec(page, url, calls)
            if errors:
                raise ValueError(f"Browser errors at {width}px: {errors}")
            page.close()
        if not args.url:
            for width in (390, 1440):
                with tempfile.TemporaryDirectory() as library:
                    check_saved_specs(browser, width, library)
            example = Path(__file__).resolve().parents[2] / "examples" / "pagination-styles.json"
            with server(None, str(example), home=home) as paging_url:
                check_paging_styles(browser.new_page(), paging_url)
        browser.close()


if __name__ == "__main__":
    main()
