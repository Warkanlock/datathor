from __future__ import annotations

import argparse
import json
import re
from typing import TYPE_CHECKING

from playwright.sync_api import expect, sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import Page


def check_editor(page: Page) -> None:
    spec = page.locator('[data-kind="spec"]')
    editor = spec.get_by_role("textbox")
    original = editor.input_value()
    expect(spec.locator(".ok")).to_have_text("No lint issues")
    editor.fill(original.replace('"count": 3', '"count": -1'))
    issue = spec.locator(".issues button")
    expect(issue).to_contain_text("entities.0.count")
    issue.click()
    expect(editor).to_be_focused()
    expect(spec.get_by_text("Routes", exact=True)).to_be_disabled()
    editor.fill(original[:-1])
    expect(spec.get_by_text("Tree", exact=True)).to_be_disabled()
    expect(spec.get_by_text("Format", exact=True)).to_be_disabled()

    changed = original.replace("/devices", "/sensors").replace("inventory", "<img src=x>")
    editor.fill(changed)
    spec.get_by_text("Tree", exact=True).click()
    expect(spec.locator(".visual")).to_contain_text("<img src=x>")
    expect(spec.locator("img")).to_have_count(0)
    spec.get_by_text("Routes", exact=True).click()
    expect(spec.locator(".routes")).to_contain_text("/sensors")
    spec.get_by_text("Format", exact=True).click()
    expect(editor).to_be_visible()
    with page.expect_download() as event:
        spec.get_by_role("button", name="Download devices.json").click()
    download = event.value
    if download.suggested_filename != "devices.json" or json.loads(download.path().read_text(encoding="utf-8")) != json.loads(changed):
        raise ValueError("The download differs from the edited spec.")
    spec.get_by_text("Reset", exact=True).click()
    expect(editor).to_have_value(original)
    response = page.locator('[data-kind="json"]').first
    response.get_by_text("Tree", exact=True).click()
    expect(response.locator(".visual")).to_contain_text("device-0001")


def check_navigation(page: Page) -> None:
    page.keyboard.press("/")
    search = page.get_by_role("searchbox")
    search.fill("endpoint keys")
    search.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/Write-a-Spec\.html#endpoint-keys$"))
    expect(page.locator("#endpoint-keys")).to_be_in_viewport()
    page.get_by_role("button", name="Search documentation").click()
    search.fill("size_param")
    expect(page.locator("#search nav")).to_contain_text("Pagination keys")
    search.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden()
    if page.locator(".library summary").is_visible():
        page.locator(".library summary").click()
    page.get_by_role("navigation", name="Guides", exact=True).get_by_text("Pagination", exact=True).click()
    expect(page.locator("h1")).to_have_text("Pagination")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test documentation search and interactive examples with Chrome.")
    parser.add_argument("url", help="URL of the guides directory")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(reduced_motion="reduce")
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for width in (390, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            page.goto(args.url)
            check_editor(page)
            check_navigation(page)
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                raise ValueError(f"Horizontal overflow at {width}px")
        if errors:
            raise ValueError(errors)
        fallback = browser.new_page(java_script_enabled=False)
        fallback.goto(args.url)
        expect(fallback.locator('[data-kind="bash"] pre').first).to_contain_text("serve --seed 42")
        expect(fallback.locator('[data-kind="spec"] pre')).to_contain_text("/devices")
        expect(fallback.get_by_role("navigation", name="Guides", exact=True)).to_be_visible()
        browser.close()


if __name__ == "__main__":
    main()
