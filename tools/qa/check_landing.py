from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import Page


def check_replay(page: Page) -> None:
    action = page.locator("#retry")
    count = page.locator("#count")
    for code in (429, 503, 200):
        page.locator(".tester").get_by_role("button", name=str(code)).press("Space")
        expect(page.locator("#request-count")).to_have_text("2 REQUESTS")
        expect(page.get_by_role("status").filter(has_text=f"HTTP {code}")).to_have_count(1)
        if code != 200:
            expect(count).to_have_text("10 of 28 tasks")
            action.press("Enter")
        expect(count).to_have_text("20 of 28 tasks")
        action.press("Enter")
        expect(count).to_have_text("28 of 28 tasks")
        expect(page.locator("#detail")).to_have_text("All rows match")
        expect(page.locator("#request-count")).to_have_text("3 REQUESTS" if code == 200 else "4 REQUESTS")
        action.press("Enter")
        expect(count).to_have_text(f"{20 if code == 200 else 10} of 28 tasks")


def check_width(page: Page) -> None:
    if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
        raise ValueError(f"Horizontal overflow at {page.viewport_size['width']}px")


def check_navigation(page: Page) -> None:
    page.evaluate("document.fonts.ready")
    check_width(page)
    if page.locator("a:not(footer a), button:not(footer button)").count() > 30:
        raise ValueError("The landing page has more than 30 links and buttons outside the footer")
    if page.locator(".comparison").evaluate("el => el.getBoundingClientRect().bottom > 2 * innerHeight"):
        raise ValueError("The retry comparison must fit within one scroll")
    menu = page.locator(".menu")
    launch = page.locator(".mast .launch")
    expect(launch).to_have_text("Start a mock API")
    page.locator(".hero .primary").click()
    expect(page.locator("#start-code")).to_be_in_viewport()
    for target in ("playground", "how", "uses", "faq", "start"):
        if target == "start":
            launch.click()
        else:
            if menu.is_visible():
                menu.click()
            page.locator(f'#nav a[href="#{target}"]').click()
        heading = page.locator(f"#{target} h2")
        expect(heading).to_be_in_viewport(ratio=1)
        if heading.bounding_box()["y"] < page.locator(".mast").evaluate("el => el.getBoundingClientRect().bottom"):
            raise ValueError(f"Sticky navigation covers {target}")
        expect(launch).to_be_in_viewport(ratio=1)
        launch.click()
        expect(page.locator("#start-code")).to_be_in_viewport(ratio=1)
        check_width(page)


def check_builder(page: Page) -> None:
    builder = page.locator("#spec-builder")
    sample = builder.get_by_label("Sample response")
    preview = builder.locator("#spec-preview")
    download = builder.get_by_role("button", name="Download spec.json")
    copy = builder.get_by_role("button", name="Copy spec")
    summary = builder.locator("#spec-summary")
    toggle = builder.locator("#toggle-spec")
    expect(summary).to_have_text("5 fields found. Spec ready.")
    expect(preview).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    with page.expect_download() as event:
        download.click()
    initial = json.loads(event.value.path().read_text(encoding="utf-8"))
    if initial["endpoints"][0]["path"] != "/tasks" or "title" not in initial["entities"][0]["fields"]:
        raise ValueError("The example must infer tasks, including the title")
    toggle.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_have_text("Hide spec")
    expect(preview).to_be_visible()
    expect(preview).to_contain_text("iso_datetime")
    check_width(page)
    sample.fill('{"data":[{"id":5,"email":"one@example.org"}],"other":[{"id":2}]}')
    builder.get_by_label("Endpoint path").fill("/v1/people")
    builder.get_by_label("Records", exact=True).fill("12")
    builder.get_by_role("button", name="Format").click()
    source = builder.get_by_label("Read from")
    source.select_option("other")
    expect(summary).to_have_text("1 field found. Spec ready.")
    expect(preview).not_to_contain_text("email")
    source.select_option("data")
    expect(summary).to_have_text("2 fields found. Spec ready.")
    expect(preview).to_contain_text("email")
    expect(preview).not_to_contain_text("one@example.org")
    copy.click()
    expect(copy).to_have_text("Copied")
    if page.evaluate("window.copied") != preview.text_content():
        raise ValueError("The spec button must copy the displayed JSON")
    with page.expect_download() as event:
        download.click()
    file = event.value
    spec = json.loads(file.path().read_text(encoding="utf-8"))
    if file.suggested_filename != "spec.json" or spec != json.loads(preview.text_content()):
        raise ValueError("The download must contain the displayed spec")
    route = spec["endpoints"][0]
    if route["path"] != "/v1/people" or route["envelope"]["items"] != "data" or spec["entities"][0]["count"] != 12:
        raise ValueError("The download must use the selected route, collection and record count")
    sample.fill('{"id":1,}')
    expect(builder.locator("#builder-error")).to_contain_text("trailing comma")
    expect(download).to_be_disabled()
    expect(copy).to_be_disabled()
    expect(preview).to_be_empty()
    sample.fill('{"id":1}')
    expect(download).to_be_enabled()
    expect(preview).to_contain_text("/v1/people/{id}")
    builder.get_by_role("button", name="Clear").click()
    expect(download).to_be_disabled()
    builder.get_by_role("button", name="Use example").click()
    expect(preview).to_contain_text("/tasks")
    toggle.press("Space")
    expect(preview).to_be_hidden()
    expect(toggle).to_have_text("Show spec")
    expect(summary).to_have_text("5 fields found. Spec ready.")
    expect(download).to_be_enabled()


def check_landing(page: Page) -> None:
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => {window.copied = text;}}})")
    check_builder(page)
    comparison = page.locator(".comparison")
    expected = comparison.get_by_role("row", name="Expected").get_by_role("cell")
    saved = comparison.get_by_role("row", name="Saved").get_by_role("cell")
    status = comparison.get_by_role("status")
    retry = comparison.get_by_role("button", name="Retry with the same cursor and filter")
    expect(expected).to_have_text(["8", "9", "10", "11", "12", "13"])
    expect(saved).to_have_text(["8", "9", "10", "10", "12", "13"])
    expect(comparison).to_contain_text("27 unique tasks")
    expect(status).to_contain_text("The next task is missing")
    retry.press("Space")
    expect(saved).to_have_text(expected.all_text_contents())
    expect(comparison).to_contain_text("28 rows saved")
    expect(comparison).to_contain_text("28 unique tasks")
    expect(status).to_have_text("All 28 tasks match the mock.")
    comparison.get_by_role("button", name="Replay the bug").click()
    expect(retry).to_be_focused()
    expect(saved).to_have_text(["8", "9", "10", "10", "12", "13"])
    expect(comparison).to_contain_text("28 rows saved")
    expect(comparison).to_contain_text("27 unique tasks")
    expect(status).to_contain_text("The next task is missing")
    expect(page.locator("#faq")).to_contain_text("cannot import OpenAPI directly")
    page.locator('#faq a[href="#how"]').click()
    expect(page.locator("#how")).to_be_in_viewport()
    page.locator(".mast .launch").click()
    expect(page.locator("#start-code")).to_be_in_viewport()
    page.locator("#copy").click()
    expect(page.locator("#copy")).to_have_text("Copied")
    if page.evaluate("window.copied") != "uvx datathor serve":
        raise ValueError("The launch button must copy only the command")
    check_width(page)
    page.get_by_role("link", name="Walkthrough", exact=True).click()
    expect(page.locator(".api-lab")).to_be_visible()


def check_collections(page: Page) -> None:
    lab = page.locator(".api-lab")
    rows = lab.locator("tbody:visible")
    expect(lab.get_by_role("radio")).to_have_count(2)
    for name, first in (("Projects", "project-0001"), ("Tasks", "task-0001")):
        lab.get_by_role("radio", name=name).check()
        expect(lab.locator("#sample-route span:visible")).to_have_text(f"/api/v1/{name.lower()}")
        expect(rows.locator("tr")).to_have_count(3)
        expect(rows.locator("td").first).to_have_text(first)


def check_project_links(page: Page) -> None:
    lab = page.locator(".api-lab")
    rows = lab.locator("tbody:visible")
    next_page = lab.get_by_role("button", name="Next page")
    previous = lab.get_by_role("button", name="Previous page")
    for task, project in (("task-0001", "project-0020"), ("task-0004", "project-0010")):
        expect(rows.locator("td").first).to_have_text(task)
        before = rows.inner_text()
        link = rows.get_by_role("button", name=project)
        link.click()
        expect(lab.get_by_role("radio", name="Projects")).to_be_checked()
        expect(rows.locator('[aria-current="true"] td').first).to_have_text(project)
        matching_page = rows.inner_text()
        next_page.click()
        expect(rows).not_to_have_text(matching_page, use_inner_text=True)
        previous.click()
        expect(rows).to_have_text(matching_page, use_inner_text=True)
        lab.get_by_role("button", name=f"Back to {task}").click()
        expect(link).to_be_focused()
        expect(rows).to_have_text(before, use_inner_text=True)
        next_page.click()
    check_collections(page)


def check_rate_limit(page: Page) -> None:
    lab = page.locator(".api-lab")
    lab.get_by_role("button", name="JSON", exact=True).click()
    preview = lab.locator("pre")
    cursor = json.loads(preview.inner_text())["pageInfo"]["nextPageCursor"]
    lab.get_by_role("button", name="Hit rate limit").click()
    expect(lab.locator(".sample-status")).to_have_text("429")
    expect(lab.locator("#sample-param")).to_have_text(f"page-cursor={cursor}")
    expect(preview).to_contain_text("datathor fault returned status 429")
    retry = lab.get_by_role("button", name="Retry page 2")
    expect(retry).to_be_disabled()
    retry.click()
    expect(lab.locator(".sample-status")).to_have_text("200 OK")
    expect(lab.locator("#sample-param")).to_have_text(f"page-cursor={cursor}")
    expect(preview).to_contain_text("task-0004")
    lab.get_by_role("button", name="Table").click()
    lab.get_by_role("button", name="Hit rate limit").click()
    expect(lab.locator("tbody:visible td").first).to_have_text("task-0004")
    lab.get_by_role("radio", name="Projects").check()
    expect(lab.get_by_role("button", name="Next page")).to_be_enabled()
    expect(lab.locator(".sample-status")).to_have_text("200 OK")


COMMANDS = ("start", "read", "fault")


def check_commands(page: Page) -> None:
    terminal = page.locator("#start .terminal")
    first = terminal.get_by_role("radio").first
    first.check()
    for index, name in enumerate(COMMANDS):
        if index:
            terminal.get_by_role("radio", checked=True).press("ArrowRight")
        expect(terminal.locator("pre:visible")).to_have_count(1)
        expect(page.locator(f"#{name}-code")).to_be_visible()
    first.check()


def check_dashboard_preview(page: Page, *, scripts: bool = True) -> None:
    preview = page.get_by_role("link", name="Preview the dashboard")
    expect(preview).to_have_attribute("href", re.compile(r"^\./task-0001\.png\?v=[a-f0-9]{12}$"))
    if not scripts:
        return
    preview.click()
    dialog = page.get_by_role("dialog", name="Dashboard preview")
    expect(dialog).to_be_visible()
    image = dialog.locator("img")
    for task in ("task-0001", "task-0003", "task-0002"):
        button = dialog.get_by_role("button", name=task)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(image).to_have_attribute("src", re.compile(rf"/{task}\.png\?v="))
        expect(image).to_have_attribute("alt", re.compile(task))
        image.evaluate("img => img.decode()")
    if page.viewport_size["width"] < 1000:
        dialog.get_by_role("button", name="Zoom in").click()
        expect(image).to_have_css("width", "960px")
        dialog.get_by_role("button", name="Zoom out").click()
        expect(image).not_to_have_css("width", "960px")
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    expect(preview).to_be_focused()


def check_walkthrough(page: Page, *, scripts: bool = True) -> None:
    example = page.locator("#examples")
    with page.expect_download() as event:
        example.get_by_role("link", name="Download tasks.py").click()
    file = event.value
    if file.suggested_filename != "tasks.py" or file.path().read_text(encoding="utf-8").rstrip() != example.locator("#client-code").text_content():
        raise ValueError("The Python download and displayed code differ")
    if example.locator("#toggle-client").is_visible():
        example.get_by_role("button", name="Show code").click()
        expect(example.locator("#client-code")).to_be_visible()
        example.get_by_role("button", name="Hide code").click()
        expect(example.locator("#client-code")).to_be_hidden()
    for task in ("task-0001", "task-0002", "task-0003"):
        example.get_by_role("radio", name=re.compile(task)).check()
        preview = example.locator(".dashboard a:visible")
        expect(preview).to_have_count(1)
        expect(preview.locator(".record-info")).to_have_count(1)
        expect(preview).to_contain_text(f"GET /api/v1/tasks/{task}")
        image = re.compile(rf"/{task}\.png\?v=[a-f0-9]{{12}}$")
        expect(preview.locator("img")).to_have_attribute("src", image)
        if scripts:
            preview.click()
            dialog = example.get_by_role("dialog")
            expect(dialog).to_be_visible()
            expect(dialog.get_by_role("button", name=task)).to_have_attribute("aria-pressed", "true")
            expect(dialog.locator("img")).to_have_attribute("src", image)
            dialog.get_by_role("button", name="Close").click()
            expect(dialog).not_to_be_visible()


def check_copy(page: Page) -> None:
    # Avoid changing the user's clipboard.
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => {window.copied = text;}}})")
    lab = page.locator(".api-lab")
    lab.get_by_role("button", name="JSON", exact=True).click()
    lab.get_by_role("button", name="Copy JSON").click()
    expect(lab.locator("#copy-page")).to_have_text("Copied")
    if page.evaluate("window.copied") != lab.locator("pre").text_content():
        raise ValueError("Copy changed the JSON response")
    for index, code in enumerate((*COMMANDS, "client")):
        if code != "client":
            page.locator("#start .terminal").get_by_role("radio").nth(index).check()
        button = page.locator("#copy-client" if code == "client" else "#copy")
        button.click()
        expect(button).to_have_text("Copied")
        if page.evaluate("window.copied") != page.locator(f"#{code}-code").text_content():
            raise ValueError(f"Copy changed the {code} command")


def share_preview(page: Page, output: Path) -> None:
    """Capture the wordmark and replay without the navigation."""
    page.set_viewport_size({"width": 1200, "height": 630})
    page.reload()
    page.locator(".mast").evaluate("header => { document.querySelector('.pitch').prepend(header.querySelector('.brand')); header.remove(); }")
    page.locator(".hero").evaluate("hero => { hero.style.minHeight = '100vh'; }")
    page.evaluate("document.fonts.ready")
    page.evaluate("window.scrollTo(0, 0)")
    expect(page.locator("#response")).to_have_text("Rate limited")
    page.screenshot(path=output, animations="disabled")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the published page with Chrome and optionally capture the share image.")
    parser.add_argument("url")
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(reduced_motion="reduce")
        for width in (390, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 844})
            page.goto(args.url)
            check_navigation(page)
            check_replay(page)
            check_landing(page)
            check_collections(page)
            check_project_links(page)
            check_rate_limit(page)
            check_commands(page)
            check_dashboard_preview(page)
            check_walkthrough(page)
            check_copy(page)
            check_width(page)
        missing = browser.new_page(reduced_motion="reduce")
        missing.route("**/playground-data.js*", lambda route: route.abort())
        walkthrough = urljoin(args.url, "walkthrough.html")
        missing.goto(walkthrough)
        expect(missing.locator("#next-page")).to_be_hidden()
        check_collections(missing)
        missing.close()
        fallback = browser.new_page(java_script_enabled=False)
        fallback.goto(args.url)
        link = fallback.get_by_role("figure", name="Interactive task sync replay").get_by_role("link", name="See an example")
        expect(link).to_have_attribute("href", "./guides/Test-a-Task-Sync.html")
        expect(fallback.locator("#spec-builder")).to_be_hidden()
        with fallback.expect_download() as event:
            fallback.get_by_role("link", name="Download catalog.json").click()
        if event.value.suggested_filename != "catalog.json" or json.loads(event.value.path().read_text(encoding="utf-8"))["endpoints"][0]["path"] != "/datasets":
            raise ValueError("The example must work without JavaScript")
        expect(fallback.locator("#start-code")).to_have_text("uvx datathor serve")
        expect(fallback.locator(".comparison button")).to_be_hidden()
        expect(fallback.locator(".comparison")).to_contain_text("27 unique tasks")
        expect(fallback.locator(".verdict")).to_contain_text("The next task is missing")
        fallback.goto(walkthrough)
        check_collections(fallback)
        check_dashboard_preview(fallback, scripts=False)
        check_walkthrough(fallback, scripts=False)
        check_commands(fallback)
        fallback.close()
        if args.preview:
            page.goto(args.url)
            share_preview(page, args.preview)
        browser.close()


if __name__ == "__main__":
    main()
