"""Optional browser check. Requires Playwright with Chromium installed."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    page.goto(Path(__file__).with_name("sharing-table.html").resolve().as_uri())
    folder = page.locator("#folder")
    table = page.locator("#table")
    folder.locator("article").first.drag_to(table)
    expect(table.get_by_text("Withdraw")).to_be_visible()
    assert "Internal reminder" not in page.evaluate("JSON.stringify([...offers])")
    page.click("#snug")
    table.locator("article").drag_to(folder)
    expect(folder.locator("article")).to_have_count(2)
    expect(folder.get_by_text("Transcript from Joe")).to_be_visible()
    page.evaluate("act('take','j1')")
    expect(folder.locator("article")).to_have_count(2)
    page.click("#joe")
    expect(folder.locator("article")).to_have_count(2)
    expect(table).to_contain_text("Snug took a copy")
    page.set_viewport_size({"width": 390, "height": 780})
    page.click("#snug")
    page.get_by_text("Offer to Joe").click()
    page.get_by_text("Withdraw").click()
    expect(table).to_contain_text("No offers waiting")
    page.get_by_text("Offer to Joe").click()
    page.click("#joe")
    page.get_by_text("Copy to My Meetings").click()
    expect(folder.get_by_text("Transcript from Snug")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#reset")
    expect(table).not_to_contain_text("took a copy")
    assert not errors, errors
    browser.close()
