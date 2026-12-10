import io
import json
import tempfile
import threading
import unittest
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from accessforge import webapp
from accessforge.batch import find_lessons, run_batch
from accessforge.cli import main
from accessforge.docx_reader import DocxError, docx_to_markdown, is_docx
from accessforge.epub import build_epub
from accessforge.glossary import Glossary
from accessforge.lesson import build_lesson
from accessforge.parser import ParseError, load_document, parse_text

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make_docx(paragraphs, extra_files=None, doctype=""):
    """paragraphs: list of (style, text, bold, numbered)"""
    body = []
    for style, text, bold, numbered in paragraphs:
        ppr = ""
        if style:
            ppr += f'<w:pStyle w:val="{style}"/>'
        if numbered:
            ppr += '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
        rpr = "<w:rPr><w:b/></w:rPr>" if bold else ""
        body.append(f"<w:p><w:pPr>{ppr}</w:pPr><w:r>{rpr}<w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>")
    xml = f'<?xml version="1.0"?>{doctype}<w:document xmlns:w="{W}"><w:body>{"".join(body)}</w:body></w:document>'
    styles = (f'<w:styles xmlns:w="{W}"><w:style w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>'
              f'<w:style w:styleId="Heading2"><w:name w:val="heading 2"/></w:style>'
              f'<w:style w:styleId="Title"><w:name w:val="Title"/></w:style></w:styles>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
        z.writestr("word/styles.xml", styles)
        for k, v in (extra_files or {}).items():
            z.writestr(k, v)
    return buf.getvalue()


SAMPLE = [("Title", "دورة الماء", False, False), ("Heading1", "التبخر", False, False),
          ("", "يتحول الماء إلى بخار.", False, False), ("", "مهم", True, False),
          ("", "نقطة أولى", False, True), ("", "نقطة ثانية", False, True)]


class DocxTests(unittest.TestCase):
    def test_conversion(self):
        md, warnings = docx_to_markdown(make_docx(SAMPLE))
        self.assertIn("# دورة الماء", md)
        self.assertIn("# التبخر", md)
        self.assertIn("**مهم**", md)
        self.assertIn("- نقطة أولى\n- نقطة ثانية", md)

    def test_load_document_from_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "lesson.docx"
            path.write_bytes(make_docx(SAMPLE))
            doc = load_document(path)
            self.assertEqual(doc.title, "دورة الماء")
            self.assertEqual(doc.format, "markdown")

    def test_is_docx(self):
        self.assertTrue(is_docx(make_docx(SAMPLE)))
        self.assertFalse(is_docx(b"hello"))
        self.assertFalse(is_docx(b"PK\x03\x04junk"))

    def test_rejects_bad_files(self):
        with self.assertRaises(DocxError):
            docx_to_markdown(b"not a zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("x.txt", "hi")
        with self.assertRaises(DocxError):
            docx_to_markdown(buf.getvalue())
        with self.assertRaises(DocxError):
            docx_to_markdown(make_docx([("", "", False, False)]))

    def test_entity_declarations_refused(self):
        evil = make_docx(SAMPLE, doctype='<!DOCTYPE x [<!ENTITY a "aaaa">]>')
        with self.assertRaises(DocxError):
            docx_to_markdown(evil)

    def test_deleted_text_dropped(self):
        xml = (f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>keep </w:t></w:r>'
               f'<w:del><w:r><w:t>gone</w:t></w:r></w:del><w:r><w:t>this</w:t></w:r></w:p></w:body></w:document>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", xml)
        md, _ = docx_to_markdown(buf.getvalue())
        self.assertNotIn("gone", md)
        self.assertIn("keep this", md)


class EpubTests(unittest.TestCase):
    def build(self, text, glossary=None):
        lesson = build_lesson(parse_text(text, fmt="markdown"), section_size=60)
        return lesson, build_epub(lesson, glossary)

    def test_structure_and_well_formed_xml(self):
        g = Glossary()
        g.add("التبخر", "تعريف الطالب")
        text = "# دورة الماء\n\n## التبخر\n\nيحدث التبخر كل يوم & <مهم>.\n\n## التكاثف\n\nيتكاثف البخار.\n\n- نقطة\n- أخرى"
        lesson, data = self.build(text, g)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            self.assertEqual(names[0], "mimetype")
            self.assertEqual(z.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.read("mimetype"), b"application/epub+zip")
            for name in names:
                if name.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                    ET.fromstring(z.read(name))  # raises if not well-formed
            opf = z.read("OEBPS/content.opf").decode("utf-8")
            self.assertIn('page-progression-direction="rtl"', opf)
            self.assertIn("<dc:language>ar</dc:language>", opf)
            joined = "".join(z.read(n).decode("utf-8") for n in names if n.endswith(".xhtml"))
            self.assertIn("تعريف الطالب", joined)
            self.assertIn("&amp;", joined)
            self.assertNotIn("<مهم>", joined)

    def test_deterministic(self):
        _, a = self.build("# T\n\nSome words here.\n\n## Two\n\nMore words.")
        _, b = self.build("# T\n\nSome words here.\n\n## Two\n\nMore words.")
        self.assertEqual(a, b)

    def test_english_is_ltr(self):
        _, data = self.build("# T\n\nSome words here.")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertNotIn("rtl", z.read("OEBPS/content.opf").decode())

    def test_cli_process_epub(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "a.md"
            src.write_text("# Title\n\nHello there world.\n", encoding="utf-8")
            self.assertEqual(main(["process", str(src), "-o", str(Path(d) / "out"), "--epub"]), 0)
            self.assertTrue((Path(d) / "out" / "lesson.epub").exists())
            self.assertEqual(main(["process", str(src), "-o", str(Path(d) / "out2")]), 0)
            self.assertFalse((Path(d) / "out2" / "lesson.epub").exists())


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / "lessons"
        self.src.mkdir()
        (self.src / "one.md").write_text("# One\n\nFirst lesson text here.\n", encoding="utf-8")
        (self.src / "two.txt").write_text("درس عن الماء\n\nالماء مهم للحياة.\n", encoding="utf-8")
        (self.src / "three.docx").write_bytes(make_docx(SAMPLE))
        (self.src / "bad.txt").write_text("   \n", encoding="utf-8")
        (self.src / "ignore.pdf").write_bytes(b"%PDF")
        self.out = Path(self.tmp.name) / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def test_find_lessons(self):
        names = [p.name for p in find_lessons(self.src)]
        self.assertEqual(names, ["bad.txt", "one.md", "three.docx", "two.txt"])

    def test_run_batch(self):
        result = run_batch(self.src, self.out, epub=True)
        self.assertEqual(len(result.items), 3)
        self.assertEqual([p.name for p, _ in result.failures], ["bad.txt"])
        for item in result.items:
            for name in ("lesson.html", "notes.txt", "lesson.epub"):
                self.assertTrue((self.out / item.folder / name).exists(), (item.folder, name))
        index = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("one/lesson.html", index)
        self.assertIn("scope=\"row\"", index)
        self.assertIn("bad.txt", index)

    def test_cli_batch(self):
        self.assertEqual(main(["batch", str(self.src), "-o", str(self.out)]), 0)
        self.assertTrue((self.out / "index.html").exists())
        self.assertEqual(main(["batch", str(self.src / "nope"), "-o", str(self.out)]), 1)

    def test_empty_folder(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        with self.assertRaises(ParseError):
            run_batch(empty, self.out)

    def test_name_collisions(self):
        (self.src / "sub").mkdir()
        (self.src / "sub" / "one.md").write_text("# Other\n\nSecond one here.\n", encoding="utf-8")
        result = run_batch(self.src, self.out, recursive=True)
        self.assertEqual(len({i.folder.lower() for i in result.items}), len(result.items))


class WebFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = webapp.make_server("127.0.0.1", 0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path, data):
        req = urllib.request.Request(self.base + path, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()

    def test_docx_upload(self):
        import base64

        payload = {"content_b64": base64.b64encode(make_docx(SAMPLE)).decode(), "filename": "w.docx"}
        status, _, body = self.post("/api/process", payload)
        self.assertEqual(status, 200)
        self.assertIn("يتحول الماء", json.loads(body)["notes"])

    def test_epub_endpoint_and_zip_option(self):
        status, headers, data = self.post("/api/epub", {"text": "# T\n\nSome text for the book."})
        self.assertEqual(headers["Content-Type"], "application/epub+zip")
        self.assertTrue(zipfile.ZipFile(io.BytesIO(data)).namelist()[0] == "mimetype")
        _, _, data = self.post("/api/pack", {"text": "# T\n\nSome text for the book.", "epub": True})
        self.assertIn("lesson.epub", zipfile.ZipFile(io.BytesIO(data)).namelist())
        _, _, data = self.post("/api/pack", {"text": "# T\n\nSome text for the book."})
        self.assertNotIn("lesson.epub", zipfile.ZipFile(io.BytesIO(data)).namelist())


if __name__ == "__main__":
    unittest.main()
