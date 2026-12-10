"""Reading and parsing lesson files (TXT, Markdown) into a block structure.

The parser keeps the author's wording. It only recognises structure
(headings, paragraphs, lists, preformatted text) and joins hard-wrapped lines
inside a paragraph with a single space.
"""

from __future__ import annotations

import codecs
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".txt": "text",
    ".md": "markdown",
    ".markdown": "markdown",
    ".docx": "markdown",
}
MAX_FILE_BYTES = 5 * 1024 * 1024

HEADING = "heading"
PARAGRAPH = "paragraph"
LIST = "list"
CODE = "code"


class ParseError(ValueError):
    """Raised when input cannot be read or contains no usable text."""


@dataclass
class Block:
    """One structural unit of a lesson.

    ``text`` holds the original wording (including inline Markdown markers when
    ``markup`` is true). For lists, ``text`` is the items joined by newlines.
    """

    kind: str
    text: str
    level: int = 0
    items: list[str] = field(default_factory=list)
    ordered: bool = False
    start: int = 1
    inferred: bool = False
    markup: bool = False
    source_lines: int = 1

    @property
    def plain(self) -> str:
        """Text with inline Markdown markers removed (for counting words)."""
        if self.kind == CODE or not self.markup:
            return self.text
        return strip_inline(self.text)


@dataclass
class Document:
    """A parsed lesson."""

    title: str
    blocks: list[Block]
    source: str = "<text>"
    format: str = "text"
    encoding: str = "utf-8"
    warnings: list[str] = field(default_factory=list)
    title_is_fallback: bool = False

    def plain_text(self) -> str:
        """All block text joined by blank lines, without Markdown markers."""
        return "\n\n".join(b.plain for b in self.blocks if b.kind != CODE)


# --------------------------------------------------------------------------
# Inline Markdown helpers
# --------------------------------------------------------------------------

_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC_RE = re.compile(r"(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])")
_CODE_RE = re.compile(r"`([^`]+)`")


def strip_inline(text: str, keep_urls: bool = False) -> str:
    """Remove inline Markdown markers, keeping the visible words."""
    text = _IMAGE_RE.sub(lambda m: m.group(1), text)
    if keep_urls:
        text = _LINK_RE.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text)
    else:
        text = _LINK_RE.sub(lambda m: m.group(1), text)
    text = _CODE_RE.sub(lambda m: m.group(1), text)
    text = _BOLD_RE.sub(lambda m: m.group(1) or m.group(2), text)
    text = _ITALIC_RE.sub(lambda m: m.group(1), text)
    return text


# --------------------------------------------------------------------------
# Reading files
# --------------------------------------------------------------------------


def decode_bytes(
    data: bytes, source: str = "<input>", encoding: str | None = None
) -> tuple[str, str, list[str]]:
    """Decode raw bytes to text.

    Returns ``(text, encoding_used, warnings)``. UTF-8 (with or without BOM)
    and UTF-16 with BOM are detected automatically. Invalid UTF-8 is decoded
    with replacement characters and a warning; if more than 10 % of the text
    would be replaced the input is rejected with a hint to use ``encoding``.

    Raises:
        ParseError: for binary data, an unknown/incorrect forced encoding, or
            text that is mostly undecodable.
    """
    warnings: list[str] = []
    if encoding:
        try:
            text = data.decode(encoding)
        except LookupError:
            raise ParseError(f"{source}: unknown encoding '{encoding}'") from None
        except UnicodeDecodeError as exc:
            raise ParseError(
                f"{source}: cannot decode as {encoding} ({exc.reason} at byte {exc.start})"
            ) from None
        used = encoding
    elif data.startswith(codecs.BOM_UTF8):
        text, used = data.decode("utf-8-sig"), "utf-8-sig"
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            text, used = data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            raise ParseError(f"{source}: invalid UTF-16 data") from None
    elif b"\x00" in data:
        raise ParseError(
            f"{source}: file looks binary (contains NUL bytes); only text files are supported"
        )
    else:
        try:
            text, used = data.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            text, used = data.decode("utf-8", errors="replace"), "utf-8 (lossy)"
            replaced = text.count("�")
            if replaced > max(10, len(text) // 10):
                raise ParseError(
                    f"{source}: not valid UTF-8 text ({replaced} undecodable sequences). "
                    "If it uses another encoding, pass --encoding (for example cp1256 "
                    "for Windows Arabic or latin-1)."
                ) from None
            warnings.append(
                f"{replaced} byte sequence(s) were not valid UTF-8 and were replaced "
                "with U+FFFD; pass --encoding if the file uses another encoding"
            )

    cleaned = text.lstrip("﻿")
    controls = [c for c in cleaned if c not in "\n\r\t" and unicodedata.category(c) == "Cc"]
    if controls:
        cleaned = "".join(c for c in cleaned if c not in controls)
        warnings.append(f"removed {len(controls)} control character(s)")
    return cleaned, used, warnings


def decode_input(data: bytes, name: str, encoding: str | None = None) -> tuple[str, str | None, str, list[str]]:
    """Turn the bytes of a lesson file into text.

    Returns ``(text, format_or_None, encoding_label, warnings)``. Word documents
    (``.docx``, or any ZIP with ``word/document.xml``) are converted to Markdown;
    everything else goes through :func:`decode_bytes`.
    """
    from .docx_reader import DocxError, docx_to_markdown, is_docx

    if name.lower().endswith(".docx") or is_docx(data):
        try:
            text, notes = docx_to_markdown(data)
        except DocxError as exc:
            raise ParseError(f"{name}: {exc}") from None
        return text, "markdown", "docx", notes
    text, used, notes = decode_bytes(data, name, encoding)
    return text, None, used, notes


def detect_format(text: str) -> str:
    """Guess ``"markdown"`` or ``"text"`` for input without a file extension."""
    return "markdown" if re.search(r"(?m)^ {0,3}#{1,6}[ \t]+\S", text) else "text"


def read_source(path: str | Path, encoding: str | None = None) -> tuple[str, str, str, list[str]]:
    """Validate and read a lesson file.

    Returns ``(text, format, encoding_used, warnings)``.

    Raises:
        ParseError: if the file is missing, unsupported, too large, empty or
            cannot be decoded.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise ParseError(f"file not found: {file_path}")
    if not file_path.is_file():
        raise ParseError(f"not a file: {file_path}")
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ParseError(
            f"unsupported file type '{suffix or '(none)'}' for {file_path.name}; "
            f"supported: {supported}"
        )
    try:
        size = file_path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ParseError(
                f"{file_path.name} is {size / 1024 / 1024:.1f} MB; "
                f"the limit is {MAX_FILE_BYTES // 1024 // 1024} MB"
            )
        data = file_path.read_bytes()
    except PermissionError:
        raise ParseError(f"permission denied reading {file_path}") from None
    except OSError as exc:
        raise ParseError(f"cannot read {file_path}: {exc.strerror or exc}") from None
    if not data.strip():
        raise ParseError(f"{file_path.name} is empty")
    text, forced_fmt, used, warnings = decode_input(data, file_path.name, encoding)
    logger.debug("read %s: %d bytes, encoding %s", file_path, len(data), used)
    return text, forced_fmt or SUPPORTED_EXTENSIONS[suffix], used, warnings


def load_document(
    path: str | Path, encoding: str | None = None, title: str | None = None
) -> Document:
    """Read and parse a ``.txt`` / ``.md`` file."""
    text, fmt, used, warnings = read_source(path, encoding)
    doc = parse_text(
        text,
        source=str(path),
        fmt=fmt,
        encoding=used,
        warnings=warnings,
        fallback_title=Path(path).stem.replace("_", " ").replace("-", " ").strip(),
    )
    if title:
        doc.title, doc.title_is_fallback = title, False
    return doc


# --------------------------------------------------------------------------
# Parsing text
# --------------------------------------------------------------------------

_ATX_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_SETEXT_RE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_HR_RE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_LIST_RE = re.compile(r"^(\s*)([-*+•]|[0-9٠-٩]+[.)])[ \t]+(\S.*)$")
_ORDERED_RE = re.compile(r"^[0-9٠-٩]+[.)]$")
_FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")
_QUOTE_RE = re.compile(r"^ {0,3}>[ \t]?(.*)$")
_TABLE_RE = re.compile(r"^\s*\|.*\|\s*$")
_CHAPTER_RE = re.compile(
    r"^(?:(?:chapter|unit|lesson|part|module|section)\s+[0-9ivxlc]+\b"
    r"|(?:الفصل|الوحدة|الدرس|"
    r"الباب|الجزء|القسم|"
    r"الموضوع)(?:\s|:|$))",
    re.IGNORECASE,
)
_DECIMAL_RE = re.compile(r"^(\d+(?:\.\d+)+)[.)]?\s+\S")
_TITLE_SENTINEL = -1


def _normalise_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", "\n").replace(" ", "\n\n")


def _strip_front_matter(lines: list[str]) -> tuple[list[str], str | None]:
    if lines and lines[0].strip() == "---":
        for idx in range(1, min(len(lines), 60)):
            if lines[idx].strip() in ("---", "..."):
                title = None
                for line in lines[1:idx]:
                    match = re.match(r"^title:\s*(.+?)\s*$", line, re.IGNORECASE)
                    if match:
                        title = match.group(1).strip("\"'")
                return lines[idx + 1:], title
    return lines, None


def _infer_heading_level(text: str, is_first: bool, next_block: Block | None) -> int:
    """Return a heading level for a one-line plain-text paragraph, else 0.

    Heuristics only (no semantic understanding): "Chapter 1"-style lines,
    decimal numbering such as "1.2 Title", ALL-CAPS lines, and short
    unpunctuated lines followed by body text.
    """
    stripped = text.strip()
    words = stripped.split()
    if not words or len(stripped) > 100 or len(words) > 12:
        return 0
    body = stripped.rstrip(":：").rstrip()
    if not body or body[-1] in ".!?؟…,;،؛":
        return 0
    if _CHAPTER_RE.match(body):
        return 1
    decimal = _DECIMAL_RE.match(body)
    if decimal:
        return min(decimal.group(1).count(".") + 1, 6)
    letters = [c for c in body if c.isalpha()]
    if len(letters) >= 3 and body == body.upper() and body != body.lower():
        return 2
    if (
        len(words) <= 8
        and not body[0].islower()
        and not body.isdigit()
        and next_block is not None
        and next_block.kind in (PARAGRAPH, LIST)
    ):
        return _TITLE_SENTINEL if is_first else 2
    return 0


def parse_text(
    text: str,
    *,
    source: str = "<text>",
    fmt: str = "text",
    encoding: str = "utf-8",
    warnings: list[str] | None = None,
    fallback_title: str | None = None,
) -> Document:
    """Parse lesson text into a :class:`Document`.

    Args:
        text: The lesson content.
        source: A label used in messages (usually the file path).
        fmt: ``"text"`` or ``"markdown"``.
        encoding: Recorded on the document (informational).
        warnings: Pre-existing warnings (for example from decoding).
        fallback_title: Title used when the lesson has no clear title.

    Raises:
        ParseError: if ``fmt`` is unknown or the text has no readable content.
    """
    if fmt not in ("text", "markdown"):
        raise ParseError(f"unknown format '{fmt}' (use 'text' or 'markdown')")
    markdown = fmt == "markdown"
    text = _normalise_newlines(text).lstrip("﻿")
    if not text.strip():
        raise ParseError(f"{source}: no readable text (the input is empty or whitespace only)")

    lines = text.split("\n")
    meta_title: str | None = None
    if markdown:
        lines, meta_title = _strip_front_matter(lines)

    notes = list(warnings or [])
    blocks: list[Block] = []
    para: list[str] = []
    current_list: Block | None = None
    gap = False

    def flush() -> None:
        if para:
            blocks.append(
                Block(PARAGRAPH, " ".join(p.strip() for p in para), markup=markdown, source_lines=len(para))
            )
            para.clear()

    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            flush()
            gap = True
            i += 1
            continue

        if markdown and _FENCE_RE.match(line):
            flush()
            current_list = None
            fence = _FENCE_RE.match(line).group(1)  # type: ignore[union-attr]
            code: list[str] = []
            i += 1
            closed = False
            while i < n:
                if lines[i].strip().startswith(fence):
                    closed = True
                    i += 1
                    break
                code.append(lines[i])
                i += 1
            if not closed:
                notes.append("a fenced code block was not closed; the rest of the file was treated as code")
            blocks.append(Block(CODE, "\n".join(code)))
            gap = False
            continue

        if markdown:
            atx = _ATX_RE.match(line)
            if atx:
                flush()
                current_list = None
                blocks.append(Block(HEADING, atx.group(2).strip(), level=len(atx.group(1)), markup=True))
                gap = True
                i += 1
                continue

        if para and len(stripped) >= 3 and _SETEXT_RE.match(line) and current_list is None:
            level = 1 if stripped[0] == "=" else 2
            blocks.append(
                Block(HEADING, " ".join(p.strip() for p in para), level=level, markup=markdown)
            )
            para.clear()
            gap = True
            i += 1
            continue

        if _HR_RE.match(line) or (len(stripped) >= 3 and set(stripped) <= {"=", "-", "_", "*"} and not para):
            flush()
            current_list = None
            i += 1
            continue

        list_match = _LIST_RE.match(line)
        if list_match:
            flush()
            marker, item = list_match.group(2), list_match.group(3).strip()
            if current_list is not None and current_list.ordered != bool(_ORDERED_RE.match(marker)):
                current_list = None
            if current_list is None:
                start = 1
                if _ORDERED_RE.match(marker):
                    digits = marker[:-1].translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
                    start = int(digits) if digits.isdigit() else 1
                current_list = Block(
                    LIST, "", items=[], ordered=bool(_ORDERED_RE.match(marker)), start=start, markup=markdown
                )
                blocks.append(current_list)
            current_list.items.append(item)
            gap = False
            i += 1
            continue

        if current_list is not None and not gap and line[:1] in (" ", "\t"):
            current_list.items[-1] += " " + stripped
            i += 1
            continue

        if markdown and _TABLE_RE.match(line):
            flush()
            current_list = None
            rows = []
            while i < n and _TABLE_RE.match(lines[i]):
                rows.append(lines[i].rstrip())
                i += 1
            blocks.append(Block(CODE, "\n".join(rows)))
            gap = False
            continue

        quote = _QUOTE_RE.match(line) if markdown else None
        current_list = None
        gap = False
        para.append(quote.group(1) if quote else line)
        i += 1

    flush()

    for block in blocks:
        if block.kind == LIST:
            block.text = "\n".join(block.items)

    if not blocks:
        raise ParseError(f"{source}: no readable text found")

    title: str | None = meta_title
    if not markdown:
        for idx, block in enumerate(blocks):
            if block.kind == PARAGRAPH and block.source_lines == 1:
                nxt = blocks[idx + 1] if idx + 1 < len(blocks) else None
                level = _infer_heading_level(block.text, idx == 0, nxt)
                if level:
                    block.kind = HEADING
                    block.level = 1 if level == _TITLE_SENTINEL else level
                    block.inferred = True
                    if level == _TITLE_SENTINEL:
                        title = block.text.strip()
                        block.level = 0
        blocks = [b for b in blocks if not (b.kind == HEADING and b.level == 0)]
        inferred = sum(1 for b in blocks if b.inferred)
        if inferred:
            notes.append(
                f"{inferred} heading(s) were inferred from plain-text formatting "
                "(for example ALL-CAPS or short lines); please check them"
            )
    if title is None:
        first = blocks[0]
        others = [b for b in blocks[1:] if b.kind == HEADING and b.level == 1]
        if first.kind == HEADING and first.level == 1 and not first.inferred and not others:
            title = first.plain
            blocks = blocks[1:]
    if title is not None and meta_title is not None and blocks and blocks[0].kind == HEADING and blocks[0].level == 1 and blocks[0].plain == title:
        blocks = blocks[1:]

    if not any(b.kind != HEADING for b in blocks):
        if not blocks and not title:
            raise ParseError(f"{source}: no readable text found")
        notes.append("the lesson contains headings but no body text")

    fallback = title is None
    final_title = title or fallback_title or "Untitled lesson"
    logger.debug("parsed %s: %d blocks (%s)", source, len(blocks), fmt)
    return Document(
        title=strip_inline(final_title) if markdown else final_title,
        blocks=blocks,
        source=source,
        format=fmt,
        encoding=encoding,
        warnings=notes,
        title_is_fallback=fallback,
    )


def heading_depths(blocks: list[Block]) -> dict[int, tuple[int, tuple[str, ...]]]:
    """Map heading block index to ``(depth, breadcrumb path)``.

    Depths are contiguous (1, 2, 3 ...) even when the source skips levels
    (for example ``#`` followed directly by ``###``).
    """
    stack: list[tuple[int, str]] = []
    result: dict[int, tuple[int, tuple[str, ...]]] = {}
    for idx, block in enumerate(blocks):
        if block.kind != HEADING:
            continue
        while stack and stack[-1][0] >= block.level:
            stack.pop()
        stack.append((block.level, block.plain))
        result[idx] = (len(stack), tuple(title for _, title in stack))
    return result
