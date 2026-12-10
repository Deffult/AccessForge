import tempfile
import unittest
from pathlib import Path
from unittest import mock

from accessforge import parser
from accessforge.parser import (
    CODE, HEADING, LIST, PARAGRAPH, ParseError, decode_bytes, detect_format,
    heading_depths, load_document, parse_text, strip_inline,
)


class ParseMarkdownTests(unittest.TestCase):
    def test_blocks_and_title(self):
        doc = parse_text(
            "# Title\n\n## Part A\n\nHello **world**.\nSecond line.\n\n- one\n- two\n\n"
            "1. first\n2. second\n\n```\ncode here\n```\n",
            fmt="markdown",
        )
        self.assertEqual(doc.title, "Title")
        kinds = [b.kind for b in doc.blocks]
        self.assertEqual(kinds, [HEADING, PARAGRAPH, LIST, LIST, CODE])
        self.assertEqual(doc.blocks[1].text, "Hello **world**. Second line.")
        self.assertEqual(doc.blocks[1].plain, "Hello world. Second line.")
        self.assertEqual(doc.blocks[2].items, ["one", "two"])
        self.assertFalse(doc.blocks[2].ordered)
        self.assertTrue(doc.blocks[3].ordered)
        self.assertEqual(doc.blocks[4].text, "code here")

    def test_multiple_h1_do_not_become_title(self):
        doc = parse_text("# A\n\ntext\n\n# B\n\nmore\n", fmt="markdown", fallback_title="file")
        self.assertEqual(doc.title, "file")
        self.assertTrue(doc.title_is_fallback)
        self.assertEqual([b.text for b in doc.blocks if b.kind == HEADING], ["A", "B"])

    def test_setext_headings(self):
        doc = parse_text("Main\n====\n\nintro\n\nSub\n---\n\nbody\n", fmt="markdown")
        self.assertEqual(doc.title, "Main")
        self.assertEqual(doc.blocks[1].kind, HEADING)
        self.assertEqual(doc.blocks[1].level, 2)

    def test_front_matter_title_and_horizontal_rule(self):
        doc = parse_text("---\ntitle: My Lesson\nauthor: x\n---\n\nSome text.\n\n---\n\nMore text.\n", fmt="markdown")
        self.assertEqual(doc.title, "My Lesson")
        self.assertEqual([b.kind for b in doc.blocks], [PARAGRAPH, PARAGRAPH])

    def test_table_becomes_preformatted(self):
        doc = parse_text("# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nafter\n", fmt="markdown")
        self.assertEqual(doc.blocks[0].kind, CODE)
        self.assertIn("| a | b |", doc.blocks[0].text)

    def test_unclosed_fence_warns(self):
        doc = parse_text("# T\n\ntext\n\n```\nnever closed\n", fmt="markdown")
        self.assertTrue(any("fenced" in w for w in doc.warnings))
        self.assertEqual(doc.blocks[-1].kind, CODE)

    def test_crlf_and_old_mac_newlines(self):
        doc = parse_text("# T\r\n\r\nline one\r\nline two\r\rnext para\r", fmt="markdown")
        self.assertEqual([b.text for b in doc.blocks], ["line one line two", "next para"])

    def test_list_continuation_and_gap(self):
        doc = parse_text("- first item\n  continues here\n\n- second item\n", fmt="markdown")
        self.assertEqual(len(doc.blocks), 1)
        self.assertEqual(doc.blocks[0].items, ["first item continues here", "second item"])

    def test_ordered_list_start(self):
        doc = parse_text("3. three\n4. four\n", fmt="text")
        self.assertEqual(doc.blocks[0].start, 3)

    def test_heading_depths_skip_levels(self):
        doc = parse_text("# T\n\n## A\n\nx\n\n#### Deep\n\ny\n\n## B\n\nz\n", fmt="markdown")
        depths = heading_depths(doc.blocks)
        values = [depths[i][0] for i in sorted(depths)]
        self.assertEqual(values, [1, 2, 1])
        self.assertEqual(depths[sorted(depths)[1]][1], ("A", "Deep"))


class ParsePlainTextTests(unittest.TestCase):
    def test_inferred_headings(self):
        text = (
            "Cells\n\nCHAPTER 1\n\nCells are small.\n\nTHE NUCLEUS\n\nIt holds DNA.\n\n"
            "1.2 Membranes\n\nThey protect the cell.\n"
        )
        doc = parse_text(text, fmt="text")
        self.assertEqual(doc.title, "Cells")
        headings = [(b.text, b.level) for b in doc.blocks if b.kind == HEADING]
        self.assertEqual(headings, [("CHAPTER 1", 1), ("THE NUCLEUS", 2), ("1.2 Membranes", 2)])
        self.assertTrue(all(b.inferred for b in doc.blocks if b.kind == HEADING))
        self.assertTrue(any("inferred" in w for w in doc.warnings))

    def test_sentences_are_not_headings(self):
        doc = parse_text("Intro\n\nThis is a sentence.\n\nAnother one here.\n", fmt="text")
        self.assertEqual([b.kind for b in doc.blocks], [PARAGRAPH, PARAGRAPH])

    def test_underlined_heading(self):
        doc = parse_text("Title\n=====\n\nBody text here.\n", fmt="text")
        self.assertEqual(doc.title, "Title")
        self.assertEqual([b.kind for b in doc.blocks], [PARAGRAPH])

    def test_arabic_headings_and_text_preserved(self):
        text = "دورة الماء\n\nالماء مهم للحياة. يحتاج إليه الجميع.\n"
        doc = parse_text(text, fmt="text")
        self.assertEqual(doc.title, "دورة الماء")
        self.assertEqual(doc.blocks[0].kind, PARAGRAPH)
        self.assertEqual(doc.blocks[0].text, "الماء مهم للحياة. يحتاج إليه الجميع.")
        doc2 = parse_text("المقدمة\n\nالدرس 1\n\nنص الدرس هنا.\n", fmt="text")
        self.assertIn("الدرس 1", [b.text for b in doc2.blocks if b.kind == HEADING])

    def test_markdown_symbols_untouched_in_plain_text(self):
        doc = parse_text("Intro line\n\nUse 2*3*4 to multiply and **not bold**.\n", fmt="text")
        self.assertFalse(doc.blocks[-1].markup)
        self.assertEqual(doc.blocks[-1].plain, "Use 2*3*4 to multiply and **not bold**.")

    def test_detect_format(self):
        self.assertEqual(detect_format("# Heading\ntext"), "markdown")
        self.assertEqual(detect_format("just text # not heading"), "text")


class ParseErrorTests(unittest.TestCase):
    def test_empty_and_whitespace(self):
        for text in ("", "   \n\t\n"):
            with self.assertRaises(ParseError):
                parse_text(text)

    def test_unknown_format(self):
        with self.assertRaises(ParseError):
            parse_text("x", fmt="rtf")

    def test_only_rules_has_no_text(self):
        with self.assertRaises(ParseError):
            parse_text("---\n\n***\n", fmt="markdown")


class ReadFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        path = self.dir / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def test_load_utf8_markdown_with_title_from_filename(self):
        path = self.write("my_lesson-one.md", "Just text.\n")
        doc = load_document(path)
        self.assertEqual(doc.title, "my lesson one")
        self.assertEqual(doc.format, "markdown")
        self.assertEqual(doc.encoding, "utf-8")

    def test_arabic_utf8_roundtrip(self):
        text = "# الماء\n\nالماء سائل شفاف. (Water) مهم جدًا.\n"
        doc = load_document(self.write("ar.md", text))
        self.assertEqual(doc.title, "الماء")
        self.assertEqual(doc.blocks[0].text, "الماء سائل شفاف. (Water) مهم جدًا.")

    def test_title_override(self):
        doc = load_document(self.write("a.txt", "Hello there.\n"), title="Custom")
        self.assertEqual(doc.title, "Custom")

    def test_missing_directory_and_unsupported(self):
        with self.assertRaisesRegex(ParseError, "not found"):
            load_document(self.dir / "nope.md")
        with self.assertRaisesRegex(ParseError, "not a file"):
            load_document(self.dir)
        with self.assertRaisesRegex(ParseError, "unsupported file type"):
            load_document(self.write("a.pdf", b"%PDF"))
        with self.assertRaisesRegex(ParseError, "unsupported file type"):
            load_document(self.write("noext", b"hello"))

    def test_empty_file(self):
        with self.assertRaisesRegex(ParseError, "empty"):
            load_document(self.write("e.txt", b""))
        with self.assertRaisesRegex(ParseError, "empty"):
            load_document(self.write("w.md", b"  \n \n"))

    def test_binary_file_rejected(self):
        with self.assertRaisesRegex(ParseError, "binary"):
            load_document(self.write("b.txt", b"abc\x00\x01\x02def"))

    def test_oversized_file(self):
        path = self.write("big.txt", "word " * 100)
        with mock.patch.object(parser, "MAX_FILE_BYTES", 100):
            with self.assertRaisesRegex(ParseError, "limit"):
                load_document(path)

    def test_bom_utf8_and_utf16(self):
        doc = load_document(self.write("bom.txt", b"\xef\xbb\xbfHello BOM.\n"))
        self.assertEqual(doc.blocks[0].text, "Hello BOM.")
        self.assertEqual(doc.encoding, "utf-8-sig")
        data = "مرحبا بالعالم.\n".encode("utf-16")
        doc16 = load_document(self.write("u16.txt", data))
        self.assertEqual(doc16.blocks[0].text, "مرحبا بالعالم.")
        self.assertEqual(doc16.encoding, "utf-16")

    def test_invalid_utf8_is_replaced_with_warning(self):
        data = b"Caf\xe9 au lait is a drink people enjoy in the morning with bread.\n" * 3
        doc = load_document(self.write("latin.txt", data))
        self.assertTrue(any("not valid UTF-8" in w for w in doc.warnings))
        self.assertIn("�", doc.blocks[0].text)

    def test_mostly_invalid_utf8_rejected_with_hint(self):
        with self.assertRaisesRegex(ParseError, "--encoding"):
            load_document(self.write("junk.txt", bytes(range(128, 256)) * 3))

    def test_forced_encoding(self):
        arabic = "السلام عليكم"
        path = self.write("win.txt", arabic.encode("cp1256"))
        doc = load_document(path, encoding="cp1256")
        self.assertEqual(doc.blocks[0].text, arabic)
        with self.assertRaisesRegex(ParseError, "unknown encoding"):
            load_document(path, encoding="no-such-codec")
        with self.assertRaisesRegex(ParseError, "cannot decode"):
            load_document(self.write("bad.txt", "ü".encode("latin-1")), encoding="ascii")

    def test_control_characters_removed(self):
        text, _enc, warnings = decode_bytes(b"ab\x07cd\x0bef\n")
        self.assertEqual(text, "abcdef\n")
        self.assertTrue(any("control" in w for w in warnings))

    def test_zero_width_and_rtl_marks_survive(self):
        text = "مرحبا‏ بكم‌ في الدرس.\n"
        doc = load_document(self.write("z.txt", text))
        self.assertEqual(doc.blocks[0].text, text.strip())


class InlineTests(unittest.TestCase):
    def test_strip_inline(self):
        raw = "A **bold** and *em* with `code`, [link](https://x.org) and ![alt](a.png)."
        self.assertEqual(strip_inline(raw), "A bold and em with code, link and alt.")
        self.assertIn("link (https://x.org)", strip_inline(raw, keep_urls=True))

    def test_asterisks_in_math_not_stripped(self):
        self.assertEqual(strip_inline("2 * 3 * 4"), "2 * 3 * 4")


if __name__ == "__main__":
    unittest.main()
