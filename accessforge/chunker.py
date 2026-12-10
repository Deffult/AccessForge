"""Split a parsed lesson into readable sections and build a table of contents.

Rules:
* A heading always starts a new section; the heading hierarchy is kept.
* Sections longer than ``max_words`` are split at block boundaries first.
* A paragraph longer than ``max_words`` is split only between sentences.
* Words are never changed, dropped or reordered; a single sentence longer
  than ``max_words`` is kept whole rather than broken mid-sentence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .language import count_words, split_sentences
from .parser import CODE, HEADING, LIST, PARAGRAPH, Block, Document, heading_depths

MIN_SECTION_WORDS = 50
MAX_SECTION_WORDS = 5000
DEFAULT_SECTION_WORDS = 300


@dataclass
class Section:
    """A readable chunk of the lesson."""

    id: str
    title: str
    depth: int
    blocks: list[Block] = field(default_factory=list)
    part: int = 1
    parts: int = 1
    path: tuple[str, ...] = ()
    heading_inferred: bool = False
    group: int = 0

    @property
    def word_count(self) -> int:
        return sum(block_words(b) for b in self.blocks)

    @property
    def is_continuation(self) -> bool:
        return self.part > 1


@dataclass(frozen=True)
class TocEntry:
    """One line of the table of contents."""

    id: str
    title: str
    depth: int
    part: int
    parts: int

    @property
    def is_continuation(self) -> bool:
        return self.part > 1


def block_words(block: Block) -> int:
    """Number of words in a block (code blocks count as zero)."""
    if block.kind == CODE:
        return 0
    return count_words(block.plain)


def validate_section_size(max_words: int) -> int:
    """Return ``max_words`` if within the supported range, else raise ValueError."""
    if not isinstance(max_words, int) or isinstance(max_words, bool):
        raise ValueError("section size must be an integer number of words")
    if not MIN_SECTION_WORDS <= max_words <= MAX_SECTION_WORDS:
        raise ValueError(
            f"section size must be between {MIN_SECTION_WORDS} and {MAX_SECTION_WORDS} words"
        )
    return max_words


def split_paragraph(block: Block, max_words: int) -> list[Block]:
    """Split a long paragraph between sentences into balanced pieces."""
    total = block_words(block)
    if block.kind != PARAGRAPH or total <= max_words:
        return [block]
    sentences = split_sentences(block.text)
    counts = [count_words(Block(PARAGRAPH, s, markup=block.markup).plain) for s in sentences]
    pieces_needed = max(2, math.ceil(total / max_words))
    target = total / pieces_needed
    pieces: list[Block] = []
    current: list[str] = []
    size = 0
    for sentence, words in zip(sentences, counts):
        if current and (size + words > max_words or size >= target):
            pieces.append(_piece(block, current))
            current, size = [], 0
        current.append(sentence)
        size += words
    if current:
        pieces.append(_piece(block, current))
    return pieces


def _piece(block: Block, sentences: list[str]) -> Block:
    return Block(PARAGRAPH, " ".join(sentences), markup=block.markup, inferred=block.inferred)


def split_list(block: Block, max_words: int) -> list[Block]:
    """Split a long list between items."""
    if block.kind != LIST or block_words(block) <= max_words:
        return [block]
    pieces: list[Block] = []
    items: list[str] = []
    size = 0
    offset = 0
    for item in block.items:
        words = count_words(Block(PARAGRAPH, item, markup=block.markup).plain)
        if items and size + words > max_words:
            pieces.append(_list_piece(block, items, offset))
            offset += len(items)
            items, size = [], 0
        items.append(item)
        size += words
    if items:
        pieces.append(_list_piece(block, items, offset))
    return pieces


def _list_piece(block: Block, items: list[str], offset: int) -> Block:
    return Block(
        LIST,
        "\n".join(items),
        items=list(items),
        ordered=block.ordered,
        start=block.start + offset,
        markup=block.markup,
    )


def chunk_document(
    doc: Document, max_words: int = DEFAULT_SECTION_WORDS, intro_title: str = "Introduction"
) -> list[Section]:
    """Group the blocks of ``doc`` into sections of roughly ``max_words`` words.

    Raises:
        ValueError: if ``max_words`` is outside the supported range.
    """
    validate_section_size(max_words)
    depths = heading_depths(doc.blocks)
    sections: list[Section] = []
    group = 0
    current: Section | None = None

    def start(title: str, depth: int, path: tuple[str, ...], inferred: bool, new_group: bool) -> Section:
        nonlocal group
        if new_group:
            group += 1
        section = Section(
            id=f"s{len(sections) + 1}",
            title=title,
            depth=depth,
            path=path,
            heading_inferred=inferred,
            group=group,
        )
        sections.append(section)
        return section

    for idx, block in enumerate(doc.blocks):
        if block.kind == HEADING:
            depth, path = depths[idx]
            current = start(block.plain, depth, path, block.inferred, True)
            continue
        if current is None:
            current = start(intro_title, 1, (intro_title,), False, True)
        if block.kind == PARAGRAPH:
            pieces = split_paragraph(block, max_words)
        elif block.kind == LIST:
            pieces = split_list(block, max_words)
        else:
            pieces = [block]
        for piece in pieces:
            words = block_words(piece)
            if current.blocks and current.word_count + words > max_words:
                current = start(current.title, current.depth, current.path, current.heading_inferred, False)
            current.blocks.append(piece)

    totals: dict[int, int] = {}
    for section in sections:
        totals[section.group] = totals.get(section.group, 0) + 1
    seen: dict[int, int] = {}
    for section in sections:
        seen[section.group] = seen.get(section.group, 0) + 1
        section.part = seen[section.group]
        section.parts = totals[section.group]
    return sections


def build_toc(sections: list[Section]) -> list[TocEntry]:
    """Build a navigable table of contents (continuation parts are nested)."""
    return [
        TocEntry(
            id=s.id,
            title=s.title,
            depth=s.depth + 1 if s.is_continuation else s.depth,
            part=s.part,
            parts=s.parts,
        )
        for s in sections
    ]
