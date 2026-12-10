import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from accessforge import __version__
from accessforge.cli import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def run(*argv, stdin: bytes | None = None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        if stdin is not None:
            fake = mock.Mock()
            fake.buffer = io.BytesIO(stdin)
            with mock.patch.object(sys, "stdin", fake):
                code = _call(argv)
        else:
            code = _call(argv)
    return code, out.getvalue(), err.getvalue()


def _call(argv):
    try:
        return main(list(argv))
    except SystemExit as exc:
        return exc.code


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = self.dir / "store.json"
        patcher = mock.patch.dict(os.environ, {"ACCESSFORGE_GLOSSARY": str(self.dir / "default.json")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, content):
        path = self.dir / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path


class GeneralTests(CliTestCase):
    def test_help_and_version(self):
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        for cmd in ("analyze", "process", "glossary", "info"):
            self.assertIn(cmd, out)
        code, out, _ = run("--version")
        self.assertEqual((code, out.strip()), (0, f"accessforge {__version__}"))
        for sub in ("analyze", "process", "glossary", "glossary add", "glossary export"):
            code, out, _ = run(*sub.split(), "--help")
            self.assertEqual(code, 0, sub)
            self.assertIn("usage:", out)

    def test_no_command_is_usage_error(self):
        code, _, err = run()
        self.assertEqual(code, 2)
        self.assertIn("usage:", err)

    def test_info(self):
        code, out, _ = run("info")
        self.assertEqual(code, 0)
        self.assertIn(f"AccessForge {__version__}", out)
        self.assertIn("Network access: none", out)

    def test_module_entry_point(self):
        result = subprocess.run([sys.executable, "-m", "accessforge", "--help"], cwd=ROOT,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0)
        self.assertIn("analyze", result.stdout)


class AnalyzeTests(CliTestCase):
    def test_analyze_english_sample(self):
        code, out, err = run("analyze", str(EXAMPLES / "sample_english.md"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Language: English (LTR layout)", out)
        self.assertIn("Long paragraphs (over 120 words): 1", out)
        self.assertIn("does not measure understanding", out)

    def test_analyze_arabic_sample(self):
        code, out, _ = run("analyze", str(EXAMPLES / "sample_arabic.md"))
        self.assertEqual(code, 0)
        self.assertIn("Language: Arabic (RTL layout)", out)
        self.assertIn("دورة الماء", out)

    def test_analyze_json(self):
        code, out, _ = run("analyze", str(EXAMPLES / "sample_english.md"), "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["statistics"]["words"], 578)
        self.assertEqual(data["language"], "en")

    def test_direct_text_and_stdin(self):
        code, out, _ = run("analyze", "--text", "# Title\n\n## A\n\nHello world. Bye now.")
        self.assertEqual(code, 0)
        self.assertIn("Sentences:    2", out)
        code, out, _ = run("analyze", "-", stdin="مرحبا بكم في الدرس. شكرا.".encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertIn("Arabic", out)

    def test_long_paragraph_option(self):
        code, out, _ = run("analyze", str(EXAMPLES / "sample_english.md"), "--long-paragraph", "40")
        self.assertIn("Long paragraphs (over 40 words)", out)

    def test_language_override_warns(self):
        code, out, _ = run("analyze", str(EXAMPLES / "sample_english.md"), "--language", "ar")
        self.assertIn("RTL", out)
        self.assertIn("overrides", out)


class ErrorTests(CliTestCase):
    def test_missing_file(self):
        code, out, err = run("analyze", str(self.dir / "missing.md"))
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.startswith("error: file not found"))
        self.assertNotIn("Traceback", err)

    def test_empty_file_and_unsupported_type_and_binary(self):
        for name, content, needle in (
            ("empty.txt", "", "empty"),
            ("blank.md", "  \n", "empty"),
            ("a.odt", b"PK\x03\x04", "unsupported file type"),
            ("bin.txt", b"ab\x00cd", "binary"),
        ):
            with self.subTest(name=name):
                code, _, err = run("analyze", str(self.write(name, content)))
                self.assertEqual(code, 1)
                self.assertIn(needle, err)

    def test_source_and_text_together(self):
        code, _, err = run("analyze", str(EXAMPLES / "sample_english.md"), "--text", "x")
        self.assertEqual(code, 1)
        self.assertIn("not both", err)

    def test_no_input(self):
        code, _, err = run("analyze")
        self.assertEqual(code, 1)
        self.assertIn("provide a lesson file", err)
        code, _, err = run("analyze", "--text", "   ")
        self.assertEqual(code, 1)

    def test_empty_stdin(self):
        code, _, err = run("analyze", "-", stdin=b"  ")
        self.assertEqual(code, 1)
        self.assertIn("standard input is empty", err)

    def test_invalid_arguments_are_usage_errors(self):
        src = str(EXAMPLES / "sample_english.md")
        bad = [
            ("analyze", src, "--long-paragraph", "3"),
            ("analyze", src, "--section-size", "abc"),
            ("analyze", src, "--language", "fr"),
            ("process", src, "-o", str(self.dir), "--section-size", "10"),
            ("process", src, "-o", str(self.dir), "--font-size", "99"),
            ("process", src, "-o", str(self.dir), "--line-spacing", "0.5"),
            ("process", src, "-o", str(self.dir), "--theme", "neon"),
            ("process", src, "-o", str(self.dir), "--font", "comic"),
            ("process", src),
            ("glossary", "bogus"),
        ]
        for argv in bad:
            with self.subTest(argv=argv):
                code, _, err = run(*argv)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)

    def test_forced_encoding_error_message(self):
        path = self.write("latin.txt", "Café lesson text here.".encode("latin-1"))
        code, _, err = run("analyze", str(path), "--encoding", "ascii")
        self.assertEqual(code, 1)
        self.assertIn("cannot decode", err)

    def test_utf8_warning_goes_to_stderr_not_crash(self):
        path = self.write("l.txt", b"Caf\xe9 is a nice place to read a long lesson every day of the week.\n" * 2)
        code, out, _ = run("process", str(path), "-o", str(self.dir / "o"))
        self.assertEqual(code, 0)
        self.assertTrue((self.dir / "o" / "lesson.html").exists())


class ProcessTests(CliTestCase):
    def test_process_english(self):
        out_dir = self.dir / "out"
        code, out, err = run("process", str(EXAMPLES / "sample_english.md"), "--output", str(out_dir),
                             "--theme", "dark", "--font-size", "22", "--line-spacing", "2.0", "--section-size", "150")
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()),
                         ["glossary.json", "lesson.html", "lesson.json", "notes.txt"])
        html = (out_dir / "lesson.html").read_text(encoding="utf-8")
        self.assertIn('data-theme="dark"', html)
        self.assertIn("--fs: 22px", html)
        self.assertIn("lesson.html", out)
        meta = json.loads((out_dir / "lesson.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["section_size_words"], 150)
        self.assertGreater(len(meta["sections"]), 5)

    def test_process_arabic_and_plain_text(self):
        for name, direction in (("sample_arabic.md", "rtl"), ("sample_plain.txt", "ltr")):
            with self.subTest(name=name):
                out_dir = self.dir / name
                code, _, _ = run("process", str(EXAMPLES / name), "-o", str(out_dir))
                self.assertEqual(code, 0)
                self.assertIn(f'dir="{direction}"', (out_dir / "lesson.html").read_text(encoding="utf-8")[:200])

    def test_process_with_glossary_and_title(self):
        out_dir = self.dir / "g"
        code, _, _ = run("process", str(EXAMPLES / "sample_english.md"), "-o", str(out_dir),
                         "--glossary", str(EXAMPLES / "sample_glossary.json"), "--title", "Plants 101")
        self.assertEqual(code, 0)
        html = (out_dir / "lesson.html").read_text(encoding="utf-8")
        self.assertIn("<title>Plants 101</title>", html)
        self.assertIn("The green pigment in chloroplasts", html)
        gloss = json.loads((out_dir / "glossary.json").read_text(encoding="utf-8"))
        by_term = {e["term"]: e for e in gloss["entries"]}
        self.assertEqual(by_term["chlorophyll"]["lessons"], ["Plants 101"])
        self.assertEqual(by_term["glucose"]["definition"], "")

    def test_process_bad_glossary(self):
        bad = self.write("bad.json", "{oops")
        code, _, err = run("process", str(EXAMPLES / "sample_english.md"), "-o", str(self.dir / "o"),
                           "--glossary", str(bad))
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)
        code, _, err = run("process", str(EXAMPLES / "sample_english.md"), "-o", str(self.dir / "o"),
                           "--glossary", str(self.dir / "nope.json"))
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_process_output_is_file(self):
        target = self.write("afile", "x")
        code, _, err = run("process", str(EXAMPLES / "sample_english.md"), "-o", str(target))
        self.assertEqual(code, 1)
        self.assertIn("not a directory", err)

    def test_process_direct_text(self):
        code, _, _ = run("process", "--text", "# Hello\n\n## One\n\nSome text here.", "-o", str(self.dir / "t"))
        self.assertEqual(code, 0)
        self.assertIn("<title>Hello</title>", (self.dir / "t" / "lesson.html").read_text(encoding="utf-8"))

    def test_large_document(self):
        paragraphs = "\n\n".join(f"## Section {i}\n\n" + " ".join(f"Sentence number {i} {j} is here." for j in range(15))
                                 for i in range(200))
        path = self.write("large.md", "# Large\n\n" + paragraphs)
        code, _, _ = run("process", str(path), "-o", str(self.dir / "L"))
        self.assertEqual(code, 0)


class GlossaryCommandTests(CliTestCase):
    def g(self, *args, **kw):
        return run("glossary", args[0], "--store", str(self.store), *args[1:], **kw)

    def test_add_edit_search_delete_cycle(self):
        code, out, _ = self.g("add", "--term", "Cell", "--definition", "Basic unit of life.", "--lesson", "Bio")
        self.assertEqual(code, 0)
        self.assertIn("Cell: Basic unit of life.", out)
        code, out, _ = self.g("add", "--term", "الخلية")
        self.assertIn("(no definition yet)", out)
        code, out, _ = self.g("list")
        self.assertIn("Cell: Basic unit of life.  [lessons: Bio]", out)
        code, out, _ = self.g("list", "--undefined")
        self.assertIn("الخلية", out)
        self.assertNotIn("Cell:", out)
        code, out, _ = self.g("edit", "الخلية", "--definition", "وحدة الحياة")
        self.assertEqual(code, 0)
        code, out, _ = self.g("search", "unit")
        self.assertIn("Cell", out)
        code, out, _ = self.g("search", "nothing-here")
        self.assertIn("No matches", out)
        code, out, _ = self.g("edit", "cell", "--rename", "Cells")
        self.assertIn("Cells", out)
        code, out, _ = self.g("delete", "Cells")
        self.assertEqual(code, 0)
        code, out, _ = self.g("list")
        self.assertNotIn("Cells", out)

    def test_errors(self):
        self.g("add", "--term", "A", "--definition", "x")
        code, _, err = self.g("add", "--term", "a")
        self.assertEqual((code, "already exists" in err), (1, True))
        code, _, err = self.g("delete", "missing")
        self.assertEqual((code, "not found" in err), (1, True))
        code, _, err = self.g("edit", "missing", "--definition", "x")
        self.assertEqual(code, 1)
        code, _, err = self.g("add", "--term", "   ")
        self.assertEqual(code, 1)

    def test_interactive_add_prompts(self):
        with mock.patch("builtins.input", side_effect=["Photosynthesis", "Making food from light"]):
            code, out, _ = self.g("add")
        self.assertEqual(code, 0)
        self.assertIn("Photosynthesis: Making food from light", out)
        with mock.patch("builtins.input", side_effect=EOFError):
            code, _, err = self.g("add")
        self.assertEqual(code, 1)
        self.assertIn("no input available", err)

    def test_export_import_roundtrip(self):
        self.g("add", "--term", "Cell", "--definition", "Unit.")
        target = self.dir / "exp" / "glossary.json"
        code, out, _ = self.g("export", "--output", str(target))
        self.assertEqual(code, 0)
        self.assertIn("Exported 1 term(s)", out)
        other = self.dir / "other.json"
        code, out, _ = run("glossary", "import", str(target), "--store", str(other))
        self.assertIn("1 added", out)
        code, out, _ = run("glossary", "import", str(target), "--store", str(other))
        self.assertIn("1 skipped", out)
        positional = self.dir / "pos.json"
        code, _, _ = self.g("export", str(positional))
        self.assertEqual(code, 0)
        self.assertTrue(positional.exists())

    def test_export_to_stdout_is_valid_json(self):
        self.g("add", "--term", "الماء", "--definition", "سائل")
        code, out, _ = self.g("export")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["entries"][0]["term"], "الماء")

    def test_import_invalid(self):
        bad = self.write("bad.json", '{"entries": [{"definition": "x"}]}')
        code, _, err = run("glossary", "import", str(bad), "--store", str(self.store))
        self.assertEqual(code, 1)
        self.assertIn("term", err)
        code, _, err = run("glossary", "import", str(self.dir / "none.json"), "--store", str(self.store))
        self.assertEqual(code, 1)

    def test_corrupt_store_gives_clear_error(self):
        self.store.write_text("not json", encoding="utf-8")
        code, _, err = self.g("list")
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)

    def test_candidates_command(self):
        code, out, _ = run("glossary", "candidates", str(EXAMPLES / "sample_english.md"), "--max-terms", "5")
        self.assertEqual(code, 0)
        self.assertIn("glucose", out)
        self.assertLessEqual(len([l for l in out.splitlines() if "  x" in l]), 5)
        code, out, _ = run("glossary", "candidates", str(EXAMPLES / "sample_english.md"), "--add", "--store", str(self.store))
        self.assertIn("with empty definitions", out)
        code, out, _ = self.g("list", "--undefined")
        self.assertIn("glucose", out)

    def test_default_store_used_without_flag(self):
        code, _, _ = run("glossary", "add", "--term", "X", "--definition", "y")
        self.assertEqual(code, 0)
        self.assertTrue((self.dir / "default.json").exists())


if __name__ == "__main__":
    unittest.main()
