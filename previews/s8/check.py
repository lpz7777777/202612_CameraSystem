"""Exercise the offline S8 dashboard preview with Chrome and Python Playwright."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    here = Path(__file__).resolve().parent
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("requestfailed", lambda request: errors.append(request.url))
        page.on("request", lambda req: None if req.url.startswith("file:") else errors.append(req.url))
        page.goto((here / "index.html").as_uri())
        page.evaluate("Promise.all([...document.images].map(img => img.decode()))")
        design = page.locator("#design")
        press = page.keyboard.press

        def frame(filename):
            src = "screens/" + filename
            expect(design).to_have_attribute("src", src)
            expect(page.locator("#original")).to_have_attribute("href", src)
            design.evaluate("img => img.decode()")
            assert design.evaluate("img => [img.naturalWidth, img.naturalHeight]") == [720, 480]

        for index, code in enumerate("ACE", 1):
            press(str(index))
            frame(code + ".png")
            for suffix in ("-partial-f5.6", "-partial-f16", "-partial-f1.4-auto", ""):
                press("ArrowDown")
                frame(code + suffix + ".png")

        for index in range(1, 11):
            press("]")
            frame(f"C-stock-{index:02d}.png" if index < 10 else "C.png")
            expect(page.locator("#film")).to_have_value(str(index % 10))
        press("[")
        frame("C-stock-09.png")
        press("f")
        expect(page.locator("#full")).to_have_attribute("aria-pressed", "true")
        press("Escape")
        expect(page.locator("#back")).to_have_attribute("aria-pressed", "true")
        assert not errors, errors
        browser.close()
    print("PASS: local S8 assets, A/C/E, four lens presets, ten stocks, full view and original links.")


if __name__ == "__main__":
    main()
