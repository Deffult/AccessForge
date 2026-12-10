"""Browser tests for v4: static site, review cards, DOCX in the browser, reading aids, accessibility audit."""

import base64
import functools
import http.server
import io
import re
import tempfile
import threading
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from accessforge import webapp
from accessforge.accessibility import load_asset
from tests.test_v4_formats import SAMPLE, make_docx
from tools.build_static import build

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


def start_static(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args, **kwargs):
            pass

    handler = functools.partial(Quiet, directory=directory)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class V4BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        build(Path(cls.tmp.name))
        cls.static = start_static(cls.tmp.name)
        cls.static_url = f"http://127.0.0.1:{cls.static.server_address[1]}/"
        cls.server = webapp.make_server("127.0.0.1", 0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.server_url = f"http://127.0.0.1:{cls.server.server_address[1]}/"
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # pragma: no cover
            cls.pw.stop()
            raise unittest.SkipTest(f"Chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.static.shutdown()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def open(self, url, **ctx):
        context = self.browser.new_context(viewport={"width": 1300, "height": 900}, locale="en", accept_downloads=True, **ctx)
        self.addCleanup(context.close)
        page = context.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on("console", lambda m: page.errors.append(m.text) if m.type == "error" else None)
        page.remote = []
        page.on("request", lambda r: page.remote.append(r.url))
        page.goto(url)
        return page

    # ----------------------------------------------------------- static site
    def test_static_site_works_without_server_api(self):
        page = self.open(self.static_url)
        page.click("#sample-ar")
        page.wait_for_selector("#preview:not([hidden])")
        frame = page.frame_locator("#preview")
        frame.locator("h1").wait_for()
        self.assertEqual(frame.locator("html").get_attribute("dir"), "rtl")
        self.assertFalse([u for u in page.remote if "/api/" in u], page.remote)
        self.assertTrue(all(u.startswith(self.static_url) or u.startswith(("blob:", "data:", "about:")) for u in page.remote), page.remote)
        self.assertEqual(page.errors, [])

    def test_static_zip_and_epub_downloads_are_valid(self):
        page = self.open(self.static_url)
        page.click("#sample-en")
        page.wait_for_selector("#preview:not([hidden])")
        page.click("#tab-export")
        with page.expect_download() as d:
            page.click("#dl-zip")
        path = d.value.path()
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ["glossary.json", "lesson.epub", "lesson.html", "lesson.json", "notes.txt"])
            self.assertIsNone(z.testzip())
            epub = z.read("lesson.epub")
        with zipfile.ZipFile(io.BytesIO(epub)) as e:
            self.assertEqual(e.namelist()[0], "mimetype")
            self.assertIsNone(e.testzip())
            for name in e.namelist():
                if name.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                    ET.fromstring(e.read(name))
        with page.expect_download() as d:
            page.click("#dl-epub")
        with zipfile.ZipFile(d.value.path()) as e:
            self.assertEqual(e.read("mimetype"), b"application/epub+zip")

    def test_static_docx_upload(self):
        page = self.open(self.static_url)
        page.set_input_files("#file", files=[{"name": "w.docx", "mimeType": "application/octet-stream", "buffer": make_docx(SAMPLE)}])
        page.wait_for_function("document.getElementById('input').value.length > 10")
        self.assertIn("يتحول الماء", page.input_value("#input"))
        page.wait_for_selector("#preview:not([hidden])")
        self.assertEqual(page.errors, [])

    def test_static_cp1256_upload(self):
        page = self.open(self.static_url)
        raw = "الماء مهم جدا للحياة على الأرض. نشرب الماء كل يوم.".encode("cp1256")
        page.set_input_files("#file", files=[{"name": "old.txt", "mimeType": "text/plain", "buffer": raw}])
        page.wait_for_function("document.getElementById('input').value.length > 10")
        self.assertIn("الماء مهم", page.input_value("#input"))

    def test_service_worker_and_manifest(self):
        page = self.open(self.static_url)
        page.wait_for_function("navigator.serviceWorker.getRegistration().then(r => !!r)", timeout=8000)
        self.assertEqual(page.evaluate("fetch('manifest.webmanifest').then(r => r.json()).then(j => j.short_name)"), "AccessForge")

    # ------------------------------------------------------------- review
    def _add_cards(self, page):
        page.click("#tab-glossary")
        for term, definition in (("alpha", "first letter"), ("beta", "second letter")):
            page.fill("#g-term", term)
            page.fill("#g-def", definition)
            page.click("#g-save")

    def test_review_flow_in_both_modes(self):
        for url in (self.static_url, self.server_url):
            page = self.open(url)
            self._add_cards(page)
            page.click("#tab-review")
            self.assertIn("2 of 2", page.inner_text("#r-stats"))
            front = page.inner_text("#r-front")
            self.assertIn(front, ("alpha", "beta"))
            page.click("#r-show")
            self.assertTrue(page.is_visible("#r-back"))
            page.click("#r-good")
            self.assertIn("1 of 2", page.inner_text("#r-stats"))
            page.click("#r-show")
            page.click("#r-again")  # comes back soon, so still due only after a minute
            page.check("#r-all")
            self.assertTrue(page.is_visible("#r-card"))
            page.select_option("#r-mode", "d2t")
            self.assertIn(page.inner_text("#r-front"), ("first letter", "second letter"))

    def test_review_progress_survives_reload(self):
        page = self.open(self.static_url)
        self._add_cards(page)
        page.click("#tab-review")
        page.click("#r-show")
        page.click("#r-good")
        page.reload()
        page.click("#tab-review")
        self.assertIn("1 of 2", page.inner_text("#r-stats"))

    def test_review_empty_state(self):
        page = self.open(self.static_url)
        page.click("#tab-review")
        self.assertTrue(page.is_visible("#r-empty"))
        self.assertFalse(page.is_visible("#r-card"))

    # ------------------------------------------------ reading aids in lesson
    def lesson_frame(self, page, key="ar"):
        page.click(f"#sample-{key}")
        page.wait_for_selector("#preview:not([hidden])")
        frame = page.frame_locator("#preview")
        frame.locator("h1").wait_for()
        return frame

    def test_tashkeel_toggle(self):
        page = self.open(self.static_url)
        page.fill("#input", "# دَرْسٌ\n\nالمَاءُ مُهِمٌّ جِدًّا لِلْحَيَاةِ. نَشْرَبُ المَاءَ كُلَّ يَوْمٍ.")
        page.wait_for_selector("#preview:not([hidden])")
        frame = page.frame_locator("#preview")
        frame.locator("h1").wait_for()
        frame.locator("#af-settings-toggle").click()
        before = frame.locator("main p").first.inner_text()
        self.assertRegex(before, "[ً-ْ]")
        frame.locator("#af-tashkeel").uncheck()
        self.assertNotRegex(frame.locator("main p").first.inner_text(), "[ً-ْ]")
        frame.locator("#af-tashkeel").check()
        self.assertEqual(frame.locator("main p").first.inner_text(), before)

    def test_tashkeel_control_only_on_arabic_pages(self):
        page = self.open(self.static_url)
        frame = self.lesson_frame(page, "en")
        self.assertEqual(frame.locator("#af-tashkeel").count(), 0)

    def test_sentence_per_line_toggle_is_reversible(self):
        page = self.open(self.static_url)
        frame = self.lesson_frame(page, "en")
        frame.locator("#af-settings-toggle").click()
        text_before = frame.locator("main").inner_text()
        html_before = frame.locator("main").inner_html()
        frame.locator("#af-lines").check()
        self.assertGreater(frame.locator("br.af-sb").count(), 3)
        frame.locator("#af-lines").uncheck()
        self.assertEqual(frame.locator("br.af-sb").count(), 0)
        self.assertEqual(frame.locator("main").inner_text(), text_before)
        self.assertEqual(frame.locator("main").inner_html().replace("&nbsp;", " "), html_before.replace("&nbsp;", " "))

    def test_lines_and_tashkeel_together_restore_exactly(self):
        page = self.open(self.static_url)
        page.fill("#input", "# دَرْسٌ\n\nالمَاءُ مُهِمٌّ. نَشْرَبُ المَاءَ. الشَّمْسُ تُسَخِّنُ البَحْرَ.")
        page.wait_for_selector("#preview:not([hidden])")
        frame = page.frame_locator("#preview")
        frame.locator("h1").wait_for()
        frame.locator("#af-settings-toggle").click()
        original = frame.locator("main p").first.inner_text()
        frame.locator("#af-lines").check()
        frame.locator("#af-tashkeel").uncheck()
        frame.locator("#af-lines").uncheck()
        frame.locator("#af-tashkeel").check()
        self.assertEqual(frame.locator("main p").first.inner_text(), original)

    def test_new_themes_apply(self):
        page = self.open(self.static_url)
        frame = self.lesson_frame(page, "en")
        frame.locator("#af-settings-toggle").click()
        for theme in ("cream", "blue-tint"):
            frame.locator("#af-theme").select_option(theme)
            self.assertEqual(frame.locator("html").get_attribute("data-theme"), theme)

    def test_large_print_sets_attribute(self):
        page = self.open(self.static_url)
        frame = self.lesson_frame(page, "en")
        frame.locator("#af-settings-toggle").click()
        frame.locator("#af-print").check()
        self.assertEqual(frame.locator("html").get_attribute("data-print"), "large")

    # ------------------------------------------------ accessibility audit
    AUDIT_JS = """() => {
      const problems = [];
      const ids = {};
      document.querySelectorAll('[id]').forEach(e => { ids[e.id] = (ids[e.id] || 0) + 1; });
      Object.entries(ids).forEach(([k, v]) => { if (v > 1) problems.push('duplicate id ' + k); });
      const name = e => (e.getAttribute('aria-label') || '').trim() || (e.getAttribute('aria-labelledby') ? e.getAttribute('aria-labelledby').split(' ').map(i => (document.getElementById(i)||{}).textContent||'').join(' ').trim() : '')
        || (e.labels && e.labels.length ? Array.from(e.labels).map(l => l.textContent).join(' ').trim() : '') || (e.title || '').trim();
      document.querySelectorAll('input:not([type=hidden]),select,textarea').forEach(e => { if (!name(e)) problems.push('unlabelled ' + e.tagName + '#' + e.id); });
      document.querySelectorAll('button,[role=tab]').forEach(e => { if (!(e.textContent.trim() || name(e))) problems.push('empty button #' + e.id); });
      document.querySelectorAll('a[href]').forEach(e => { if (!(e.textContent.trim() || name(e))) problems.push('empty link ' + e.getAttribute('href')); });
      document.querySelectorAll('img').forEach(e => { if (!e.hasAttribute('alt')) problems.push('img without alt'); });
      document.querySelectorAll('iframe').forEach(e => { if (!e.title) problems.push('iframe without title'); });
      if (!document.documentElement.lang) problems.push('no lang');
      if (!document.documentElement.dir) problems.push('no dir');
      if (!document.title) problems.push('no title');
      if (document.querySelectorAll('h1').length !== 1) problems.push('h1 count ' + document.querySelectorAll('h1').length);
      let last = 0;
      document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => { const l = +h.tagName[1]; if (last && l > last + 1 && !h.closest('[hidden]')) problems.push('heading jump to ' + h.tagName + ' ' + h.textContent.trim().slice(0, 20)); last = l; });
      document.querySelectorAll('[role=tab]').forEach(t => { if (!document.getElementById(t.getAttribute('aria-controls'))) problems.push('tab without panel'); });
      return problems;
    }"""

    def test_audit_app_all_tabs_both_languages(self):
        for url in (self.static_url, self.server_url):
            page = self.open(url)
            page.click("#sample-en")
            page.wait_for_selector("#preview:not([hidden])")
            for lang in ("en", "ar"):
                if lang == "ar":
                    page.click("#lang-toggle")
                for tab in ("preview", "insights", "glossary", "review", "export"):
                    page.click(f"#tab-{tab}")
                    problems = page.evaluate(self.AUDIT_JS)
                    self.assertEqual(problems, [], (url, lang, tab))

    def test_audit_lesson_page(self):
        page = self.open(self.static_url)
        for key in ("en", "ar"):
            frame = self.lesson_frame(page, key)
            frame.locator("#af-settings-toggle").click()
            handle = page.query_selector("#preview").content_frame()
            problems = handle.evaluate(self.AUDIT_JS)
            self.assertEqual(problems, [], key)

    def test_reduced_motion_and_keyboard_reach_every_control(self):
        page = self.open(self.static_url, reduced_motion="reduce")
        frame = self.lesson_frame(page, "en")
        frame.locator("#af-settings-toggle").click()
        ids = frame.locator("#af-settings input, #af-settings select, #af-settings button").evaluate_all("els => els.filter(e => e.offsetParent !== null).map(e => e.id)")
        self.assertGreaterEqual(len(ids), 12)
        tabbable = frame.locator("#af-settings input, #af-settings select, #af-settings button").evaluate_all("els => els.filter(e => e.offsetParent !== null).every(e => e.tabIndex >= 0)")
        self.assertTrue(tabbable)


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class AuditSelfTest(unittest.TestCase):
    """The audit script must really catch problems (otherwise a passing audit means nothing)."""

    def test_audit_detects_defects(self):
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:  # pragma: no cover
                raise unittest.SkipTest(str(exc))
            page = browser.new_page()
            page.set_content("<html><body><h1>a</h1><h3>b</h3><input id=x><input id=x><img src='data:,'><button></button>"
                             "<iframe></iframe></body></html>")
            problems = " | ".join(page.evaluate(V4BrowserTests.AUDIT_JS))
            browser.close()
        for needle in ("duplicate id x", "unlabelled INPUT", "img without alt", "empty button", "iframe without title", "no lang", "heading jump"):
            self.assertIn(needle, problems)

    def test_contrast_function_known_values(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0, places=1)
        self.assertLess(contrast("#777777", "#888888"), 1.5)


def _luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


class ThemeContrastTests(unittest.TestCase):
    """WCAG 2.x contrast for every theme of the lesson page (computed from the stylesheet itself)."""

    def themes(self):
        css = load_asset("lesson.css")
        out = {}
        base = re.search(r":root \{(.*?)\}", css, re.S).group(1)
        out["light"] = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", base))
        for name in ("dark", "high-contrast", "cream", "blue-tint"):
            m = re.search(r':root\[data-theme="%s"\] \{(.*?)\}' % name, css, re.S)
            vals = dict(out["light"])
            vals.update(dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", m.group(1))))
            out[name] = vals
        return out

    def test_text_and_ui_contrast(self):
        for name, v in self.themes().items():
            self.assertGreaterEqual(contrast(v["fg"], v["bg"]), 7.0, f"{name}: text on background (AAA)")
            self.assertGreaterEqual(contrast(v["muted"], v["bg"]), 4.5, f"{name}: muted text on background")
            self.assertGreaterEqual(contrast(v["fg"], v["surface"]), 4.5, f"{name}: text on surface")
            self.assertGreaterEqual(contrast(v["muted"], v["surface"]), 4.5, f"{name}: muted text on surface")
            self.assertGreaterEqual(contrast(v["accent"], v["bg"]), 4.5, f"{name}: links on background")
            self.assertGreaterEqual(contrast(v["accent"], v["surface"]), 4.5, f"{name}: links on surface")
            self.assertGreaterEqual(contrast(v["fg"], v["term-bg"]), 4.5, f"{name}: text on highlighted term")
            self.assertGreaterEqual(contrast(v["border"], v["bg"]), 3.0, f"{name}: borders (non-text)")
            self.assertGreaterEqual(contrast(v["focus"], v["bg"]), 3.0, f"{name}: focus ring (non-text)")


if __name__ == "__main__":
    unittest.main()
