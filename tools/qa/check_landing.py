from __future__ import annotations

import argparse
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


def check_seeds(page: Page) -> None:
    rows = page.locator("#rows")
    collection = page.get_by_role("combobox", name="Preview collection")
    for route, first_column in (("projects", "id"), ("tasks", "taskId")):
        collection.select_option(route)
        expect(page.locator(".sample th").first).to_have_text(first_column)
        first = rows.inner_text()
        for seed in ("17", "89"):
            page.get_by_role("button", name=seed, exact=True).click()
            expect(rows).not_to_have_text(first, use_inner_text=True)
        page.get_by_role("button", name="42", exact=True).click()
        expect(rows).to_have_text(first, use_inner_text=True)


COMMANDS = {"start": ("start", "read", "fault"), "examples": ("events", "limit", "verify")}


def check_commands(page: Page) -> None:
    for section, steps in COMMANDS.items():
        terminal = page.locator(f"#{section} .terminal")
        first = terminal.get_by_role("radio").first
        first.check()
        for index, name in enumerate(steps):
            if index:
                terminal.get_by_role("radio", checked=True).press("ArrowRight")
            expect(terminal.locator("pre:visible")).to_have_count(1)
            expect(page.locator(f"#{name}-code")).to_be_visible()
        first.check()


def check_copy(page: Page) -> None:
    # Avoid changing the user's clipboard.
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => {window.copied = text;}}})")
    for section, steps in COMMANDS.items():
        terminal = page.locator(f"#{section} .terminal")
        for index, code in enumerate(steps):
            terminal.get_by_role("radio").nth(index).check()
            button = terminal.get_by_role("button")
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
            check_commands(page)
            check_copy(page)
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                raise ValueError(f"Horizontal overflow at {width}px")
        fallback = browser.new_page(java_script_enabled=False)
        fallback.goto(args.url)
        link = fallback.get_by_role("figure", name="Interactive task sync replay").get_by_role("link", name="Test a retry")
        expect(link).to_have_attribute("href", "#examples")
        with fallback.expect_download() as event:
            fallback.get_by_role("link", name="Download the events spec").click()
        if event.value.suggested_filename != "pagination-styles.json":
            raise ValueError("Unexpected spec filename")
        fallback.get_by_role("link", name="Follow the retry test").click()
        expect(fallback.locator("#retry-page-two")).to_be_in_viewport()
        fallback.go_back()
        check_commands(fallback)
        fallback.close()
        if args.preview:
            share_preview(page, args.preview)
        browser.close()


if __name__ == "__main__":
    main()
