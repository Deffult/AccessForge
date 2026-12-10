"""Deterministic lesson analysis using transparent text statistics.

Nothing here "understands" the lesson. The numbers describe surface features
(sentence length, word length, counts) and the labels are rough guides.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .glossary import STOPWORDS, Candidate, extract_candidates
from .language import (
    arabic_stem,
    count_scripts,
    detect_direction,
    detect_language,
    dominant_language,
    is_arabic_char,
    normalize_term,
    split_sentences,
    strip_marks,
    words,
)
from .parser import CODE, HEADING, LIST, PARAGRAPH, Block, Document, heading_depths

WORDS_PER_MINUTE = 200
DEFAULT_LONG_PARAGRAPH_WORDS = 120
LONG_SENTENCE_WORDS = 35
LONG_WORD_LATIN = 7
LONG_WORD_ARABIC = 6

METHOD_NOTE = (
    "Heuristic estimate from sentence length and word length. It does not measure "
    "understanding, topic difficulty or any individual's reading ability."
)

LANGUAGE_NAMES = {"en": "English", "ar": "Arabic", "mixed": "Mixed Arabic/English", "unknown": "Unknown"}


@dataclass(frozen=True)
class Complexity:
    """Score from 0 (very simple) to 100 and the numbers behind it.

    ``score = 50 * min(avg_sentence_words, 40) / 40 + 50 * min(long_word_ratio, 0.4) / 0.4``
    where a long word has >= 7 Latin letters or >= 6 Arabic letters.
    Labels: below 30 "easy", below 55 "moderate", otherwise "challenging".
    """

    score: float
    label: str
    avg_sentence_words: float
    avg_word_length: float
    long_word_ratio: float


@dataclass
class ParagraphInfo:
    index: int
    words: int
    sentences: int
    avg_sentence_words: float
    complexity: float
    label: str
    is_long: bool
    preview: str

    def to_dict(self) -> dict[str, object]:
        return {
            "paragraph": self.index,
            "words": self.words,
            "sentences": self.sentences,
            "avg_sentence_words": round(self.avg_sentence_words, 1),
            "complexity_score": round(self.complexity, 1),
            "complexity_label": self.label,
            "preview": self.preview,
        }


@dataclass
class OutlineItem:
    level: int
    title: str
    words: int
    inferred: bool = False

    def to_dict(self) -> dict[str, object]:
        return {"level": self.level, "title": self.title, "words": self.words, "inferred": self.inferred}


@dataclass
class AnalysisReport:
    title: str
    language: str
    direction: str
    words: int
    sentences: int
    paragraphs: int
    list_items: int
    headings: int
    code_blocks: int
    characters: int
    reading_minutes: int
    avg_sentence_words: float
    long_sentences: int
    complexity: Complexity
    flesch_reading_ease: float | None
    long_paragraph_threshold: int
    long_paragraphs: list[ParagraphInfo]
    outline: list[OutlineItem]
    repeated_terms: list[tuple[str, int]]
    candidate_terms: list[Candidate]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "title": self.title,
            "language": self.language,
            "direction": self.direction,
            "statistics": {
                "words": self.words,
                "sentences": self.sentences,
                "paragraphs": self.paragraphs,
                "list_items": self.list_items,
                "headings": self.headings,
                "code_blocks": self.code_blocks,
                "characters": self.characters,
                "estimated_reading_minutes": self.reading_minutes,
                "reading_speed_assumed_wpm": WORDS_PER_MINUTE,
                "avg_sentence_words": round(self.avg_sentence_words, 1),
                "long_sentences": self.long_sentences,
                "long_sentence_threshold_words": LONG_SENTENCE_WORDS,
            },
            "complexity": {
                "score": round(self.complexity.score, 1),
                "label": self.complexity.label,
                "avg_word_length": round(self.complexity.avg_word_length, 2),
                "long_word_ratio": round(self.complexity.long_word_ratio, 3),
                "flesch_reading_ease_english_only": (
                    None if self.flesch_reading_ease is None else round(self.flesch_reading_ease, 1)
                ),
                "method": METHOD_NOTE,
            },
            "long_paragraph_threshold_words": self.long_paragraph_threshold,
            "long_paragraphs": [p.to_dict() for p in self.long_paragraphs],
            "outline": [o.to_dict() for o in self.outline],
            "repeated_terms": [{"term": t, "count": c} for t, c in self.repeated_terms],
            "candidate_terms": [c.to_dict() for c in self.candidate_terms],
            "warnings": list(self.warnings),
        }


def _letters_only(word: str) -> str:
    return "".join(ch for ch in strip_marks(word) if ch.isalpha())


def _is_long_word(word: str) -> bool:
    letters = _letters_only(word)
    if not letters:
        return False
    if is_arabic_char(letters[0]):
        return len(letters) >= LONG_WORD_ARABIC
    return len(letters) >= LONG_WORD_LATIN


def classify(score: float) -> str:
    """Map a 0-100 complexity score to a label."""
    if score < 30:
        return "easy"
    if score < 55:
        return "moderate"
    return "challenging"


def measure_complexity(word_list: list[str], sentence_count: int) -> Complexity:
    """Compute the transparent complexity score described on :class:`Complexity`."""
    if not word_list or sentence_count <= 0:
        return Complexity(0.0, "easy", 0.0, 0.0, 0.0)
    avg_sentence = len(word_list) / sentence_count
    lengths = [len(_letters_only(w)) for w in word_list if _letters_only(w)]
    avg_len = sum(lengths) / len(lengths) if lengths else 0.0
    long_ratio = sum(1 for w in word_list if _is_long_word(w)) / len(word_list)
    score = 50 * min(avg_sentence, 40) / 40 + 50 * min(long_ratio, 0.4) / 0.4
    return Complexity(score, classify(score), avg_sentence, avg_len, long_ratio)


def _syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    count = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and not word.endswith(("le", "ee")) and count > 1:
        count -= 1
    return max(count, 1)


def flesch_reading_ease(word_list: list[str], sentence_count: int) -> float | None:
    """Flesch Reading Ease with a vowel-group syllable guess (English only)."""
    latin = [w for w in word_list if w.isascii() and w.isalpha()]
    if not latin or sentence_count <= 0:
        return None
    syllables = sum(_syllables(w) for w in latin)
    return 206.835 - 1.015 * (len(word_list) / sentence_count) - 84.6 * (syllables / len(latin))


def _sentences_of(block: Block) -> list[str]:
    if block.kind == LIST:
        result: list[str] = []
        for item in block.items:
            result.extend(split_sentences(Block(PARAGRAPH, item, markup=block.markup).plain) or [item])
        return result
    return split_sentences(block.plain)


def _preview(text: str, limit: int = 70) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _repeated_terms(word_list: list[str], limit: int) -> list[tuple[str, int]]:
    counter: Counter[str] = Counter()
    surfaces: dict[str, Counter[str]] = {}
    for word in word_list:
        if any(ch.isdigit() for ch in word):
            continue
        key = normalize_term(word)
        if key in STOPWORDS:
            continue
        stem = arabic_stem(word) if is_arabic_char(word[0]) else word
        if len(_letters_only(stem)) < 4:
            continue
        counter[key] += 1
        surfaces.setdefault(key, Counter())[word] += 1
    rows = [(surfaces[k].most_common(1)[0][0], c) for k, c in counter.items() if c >= 3]
    rows.sort(key=lambda row: (-row[1], normalize_term(row[0])))
    return [(w.lower() if w.isascii() and not w.isupper() else w, c) for w, c in rows[:limit]]


def analyze_document(
    doc: Document,
    *,
    long_paragraph_words: int = DEFAULT_LONG_PARAGRAPH_WORDS,
    language: str = "auto",
    max_terms: int = 10,
    max_candidates: int = 30,
) -> AnalysisReport:
    """Analyse ``doc`` and return an :class:`AnalysisReport`.

    Args:
        language: ``"auto"``, ``"en"`` or ``"ar"``; overrides detection when not auto.

    Raises:
        ValueError: for an unknown ``language`` or non-positive threshold.
    """
    if language not in ("auto", "en", "ar"):
        raise ValueError("language must be 'auto', 'en' or 'ar'")
    if long_paragraph_words < 10:
        raise ValueError("long paragraph threshold must be at least 10 words")

    body_blocks = [b for b in doc.blocks if b.kind in (PARAGRAPH, LIST)]
    all_text = "\n".join([doc.title] + [b.plain for b in doc.blocks if b.kind != CODE])
    detected = detect_language(all_text)
    if language == "auto":
        lang_code = detected
        direction = detect_direction(all_text)
    else:
        lang_code = language
        direction = "rtl" if language == "ar" else "ltr"

    body_words: list[str] = []
    sentence_total = 0
    long_sentences = 0
    paragraph_infos: list[ParagraphInfo] = []
    paragraph_count = 0
    list_items = 0
    for block in body_blocks:
        block_words = words(block.plain)
        body_words.extend(block_words)
        sentences = _sentences_of(block)
        sentence_total += len(sentences)
        long_sentences += sum(1 for s in sentences if len(words(Block(PARAGRAPH, s, markup=block.markup).plain)) > LONG_SENTENCE_WORDS)
        if block.kind == LIST:
            list_items += len(block.items)
            continue
        paragraph_count += 1
        cx = measure_complexity(block_words, len(sentences))
        paragraph_infos.append(
            ParagraphInfo(
                index=paragraph_count,
                words=len(block_words),
                sentences=len(sentences),
                avg_sentence_words=cx.avg_sentence_words,
                complexity=cx.score,
                label=cx.label,
                is_long=len(block_words) > long_paragraph_words,
                preview=_preview(block.plain),
            )
        )

    heading_words = sum(len(words(b.plain)) for b in doc.blocks if b.kind == HEADING)
    total_words = len(body_words) + heading_words
    depths = heading_depths(doc.blocks)
    outline: list[OutlineItem] = []
    for idx, (depth, _path) in depths.items():
        count = 0
        for follower in doc.blocks[idx + 1:]:
            if follower.kind == HEADING:
                break
            if follower.kind != CODE:
                count += len(words(follower.plain))
        outline.append(OutlineItem(depth, doc.blocks[idx].plain, count, doc.blocks[idx].inferred))

    complexity = measure_complexity(body_words, sentence_total)
    warnings = list(doc.warnings)
    if not outline:
        warnings.append("no headings were found; the lesson is shown as a single flow of sections")
    if arabic_mixed(detected):
        warnings.append("the text mixes Arabic and non-Arabic letters; direction is set per paragraph")
    if language != "auto" and language != dominant_language(all_text) and detected != "unknown":
        warnings.append(f"--language {language} overrides the detected language ({LANGUAGE_NAMES[detected]})")
    if total_words == 0:
        warnings.append("no words were found in the lesson")

    return AnalysisReport(
        title=doc.title,
        language=lang_code,
        direction=direction,
        words=total_words,
        sentences=sentence_total,
        paragraphs=paragraph_count,
        list_items=list_items,
        headings=len(outline),
        code_blocks=sum(1 for b in doc.blocks if b.kind == CODE),
        characters=len(all_text),
        reading_minutes=max(1, math.ceil(total_words / WORDS_PER_MINUTE)) if total_words else 0,
        avg_sentence_words=complexity.avg_sentence_words,
        long_sentences=long_sentences,
        complexity=complexity,
        flesch_reading_ease=flesch_reading_ease(body_words, sentence_total) if lang_code == "en" else None,
        long_paragraph_threshold=long_paragraph_words,
        long_paragraphs=[p for p in paragraph_infos if p.is_long],
        outline=outline,
        repeated_terms=_repeated_terms(body_words, max_terms),
        candidate_terms=extract_candidates(doc, max_candidates),
        warnings=warnings,
    )


def arabic_mixed(language_code: str) -> bool:
    """True when detection found both Arabic and non-Arabic text in quantity."""
    return language_code == "mixed"


def format_report(report: AnalysisReport, source: str = "") -> str:
    """Render a report as readable plain text for the terminal."""
    cx = report.complexity
    lines = [f"AccessForge analysis: {report.title}"]
    if source:
        lines.append(f"Source: {source}")
    lines += [
        f"Language: {LANGUAGE_NAMES.get(report.language, report.language)} "
        f"({report.direction.upper()} layout)",
        "",
        "Statistics",
        f"  Words:        {report.words}",
        f"  Sentences:    {report.sentences}",
        f"  Paragraphs:   {report.paragraphs} (+ {report.list_items} list items)",
        f"  Headings:     {report.headings}",
        f"  Reading time: about {report.reading_minutes} min at {WORDS_PER_MINUTE} words/min",
        f"  Avg sentence: {report.avg_sentence_words:.1f} words "
        f"({report.long_sentences} sentence(s) over {LONG_SENTENCE_WORDS} words)",
        "",
        f"Reading difficulty (heuristic): {cx.label}, score {cx.score:.0f}/100",
        f"  average word length {cx.avg_word_length:.1f} letters, "
        f"long words {cx.long_word_ratio * 100:.0f}%",
    ]
    if report.flesch_reading_ease is not None:
        lines.append(f"  Flesch Reading Ease (English, approximate): {report.flesch_reading_ease:.0f}")
    lines.append(f"  Note: {METHOD_NOTE}")
    lines += ["", "Outline"]
    if report.outline:
        for item in report.outline:
            mark = " [inferred]" if item.inferred else ""
            lines.append(f"  {'  ' * (item.level - 1)}- {item.title} ({item.words} words){mark}")
    else:
        lines.append("  (no headings found)")
    lines += ["", f"Long paragraphs (over {report.long_paragraph_threshold} words): {len(report.long_paragraphs)}"]
    for para in report.long_paragraphs:
        lines.append(f"  #{para.index}: {para.words} words, {para.sentences} sentences - \"{para.preview}\"")
    lines += ["", "Repeated terms (3+ occurrences)"]
    lines.append("  " + (", ".join(f"{t} ({c})" for t, c in report.repeated_terms) or "(none)"))
    lines += ["", "Candidate terms to look up (heuristic; no definitions are generated)"]
    if report.candidate_terms:
        for cand in report.candidate_terms:
            lines.append(f"  - {cand.term} x{cand.count}: {', '.join(cand.reasons)}")
    else:
        lines.append("  (none)")
    if report.warnings:
        lines += ["", "Warnings"]
        lines += [f"  ! {w}" for w in report.warnings]
    return "\n".join(lines)
