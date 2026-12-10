import unittest

from accessforge.language import (
    count_scripts, count_words, detect_direction, detect_language, dominant_language,
    normalize_term, split_sentences, words,
)


class LanguageTests(unittest.TestCase):
    def test_detect_language(self):
        self.assertEqual(detect_language("Plants make food from light."), "en")
        self.assertEqual(detect_language("النباتات تصنع غذاءها من الضوء"), "ar")
        self.assertEqual(detect_language("النباتات plants تصنع food غذاءها"), "mixed")
        self.assertEqual(detect_language("123 456 ... !!!"), "unknown")
        self.assertEqual(detect_language(""), "unknown")

    def test_direction(self):
        self.assertEqual(detect_direction("الماء مهم"), "rtl")
        self.assertEqual(detect_direction("Water is vital"), "ltr")
        self.assertEqual(detect_direction("12345"), "ltr")
        self.assertEqual(dominant_language("الماء مهم (water)"), "ar")

    def test_mixed_sentence_counts(self):
        arabic, other = count_scripts("الماء H2O water")
        self.assertEqual(arabic, 5)
        self.assertEqual(other, 7)

    def test_words_keep_arabic_diacritics_and_hyphens(self):
        self.assertEqual(words("مُحَمَّد يكتب"), ["مُحَمَّد", "يكتب"])
        self.assertEqual(words("well-known don't 3.14"), ["well-known", "don't", "3", "14"])
        self.assertEqual(count_words("  "), 0)

    def test_normalize_term(self):
        self.assertEqual(normalize_term("  Photo   Synthesis "), "photo synthesis")
        self.assertEqual(normalize_term("الْمَاءُ"), normalize_term("الماء"))
        self.assertEqual(normalize_term("أحمد"), normalize_term("احمد"))
        self.assertEqual(normalize_term("ＡＢＣ"), "abc")


class SentenceTests(unittest.TestCase):
    def test_basic_split(self):
        self.assertEqual(
            split_sentences("One is here. Two is here! Is three here? Yes."),
            ["One is here.", "Two is here!", "Is three here?", "Yes."],
        )

    def test_abbreviations_decimals_initials(self):
        text = "Dr. Smith measured 3.14 metres, e.g. in the lab. J. Doe agreed."
        self.assertEqual(len(split_sentences(text)), 2)

    def test_lowercase_after_period_is_not_boundary(self):
        self.assertEqual(len(split_sentences("See fig. 2 for details. Next.")), 2)

    def test_arabic_punctuation(self):
        text = "ما هي الدورة؟ هي حركة الماء. تبدأ بالتبخر!"
        self.assertEqual(len(split_sentences(text)), 3)

    def test_quotes_and_ellipsis(self):
        parts = split_sentences('He said "stop." Then he left… Later he came back.')
        self.assertEqual(len(parts), 3)

    def test_no_words_lost(self):
        text = "First sentence. Second one? Third! Dr. Who is fourth. Fifth."
        self.assertEqual(" ".join(split_sentences(text)).split(), text.split())

    def test_empty(self):
        self.assertEqual(split_sentences("   "), [])


if __name__ == "__main__":
    unittest.main()
