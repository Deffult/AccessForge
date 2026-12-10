"""EPUB 3 export (standard library only).

One XHTML chapter per lesson section plus the glossary, a navigation document,
an EPUB 2 NCX for older readers, and a small stylesheet that follows the
reader's own font and size settings. Wording is the same as in the HTML page.
Output is deterministic (fixed timestamps, identifier derived from the title).
"""

from __future__ import annotations

import io
import uuid
import zipfile
from html import escape

from . import __version__
from .accessibility import ui_strings
from .exporter import _TermHighlighter, _render_block, build_pack_glossary
from .glossary import Glossary
from .lesson import Lesson

_FIXED_TIME = (2026, 1, 1, 0, 0, 0)
_MODIFIED = "2026-01-01T00:00:00Z"

_CSS = """\
body { line-height: 1.7; margin: 5%; }
h1, h2, h3, h4, h5, h6 { line-height: 1.3; page-break-after: avoid; }
p { margin: 0 0 1em; text-align: start; }
pre { white-space: pre-wrap; direction: ltr; text-align: left; }
.term { border-bottom: 1px dotted; }
.term-box { border-inline-start: 0.3em solid; padding: 0 1em; margin: 1em 0; }
.empty-def { font-style: italic; }
"""


def _xhtml(lang: str, direction: str, title: str, body: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
        f'lang="{lang}" xml:lang="{lang}" dir="{direction}">\n'
        f'<head><meta charset="utf-8"/><title>{escape(title)}</title>'
        '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
        f"<body>\n{body}\n</body>\n</html>\n"
    )


def _void_fix(html: str) -> str:
    """HTML5 void elements are not used by the renderer, but keep the output XML-safe."""
    return html.replace("<br>", "<br/>")


def build_epub(lesson: Lesson, glossary: Glossary | None = None) -> bytes:
    """Return the bytes of an EPUB 3 file for ``lesson``."""
    glossary = build_pack_glossary(lesson, glossary)
    strings = ui_strings(lesson.language)
    highlighter = _TermHighlighter(glossary.entries())
    lang, direction = lesson.language, lesson.direction

    chapters: list[tuple[str, str, str]] = []  # (file name, title, xhtml)
    for index, section in enumerate(lesson.sections, start=1):
        level = min(section.depth + 1, 6)
        seen: set[str] = set()
        found: list = []
        body = "\n".join(_render_block(b, lesson, highlighter, seen, found, strings) for b in section.blocks)
        title = section.title
        if section.parts > 1:
            title += " (" + strings["part"].format(i=section.part, n=section.parts) + ")"
        terms = ""
        if found:
            terms = (
                f'<div class="term-box"><h{min(level + 1, 6)}>{escape(strings["key_terms"])}</h{min(level + 1, 6)}><dl>'
                + "".join(f"<dt>{escape(e.term)}</dt><dd>{escape(e.definition)}</dd>" for e in found)
                + "</dl></div>"
            )
        name = f"s{index:03d}.xhtml"
        html = f'<h{level} id="{section.id}">{escape(title)}</h{level}>\n{body}\n{terms}'
        chapters.append((name, title, _xhtml(lang, direction, title, _void_fix(html))))

    defined = [e for e in glossary.entries(lesson.title) if e.is_defined]
    if defined:
        gl = f'<h2 id="glossary">{escape(strings["glossary"])}</h2><dl>' + "".join(
            f"<dt>{escape(e.term)}</dt><dd>{escape(e.definition)}</dd>" for e in defined
        ) + "</dl>"
        chapters.append(("glossary.xhtml", strings["glossary"], _xhtml(lang, direction, strings["glossary"], gl)))

    ident = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "accessforge:" + lesson.title))
    nav_items = "".join(f'<li><a href="{n}">{escape(t)}</a></li>' for n, t, _ in chapters)
    nav = _xhtml(
        lang, direction, strings["contents"],
        f'<nav epub:type="toc" id="toc"><h1>{escape(strings["contents"])}</h1><ol>{nav_items}</ol></nav>',
    )
    manifest = "".join(f'<item id="c{i}" href="{n}" media-type="application/xhtml+xml"/>' for i, (n, _, _) in enumerate(chapters))
    spine = "".join(f'<itemref idref="c{i}"/>' for i in range(len(chapters)))
    progression = ' page-progression-direction="rtl"' if direction == "rtl" else ""
    opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{lang}" dir="{direction}">\n'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:identifier id="bookid">{ident}</dc:identifier><dc:title>{escape(lesson.title)}</dc:title>'
        f'<dc:language>{lang}</dc:language><dc:creator>AccessForge {__version__}</dc:creator>'
        f'<meta property="dcterms:modified">{_MODIFIED}</meta>'
        '<meta property="schema:accessMode">textual</meta><meta property="schema:accessibilityFeature">readingOrder</meta>'
        '<meta property="schema:accessibilityFeature">tableOfContents</meta>'
        '<meta property="schema:accessibilityHazard">none</meta></metadata>\n'
        '<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        '<item id="css" href="style.css" media-type="text/css"/>'
        f"{manifest}</manifest>\n"
        f'<spine toc="ncx"{progression}><itemref idref="nav"/>{spine}</spine>\n</package>\n'
    )
    points = "".join(
        f'<navPoint id="n{i}" playOrder="{i + 1}"><navLabel><text>{escape(t)}</text></navLabel><content src="{n}"/></navPoint>'
        for i, (n, t, _) in enumerate(chapters)
    )
    ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        f'<head><meta name="dtb:uid" content="{ident}"/></head><docTitle><text>{escape(lesson.title)}</text></docTitle>'
        f"<navMap>{points}</navMap></ncx>\n"
    )
    container = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n'
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        def add(name: str, text: str, deflate: bool = True) -> None:
            info = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED if deflate else zipfile.ZIP_STORED
            z.writestr(info, text.encode("utf-8"))

        add("mimetype", "application/epub+zip", deflate=False)  # must be first and stored
        add("META-INF/container.xml", container)
        add("OEBPS/content.opf", opf)
        add("OEBPS/nav.xhtml", nav)
        add("OEBPS/toc.ncx", ncx)
        add("OEBPS/style.css", _CSS)
        for name, _title, xhtml in chapters:
            add(f"OEBPS/{name}", xhtml)
    return buffer.getvalue()
