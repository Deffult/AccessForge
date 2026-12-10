import html as htmllib
import json
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from accessforge.accessibility import ReadingSettings
from accessforge.exporter import (
    ExportError, build_pack_glossary, export_study_pack, lesson_metadata, render_html,
    render_inline, render_text,
)
from accessforge.glossary import Glossary
from accessforge.language import words
from accessforge.lesson import build_lesson
from accessforge.parser import CODE, HEADING, parse_text

VOID = {"meta", "br", "input", "link", "hr", "img"}
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

EN = (
    "# Plants and Light\n\n## Basics\n\nPlants use **photosynthesis** to make food. "
    "Chlorophyll absorbs light.\n\n- Light\n- Water\n\n## More\n\nSecond section text here.\n"
)
AR = "# الماء\n\n## التبخر\n\nيسمى هذا التحول **التبخر**. تساهم النباتات أيضًا.\n\n## التكاثف\n\nتتكون الغيوم.\n"
MIXED = "# Mixed\n\n## Part\n\nالماء مهم جدا للحياة و Water is important لكل الكائنات (H2O).\n\nEnglish paragraph follows here.\n"


class Structure(HTMLParser):
    """Collects structural facts and checks tag balance."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.errors = [], []
        self.ids, self.hrefs, self.labels_for = [], [], []
        self.tags, self.headings = [], []
        self.attrs_by_tag = {}
        self._in_h = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        self.attrs_by_tag.setdefault(tag, []).append(a)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a" and a.get("href", "").startswith("#"):
            self.hrefs.append(a["href"][1:])
        if tag == "label" and "for" in a:
            self.labels_for.append(a["for"])
        if re.fullmatch(r"h[1-6]", tag):
            self._in_h = [tag, ""]
        if tag not in VOID:
            self.stack.append(tag)

    def handle_data(self, data):
        if self._in_h:
            self._in_h[1] += data

    def handle_endtag(self, tag):
        if self._in_h and self._in_h[0] == tag:
            self.headings.append(tuple(self._in_h))
            self._in_h = None
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}> with stack {self.stack[-3:]}")
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()


def structure(html):
    s = Structure()
    s.feed(html)
    s.close()
    return s


def make(text, **kwargs):
    return build_lesson(parse_text(text, fmt="markdown"), **kwargs)


def definitions():
    g = Glossary()
    g.add("photosynthesis", "How plants make food from light.")
    g.add("chlorophyll", "Green pigment.")
    return g


class HtmlStructureTests(unittest.TestCase):
    def check_valid(self, html):
        s = structure(html)
        self.assertEqual(s.errors, [])
        self.assertEqual(s.stack, [])
        self.assertEqual(len(s.ids), len(set(s.ids)), "duplicate ids")
        for target in s.hrefs:
            self.assertIn(target, s.ids, f"broken in-page link #{target}")
        for target in s.labels_for:
            self.assertIn(target, s.ids)
        return s

    def test_english_page(self):
        html = render_html(make(EN), glossary=definitions())
        s = self.check_valid(html)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn('<html lang="en" dir="ltr"', html)
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', html)
        self.assertEqual(s.tags.count("h1"), 1)
        for landmark in ("header", "nav", "main", "footer", "article"):
            self.assertEqual(s.tags.count(landmark), 1 + (landmark == "nav") * 0 if landmark != "nav" else s.tags.count("nav"), landmark)
        self.assertEqual(s.tags.count("main"), 1)
        self.assertIn("title", s.tags)
        self.assertEqual(s.attrs_by_tag["a"][0]["href"], "#main")  # skip link first
        self.assertEqual(s.attrs_by_tag["nav"][0]["aria-label"], "Contents")

    def test_heading_hierarchy_never_skips(self):
        s = self.check_valid(render_html(make("# T\n\n## A\n\nx y.\n\n#### D\n\nz.\n"), glossary=Glossary()))
        levels = [int(t[1]) for t, _ in s.headings]
        self.assertEqual(levels[0], 1)
        for prev, cur in zip(levels, levels[1:]):
            self.assertLessEqual(cur - prev, 1, levels)

    def test_toc_links_to_every_section(self):
        lesson = make(EN)
        s = self.check_valid(render_html(lesson))
        for sec in lesson.sections:
            self.assertIn(sec.id, s.hrefs)
            self.assertIn(sec.id, s.ids)

    def test_sections_labelled_and_navigable(self):
        s = self.check_valid(render_html(make(EN)))
        sections = s.attrs_by_tag["section"]
        self.assertTrue(all(a["aria-labelledby"] + "" in s.ids for a in sections))
        h2s = [a for a in s.attrs_by_tag["h2"] if a.get("id", "").endswith("-h")]
        self.assertGreaterEqual(len(h2s), 2)
        self.assertTrue(all(a.get("tabindex") == "-1" for a in h2s))
        self.assertTrue(any(a.get("rel") == "next" for a in s.attrs_by_tag["a"]))
        self.assertTrue(any(a.get("rel") == "prev" for a in s.attrs_by_tag["a"]))

    def test_progress_indicator_and_status_region(self):
        html = render_html(make(EN))
        s = self.check_valid(html)
        bar = next(a for a in s.attrs_by_tag["div"] if a.get("role") == "progressbar")
        self.assertEqual((bar["aria-valuemin"], bar["aria-valuemax"]), ("0", "100"))
        self.assertIn("aria-label", bar)
        self.assertIn('role="status"', html)

    def test_page_is_self_contained_and_offline(self):
        html = render_html(make(EN), glossary=definitions())
        self.assertNotIn("<link", html)
        self.assertNotRegex(html, r"<script[^>]+src=")
        self.assertNotRegex(html, r"<img[^>]+src=[\"']?https?")
        self.assertNotRegex(html, r"url\(\s*[\"']?https?")
        self.assertNotIn("@import", html)
        self.assertIn("Content-Security-Policy", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotRegex(html, r"(?:src|href)=\"https?://")  # sample has no links

    def test_unreplaced_placeholders_never_remain(self):
        self.assertNotRegex(render_html(make(EN)), r"\{\{[A-Z_]+\}\}")

    def test_initial_settings_baked_in(self):
        html = render_html(make(EN), ReadingSettings(theme="high-contrast", font_size=26, font="dyslexia", line_spacing=2.1))
        self.assertIn('data-theme="high-contrast"', html)
        self.assertIn('data-font="dyslexia"', html)
        self.assertIn("--fs: 26px", html)
        self.assertIn("--lh: 2.1", html)
        self.assertIn('<option value="high-contrast" selected>', html)

    def test_script_has_working_handlers_for_every_control(self):
        html = render_html(make(EN))
        for ident in ("af-font-size", "af-font-dec", "af-font-inc", "af-line-spacing", "af-letter-spacing",
                      "af-theme", "af-font", "af-focus", "af-terms", "af-reset", "af-settings-toggle"):
            self.assertIn(f'id="{ident}"', html)
            self.assertIn(f"'{ident}'", html)


class DirectionTests(unittest.TestCase):
    def test_arabic_page_is_rtl_with_arabic_ui(self):
        lesson = make(AR)
        html = render_html(lesson)
        s = structure(html)
        self.assertEqual(s.errors, [])
        self.assertIn('<html lang="ar" dir="rtl"', html)
        self.assertIn("إعدادات القراءة", html)
        self.assertIn('<h1 dir="rtl">الماء</h1>', html)
        self.assertIn("<p dir=\"rtl\">", html)
        self.assertNotIn("&#x", html.split("<main")[1].split("</main>")[0].replace("&#x2190;", "").replace("&#x2192;", ""))

    def test_english_page_paragraphs_are_ltr(self):
        html = render_html(make(EN))
        self.assertIn("<p dir=\"ltr\">", html)
        self.assertNotIn('dir="rtl"', html.split("<main")[1])

    def test_mixed_document_keeps_per_paragraph_direction(self):
        lesson = make(MIXED)
        html = render_html(lesson)
        self.assertEqual(structure(html).errors, [])
        main = re.search(r"<main[^>]*>(.*)</main>", html, re.S).group(1)
        paragraphs = re.findall(r"<p([^>]*)>(.*?)</p>", main, re.S)
        self.assertEqual(len(paragraphs), 2)
        arabic_attrs, arabic_text = paragraphs[0]
        english_attrs, _ = paragraphs[1]
        self.assertIn('dir="rtl"', arabic_attrs)
        self.assertIn('dir="ltr"', english_attrs)
        # Mixed paragraph text survives intact, including Latin runs and the formula.
        self.assertIn("Water is important", arabic_text)
        self.assertIn("(H2O)", arabic_text)

    def test_arabic_paragraph_in_english_page_gets_lang(self):
        text = "# Title\n\n## S\n\nThis is an English page with enough English words to dominate everything here.\n\nنص عربي قصير هنا للتجربة والاختبار فقط.\n"
        html = render_html(make(text))
        self.assertIn('lang="ar"', html)
        self.assertIn('<html lang="en" dir="ltr"', html)

    def test_forced_language(self):
        lesson = make(EN, language="ar")
        self.assertEqual((lesson.language, lesson.direction), ("ar", "rtl"))
        self.assertIn('<html lang="ar" dir="rtl"', render_html(lesson))

    def test_unicode_preserved_exactly(self):
        text = "# ملف\n\n## قسم\n\nمُحَمَّد‏ يكتب (Test) — “اقتباس” ١٢٣ 🌿 é.\n"
        html = render_html(make(text))
        for fragment in ("مُحَمَّد‏", "“اقتباس”", "١٢٣", "🌿", "é"):
            self.assertIn(fragment, html)


class ContentTests(unittest.TestCase):
    def body_text(self, html):
        main = re.search(r"<main[^>]*>(.*)</main>", html, re.S).group(1)
        main = re.sub(r"<div class=\"term-box\".*?</div>", " ", main, flags=re.S)
        main = re.sub(r"<nav class=\"section-nav\".*?</nav>", " ", main, flags=re.S)
        main = re.sub(r"<h[2-6][ >].*?</h[2-6]>", " ", main, flags=re.S)
        main = re.sub(r"<pre.*?</pre>", " ", main, flags=re.S)
        main = re.sub(r"<[^>]+>", " ", main)
        return htmllib.unescape(main)

    def test_all_original_words_present_in_order(self):
        for name in ("sample_english.md", "sample_arabic.md"):
            with self.subTest(name=name):
                from accessforge.parser import load_document
                doc = load_document(EXAMPLES / name)
                lesson = build_lesson(doc, section_size=100)
                shown = words(self.body_text(render_html(lesson)))
                expected = []
                for b in doc.blocks:
                    if b.kind not in (CODE, HEADING):
                        expected += words(b.plain)
                self.assertEqual(shown, expected)

    def test_html_is_escaped(self):
        text = "# <script>alert(1)</script>\n\n## <b>Head</b>\n\nText <img src=x onerror=alert(1)> & more \"quotes\".\n"
        html = render_html(make(text))
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>Head", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertEqual(structure(html).errors, [])

    def test_script_close_tag_in_content_cannot_break_page(self):
        html = render_html(make("# T\n\n## S\n\nEvil </script><script>alert(1)</script> text here.\n"))
        self.assertEqual(html.count("</script>"), 2)  # config + behaviour only

    def test_inline_markdown_rendering(self):
        self.assertEqual(render_inline("a **b** *c* `d<e` [x](https://x.org?a=1&b=2)", True),
                         'a <strong>b</strong> <em>c</em> <code>d&lt;e</code> '
                         '<a href="https://x.org?a=1&amp;b=2" rel="noopener noreferrer">x</a>')
        self.assertEqual(render_inline("**b** <i>", False), "**b** &lt;i&gt;")
        self.assertEqual(render_inline("[x](javascript:alert(1))", True), "[x](javascript:alert(1))")
        self.assertEqual(render_inline("2 * 3 * 4", True), "2 * 3 * 4")

    def test_code_block_is_focusable_and_ltr(self):
        html = render_html(make("# T\n\n## C\n\n```\nx = 1 < 2\n```\n"))
        self.assertIn('<pre tabindex="0" role="region"', html)
        self.assertIn("x = 1 &lt; 2", html)

    def test_ordered_list_start_preserved(self):
        html = render_html(make("# T\n\n## L\n\n3. three\n4. four\n"))
        self.assertIn('<ol class="body-list" start="3"', html)


class GlossaryDisplayTests(unittest.TestCase):
    def test_defined_terms_highlighted_once_and_explained(self):
        lesson = make(EN)
        html = render_html(lesson, glossary=build_pack_glossary(lesson, definitions()))
        s = structure(html)
        self.assertEqual(s.errors, [])
        self.assertEqual(html.count('<span class="term">photosynthesis</span>'), 1)
        self.assertIn("<dt dir=\"auto\">photosynthesis</dt><dd dir=\"auto\">How plants make food from light.</dd>", html)
        self.assertIn('class="term-box"', html)

    def test_undefined_terms_never_get_invented_definitions(self):
        lesson = make(EN)
        glossary = build_pack_glossary(lesson, None)
        html = render_html(lesson, glossary=glossary)
        self.assertIn("No definition yet", html)
        self.assertNotIn('class="term-box"', html)
        self.assertNotIn('class="term"', html)
        for entry in glossary.entries():
            self.assertEqual(entry.definition, "")

    def test_arabic_term_highlight(self):
        lesson = make(AR)
        g = Glossary()
        g.add("التبخر", "تحول الماء إلى بخار.")
        html = render_html(lesson, glossary=build_pack_glossary(lesson, g))
        self.assertIn('<span class="term">التبخر</span>', html)
        self.assertIn("تحول الماء إلى بخار.", html)

    def test_terms_not_highlighted_inside_code_or_links(self):
        lesson = make("# T\n\n## S\n\nSee `photosynthesis` and [photosynthesis](https://example.org) then photosynthesis.\n")
        html = render_html(lesson, glossary=build_pack_glossary(lesson, definitions()))
        self.assertIn("<code>photosynthesis</code>", html)
        self.assertEqual(html.count('<span class="term">'), 1)
        self.assertEqual(structure(html).errors, [])

    def test_term_with_special_characters(self):
        lesson = make("# T\n\n## S\n\nUse R&D budgets wisely.\n")
        g = Glossary()
        g.add("R&D", "Research and development.")
        html = render_html(lesson, glossary=build_pack_glossary(lesson, g))
        self.assertIn('<span class="term">R&amp;D</span>', html)

    def test_pack_glossary_associates_and_keeps_user_entries(self):
        lesson = make(EN)
        base = definitions()
        base.add("unrelated", "Not in the lesson.")
        pack = build_pack_glossary(lesson, base)
        self.assertEqual(pack.get("photosynthesis").lessons, [lesson.title])
        self.assertEqual(pack.get("unrelated").lessons, [])
        self.assertEqual(len(base.get("photosynthesis").lessons), 0, "base must not be mutated")


class TextAndMetadataTests(unittest.TestCase):
    def test_plain_text_is_clean(self):
        lesson = make(EN)
        text = render_text(lesson, build_pack_glossary(lesson, definitions()))
        self.assertNotIn("**", text)
        self.assertIn("## Basics", text)
        self.assertIn("- Light", text)
        self.assertIn("photosynthesis: How plants make food from light.", text)
        self.assertTrue(text.endswith("\n"))
        self.assertIn("(No definition yet)", render_text(lesson, build_pack_glossary(lesson, None)))

    def test_plain_text_arabic(self):
        text = render_text(make(AR))
        self.assertIn("## التبخر", text)
        self.assertIn("يسمى هذا التحول التبخر.", text)

    def test_links_kept_as_text_with_url(self):
        text = render_text(make("# T\n\n## S\n\nRead [the guide](https://example.org/g) now.\n"))
        self.assertIn("Read the guide (https://example.org/g) now.", text)

    def test_metadata_structure(self):
        meta = lesson_metadata(make(EN))
        json.dumps(meta, ensure_ascii=False)
        self.assertEqual(meta["format"], "accessforge-lesson")
        self.assertEqual(meta["language"], "en")
        self.assertEqual([s["id"] for s in meta["sections"]], ["s1", "s2"])
        self.assertIn("do not measure comprehension", meta["notice"])
        self.assertNotIn("generated_at", meta)

    def test_metadata_deterministic(self):
        a = json.dumps(lesson_metadata(make(EN)), sort_keys=True)
        b = json.dumps(lesson_metadata(make(EN)), sort_keys=True)
        self.assertEqual(a, b)


class StudyPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pack_files_written_locally(self):
        result = export_study_pack(make(EN), self.dir / "nested" / "pack", glossary=definitions())
        self.assertEqual(sorted(p.name for p in result.directory.iterdir()),
                         ["glossary.json", "lesson.html", "lesson.json", "notes.txt"])
        for path in result.files.values():
            self.assertGreater(path.stat().st_size, 0)
        meta = json.loads((result.directory / "lesson.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["title"], "Plants and Light")
        gloss = json.loads((result.directory / "glossary.json").read_text(encoding="utf-8"))
        terms = {e["term"]: e for e in gloss["entries"]}
        self.assertEqual(terms["photosynthesis"]["definition"], "How plants make food from light.")
        self.assertEqual(terms["photosynthesis"]["lessons"], ["Plants and Light"])

    def test_arabic_pack_is_utf8(self):
        result = export_study_pack(make(AR), self.dir)
        raw = result.files["html"].read_bytes().decode("utf-8")
        self.assertIn("التبخر", raw)
        self.assertIn("التبخر", result.files["metadata"].read_text(encoding="utf-8"))

    def test_rerun_replaces_files_and_leaves_no_temp_files(self):
        export_study_pack(make(EN), self.dir)
        (self.dir / "extra.txt").write_text("keep me", encoding="utf-8")
        export_study_pack(make(EN), self.dir)
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, ["extra.txt", "glossary.json", "lesson.html", "lesson.json", "notes.txt"])

    def test_glossary_roundtrip_from_pack(self):
        result = export_study_pack(make(EN), self.dir)
        reloaded = Glossary.load(result.files["glossary"])
        self.assertTrue(len(reloaded) > 0)
        reloaded.edit("photosynthesis", definition="Student's own words.")
        reloaded.save(self.dir / "mine.json")
        second = export_study_pack(make(EN), self.dir / "p2", glossary=Glossary.load(self.dir / "mine.json"))
        self.assertIn("Student&#x27;s own words.", second.files["html"].read_text(encoding="utf-8"))

    def test_output_path_is_a_file(self):
        target = self.dir / "file.txt"
        target.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(ExportError, "not a directory"):
            export_study_pack(make(EN), target)
        with self.assertRaises(ExportError):
            export_study_pack(make(EN), target / "sub")

    def test_example_files_export(self):
        from accessforge.parser import load_document
        for name in ("sample_english.md", "sample_arabic.md", "sample_plain.txt"):
            with self.subTest(name=name):
                lesson = build_lesson(load_document(EXAMPLES / name), section_size=120)
                result = export_study_pack(lesson, self.dir / name)
                html = result.files["html"].read_text(encoding="utf-8")
                self.assertEqual(structure(html).errors, [])
                self.assertGreater(len(lesson.sections), 3)


if __name__ == "__main__":
    unittest.main()
