"""Teacher mode: turn a whole folder of lessons into study packs plus an index page."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from . import __version__
from .accessibility import ReadingSettings, load_asset, settings_css
from .exporter import export_study_pack
from .fsutil import atomic_write_text
from .glossary import Glossary
from .lesson import build_lesson
from .parser import SUPPORTED_EXTENSIONS, ParseError, load_document

_SLUG_RE = re.compile(r"[^\w\-]+", re.UNICODE)

_STRINGS = {
    "en": {
        "title": "Class pack", "intro": "{n} lesson(s) prepared with AccessForge. Open any lesson in a browser; no internet is needed.",
        "lesson": "Lesson", "words": "Words", "minutes": "Minutes", "difficulty": "Difficulty (estimate)",
        "language": "Language", "files": "Files", "page": "Page", "notes": "Notes", "epub": "EPUB",
        "problems": "Files that could not be processed", "easy": "easy", "moderate": "moderate", "challenging": "challenging",
        "ar": "Arabic", "en": "English",
    },
    "ar": {
        "title": "حزمة الدروس", "intro": "{n} درسًا جُهّزت بواسطة AccessForge. افتح أي درس في المتصفح دون حاجة إلى إنترنت.",
        "lesson": "الدرس", "words": "الكلمات", "minutes": "الدقائق", "difficulty": "الصعوبة (تقدير)",
        "language": "اللغة", "files": "الملفات", "page": "الصفحة", "notes": "الملاحظات", "epub": "EPUB",
        "problems": "ملفات تعذّرت معالجتها", "easy": "سهلة", "moderate": "متوسطة", "challenging": "صعبة",
        "ar": "العربية", "en": "الإنجليزية",
    },
}


@dataclass
class BatchItem:
    source: Path
    folder: str
    title: str
    words: int
    minutes: int
    difficulty: str
    language: str
    direction: str
    epub: bool


@dataclass
class BatchResult:
    output: Path
    items: list[BatchItem] = field(default_factory=list)
    failures: list[tuple[Path, str]] = field(default_factory=list)


def _slug(name: str, used: set[str]) -> str:
    base = _SLUG_RE.sub("-", name).strip("-_") or "lesson"
    slug, n = base, 2
    while slug.lower() in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug.lower())
    return slug


def find_lessons(source: Path, recursive: bool = False) -> list[Path]:
    pattern = "**/*" if recursive else "*"
    return sorted(
        p for p in source.glob(pattern)
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS and not p.name.startswith((".", "~$"))
    )


def render_index(result: BatchResult) -> str:
    langs = [i.language for i in result.items]
    page_lang = "ar" if langs.count("ar") * 2 >= max(len(langs), 1) else "en"
    s = _STRINGS[page_lang]
    direction = "rtl" if page_lang == "ar" else "ltr"
    rows = []
    for item in result.items:
        links = [f'<a href="{escape(item.folder)}/lesson.html">{escape(s["page"])}</a>',
                 f'<a href="{escape(item.folder)}/notes.txt">{escape(s["notes"])}</a>']
        if item.epub:
            links.append(f'<a href="{escape(item.folder)}/lesson.epub">{escape(s["epub"])}</a>')
        rows.append(
            f'<tr><th scope="row" dir="auto"><a href="{escape(item.folder)}/lesson.html">{escape(item.title)}</a></th>'
            f"<td>{item.words}</td><td>{item.minutes}</td><td>{escape(s[item.difficulty])}</td>"
            f'<td>{escape(s[item.language])}</td><td>{" · ".join(links)}</td></tr>'
        )
    problems = ""
    if result.failures:
        problems = (f'<h2>{escape(s["problems"])}</h2><ul>' + "".join(
            f'<li dir="auto">{escape(p.name)}: {escape(msg)}</li>' for p, msg in result.failures) + "</ul>")
    css = load_asset("lesson.css")
    return f"""<!DOCTYPE html>
<html lang="{page_lang}" dir="{direction}" data-theme="auto" data-font="default" data-focus="off" data-terms="on" data-print="normal">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="generator" content="AccessForge {__version__}">
<title>{escape(s["title"])}</title>
<style>
{css}
{settings_css(ReadingSettings())}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid var(--border); padding: 0.5rem 0.7rem; text-align: start; }}
thead th {{ background: var(--surface); }}
.wrap {{ overflow-x: auto; }}
</style>
</head>
<body>
<div class="container">
<main id="main">
<h1>{escape(s["title"])}</h1>
<p>{escape(s["intro"].format(n=len(result.items)))}</p>
<div class="wrap" role="region" aria-label="{escape(s["title"])}" tabindex="0">
<table>
<thead><tr><th scope="col">{escape(s["lesson"])}</th><th scope="col">{escape(s["words"])}</th><th scope="col">{escape(s["minutes"])}</th><th scope="col">{escape(s["difficulty"])}</th><th scope="col">{escape(s["language"])}</th><th scope="col">{escape(s["files"])}</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody>
</table>
</div>
{problems}
</main>
</div>
</body>
</html>
"""


def run_batch(
    source: Path,
    output: Path,
    *,
    recursive: bool = False,
    epub: bool = False,
    settings: ReadingSettings | None = None,
    glossary: Glossary | None = None,
    section_size: int = 300,
    language: str = "auto",
    max_terms: int = 30,
) -> BatchResult:
    """Process every lesson file in ``source`` into ``output/<name>/`` and write ``output/index.html``.

    A lesson that fails does not stop the others; it is listed in ``failures``.
    """
    if not source.is_dir():
        raise ParseError(f"not a folder: {source}")
    files = find_lessons(source, recursive)
    if not files:
        raise ParseError(f"no lesson files (.txt, .md, .markdown, .docx) found in {source}")
    result = BatchResult(output)
    used: set[str] = set()
    for path in files:
        try:
            lesson = build_lesson(load_document(path), section_size=section_size, language=language, max_candidates=max_terms)
            folder = _slug(path.stem, used)
            export_study_pack(lesson, output / folder, settings, glossary, epub=epub)
        except (ParseError, ValueError, OSError) as exc:
            result.failures.append((path, str(exc)))
            continue
        report = lesson.analysis
        result.items.append(BatchItem(path, folder, lesson.title, report.words, report.reading_minutes,
                                      report.complexity.label, lesson.language, lesson.direction, epub))
    output.mkdir(parents=True, exist_ok=True)
    atomic_write_text(output / "index.html", render_index(result))
    return result
