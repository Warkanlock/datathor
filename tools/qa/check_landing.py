from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from playwright.sync_api import expect, sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import Page


def check_replay(page: Page) -> None:
    action = page.locator("#retry")
    count = page.locator("#count")
    for code in (429, 503, 200):
        page.get_by_role("button", name=str(code)).press("Space")
        expect(page.get_by_role("status").filter(has_text=f"HTTP {code}")).to_have_count(1)
        if code != 200:
            expect(count).to_have_text("10 of 28 tasks")
            action.press("Enter")
        expect(count).to_have_text("20 of 28 tasks")
        action.press("Enter")
        expect(count).to_have_text("28 of 28 tasks")
        action.press("Enter")
        expect(count).to_have_text(f"{20 if code == 200 else 10} of 28 tasks")


def check_seed_switch(page: Page) -> None:
    rows = page.locator("#sample-table tbody:visible")
    expect(rows.locator("tr")).to_have_count(3)
    original = rows.inner_text()
    expect(rows).to_contain_text("project-0020")
    for seed, project in (("17", "project-0013"), ("89", "project-0010")):
        page.get_by_role("radio", name=seed, exact=True).check()
        expect(rows).to_contain_text(project)
    page.get_by_role("radio", name="42", exact=True).check()
    expect(rows).to_have_text(original, use_inner_text=True)


def check_seeds(page: Page) -> None:
    check_seed_switch(page)
    lab = page.locator(".seed-lab")
    rows = lab.locator("tbody")
    route = lab.get_by_role("combobox", name="Preview collection")
    for collection, first_id, next_id in (("projects", "project-0001", "project-0004"), ("tasks", "task-0001", "task-0004")):
        route.select_option(collection)
        expect(rows.locator("td").first).to_have_text(first_id)
        first = rows.inner_text()
        lab.get_by_role("radio", name="42").press("ArrowRight")
        expect(lab.locator(".changed").first).to_be_visible()
        expect(rows).not_to_have_text(first, use_inner_text=True)
        lab.get_by_role("radio", name="42").check()
        expect(rows).to_have_text(first, use_inner_text=True)
        lab.get_by_role("button", name="Next page").click()
        expect(rows.locator("td").first).to_have_text(next_id)
        lab.get_by_role("radio", name="89").check()
        expect(rows.locator("td").first).to_have_text(next_id)
        lab.get_by_role("button", name="Previous page").click()
        lab.get_by_role("radio", name="42").check()
        expect(rows).to_have_text(first, use_inner_text=True)


def check_rate_limit(page: Page) -> None:
    lab = page.locator(".seed-lab")
    lab.get_by_role("button", name="JSON", exact=True).click()
    preview = lab.locator("pre")
    cursor = json.loads(preview.inner_text())["pageInfo"]["nextPageCursor"]
    lab.get_by_role("button", name="Fail page 2").click()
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
    lab.get_by_role("button", name="Fail page 3").click()
    expect(lab.locator("tbody td").first).to_have_text("task-0004")
    lab.get_by_role("radio", name="17").check()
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
    lab = page.locator(".seed-lab")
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
    """Capture the original replay with the wordmark in place of the release link."""
    page.set_viewport_size({"width": 1200, "height": 630})
    page.reload()
    page.locator(".mast").evaluate("header => { document.querySelector('.version').replaceWith(header.querySelector('.brand')); header.remove(); }")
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
        for width in (390, 1440):
            page.set_viewport_size({"width": width, "height": 844})
            page.goto(args.url)
            check_replay(page)
            check_seeds(page)
            check_rate_limit(page)
            check_commands(page)
            check_dashboard_preview(page)
            check_walkthrough(page)
            check_copy(page)
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                raise ValueError(f"Horizontal overflow at {width}px")
        missing = browser.new_page(reduced_motion="reduce")
        missing.route("**/playground-data.js*", lambda route: route.abort())
        missing.goto(args.url)
        expect(missing.locator("#collection")).to_be_hidden()
        check_seed_switch(missing)
        missing.close()
        fallback = browser.new_page(java_script_enabled=False)
        fallback.goto(args.url)
        check_seed_switch(fallback)
        link = fallback.get_by_role("figure", name="Interactive task sync replay").get_by_role("link", name="See an example")
        expect(link).to_have_attribute("href", "#examples")
        check_dashboard_preview(fallback, scripts=False)
        check_walkthrough(fallback, scripts=False)
        check_commands(fallback)
        fallback.close()
        if args.preview:
            share_preview(page, args.preview)
        browser.close()


if __name__ == "__main__":
    main()
