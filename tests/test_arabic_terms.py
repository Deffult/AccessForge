import unittest

from accessforge.accessibility import ReadingSettings
from accessforge.exporter import render_html
from accessforge.glossary import Glossary
from accessforge.language import has_arabic, prefix_variants, term_regex
from accessforge.lesson import build_lesson
from accessforge.parser import parse_text

TEXT = "# درس\n\nيحدث التبخر من البحر. ثم والتبخر مستمر، وبالتبخر يرتفع البخار. التبخرات ليست مثله."


class PrefixMatchingTests(unittest.TestCase):
    def test_helpers(self):
        self.assertTrue(has_arabic("abc ماء"))
        self.assertFalse(has_arabic("water"))
        self.assertEqual(term_regex("water", "water"), "water")
        self.assertIn("ال", term_regex("ماء", "ماء"))
        self.assertEqual(prefix_variants("والتبخر")[0], "والتبخر")
        self.assertIn("التبخر", prefix_variants("والتبخر"))

    def test_find_in_text_with_prefixes(self):
        g = Glossary()
        g.add("التبخر", "x")
        self.assertEqual(len(g.find_in_text("وبالتبخر يرتفع")), 1)
        self.assertEqual(len(g.find_in_text("للتبخر")), 1)
        self.assertEqual(len(g.find_in_text("التبخرات")), 0)

    def test_term_without_article_matches_with_article(self):
        g = Glossary()
        g.add("تبخر", "x")
        self.assertEqual(len(g.find_in_text("حدث والتبخر")), 1)

    def test_english_terms_unchanged(self):
        g = Glossary()
        g.add("stomata", "x")
        self.assertEqual(len(g.find_in_text("the stomata open")), 1)
        self.assertEqual(len(g.find_in_text("bstomata")), 0)

    def test_highlight_wraps_prefixed_form_and_adds_term_box(self):
        g = Glossary()
        g.add("التبخر", "تحول الماء إلى بخار")
        lesson = build_lesson(parse_text(TEXT, fmt="markdown"))
        html = render_html(lesson, ReadingSettings(), g)
        self.assertIn('<span class="term">التبخر</span>', html)
        self.assertIn("تحول الماء إلى بخار", html)

    def test_highlight_prefixed_first_occurrence(self):
        g = Glossary()
        g.add("التبخر", "تعريف")
        lesson = build_lesson(parse_text("# د\n\nيرتفع والتبخر هنا.", fmt="markdown"))
        html = render_html(lesson, ReadingSettings(), g)
        self.assertIn('<span class="term">والتبخر</span>', html)

    def test_longer_word_not_matched(self):
        g = Glossary()
        g.add("ماء", "تعريف")
        lesson = build_lesson(parse_text("# د\n\nكلمة مثل الماءات ليست هي.", fmt="markdown"))
        html = render_html(lesson, ReadingSettings(), g)
        self.assertNotIn('class="term"', html.split("<main")[1])


if __name__ == "__main__":
    unittest.main()
