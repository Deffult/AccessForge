"""Read the text of a ``.docx`` file as Markdown, using only the standard library.

Supported: paragraphs, ``Title``/``Heading 1-6`` styles, bullet and numbered
lists (flattened), bold and italic runs, tables (as preformatted rows) and line
breaks. Images, text boxes, footnotes, comments and tracked-change history are
ignored (inserted text is kept, deleted text is dropped).

The file is untrusted input: size limits apply and XML containing DTD or entity
declarations is refused, which rules out entity-expansion attacks.
"""

from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML_BYTES = 25 * 1024 * 1024
_HEADING_RE = re.compile(r"^(?:heading|عنوان)\s*([1-6])$", re.IGNORECASE)


class DocxError(ValueError):
    """Raised when the file is not a readable .docx document."""


def is_docx(data: bytes) -> bool:
    """True if the bytes look like a ZIP archive containing ``word/document.xml``."""
    if not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _read_part(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_XML_BYTES:
        raise DocxError("the document is too large to read safely")
    data = archive.read(name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise DocxError("the document contains unsupported XML declarations")
    return data


def _style_names(archive: zipfile.ZipFile) -> dict[str, str]:
    data = _read_part(archive, "word/styles.xml")
    names: dict[str, str] = {}
    if data:
        root = ET.fromstring(data)
        for style in root.iter(f"{W}style"):
            sid = style.get(f"{W}styleId")
            name = style.find(f"{W}name")
            if sid and name is not None:
                names[sid] = name.get(f"{W}val", "")
    return names


def _run_text(run: ET.Element) -> str:
    out = []
    for child in run:
        if child.tag == f"{W}t":
            out.append(child.text or "")
        elif child.tag in (f"{W}tab",):
            out.append(" ")
        elif child.tag in (f"{W}br", f"{W}cr"):
            out.append(" ")
    return "".join(out)


def _on(props: ET.Element | None, tag: str) -> bool:
    if props is None:
        return False
    node = props.find(f"{W}{tag}")
    if node is None:
        return False
    return node.get(f"{W}val", "true").lower() not in ("0", "false", "off")


def _paragraph_inline(par: ET.Element) -> str:
    pieces: list[str] = []

    def walk(node: ET.Element) -> None:
        for child in node:
            if child.tag == f"{W}r":
                text = _run_text(child)
                if not text:
                    continue
                props = child.find(f"{W}rPr")
                bold, italic = _on(props, "b"), _on(props, "i")
                if text.strip() and (bold or italic):
                    lead = text[: len(text) - len(text.lstrip())]
                    trail = text[len(text.rstrip()):]
                    mark = "**" if bold else "*"
                    text = f"{lead}{mark}{text.strip()}{mark}{trail}"
                pieces.append(text)
            elif child.tag in (f"{W}hyperlink", f"{W}ins", f"{W}smartTag", f"{W}sdt", f"{W}sdtContent"):
                walk(child)
            # w:del (deleted text) is skipped on purpose

    walk(par)
    text = "".join(pieces)
    return re.sub(r"\*\*\s+\*\*", " ", re.sub(r"[ \t]+", " ", text)).strip()


def _paragraph_markdown(par: ET.Element, styles: dict[str, str], shift: int = 0) -> str | None:
    text = _paragraph_inline(par)
    if not text:
        return None
    ppr = par.find(f"{W}pPr")
    style = ""
    if ppr is not None:
        pstyle = ppr.find(f"{W}pStyle")
        if pstyle is not None:
            sid = pstyle.get(f"{W}val", "")
            style = styles.get(sid, sid)
    plain = text.replace("**", "").strip()
    if style.lower() == "title":
        return f"# {plain}"
    match = _HEADING_RE.match(style.strip())
    if match:
        return f"{'#' * min(6, int(match.group(1)) + shift)} {plain}"
    if ppr is not None and ppr.find(f"{W}numPr") is not None:
        return f"- {text}"
    return text


def docx_to_markdown(data: bytes) -> tuple[str, list[str]]:
    """Return ``(markdown, warnings)`` for the bytes of a .docx file."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise DocxError("this is not a valid .docx file") from None
    with archive:
        xml = _read_part(archive, "word/document.xml")
        if xml is None:
            raise DocxError("this is not a Word document (word/document.xml is missing)")
        styles = _style_names(archive)
        try:
            root = ET.fromstring(xml)
        except ET.ParseError:
            raise DocxError("the document XML is damaged") from None
    body = root.find(f"{W}body")
    if body is None:
        raise DocxError("the document has no body")
    lines: list[str] = []
    warnings: list[str] = []
    skipped = 0
    # a "Title" paragraph becomes the page title, so Heading 1 sections go one level below it
    def _is_title(p: ET.Element) -> bool:
        node = p.find(f"{W}pPr/{W}pStyle")
        return node is not None and styles.get(node.get(f"{W}val", ""), node.get(f"{W}val", "")).lower() == "title"

    shift = int(any(_is_title(p) for p in body.iter(f"{W}p")))

    def emit(block: str, tight: bool = False) -> None:
        if lines and not (tight and lines[-1].startswith("- ") and block.startswith("- ")):
            lines.append("")
        lines.append(block)

    for child in body:
        if child.tag == f"{W}p":
            md = _paragraph_markdown(child, styles, shift)
            if md is not None:
                emit(md, tight=True)
        elif child.tag == f"{W}tbl":
            rows = []
            for tr in child.iter(f"{W}tr"):
                cells = [" ".join(filter(None, (_paragraph_inline(p) for p in tc.iter(f"{W}p")))) for tc in tr.findall(f"{W}tc")]
                if any(cells):
                    rows.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
            if rows:
                emit("\n".join(rows))
        elif child.tag in (f"{W}sectPr",):
            continue
        else:
            skipped += 1
    if skipped:
        warnings.append(f"{skipped} unsupported element(s) in the Word file were skipped")
    if any(el.tag in (f"{W}drawing", f"{W}pict") for el in root.iter()):
        warnings.append("images in the Word file are not included")
    text = "\n".join(lines).strip()
    if not text:
        raise DocxError("the Word document contains no text")
    return text + "\n", warnings
