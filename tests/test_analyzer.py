import json
import unittest

from accessforge.analyzer import (
    analyze_document, classify, flesch_reading_ease, format_report, measure_complexity,
)
from accessforge.language import words
from accessforge.parser import parse_text

SIMPLE = "The cat sat. The dog ran. We like it. It is fun. We go now."
HARD = (
    "Photosynthesis fundamentally transforms electromagnetic radiation into biochemical "
    "energy through extraordinarily complicated intermediate reactions, notwithstanding "
    "considerable environmental variation across heterogeneous ecosystems."
)


def doc_of(text, fmt="markdown"):
    return parse_text(text, fmt=fmt)


class CountTests(unittest.TestCase):
    def test_exact_counts(self):
        doc = doc_of("# T\n\n## Intro\n\nOne two three. Four five!\n\nSix seven eight nine?\n\n- ten eleven\n- twelve\n")
        r = analyze_document(doc)
        self.assertEqual(r.paragraphs, 2)
        self.assertEqual(r.list_items, 2)
        self.assertEqual(r.headings, 1)
        self.assertEqual(r.sentences, 5)  # 2 + 1 + two list items
        self.assertEqual(r.words, 1 + 5 + 4 + 3 + 0 + 0)  # heading + paras + list items
        self.assertEqual(r.reading_minutes, 1)

    def test_code_block_not_counted(self):
        doc = doc_of("## A\n\nOne two.\n\n```\nlots of code words here\n```\n")
        r = analyze_document(doc)
        self.assertEqual(r.code_blocks, 1)
        self.assertEqual(r.words, 3)

    def test_reading_time_scales(self):
        doc = doc_of("## A\n\n" + " ".join(["word."] * 999) + "\n")
        self.assertEqual(analyze_document(doc).reading_minutes, 5)

    def test_markdown_markers_not_counted_as_words(self):
        r = analyze_document(doc_of("## A\n\nSome **bold** text with [a link](https://example.org/x).\n"))
        self.assertEqual(r.words, 1 + 6 + 0)


class ComplexityTests(unittest.TestCase):
    def test_hard_scores_higher_than_simple(self):
        easy = measure_complexity(words(SIMPLE), 5)
        hard = measure_complexity(words(HARD), 1)
        self.assertLess(easy.score, 30)
        self.assertEqual(easy.label, "easy")
        self.assertGreater(hard.score, 55)
        self.assertEqual(hard.label, "challenging")
        self.assertGreater(hard.score, easy.score)

    def test_formula_is_transparent(self):
        # 10 words per sentence, 2 of 10 words are long (>= 7 letters)
        wl = ["aaaaaaa", "bbbbbbb"] + ["cc"] * 8
        cx = measure_complexity(wl, 1)
        self.assertAlmostEqual(cx.score, 50 * 10 / 40 + 50 * 0.2 / 0.4)
        self.assertAlmostEqual(cx.long_word_ratio, 0.2)

    def test_score_is_bounded_and_empty_safe(self):
        self.assertEqual(measure_complexity([], 0).score, 0.0)
        huge = measure_complexity(["abcdefghijkl"] * 500, 1)
        self.assertLessEqual(huge.score, 100.0)

    def test_labels(self):
        self.assertEqual([classify(x) for x in (0, 29.9, 30, 54.9, 55, 100)],
                         ["easy", "easy", "moderate", "moderate", "challenging", "challenging"])

    def test_flesch_english_only(self):
        self.assertGreater(flesch_reading_ease(words(SIMPLE), 5), 80)
        self.assertLess(flesch_reading_ease(words(HARD), 1), 0)
        self.assertIsNone(flesch_reading_ease(words("النباتات تصنع الغذاء"), 1))
        r = analyze_document(doc_of("## ا\n\nالماء مهم للحياة. يحتاج إليه الجميع.\n"))
        self.assertIsNone(r.flesch_reading_ease)


class StructureTests(unittest.TestCase):
    def test_long_paragraphs_flagged_with_threshold(self):
        long_p = " ".join(["This is a sentence with seven words."] * 20)
        doc = doc_of(f"## A\n\nShort one here.\n\n{long_p}\n")
        r = analyze_document(doc, long_paragraph_words=100)
        self.assertEqual([p.index for p in r.long_paragraphs], [2])
        self.assertEqual(r.long_paragraphs[0].words, 140)
        self.assertEqual(len(analyze_document(doc, long_paragraph_words=200).long_paragraphs), 0)

    def test_outline_levels_and_word_counts(self):
        doc = doc_of("# T\n\n## A\n\none two.\n\n### A1\n\nthree four five.\n\n## B\n\nsix.\n")
        outline = [(o.level, o.title, o.words) for o in analyze_document(doc).outline]
        self.assertEqual(outline, [(1, "A", 2), (2, "A1", 3), (1, "B", 1)])

    def test_no_headings_warning(self):
        r = analyze_document(parse_text("Just a plain sentence here. And another one follows.", fmt="text"))
        self.assertTrue(any("no headings" in w for w in r.warnings))

    def test_inferred_outline_flagged(self):
        r = analyze_document(parse_text("Intro title\n\nTHE PARTS\n\nSome body text.\n", fmt="text"))
        self.assertTrue(r.outline[0].inferred)
        self.assertTrue(any("inferred" in w for w in r.warnings))

    def test_repeated_terms(self):
        doc = doc_of("## A\n\nEnergy flows. Energy is stored. Energy moves. Water and the water and a water drop. Rare word.\n")
        repeated = dict(analyze_document(doc).repeated_terms)
        self.assertEqual(repeated["energy"], 3)
        self.assertEqual(repeated["water"], 3)
        self.assertNotIn("the", repeated)
        self.assertNotIn("rare", repeated)

    def test_candidate_terms_have_reasons(self):
        doc = doc_of("## A\n\nThe **mitochondrion** makes ATP. Photosynthesis happens elsewhere. It is big.\n")
        cands = {c.term: c.reasons for c in analyze_document(doc).candidate_terms}
        self.assertIn("emphasised in the source", cands["mitochondrion"])
        self.assertEqual(cands["ATP"], ["acronym"])
        self.assertEqual(cands["photosynthesis"], ["long word"])
        self.assertNotIn("big", cands)

    def test_long_sentences_counted(self):
        doc = doc_of("## A\n\n" + " ".join(["word"] * 40) + ". Short one.\n")
        self.assertEqual(analyze_document(doc).long_sentences, 1)


class LanguageTests(unittest.TestCase):
    def test_arabic_detected(self):
        r = analyze_document(doc_of("# الماء\n\n## مقدمة\n\nالماء مهم للحياة. يحتاج إليه الجميع.\n"))
        self.assertEqual((r.language, r.direction), ("ar", "rtl"))

    def test_english_detected(self):
        r = analyze_document(doc_of("## A\n\nWater matters to life.\n"))
        self.assertEqual((r.language, r.direction), ("en", "ltr"))

    def test_mixed_warning(self):
        text = "## A\n\nالماء مهم. Water is important. النباتات plants تحتاج water ماء.\n"
        r = analyze_document(doc_of(text))
        self.assertEqual(r.language, "mixed")
        self.assertTrue(any("mixes" in w for w in r.warnings))

    def test_language_override(self):
        r = analyze_document(doc_of("## A\n\nWater matters.\n"), language="ar")
        self.assertEqual((r.language, r.direction), ("ar", "rtl"))
        self.assertTrue(any("overrides" in w for w in r.warnings))

    def test_invalid_arguments(self):
        doc = doc_of("## A\n\ntext.\n")
        with self.assertRaises(ValueError):
            analyze_document(doc, language="fr")
        with self.assertRaises(ValueError):
            analyze_document(doc, long_paragraph_words=1)


class OutputTests(unittest.TestCase):
    def test_deterministic(self):
        doc = doc_of("# T\n\n## A\n\n" + HARD + " " + SIMPLE + "\n")
        a = json.dumps(analyze_document(doc).to_dict(), sort_keys=True)
        b = json.dumps(analyze_document(doc).to_dict(), sort_keys=True)
        self.assertEqual(a, b)

    def test_report_json_and_text(self):
        doc = doc_of("# T\n\n## A\n\nThe **cell** is small. " + HARD + "\n")
        report = analyze_document(doc)
        data = json.loads(json.dumps(report.to_dict(), ensure_ascii=False))
        self.assertEqual(data["statistics"]["headings"], 1)
        self.assertIn("does not measure", data["complexity"]["method"])
        text = format_report(report, "x.md")
        self.assertIn("Reading difficulty (heuristic)", text)
        self.assertIn("It does not measure understanding", text)

    def test_heading_only_document_does_not_crash(self):
        r = analyze_document(doc_of("## Just a heading\n"))
        self.assertEqual(r.sentences, 0)
        self.assertEqual(r.complexity.score, 0.0)


if __name__ == "__main__":
    unittest.main()
