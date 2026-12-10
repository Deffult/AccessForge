import time
import unittest

from accessforge.chunker import (
    MAX_SECTION_WORDS, MIN_SECTION_WORDS, build_toc, chunk_document, split_paragraph,
    validate_section_size,
)
from accessforge.language import split_sentences, words
from accessforge.parser import CODE, HEADING, LIST, PARAGRAPH, Block, parse_text


def sentence_paragraph(n_sentences: int, words_per: int = 10, tag: str = "w") -> str:
    return " ".join(
        " ".join(f"{tag.upper()}{i}x{j}" for j in range(words_per - 1)) + " end."
        for i in range(n_sentences)
    )


def all_words(blocks) -> list[str]:
    result: list[str] = []
    for block in blocks:
        if block.kind not in (CODE, HEADING):
            result.extend(words(block.plain))
    return result


class ChunkTests(unittest.TestCase):
    def test_headings_start_sections_and_hierarchy(self):
        doc = parse_text("# T\n\n## A\n\nx y z.\n\n### A1\n\nq.\n\n## B\n\nr.\n", fmt="markdown")
        sections = chunk_document(doc, 100)
        self.assertEqual([s.title for s in sections], ["A", "A1", "B"])
        self.assertEqual([s.depth for s in sections], [1, 2, 1])
        self.assertEqual(sections[1].path, ("A", "A1"))

    def test_skipped_levels_get_contiguous_depth(self):
        doc = parse_text("# T\n\n## A\n\ntext.\n\n#### D\n\ntext.\n", fmt="markdown")
        self.assertEqual([s.depth for s in chunk_document(doc, 100)], [1, 2])

    def test_intro_section_for_text_before_first_heading(self):
        doc = parse_text("# T\n\nPreamble text here.\n\n## A\n\nBody.\n", fmt="markdown")
        sections = chunk_document(doc, 100, intro_title="مقدمة")
        self.assertEqual(sections[0].title, "مقدمة")
        self.assertEqual(sections[1].title, "A")

    def test_long_section_split_between_blocks(self):
        paras = "\n\n".join(sentence_paragraph(3, 10, f"p{i}") for i in range(10))
        doc = parse_text("## Big\n\n" + paras + "\n", fmt="markdown")
        sections = chunk_document(doc, 80)
        self.assertGreater(len(sections), 3)
        self.assertTrue(all(s.title == "Big" for s in sections))
        self.assertEqual([s.part for s in sections], list(range(1, len(sections) + 1)))
        self.assertTrue(all(s.parts == len(sections) for s in sections))
        for s in sections:
            self.assertLessEqual(s.word_count, 80)

    def test_long_paragraph_splits_only_between_sentences(self):
        text = sentence_paragraph(30, 12)
        pieces = split_paragraph(Block(PARAGRAPH, text), 100)
        self.assertGreater(len(pieces), 2)
        original = split_sentences(text)
        rebuilt = [s for p in pieces for s in split_sentences(p.text)]
        self.assertEqual(rebuilt, original)
        for piece in pieces:
            self.assertTrue(piece.text.endswith("end."))
            self.assertLessEqual(len(words(piece.text)), 100)

    def test_pieces_are_balanced_not_tiny(self):
        pieces = split_paragraph(Block(PARAGRAPH, sentence_paragraph(11, 10)), 100)
        sizes = [len(words(p.text)) for p in pieces]
        self.assertEqual(len(pieces), 2)
        self.assertGreaterEqual(min(sizes), 40)

    def test_giant_sentence_is_kept_whole(self):
        sentence = " ".join(f"word{i}" for i in range(200)) + "."
        pieces = split_paragraph(Block(PARAGRAPH, sentence), 60)
        self.assertEqual(len(pieces), 1)
        self.assertEqual(pieces[0].text, sentence)

    def test_wording_is_preserved_exactly(self):
        text = "# T\n\n## S\n\n" + "\n\n".join(sentence_paragraph(40, 11, f"q{i}") for i in range(8)) + "\n\n- item one here\n- item two here\n"
        doc = parse_text(text, fmt="markdown")
        for size in (50, 120, 300, 5000):
            with self.subTest(size=size):
                sections = chunk_document(doc, size)
                before = all_words(doc.blocks)
                after = all_words([b for s in sections for b in s.blocks])
                self.assertEqual(after, before)

    def test_code_blocks_never_split_and_not_counted(self):
        code = "\n".join(f"line {i}" for i in range(500))
        doc = parse_text("## C\n\n```\n" + code + "\n```\n", fmt="markdown")
        sections = chunk_document(doc, 50)
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0].blocks[0].text, code)

    def test_long_list_split_keeps_numbering(self):
        items = "\n".join(f"{i}. item number {i} with several extra words" for i in range(1, 21))
        doc = parse_text("## L\n\n" + items + "\n", fmt="markdown")
        sections = chunk_document(doc, 50)
        lists = [b for s in sections for b in s.blocks if b.kind == LIST]
        self.assertGreater(len(lists), 1)
        self.assertEqual(lists[1].start, 1 + len(lists[0].items))
        self.assertEqual(sum(len(b.items) for b in lists), 20)

    def test_toc_marks_continuations(self):
        paras = "\n\n".join(sentence_paragraph(3, 10, f"p{i}") for i in range(6))
        doc = parse_text("## Big\n\n" + paras + "\n\n## Small\n\nTiny text.\n", fmt="markdown")
        toc = build_toc(chunk_document(doc, 60))
        self.assertFalse(toc[0].is_continuation)
        self.assertTrue(toc[1].is_continuation)
        self.assertEqual(toc[1].depth, toc[0].depth + 1)
        self.assertEqual(toc[-1].title, "Small")
        self.assertEqual(len({t.id for t in toc}), len(toc))

    def test_section_size_validation(self):
        for bad in (0, 10, MIN_SECTION_WORDS - 1, MAX_SECTION_WORDS + 1, -5):
            with self.assertRaises(ValueError):
                validate_section_size(bad)
        with self.assertRaises(ValueError):
            validate_section_size("100")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            validate_section_size(True)  # type: ignore[arg-type]
        self.assertEqual(validate_section_size(MIN_SECTION_WORDS), MIN_SECTION_WORDS)
        doc = parse_text("text here.", fmt="text")
        with self.assertRaises(ValueError):
            chunk_document(doc, 5)

    def test_configurable_size_changes_section_count(self):
        paras = "\n\n".join(sentence_paragraph(3, 10, f"p{i}") for i in range(20))
        doc = parse_text("## S\n\n" + paras + "\n", fmt="markdown")
        small = len(chunk_document(doc, 60))
        large = len(chunk_document(doc, 600))
        self.assertGreater(small, large)

    def test_arabic_long_paragraph_split_on_arabic_sentences(self):
        sentence = "تبدأ دورة الماء بالتبخر ثم تتكاثف الغيوم في السماء."
        text = "## الماء\n\n" + " ".join([sentence] * 30) + "\n"
        doc = parse_text(text, fmt="markdown")
        sections = chunk_document(doc, 100)
        self.assertGreater(len(sections), 1)
        for s in sections:
            for b in s.blocks:
                self.assertTrue(b.text.endswith("السماء."))

    def test_large_document_is_fast(self):
        body = "\n\n".join(sentence_paragraph(4, 12, f"k{i}") for i in range(3000))
        doc = parse_text("# Big\n\n" + "\n\n".join(f"## H{i}\n\n" + sentence_paragraph(4, 12, f"z{i}") for i in range(300)) + "\n\n" + body, fmt="markdown")
        start = time.perf_counter()
        sections = chunk_document(doc, 300)
        elapsed = time.perf_counter() - start
        self.assertGreater(len(sections), 300)
        self.assertLess(elapsed, 5.0)
        self.assertEqual(all_words([b for s in sections for b in s.blocks]), all_words(doc.blocks))

    def test_heading_only_document(self):
        doc = parse_text("## Only a heading\n", fmt="markdown")
        sections = chunk_document(doc, 100)
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0].blocks, [])
        self.assertTrue(any("no body text" in w for w in doc.warnings))


if __name__ == "__main__":
    unittest.main()
