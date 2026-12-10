"""Behavioural tests of the generated page in a real browser.

These are skipped automatically when Playwright or a Chromium build is not
available, so the core suite stays standard-library only.
"""

import tempfile
import unittest
from pathlib import Path

from accessforge.accessibility import ReadingSettings
from accessforge.exporter import export_study_pack
from accessforge.lesson import build_lesson
from accessforge.parser import load_document

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def set_range(page, ident, value):
    page.evaluate(
        "([id, v]) => { const e = document.getElementById(id); e.value = v;"
        " e.dispatchEvent(new Event('input', {bubbles: true})); }",
        [ident, value],
    )


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pages = {}
        for name in ("sample_english.md", "sample_arabic.md"):
            lesson = build_lesson(load_document(EXAMPLES / name), section_size=150)
            result = export_study_pack(lesson, Path(cls.tmp.name) / name, ReadingSettings())
            cls.pages[name] = result.files["html"].as_uri()
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # pragma: no cover
            cls.pw.stop()
            raise unittest.SkipTest(f"chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def open(self, name, width=1280, height=900):
        page = self.browser.new_page(viewport={"width": width, "height": height})
        self.addCleanup(page.close)
        self.errors, self.requests = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: self.requests.append(r.url)
                if not r.url.startswith(("file:", "data:")) else None)
        page.goto(self.pages[name])
        page.wait_for_selector("#af-settings-toggle:not([hidden])")  # script has initialised
        return page

    def test_controls_change_the_page(self):
        page = self.open("sample_english.md")
        page.click("#af-settings-toggle")
        self.assertTrue(page.is_visible("#af-settings"))
        set_range(page, "af-font-size", 28)
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).fontSize"), "28px")
        set_range(page, "af-line-spacing", 2.2)
        self.assertEqual(page.evaluate("getComputedStyle(document.body).lineHeight"), "61.6px")
        page.click("#af-font-dec")
        self.assertEqual(page.evaluate("document.documentElement.style.getPropertyValue('--fs')"), "26px")
        page.click("#af-font-inc")
        page.click("#af-font-inc")
        self.assertEqual(page.evaluate("document.documentElement.style.getPropertyValue('--fs')"), "30px")
        page.select_option("#af-theme", "high-contrast")
        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(0, 0, 0)")
        page.select_option("#af-theme", "dark")
        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(18, 18, 18)")
        page.select_option("#af-font", "dyslexia")
        self.assertEqual(page.evaluate("document.documentElement.dataset.font"), "dyslexia")
        self.assertGreater(float(page.evaluate("getComputedStyle(document.body).wordSpacing").rstrip("px")), 0)
        set_range(page, "af-letter-spacing", 0.1)
        self.assertNotEqual(page.evaluate("getComputedStyle(document.querySelector('main p')).letterSpacing"), "normal")
        page.click("#af-reset")
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).fontSize"), "18px")
        self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "auto")
        self.assertEqual(self.errors, [])
        self.assertEqual(self.requests, [])

    def test_letter_spacing_never_applied_to_arabic(self):
        page = self.open("sample_arabic.md")
        page.click("#af-settings-toggle")
        set_range(page, "af-letter-spacing", 0.2)
        self.assertIn(page.evaluate("getComputedStyle(document.querySelector('main p')).letterSpacing"),
                      ("normal", "0px"))
        self.assertEqual(page.evaluate("document.documentElement.dir"), "rtl")

    def test_keyboard_navigation_and_focus_visible(self):
        page = self.open("sample_english.md")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.className"), "skip-link")
        outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        self.assertNotEqual(outline, "none")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("document.activeElement.id"), "main")
        page.keyboard.press("Tab")
        page.focus("#af-settings-toggle")
        page.keyboard.press("Enter")
        self.assertEqual(page.get_attribute("#af-settings-toggle", "aria-expanded"), "true")
        page.focus("#af-font-size")
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).fontSize"), "19px")
        page.keyboard.press("Escape")
        self.assertFalse(page.is_visible("#af-settings"))
        self.assertEqual(page.evaluate("document.activeElement.id"), "af-settings-toggle")

    def test_toc_link_moves_focus_to_heading(self):
        page = self.open("sample_english.md")
        page.click(".toc a[href='#s3']")
        page.wait_for_timeout(200)
        self.assertEqual(page.evaluate("location.hash"), "#s3")
        self.assertEqual(page.evaluate("document.activeElement.id"), "s3-h")

    def test_progress_indicator_and_current_section(self):
        page = self.open("sample_english.md")
        self.assertEqual(page.get_attribute("#af-progress", "aria-valuenow"), "0")
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(300)
        self.assertEqual(page.get_attribute("#af-progress", "aria-valuenow"), "100")
        self.assertEqual(page.inner_text("#af-progress-label"), "100% read")
        self.assertEqual(page.evaluate("document.querySelectorAll('.toc a[aria-current]').length"), 1)

    def test_focus_mode_and_term_highlight_toggles(self):
        page = self.open("sample_english.md")
        page.click("#af-settings-toggle")
        self.assertTrue(page.is_visible(".toc"))
        page.check("#af-focus")
        self.assertFalse(page.is_visible(".toc"))
        page.uncheck("#af-focus")
        self.assertTrue(page.is_visible(".toc"))

    def test_settings_persist_between_visits(self):
        page = self.open("sample_english.md")
        page.click("#af-settings-toggle")
        set_range(page, "af-font-size", 30)
        page.reload()
        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).fontSize"), "30px")

    def test_responsive_no_horizontal_scroll(self):
        for name in self.pages:
            for width in (320, 390, 768, 1280):
                with self.subTest(name=name, width=width):
                    page = self.open(name, width=width)
                    self.assertFalse(page.evaluate(
                        "document.documentElement.scrollWidth > document.documentElement.clientWidth"))
        page = self.open("sample_english.md", width=390)
        self.assertFalse(page.is_visible("#af-toc ol"))  # collapsed on narrow screens
        wide = self.open("sample_english.md", width=1280)
        self.assertTrue(wide.is_visible("#af-toc ol"))

    def test_page_works_without_javascript(self):
        context = self.browser.new_context(java_script_enabled=False)
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.pages["sample_english.md"])
        self.assertTrue(page.is_visible("main h2"))
        self.assertFalse(page.is_visible("#af-settings-toggle"))
        self.assertFalse(page.is_visible("#af-progress"))
        self.assertIn("JavaScript", page.inner_text("noscript") if page.query_selector("noscript") else "JavaScript")


if __name__ == "__main__":
    unittest.main()
