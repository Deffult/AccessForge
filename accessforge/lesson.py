"""High-level pipeline: parse -> analyse -> chunk -> candidate terms."""

from __future__ import annotations

from dataclasses import dataclass

from .analyzer import DEFAULT_LONG_PARAGRAPH_WORDS, AnalysisReport, analyze_document
from .chunker import DEFAULT_SECTION_WORDS, Section, TocEntry, build_toc, chunk_document
from .glossary import Candidate
from .language import detect_direction, dominant_language
from .parser import Document


@dataclass
class Lesson:
    """A fully processed lesson, ready to export."""

    document: Document
    analysis: AnalysisReport
    sections: list[Section]
    toc: list[TocEntry]
    language: str
    direction: str
    section_size: int

    @property
    def title(self) -> str:
        return self.document.title

    @property
    def candidates(self) -> list[Candidate]:
        return self.analysis.candidate_terms


def build_lesson(
    document: Document,
    *,
    section_size: int = DEFAULT_SECTION_WORDS,
    language: str = "auto",
    long_paragraph_words: int = DEFAULT_LONG_PARAGRAPH_WORDS,
    max_candidates: int = 30,
) -> Lesson:
    """Run the full deterministic pipeline on a parsed document.

    The page language is ``"ar"`` or ``"en"`` (the majority script) unless
    ``language`` forces one of them.

    Raises:
        ValueError: for invalid options (language, section size, thresholds).
    """
    report = analyze_document(
        document,
        long_paragraph_words=long_paragraph_words,
        language=language,
        max_candidates=max_candidates,
    )
    if language == "auto":
        text = document.title + "\n" + document.plain_text()
        page_language = dominant_language(text)
        direction = detect_direction(text)
    else:
        page_language = language
        direction = "rtl" if language == "ar" else "ltr"
    intro = "مقدمة" if page_language == "ar" else "Introduction"
    sections = chunk_document(document, section_size, intro_title=intro)
    return Lesson(
        document=document,
        analysis=report,
        sections=sections,
        toc=build_toc(sections),
        language=page_language,
        direction=direction,
        section_size=section_size,
    )
