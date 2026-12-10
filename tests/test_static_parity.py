"""The JavaScript engine (static site) must produce the same lesson as the Python pipeline."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from accessforge.accessibility import ReadingSettings  # noqa: E402
from accessforge.exporter import build_pack_glossary, render_html, render_text  # noqa: E402
from accessforge.glossary import Glossary  # noqa: E402
from accessforge.lesson import build_lesson  # noqa: E402
from accessforge.parser import parse_text  # noqa: E402
from tools.build_static import build  # noqa: E402

EX = ROOT / "examples"
CASES = []


def add(text, **kw):
    CASES.append({"text": text, **kw})


add((EX / "sample_english.md").read_text(encoding="utf-8"), filename="sample_english.md", section_size=150)
add((EX / "sample_arabic.md").read_text(encoding="utf-8"), filename="sample_arabic.md")
add((EX / "sample_plain.txt").read_text(encoding="utf-8"), filename="sample_plain.txt")
add("# Title\n\nSetext Heading\n================\n\nBody with `code`, **bold**, *italic* and a [link](https://example.com/x).\n\n"
    "1. one\n2. two\n\n- a\n- b\n  continued\n\n```\nraw <b>\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n> quoted line\n", filename="x.md")
add("# درس\n\nيحدث **التبخر** كل يوم. ثم والتبخر مستمر. وبالتبخر يرتفع البخار. للتبخر أثر كبير.\n\n## الماء\n\nالماء مهم جدا. " * 3,
    glossary=[{"term": "التبخر", "definition": "تحول الماء إلى بخار"}], section_size=60)
add("INTRODUCTION\n\nSome words here for the intro paragraph. Dr. Smith went home. It was late.\n\nChapter 1\n\nMore text in chapter one.\n\n1.2 Detail\n\nDetails go here.", filename="p.txt")
add("Just one plain line without any structure at all")
add("# T\n\n" + " ".join(["Sentence number %d is here." % i for i in range(80)]), section_size=100, settings={"theme": "cream", "font": "dyslexia", "font_size": 22, "line_spacing": 2.0})
add("---\ntitle: Front Matter Title\n---\n\n# Front Matter Title\n\nBody text for the front matter example.\n", filename="f.md")


def python_result(case):
    doc = parse_text(case["text"], fmt=("markdown" if case.get("filename", "").endswith(".md") or re.search(r"(?m)^ {0,3}#{1,6}[ \t]+\S", case["text"]) and not case.get("filename", "").endswith(".txt") else "text"),
                     source=case.get("filename", "<web>"), fallback_title=(case.get("filename") or "Untitled lesson").rsplit(".", 1)[0])
    lesson = build_lesson(doc, section_size=case.get("section_size", 300))
    g = Glossary.from_dict(case.get("glossary", []))
    pack = build_pack_glossary(lesson, g)
    s = case.get("settings", {})
    settings = ReadingSettings(theme=s.get("theme", "auto"), font=s.get("font", "default"), font_size=s.get("font_size", 18),
                               line_spacing=s.get("line_spacing", 1.7))
    return lesson, render_text(lesson, pack), render_html(lesson, settings, pack)


def body_of(html):
    return html[html.index('<nav class="toc"'):html.index("</main>")]


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class ParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        build(Path(cls.tmp.name))
        proc = subprocess.run(["node", str(ROOT / "tests" / "parity_runner.js")], input=json.dumps({"site": cls.tmp.name, "cases": CASES}),
                              capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise RuntimeError(proc.stderr)
        cls.js = json.loads(proc.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_all_cases_ran(self):
        for i, r in enumerate(self.js["out"]):
            if i != 6 or r["ok"]:
                self.assertTrue(r["ok"], (i, r.get("error")))

    def test_notes_identical(self):
        for i, case in enumerate(CASES):
            lesson, notes, _ = python_result(case)
            self.assertEqual(self.js["out"][i]["notes"], notes, f"case {i}")

    def test_lesson_body_identical(self):
        for i, case in enumerate(CASES):
            _, _, html = python_result(case)
            self.assertEqual(body_of(self.js["out"][i]["html"]), body_of(html), f"case {i}")

    def test_title_language_direction(self):
        for i, case in enumerate(CASES):
            lesson, _, _ = python_result(case)
            js = self.js["out"][i]
            self.assertEqual((js["title"], js["language"], js["direction"], js["sections"]),
                             (lesson.title, lesson.language, lesson.direction, len(lesson.sections)), f"case {i}")

    def test_analysis_matches(self):
        for i, case in enumerate(CASES):
            lesson, _, _ = python_result(case)
            py = lesson.analysis.to_dict()
            js = self.js["out"][i]["analysis"]
            for key in ("language", "direction", "outline", "long_paragraphs", "candidate_terms", "warnings"):
                self.assertEqual(js[key], py[key], f"case {i} {key}")
            for key in ("words", "sentences", "paragraphs", "list_items", "headings", "code_blocks", "characters", "estimated_reading_minutes", "long_sentences"):
                self.assertEqual(js["statistics"][key], py["statistics"][key], f"case {i} {key}")
            self.assertEqual(js["complexity"]["label"], py["complexity"]["label"], f"case {i}")
            self.assertAlmostEqual(js["complexity"]["score"], py["complexity"]["score"], delta=0.11, msg=f"case {i}")
            self.assertEqual(js["repeated_terms"], py["repeated_terms"], f"case {i}")

    def test_settings_are_applied(self):
        html = self.js["out"][7]["html"]
        self.assertIn('data-theme="cream"', html)
        self.assertIn("--fs: 22px; --lh: 2.0; --ls: 0.0em;", html)

    def test_zip_signature(self):
        self.assertEqual(self.js["zipOk"]["sig"], [0x50, 0x4B, 0x03, 0x04])


if __name__ == "__main__":
    unittest.main()
