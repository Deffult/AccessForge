"""Render a processed lesson as HTML, plain text and JSON and write a study pack."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

from . import __version__
from .accessibility import (
    ReadingSettings,
    config_json,
    load_asset,
    render_controls,
    settings_css,
    settings_dict,
    ui_strings,
)
from .analyzer import METHOD_NOTE, WORDS_PER_MINUTE
from .fsutil import atomic_write_text
from .glossary import Entry, Glossary
from .language import detect_direction, dominant_language, normalize_term, prefix_variants, term_regex
from .lesson import Lesson
from .parser import CODE, LIST, PARAGRAPH, Block, strip_inline

logger = logging.getLogger(__name__)

PACK_FILES = {
    "html": "lesson.html",
    "text": "notes.txt",
    "metadata": "lesson.json",
    "glossary": "glossary.json",
    "epub": "lesson.epub",
}
METADATA_VERSION = 1


class ExportError(RuntimeError):
    """Raised when a study pack cannot be written."""


@dataclass
class PackResult:
    """Paths of the files written by :func:`export_study_pack`."""

    directory: Path
    files: dict[str, Path]


# --------------------------------------------------------------------------
# Inline Markdown -> HTML
# --------------------------------------------------------------------------

_INLINE_RE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\*\*(?P<bold>[^*]+?)\*\*"
    r"|__(?P<bold2>[^_]+?)__"
    r"|(?<![\w*])\*(?P<em>[^\s*][^*]*?)\*(?![\w*])"
    r"|!\[(?P<alt>[^\]]*)\]\([^)]*\)"
    r"|\[(?P<label>[^\]]+)\]\((?P<url>https?://[^)\s]+)\)"
)


def render_inline(text: str, markup: bool) -> str:
    """Escape ``text`` and convert simple inline Markdown to HTML.

    Supports code, bold, italics, images (as alt text) and http(s) links.
    Everything else is escaped literally.
    """
    if not markup:
        return escape(text)
    out: list[str] = []
    pos = 0
    for m in _INLINE_RE.finditer(text):
        out.append(escape(text[pos:m.start()]))
        if m.group("code") is not None:
            out.append(f"<code>{escape(m.group('code'))}</code>")
        elif m.group("bold") is not None or m.group("bold2") is not None:
            out.append(f"<strong>{escape(m.group('bold') or m.group('bold2'))}</strong>")
        elif m.group("em") is not None:
            out.append(f"<em>{escape(m.group('em'))}</em>")
        elif m.group("alt") is not None:
            out.append(escape(m.group("alt")))
        else:
            out.append(
                f'<a href="{escape(m.group("url"))}" rel="noopener noreferrer">{escape(m.group("label"))}</a>'
            )
        pos = m.end()
    out.append(escape(text[pos:]))
    return "".join(out)


class _TermHighlighter:
    """Wrap the first occurrence of each defined term per section."""

    def __init__(self, entries: list[Entry]) -> None:
        self.by_key = {e.key: e for e in entries if e.is_defined}
        terms = sorted(self.by_key.values(), key=lambda e: len(e.term), reverse=True)
        self.pattern = (
            re.compile(
                r"(?<!\w)(?:"
                + "|".join(term_regex(re.escape(escape(e.term)), e.term) for e in terms)
                + r")(?!\w)",
                re.IGNORECASE,
            )
            if terms
            else None
        )

    def apply(self, html: str, seen: set[str], found: list[Entry]) -> str:
        if self.pattern is None:
            return html

        def repl(match: re.Match[str]) -> str:
            key, entry = "", None
            for variant in prefix_variants(match.group(0)):
                key = normalize_term(_unescape(variant))
                entry = self.by_key.get(key)
                if entry is not None:
                    break
            if entry is None or key in seen:
                return match.group(0)
            seen.add(key)
            found.append(entry)
            return f'<span class="term">{match.group(0)}</span>'

        parts = re.split(r"(<[^>]+>)", html)
        skip = 0
        for idx, part in enumerate(parts):
            if idx % 2:
                tag = part.lower()
                if tag.startswith(("<code", "<a ")):
                    skip += 1
                elif tag.startswith(("</code", "</a")):
                    skip = max(0, skip - 1)
            elif not skip:
                parts[idx] = self.pattern.sub(repl, part)
        return "".join(parts)


def _unescape(text: str) -> str:
    from html import unescape

    return unescape(text)


# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------


def _dir_attrs(text: str, page_lang: str, page_dir: str) -> str:
    """``dir`` (always) and ``lang`` (when it differs from the page) attributes."""
    direction = detect_direction(text) if any(ch.isalpha() for ch in text) else page_dir
    lang = dominant_language(text) if any(ch.isalpha() for ch in text) else page_lang
    attrs = f' dir="{direction}"'
    if lang != page_lang:
        attrs += f' lang="{lang}"'
    return attrs


def _fill(template: str, values: dict[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise ExportError(f"internal error: template placeholder {key} has no value")
        return values[key]

    return re.sub(r"\{\{([A-Z_]+)\}\}", repl, template)


def _render_block(block: Block, lesson: Lesson, highlighter: _TermHighlighter,
                  seen: set[str], found: list[Entry], strings: dict[str, str]) -> str:
    page_lang, page_dir = lesson.language, lesson.direction
    if block.kind == CODE:
        return (
            f'<pre tabindex="0" role="region" aria-label="{escape(strings["code"])}">'
            f"<code>{escape(block.text)}</code></pre>"
        )
    if block.kind == LIST:
        tag = "ol" if block.ordered else "ul"
        start = f' start="{block.start}"' if block.ordered and block.start != 1 else ""
        cls = ' class="body-list"' if block.ordered else ""
        attrs = _dir_attrs(block.plain, page_lang, page_dir)
        items = "".join(
            f"<li>{highlighter.apply(render_inline(item, block.markup), seen, found)}</li>"
            for item in block.items
        )
        return f"<{tag}{cls}{start}{attrs}>{items}</{tag}>"
    html = highlighter.apply(render_inline(block.text, block.markup), seen, found)
    return f"<p{_dir_attrs(block.plain, page_lang, page_dir)}>{html}</p>"


def _render_section(lesson: Lesson, index: int, highlighter: _TermHighlighter,
                    strings: dict[str, str]) -> str:
    section = lesson.sections[index]
    level = min(section.depth + 1, 6)
    seen: set[str] = set()
    found: list[Entry] = []
    body = "".join(
        _render_block(b, lesson, highlighter, seen, found, strings) + "\n" for b in section.blocks
    )
    part = ""
    if section.parts > 1:
        label = strings["part"].format(i=section.part, n=section.parts)
        part = f' <span class="part-label">({escape(label)})</span>'
    head_attrs = _dir_attrs(section.title, lesson.language, lesson.direction)
    parts = [
        f'<section id="{section.id}" class="lesson-section" aria-labelledby="{section.id}-h">',
        f'<h{level} id="{section.id}-h" tabindex="-1"{head_attrs}>{escape(section.title)}{part}</h{level}>',
        body.rstrip("\n"),
    ]
    if found:
        parts.append(
            f'<div class="term-box" role="group" aria-labelledby="{section.id}-terms">'
            f'<h{min(level + 1, 6)} id="{section.id}-terms">{escape(strings["key_terms"])}</h{min(level + 1, 6)}><dl>'
            + "".join(
                f'<dt dir="auto">{escape(e.term)}</dt><dd dir="auto">{escape(e.definition)}</dd>'
                for e in found
            )
            + "</dl></div>"
        )
    links = []
    if index > 0:
        prev = lesson.sections[index - 1]
        links.append(f'<a rel="prev" href="#{prev.id}">&#x2190; {escape(strings["prev"])}</a>')
    if index + 1 < len(lesson.sections):
        nxt = lesson.sections[index + 1]
        links.append(f'<a rel="next" href="#{nxt.id}">{escape(strings["next"])} &#x2192;</a>')
    if links:
        parts.append(f'<nav class="section-nav" aria-label="{escape(strings["contents"])} {index + 1}">'
                     + "".join(links) + "</nav>")
    parts.append("</section>")
    return "\n".join(p for p in parts if p)


def _render_glossary(lesson: Lesson, glossary: Glossary, strings: dict[str, str]) -> str:
    defined = [e for e in glossary.entries(lesson.title) if e.is_defined]
    undefined = [e for e in glossary.entries(lesson.title) if not e.is_defined]
    if not defined and not undefined:
        return ""
    parts = ['<section id="glossary" class="lesson-section glossary" aria-labelledby="glossary-h">',
             f'<h2 id="glossary-h" tabindex="-1">{escape(strings["glossary"])}</h2>']
    if defined:
        parts.append("<dl>" + "".join(
            f'<dt dir="auto">{escape(e.term)}</dt><dd dir="auto">{escape(e.definition)}</dd>' for e in defined
        ) + "</dl>")
    if undefined:
        parts.append(f'<h3 id="glossary-lookup">{escape(strings["lookup"])}</h3>')
        parts.append('<ul aria-labelledby="glossary-lookup">' + "".join(
            f'<li dir="auto">{escape(e.term)} <span class="empty-def">({escape(strings["no_def"])})</span></li>'
            for e in undefined
        ) + "</ul>")
    parts.append("</section>")
    return "\n".join(parts)


def _meta_line(lesson: Lesson, strings: dict[str, str]) -> str:
    report = lesson.analysis
    label = strings[report.complexity.label]
    return " · ".join(
        [
            strings["words"].format(n=report.words),
            strings["minutes"].format(n=report.reading_minutes),
            f'{strings["complexity"]}: {label}',
        ]
    )


def render_html(
    lesson: Lesson,
    settings: ReadingSettings | None = None,
    glossary: Glossary | None = None,
) -> str:
    """Render the lesson as one standalone, offline HTML document."""
    settings = settings or ReadingSettings()
    glossary = glossary if glossary is not None else Glossary()
    strings = ui_strings(lesson.language)
    highlighter = _TermHighlighter(glossary.entries())

    sections_html = [
        _render_section(lesson, i, highlighter, strings) for i in range(len(lesson.sections))
    ]
    gloss_html = _render_glossary(lesson, glossary, strings)

    toc_items = []
    for entry in lesson.toc:
        cls = ' class="cont"' if entry.is_continuation else ""
        title = escape(entry.title)
        if entry.is_continuation:
            title = escape(strings["part"].format(i=entry.part, n=entry.parts))
        toc_items.append(
            f'<li{cls} style="--lvl:{entry.depth}"><a href="#{entry.id}"{_dir_attrs(entry.title, lesson.language, lesson.direction)}>{title}</a></li>'
        )
    if gloss_html:
        toc_items.append(f'<li style="--lvl:1"><a href="#glossary">{escape(strings["glossary"])}</a></li>')

    values = {
        "LANG": lesson.language,
        "DIR": lesson.direction,
        "THEME": settings.theme,
        "FONT": settings.font,
        "VERSION": __version__,
        "TITLE": escape(lesson.title),
        "TITLE_DIR": detect_direction(lesson.title) if any(c.isalpha() for c in lesson.title) else lesson.direction,
        "CSS": load_asset("lesson.css"),
        "SETTINGS_CSS": settings_css(settings),
        "SKIP": escape(strings["skip"]),
        "PROGRESS_ARIA": escape(strings["progress_aria"]),
        "META": escape(_meta_line(lesson, strings)),
        "NOSCRIPT": escape(strings["noscript"]),
        "CONTROLS": render_controls(lesson.language, settings),
        "CONTENTS": escape(strings["contents"]),
        "TOC": "\n".join(toc_items),
        "BODY": "\n".join(sections_html + ([gloss_html] if gloss_html else [])),
        "FOOTER": escape(strings["footer"]),
        "CONFIG": config_json(settings, lesson.language),
        "SCRIPT": load_asset("lesson.js").replace("</script", "<\\/script"),
    }
    return _fill(load_asset("lesson.html"), values)


# --------------------------------------------------------------------------
# Plain text
# --------------------------------------------------------------------------


def _text_block(block: Block) -> str:
    if block.kind == CODE:
        return "\n".join("    " + line for line in block.text.splitlines())
    if block.kind == LIST:
        lines = []
        for offset, item in enumerate(block.items):
            marker = f"{block.start + offset}." if block.ordered else "-"
            lines.append(f"{marker} {strip_inline(item, keep_urls=True) if block.markup else item}")
        return "\n".join(lines)
    return strip_inline(block.text, keep_urls=True) if block.markup else block.text


def render_text(lesson: Lesson, glossary: Glossary | None = None) -> str:
    """Render clean plain-text study notes (UTF-8, no Markdown markers)."""
    glossary = glossary if glossary is not None else Glossary()
    strings = ui_strings(lesson.language)
    report = lesson.analysis
    lines = [lesson.title, "=" * max(3, min(len(lesson.title), 72)), "", _meta_line(lesson, strings), ""]
    lines.append(strings["contents"])
    lines.append("-" * len(strings["contents"]))
    for entry in lesson.toc:
        if entry.is_continuation:
            continue
        lines.append(f"{'  ' * (entry.depth - 1)}- {entry.title}")
    lines.append("")
    for section in lesson.sections:
        marks = "#" * min(section.depth + 1, 6)
        suffix = f" ({strings['part'].format(i=section.part, n=section.parts)})" if section.parts > 1 else ""
        lines.append(f"{marks} {section.title}{suffix}")
        lines.append("")
        for block in section.blocks:
            lines.append(_text_block(block))
            lines.append("")
    entries = glossary.entries(lesson.title)
    if entries:
        lines += [strings["glossary"], "-" * len(strings["glossary"]), ""]
        for entry in entries:
            if entry.is_defined:
                lines.append(f"{entry.term}: {entry.definition}")
            else:
                lines.append(f"{entry.term}: ({strings['no_def']})")
        lines.append("")
    lines.append(f"[{report.language}] {METHOD_NOTE}")
    return "\n".join(lines).rstrip("\n") + "\n"


# --------------------------------------------------------------------------
# JSON metadata and glossary
# --------------------------------------------------------------------------


def build_pack_glossary(lesson: Lesson, base: Glossary | None = None) -> Glossary:
    """Glossary for the pack: the student's entries plus undefined candidates.

    Entries from ``base`` keep their definitions; those that occur in the
    lesson are tied to it. Candidate terms become entries with an empty
    definition. No definition text is ever generated.
    """
    glossary = base.copy() if base is not None else Glossary()
    name = lesson.title
    for entry in glossary.find_in_text(lesson.document.title + "\n" + lesson.document.plain_text()):
        glossary.associate(entry.term, name)
    glossary.add_candidates(lesson.candidates, name)
    return glossary


def lesson_metadata(lesson: Lesson, settings: ReadingSettings | None = None) -> dict[str, object]:
    """Structured lesson metadata (deterministic: no timestamps)."""
    settings = settings or ReadingSettings()
    report = lesson.analysis.to_dict()
    return {
        "format": "accessforge-lesson",
        "version": METADATA_VERSION,
        "generator": f"AccessForge {__version__}",
        "title": lesson.title,
        "source": lesson.document.source,
        "source_format": lesson.document.format,
        "encoding": lesson.document.encoding,
        "language": lesson.language,
        "direction": lesson.direction,
        "section_size_words": lesson.section_size,
        "reading_settings_defaults": settings_dict(settings),
        "statistics": report["statistics"],
        "complexity": report["complexity"],
        "outline": report["outline"],
        "sections": [
            {
                "id": s.id,
                "title": s.title,
                "depth": s.depth,
                "part": s.part,
                "parts": s.parts,
                "words": s.word_count,
                "path": list(s.path),
                "heading_inferred": s.heading_inferred,
            }
            for s in lesson.sections
        ],
        "long_paragraphs": report["long_paragraphs"],
        "long_paragraph_threshold_words": report["long_paragraph_threshold_words"],
        "repeated_terms": report["repeated_terms"],
        "candidate_terms": report["candidate_terms"],
        "warnings": report["warnings"],
        "notice": (
            "All figures come from simple text heuristics. They do not measure "
            f"comprehension. Reading time assumes {WORDS_PER_MINUTE} words per minute."
        ),
    }


def export_study_pack(
    lesson: Lesson,
    output_dir: str | Path,
    settings: ReadingSettings | None = None,
    glossary: Glossary | None = None,
    epub: bool = False,
) -> PackResult:
    """Write ``lesson.html``, ``notes.txt``, ``lesson.json`` and ``glossary.json`` (and ``lesson.epub`` if asked).

    Existing files with those names in ``output_dir`` are replaced. The
    directory is created if needed.

    Raises:
        ExportError: if the directory or files cannot be written.
    """
    settings = settings or ReadingSettings()
    directory = Path(output_dir)
    if directory.exists() and not directory.is_dir():
        raise ExportError(f"output path exists and is not a directory: {directory}")
    pack_glossary = build_pack_glossary(lesson, glossary)
    contents = {
        "html": render_html(lesson, settings, pack_glossary),
        "text": render_text(lesson, pack_glossary),
        "metadata": json.dumps(lesson_metadata(lesson, settings), ensure_ascii=False, indent=2) + "\n",
        "glossary": pack_glossary.to_json(),
    }
    written: dict[str, Path] = {}
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for key, text in contents.items():
            path = directory / PACK_FILES[key]
            atomic_write_text(path, text)
            written[key] = path
        if epub:
            from .epub import build_epub

            path = directory / PACK_FILES["epub"]
            path.write_bytes(build_epub(lesson, pack_glossary))
            written["epub"] = path
    except PermissionError:
        raise ExportError(f"permission denied writing to {directory}") from None
    except OSError as exc:
        raise ExportError(f"cannot write study pack to {directory}: {exc.strerror or exc}") from None
    logger.debug("wrote study pack to %s", directory)
    return PackResult(directory, written)
