"""Real-browser tests of the web app and the new reading aids.

Skipped automatically when Playwright or Chromium is unavailable.
"""

import threading
import unittest

from accessforge import webapp

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class WebAppBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = webapp.make_server("127.0.0.1", 0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/"
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # pragma: no cover
            cls.pw.stop()
            cls.server.shutdown()
            raise unittest.SkipTest(f"Chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1300, "height": 900}, locale="en")
        self.page = self.context.new_page()
        self.errors = []
        self.requests = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.requests.append(r.url))
        self.page.goto(self.url)

    def tearDown(self):
        self.context.close()

    def load_sample(self, key):
        self.page.click(f"#sample-{key}")
        self.page.wait_for_selector("#preview:not([hidden])")
        self.page.wait_for_function(
            "() => document.getElementById('open-tab').getAttribute('href')"
        )
        return self.page.frame_locator("#preview")

    def test_sample_renders_and_direction_follows_language(self):
        frame = self.load_sample("ar")
        frame.locator("h1").wait_for()
        self.assertEqual(frame.locator("html").get_attribute("dir"), "rtl")
        self.assertEqual(self.page.locator("#input").input_value()[:2], "# ")
        self.load_sample("en")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.frame_locator("#preview").locator("html").get_attribute("dir"), "ltr")
        self.assertEqual(self.errors, [])

    def test_only_local_requests(self):
        self.load_sample("en")
        self.page.click("#tab-insights")
        self.assertTrue(all(u.startswith(self.url.rstrip("/")) or u.startswith("blob:") for u in self.requests), self.requests)

    def test_language_toggle_switches_interface_and_direction(self):
        self.page.click("#lang-toggle")
        self.assertEqual(self.page.get_attribute("html", "dir"), "rtl")
        self.assertIn("أدخل", self.page.inner_text("#in-h"))
        self.page.click("#lang-toggle")
        self.assertEqual(self.page.get_attribute("html", "dir"), "ltr")

    def test_appearance_controls_change_the_page(self):
        self.load_sample("en")
        self.page.select_option("#theme", "high-contrast")
        self.page.wait_for_timeout(900)
        frame = self.page.frame_locator("#preview")
        frame.locator("h1").wait_for()
        self.assertEqual(frame.locator("html").get_attribute("data-theme"), "high-contrast")

    def test_glossary_definition_reaches_lesson(self):
        self.load_sample("en")
        self.page.click("#tab-glossary")
        self.page.fill("#g-term", "photosynthesis")
        self.page.fill("#g-def", "Making food from light.")
        self.page.click("#g-save")
        self.assertEqual(self.page.locator("#g-list li").count(), 1)
        self.page.click("#tab-preview")
        self.page.wait_for_timeout(1000)
        frame = self.page.frame_locator("#preview")
        frame.locator(".term-box").first.wait_for()
        self.assertIn("Making food from light.", frame.locator("main").inner_text())

    def test_insights_show_stats(self):
        self.load_sample("en")
        self.page.click("#tab-insights")
        self.page.wait_for_selector("#insights .stat")
        self.assertGreaterEqual(self.page.locator("#insights .stat").count(), 6)
        self.assertEqual(self.page.get_attribute("#insights [role=meter]", "aria-label")[:7], "Reading")

    def test_tabs_keyboard_navigation(self):
        self.page.focus("#tab-preview")
        self.page.keyboard.press("ArrowRight")
        self.assertEqual(self.page.get_attribute("#tab-insights", "aria-selected"), "true")
        self.page.keyboard.press("End")
        self.assertEqual(self.page.get_attribute("#tab-export", "aria-selected"), "true")

    def test_zip_download(self):
        self.load_sample("en")
        self.page.click("#tab-export")
        with self.page.expect_download() as info:
            self.page.click("#dl-zip")
        self.assertEqual(info.value.suggested_filename, "accessforge-study-pack.zip")

    def test_mobile_has_no_horizontal_scroll(self):
        ctx = self.browser.new_context(viewport={"width": 360, "height": 740}, is_mobile=True)
        page = ctx.new_page()
        page.goto(self.url)
        page.click("#sample-ar")
        page.wait_for_selector("#preview:not([hidden])")
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        ctx.close()

    def test_reading_ruler_and_read_aloud_controls_in_lesson(self):
        self.load_sample("en")
        frame = self.page.frame_locator("#preview")
        frame.locator("#af-settings-toggle").click()
        frame.locator("#af-ruler").check()
        self.assertEqual(frame.locator(".af-ruler-shade").count(), 2)
        frame.locator("#af-ruler").uncheck()
        self.assertEqual(frame.locator(".af-ruler-shade").count(), 0)
        # speech may be unavailable in headless Chromium: the control must then stay hidden, never broken
        has_speech = self.page.evaluate("'speechSynthesis' in window")
        visible = frame.locator("#af-listen").is_visible()
        self.assertEqual(visible, has_speech)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
