import base64
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

from accessforge import webapp

SAMPLE_AR = "# دورة الماء\n\nالماء ينتقل بين البحر والهواء. **التبخر** خطوة مهمة.\n\n## التكاثف\n\nيتحول البخار إلى غيوم."
SAMPLE_EN = "# Plants\n\nPlants make food from light. **Photosynthesis** needs water.\n\n## Leaves\n\nLeaves hold chlorophyll."


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = webapp.make_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, path, data=None, headers=None, method=None, raw=None):
        body = raw if raw is not None else (None if data is None else json.dumps(data).encode("utf-8"))
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        hdrs.update(headers or {})
        req = urllib.request.Request(self.base + path, data=body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def post_json(self, path, data, **kw):
        status, headers, body = self.request(path, data, **kw)
        return status, json.loads(body.decode("utf-8")), headers


class StaticTests(ServerCase):
    def test_index_and_assets(self):
        for path, kind in (("/", "text/html"), ("/app.css", "text/css"), ("/app.js", "javascript")):
            status, headers, body = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertIn(kind, headers["Content-Type"])
            self.assertTrue(body)

    def test_security_headers(self):
        _, headers, _ = self.request("/")
        csp = headers["Content-Security-Policy"]
        self.assertIn("default-src 'none'", csp)
        self.assertNotIn("http://", csp)
        self.assertNotIn("https://", csp)
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_index_has_no_inline_script_or_remote_urls(self):
        _, _, body = self.request("/")
        text = body.decode("utf-8")
        self.assertNotIn("http://", text.replace("http://www.w3.org", ""))
        self.assertNotIn("https://", text)
        self.assertNotIn("<script>", text)
        self.assertNotIn(" style=", text)

    def test_unknown_path(self):
        self.assertEqual(self.request("/nope")[0], 404)
        self.assertEqual(self.request("/preview/missing")[0], 404)

    def test_info(self):
        status, body, _ = self.post_json("/api/info", {})
        self.assertEqual(status, 200)
        self.assertEqual(body["network"], "none")


class ProcessTests(ServerCase):
    def test_process_arabic(self):
        status, body, _ = self.post_json("/api/process", {"text": SAMPLE_AR})
        self.assertEqual(status, 200)
        self.assertEqual(body["language"], "ar")
        self.assertEqual(body["direction"], "rtl")
        self.assertGreaterEqual(body["sections"], 2)
        self.assertIn("التبخر", body["notes"])
        self.assertNotIn("html", body)
        status, headers, page = self.request(body["preview_url"])
        self.assertEqual(status, 200)
        text = page.decode("utf-8")
        self.assertIn('dir="rtl"', text)
        self.assertIn("دورة الماء", text)
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Content-Security-Policy"].count("frame-ancestors"), 1)

    def test_process_english_with_settings_and_glossary(self):
        payload = {
            "text": SAMPLE_EN, "language": "en", "section_size": 50, "title": "My Title",
            "settings": {"theme": "dark", "font": "dyslexia", "font_size": 24, "line_spacing": 2.0},
            "glossary": [{"term": "photosynthesis", "definition": "Making sugar from light."}],
        }
        status, body, _ = self.post_json("/api/process", payload)
        self.assertEqual(status, 200)
        self.assertEqual(body["title"], "My Title")
        _, _, page = self.request(body["preview_url"])
        text = page.decode("utf-8")
        self.assertIn('data-theme="dark"', text)
        self.assertIn('data-font="dyslexia"', text)
        self.assertIn("--fs: 24px", text)
        self.assertIn("Making sugar from light.", text)

    def test_wording_is_unchanged(self):
        _, body, _ = self.post_json("/api/process", {"text": SAMPLE_EN})
        for phrase in ("Plants make food from light.", "Leaves hold chlorophyll."):
            self.assertIn(phrase, body["notes"])

    def test_html_is_escaped(self):
        _, body, _ = self.post_json("/api/process", {"text": "# T\n\n<script>alert(1)</script> hello there friend."})
        _, _, page = self.request(body["preview_url"])
        self.assertNotIn("<script>alert(1)</script>", page.decode("utf-8"))

    def test_upload_cp1256(self):
        raw = "الماء مهم جدا للحياة على الأرض. نشرب الماء كل يوم.".encode("cp1256")
        status, body, _ = self.post_json("/api/process", {
            "content_b64": base64.b64encode(raw).decode(), "filename": "درس.txt"})
        self.assertEqual(status, 200)
        self.assertIn("الماء مهم", body["notes"])
        self.assertTrue(any("Windows-1256" in w for w in body["warnings"]))

    def test_analyze(self):
        status, body, _ = self.post_json("/api/analyze", {"text": SAMPLE_EN})
        self.assertEqual(status, 200)
        self.assertGreater(body["analysis"]["statistics"]["words"], 10)

    def test_markdown_file_extension_selects_format(self):
        status, body, _ = self.post_json("/api/process", {"text": "# Heading\n\nSome body text here.", "filename": "a.md"})
        self.assertEqual(status, 200)
        self.assertEqual(body["title"], "Heading")


class PackTests(ServerCase):
    def test_zip_contains_the_pack(self):
        status, headers, data = self.request("/api/pack", {"text": SAMPLE_AR})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/zip")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(sorted(archive.namelist()), ["glossary.json", "lesson.html", "lesson.json", "notes.txt"])
            self.assertIn("دورة الماء", archive.read("lesson.html").decode("utf-8"))
            json.loads(archive.read("lesson.json"))

    def test_zip_is_deterministic(self):
        a = self.request("/api/pack", {"text": SAMPLE_EN})[2]
        b = self.request("/api/pack", {"text": SAMPLE_EN})[2]
        self.assertEqual(a, b)


class ErrorTests(ServerCase):
    def test_validation_errors(self):
        cases = [
            ({"text": ""}, "no readable text"),
            ({"text": "   \n  "}, "no readable text"),
            ({"text": SAMPLE_EN, "language": "fr"}, "language"),
            ({"text": SAMPLE_EN, "section_size": 5}, "section"),
            ({"text": SAMPLE_EN, "section_size": "abc"}, "number"),
            ({"text": SAMPLE_EN, "settings": {"theme": "neon"}}, "theme"),
            ({"text": SAMPLE_EN, "settings": {"font_size": 99}}, "font size"),
            ({"text": SAMPLE_EN, "glossary": "x"}, "glossary"),
            ({"text": SAMPLE_EN, "glossary": [{"definition": "x"}]}, "term"),
            ({"text": 5}, "text"),
            ({"content_b64": "###"}, "base64"),
            ({"text": SAMPLE_EN, "format": "pdf"}, "format"),
        ]
        for payload, needle in cases:
            status, body, _ = self.post_json("/api/process", payload)
            self.assertEqual(status, 400, payload)
            self.assertIn(needle, body["error"].lower(), payload)

    def test_binary_upload_rejected(self):
        status, body, _ = self.post_json("/api/process", {
            "content_b64": base64.b64encode(b"\x00\x01\x02\x03" * 50).decode(), "filename": "x.txt"})
        self.assertEqual(status, 400)

    def test_bad_json_and_non_object(self):
        status, _, body = self.request("/api/process", raw=b"{nope")
        self.assertEqual(status, 400)
        status, _, body = self.request("/api/process", raw=b"[1,2]")
        self.assertEqual(status, 400)

    def test_content_type_required(self):
        status, _, _ = self.request("/api/process", raw=b"{}", headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 415)

    def test_too_large(self):
        import http.client

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/process")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(webapp.MAX_BODY_BYTES + 10))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)
        conn.close()

    def test_text_limit(self):
        status, body, _ = self.post_json("/api/process", {"text": "a " * (webapp.MAX_TEXT_CHARS // 2 + 10)})
        self.assertEqual(status, 413)

    def test_get_on_post_route(self):
        self.assertEqual(self.request("/api/process")[0], 404)

    def test_errors_do_not_leak_text(self):
        status, body, _ = self.post_json("/api/process", {"text": SAMPLE_EN, "language": "xx-secret"})
        self.assertNotIn("Photosynthesis", body["error"])


class OriginTests(ServerCase):
    def test_foreign_origin_rejected(self):
        status, body, _ = self.post_json("/api/process", {"text": SAMPLE_EN}, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def test_same_origin_accepted(self):
        status, _, _ = self.post_json("/api/process", {"text": SAMPLE_EN}, headers={"Origin": self.base})
        self.assertEqual(status, 200)

    def test_rebinding_host_rejected(self):
        self.assertEqual(self.request("/", headers={"Host": "evil.example"})[0], 403)
        status, _, _ = self.request("/api/process", {"text": SAMPLE_EN}, headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_preview_store_is_bounded(self):
        tokens = [self.server.add_preview(f"<p>{i}</p>") for i in range(webapp.MAX_PREVIEWS + 3)]
        self.assertIsNone(self.server.get_preview(tokens[0]))
        self.assertIsNotNone(self.server.get_preview(tokens[-1]))


class CliTests(unittest.TestCase):
    def test_serve_command_is_registered(self):
        from accessforge.cli import build_parser

        args = build_parser().parse_args(["serve", "--port", "0"])
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
