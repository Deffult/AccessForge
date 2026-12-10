"""Command-line interface: ``python -m accessforge <command>``."""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .accessibility import FONTS, THEMES, ReadingSettings, SettingsError
from .analyzer import DEFAULT_LONG_PARAGRAPH_WORDS, WORDS_PER_MINUTE, analyze_document, format_report
from .chunker import DEFAULT_SECTION_WORDS, MAX_SECTION_WORDS, MIN_SECTION_WORDS
from .exporter import ExportError, export_study_pack
from .glossary import Glossary, GlossaryError, default_store_path, extract_candidates
from .lesson import build_lesson
from .parser import (
    MAX_FILE_BYTES,
    SUPPORTED_EXTENSIONS,
    Document,
    ParseError,
    decode_bytes,
    decode_input,
    detect_format,
    load_document,
    parse_text,
)

logger = logging.getLogger("accessforge")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class CliError(Exception):
    """A user-facing error; printed as ``error: ...`` with exit status 1."""


# --------------------------------------------------------------------------
# Argument validation helpers
# --------------------------------------------------------------------------


def _int_range(low: int, high: int, name: str):
    def convert(value: str) -> int:
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name} must be a whole number, got {value!r}") from None
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"{name} must be between {low} and {high}")
        return number

    return convert


def _float_range(low: float, high: float, name: str):
    def convert(value: str) -> float:
        try:
            number = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name} must be a number, got {value!r}") from None
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"{name} must be between {low} and {high}")
        return number

    return convert


def _source_options() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("source", nargs="?", help="lesson file (.txt, .md) or '-' to read standard input")
    parent.add_argument("--text", metavar="TEXT", help="use this text directly instead of a file")
    parent.add_argument("--encoding", help="force a text encoding (default: detect UTF-8/UTF-16)")
    parent.add_argument("--format", choices=("auto", "text", "markdown"), default="auto",
                        help="input format; auto uses the file extension (default: auto)")
    parent.add_argument("--title", help="lesson title (default: from the first heading or file name)")
    parent.add_argument("--language", choices=("auto", "en", "ar"), default="auto",
                        help="force English (LTR) or Arabic (RTL) instead of detecting (default: auto)")
    parent.add_argument("--long-paragraph", type=_int_range(10, 5000, "--long-paragraph"),
                        default=DEFAULT_LONG_PARAGRAPH_WORDS, metavar="WORDS",
                        help=f"flag paragraphs longer than this (default: {DEFAULT_LONG_PARAGRAPH_WORDS})")
    parent.add_argument("--max-terms", type=_int_range(0, 200, "--max-terms"), default=30, metavar="N",
                        help="maximum candidate terms to list (default: 30)")
    parent.add_argument("--section-size", type=_int_range(MIN_SECTION_WORDS, MAX_SECTION_WORDS, "--section-size"),
                        default=DEFAULT_SECTION_WORDS, metavar="WORDS",
                        help=f"target maximum words per section, {MIN_SECTION_WORDS}-{MAX_SECTION_WORDS} "
                             f"(default: {DEFAULT_SECTION_WORDS})")
    return parent


def _store_option() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--store", type=Path, metavar="FILE",
                        help=f"personal glossary file (default: {default_store_path()})")
    return parent


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="accessforge",
        description="Offline-first accessibility toolkit: turn lessons into accessible study packs.",
        epilog="Everything runs locally. No network access, accounts or AI models are used.",
    )
    parser.add_argument("--version", action="version", version=f"accessforge {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="print debug messages to stderr")
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.required = True
    source = _source_options()

    analyze = sub.add_parser("analyze", parents=[source], help="analyse a lesson's structure and readability",
                             description="Print statistics, outline, long paragraphs and candidate terms.")
    analyze.add_argument("--json", action="store_true", help="print the report as JSON")

    process = sub.add_parser("process", parents=[source], help="create an accessible study pack",
                             description="Write lesson.html, notes.txt, lesson.json and glossary.json.")
    process.add_argument("-o", "--output", required=True, type=Path, metavar="DIR", help="output directory")
    process.add_argument("--theme", choices=THEMES, default="auto", help="initial theme (default: auto)")
    process.add_argument("--font-size", type=_int_range(14, 32, "--font-size"), default=18, metavar="PX",
                         help="initial font size in px, 14-32 (default: 18)")
    process.add_argument("--line-spacing", type=_float_range(1.2, 2.4, "--line-spacing"), default=1.7,
                         metavar="X", help="initial line height, 1.2-2.4 (default: 1.7)")
    process.add_argument("--letter-spacing", type=_float_range(0.0, 0.2, "--letter-spacing"), default=0.0,
                         metavar="EM", help="initial letter spacing in em, 0-0.2; not applied to Arabic")
    process.add_argument("--font", choices=FONTS, default="default",
                         help="initial font style; 'dyslexia' uses an installed dyslexia-oriented font")
    process.add_argument("--glossary", type=Path, metavar="FILE",
                         help="glossary JSON whose definitions should appear in the lesson")
    process.add_argument("--epub", action="store_true", help="also write lesson.epub (EPUB 3)")

    batch = sub.add_parser("batch", help="teacher mode: process every lesson in a folder",
                           description="Write one study pack per lesson file plus an index.html for the whole folder.")
    batch.add_argument("folder", type=Path, help="folder with .txt, .md or .docx lessons")
    batch.add_argument("-o", "--output", required=True, type=Path, metavar="DIR", help="output directory")
    batch.add_argument("-r", "--recursive", action="store_true", help="also look in sub-folders")
    batch.add_argument("--epub", action="store_true", help="also write lesson.epub for each lesson")
    batch.add_argument("--language", choices=["auto", "en", "ar"], default="auto")
    batch.add_argument("--section-size", type=_int_range(50, 5000, "--section-size"), default=300, metavar="WORDS")
    batch.add_argument("--max-terms", type=_int_range(1, 200, "--max-terms"), default=30, metavar="N")
    batch.add_argument("--theme", choices=THEMES, default="auto")
    batch.add_argument("--font", choices=FONTS, default="default")
    batch.add_argument("--glossary", type=Path, metavar="FILE", help="glossary JSON used for every lesson")

    serve = sub.add_parser("serve", help="start the local web app",
                           description="Run the AccessForge web interface on this computer (no internet needed).")
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1, this computer only)")
    serve.add_argument("--port", type=_int_range(0, 65535, "--port"), default=8765, help="port (default: 8765)")
    serve.add_argument("--open", action="store_true", help="open the app in your default browser")

    glossary = sub.add_parser("glossary", help="manage your personal glossary",
                              description="Add, edit, delete, search, import and export glossary terms.")
    gsub = glossary.add_subparsers(dest="glossary_command", metavar="<action>")
    gsub.required = True
    store = _store_option()

    add = gsub.add_parser("add", parents=[store], help="add a term (prompts if --term is omitted)")
    add.add_argument("--term")
    add.add_argument("--definition", help="your own definition; may be left empty")
    add.add_argument("--notes")
    add.add_argument("--lesson", help="lesson name to associate with the term")

    edit = gsub.add_parser("edit", parents=[store], help="change a term")
    edit.add_argument("term")
    edit.add_argument("--definition")
    edit.add_argument("--notes")
    edit.add_argument("--rename", metavar="NEW_TERM")
    edit.add_argument("--lesson", help="associate the term with this lesson")

    delete = gsub.add_parser("delete", parents=[store], help="remove a term")
    delete.add_argument("term")

    lst = gsub.add_parser("list", parents=[store], help="list terms")
    lst.add_argument("--lesson", help="only terms associated with this lesson")
    lst.add_argument("--undefined", action="store_true", help="only terms without a definition")

    search = gsub.add_parser("search", parents=[store], help="search terms, definitions and notes")
    search.add_argument("query")

    export = gsub.add_parser("export", parents=[store], help="export the glossary as JSON")
    export.add_argument("path", nargs="?", type=Path, help="output file (same as --output)")
    export.add_argument("-o", "--output", type=Path, metavar="FILE", help="output file (default: print to stdout)")

    imp = gsub.add_parser("import", parents=[store], help="import glossary JSON into your store")
    imp.add_argument("path", type=Path)
    imp.add_argument("--overwrite", action="store_true", help="replace existing definitions")

    cand = gsub.add_parser("candidates", parents=[source], help="list candidate terms found in a lesson")
    cand.add_argument("--add", action="store_true", help="add them to your store with empty definitions")
    cand.add_argument("--store", type=Path, metavar="FILE",
                      help=f"personal glossary file (default: {default_store_path()})")

    sub.add_parser("info", help="show version, supported formats and privacy facts")
    return parser


# --------------------------------------------------------------------------
# Command implementations
# --------------------------------------------------------------------------


def _load_document(args: argparse.Namespace) -> Document:
    if args.text is not None and args.source:
        raise CliError("give either a file or --text, not both")
    fmt = None if args.format == "auto" else args.format
    try:
        if args.text is not None:
            if not args.text.strip():
                raise CliError("--text is empty")
            return _finish(parse_text(args.text, source="<text>", fmt=fmt or detect_format(args.text),
                                      fallback_title="Untitled lesson"), args)
        if not args.source:
            raise CliError("provide a lesson file, '-' for standard input, or --text")
        if args.source == "-":
            data = sys.stdin.buffer.read()
            if not data.strip():
                raise CliError("standard input is empty")
            text, used, notes = decode_bytes(data, "<stdin>", args.encoding)
            return _finish(parse_text(text, source="<stdin>", fmt=fmt or detect_format(text), encoding=used,
                                      warnings=notes, fallback_title="Untitled lesson"), args)
        doc = load_document(args.source, encoding=args.encoding)
        if fmt and fmt != doc.format:
            text = Path(args.source).read_bytes()
            decoded, _forced, used, notes = decode_input(text, str(args.source), args.encoding)
            doc = parse_text(decoded, source=str(args.source), fmt=fmt, encoding=used, warnings=notes,
                             fallback_title=Path(args.source).stem)
        return _finish(doc, args)
    except ParseError as exc:
        raise CliError(str(exc)) from None


def _finish(doc: Document, args: argparse.Namespace) -> Document:
    if getattr(args, "title", None):
        doc.title, doc.title_is_fallback = args.title.strip(), False
    return doc


def _print_warnings(warnings: list[str]) -> None:
    for note in warnings:
        print(f"warning: {note}", file=sys.stderr)


def cmd_analyze(args: argparse.Namespace) -> int:
    doc = _load_document(args)
    report = analyze_document(doc, long_paragraph_words=args.long_paragraph, language=args.language,
                              max_candidates=args.max_terms)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_report(report, source=doc.source))
    return EXIT_OK


def cmd_process(args: argparse.Namespace) -> int:
    doc = _load_document(args)
    try:
        settings = ReadingSettings(theme=args.theme, font_size=args.font_size, line_spacing=args.line_spacing,
                                   letter_spacing=args.letter_spacing, font=args.font)
        base = Glossary.load(args.glossary, must_exist=True) if args.glossary else None
        lesson = build_lesson(doc, section_size=args.section_size, language=args.language,
                              long_paragraph_words=args.long_paragraph, max_candidates=args.max_terms)
        result = export_study_pack(lesson, args.output, settings, base, epub=args.epub)
    except (SettingsError, GlossaryError, ValueError, ExportError) as exc:
        raise CliError(str(exc)) from None
    _print_warnings(lesson.analysis.warnings)
    report = lesson.analysis
    print(f"Study pack for \"{lesson.title}\" written to {result.directory}")
    for key in ("html", "text", "metadata", "glossary", "epub"):
        if key in result.files:
            print(f"  {result.files[key].name}")
    print(f"{report.words} words in {len(lesson.sections)} section(s); "
          f"{lesson.language.upper()} ({lesson.direction.upper()}); "
          f"difficulty (heuristic): {report.complexity.label}")
    print(f"Open {result.files['html']} in any web browser (no internet needed).")
    return EXIT_OK


def _store_path(args: argparse.Namespace) -> Path:
    return args.store if args.store else default_store_path()


def _format_entry(entry) -> str:
    definition = entry.definition if entry.is_defined else "(no definition yet)"
    lessons = f"  [lessons: {', '.join(entry.lessons)}]" if entry.lessons else ""
    return f"{entry.term}: {definition}{lessons}"


def _prompt(label: str) -> str:
    try:
        return input(label).strip()
    except EOFError:
        raise CliError("no input available; pass --term (and optionally --definition)") from None


def cmd_glossary(args: argparse.Namespace) -> int:
    action = args.glossary_command
    try:
        if action == "candidates":
            return _glossary_candidates(args)
        path = _store_path(args)
        glossary = Glossary.load(path)
        if action == "add":
            prompted = args.term is None
            term = args.term if args.term is not None else _prompt("Term: ")
            definition = args.definition
            if definition is None:
                definition = _prompt("Your definition (Enter to leave empty): ") if prompted else ""
            entry = glossary.add(term, definition, lesson=args.lesson, notes=args.notes or "")
            glossary.save(path)
            print(f"Added: {_format_entry(entry)}")
        elif action == "edit":
            entry = glossary.edit(args.term, definition=args.definition, notes=args.notes,
                                  new_term=args.rename, lesson=args.lesson)
            glossary.save(path)
            print(f"Updated: {_format_entry(entry)}")
        elif action == "delete":
            entry = glossary.delete(args.term)
            glossary.save(path)
            print(f"Deleted: {entry.term}")
        elif action == "list":
            entries = glossary.entries(args.lesson)
            if args.undefined:
                entries = [e for e in entries if not e.is_defined]
            if not entries:
                print("(no entries)")
            for entry in entries:
                print(_format_entry(entry))
        elif action == "search":
            found = glossary.search(args.query)
            if not found:
                print(f"No matches for {args.query!r}.")
            for entry in found:
                print(_format_entry(entry))
        elif action == "export":
            target = args.output or args.path
            if target:
                glossary.save(target)
                print(f"Exported {len(glossary)} term(s) to {target}")
            else:
                sys.stdout.write(glossary.to_json())
        elif action == "import":
            incoming = Glossary.load(args.path, must_exist=True)
            added, updated, skipped = glossary.merge(incoming, overwrite=args.overwrite)
            glossary.save(path)
            print(f"Imported from {args.path}: {added} added, {updated} updated, {skipped} skipped")
    except GlossaryError as exc:
        raise CliError(str(exc)) from None
    return EXIT_OK


def _glossary_candidates(args: argparse.Namespace) -> int:
    doc = _load_document(args)
    candidates = extract_candidates(doc, args.max_terms)
    if not candidates:
        print("(no candidate terms found)")
    for cand in candidates:
        print(f"{cand.term}  x{cand.count}  ({', '.join(cand.reasons)})")
    if args.add:
        path = _store_path(args)
        glossary = Glossary.load(path)
        added = glossary.add_candidates(candidates, doc.title)
        glossary.save(path)
        print(f"Added {added} new term(s) with empty definitions to {path}")
    return EXIT_OK


def cmd_batch(args: argparse.Namespace) -> int:
    from .batch import run_batch

    try:
        base = Glossary.load(args.glossary, must_exist=True) if args.glossary else None
        result = run_batch(args.folder, args.output, recursive=args.recursive, epub=args.epub,
                           settings=ReadingSettings(theme=args.theme, font=args.font), glossary=base,
                           section_size=args.section_size, language=args.language, max_terms=args.max_terms)
    except (ParseError, GlossaryError, SettingsError, ValueError, ExportError) as exc:
        raise CliError(str(exc)) from None
    for item in result.items:
        print(f"  {item.folder}/  {item.words} words, {item.language.upper()}, {item.difficulty}")
    for path, message in result.failures:
        print(f"  skipped {path.name}: {message}", file=sys.stderr)
    print(f"{len(result.items)} lesson(s) written to {result.output}; open {result.output / 'index.html'}")
    return EXIT_OK if result.items else EXIT_ERROR


def cmd_serve(args: argparse.Namespace) -> int:
    from .webapp import serve

    try:
        return serve(args.host, args.port, args.open)
    except OSError as exc:
        raise CliError(f"cannot start the web app on {args.host}:{args.port}: {exc.strerror or exc}") from None


def cmd_info(_args: argparse.Namespace) -> int:
    print(f"AccessForge {__version__}")
    print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    print(f"Input formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}, direct text (--text), standard input (-)")
    print(f"Input size limit: {MAX_FILE_BYTES // 1024 // 1024} MB")
    print("Languages: English (LTR), Arabic (RTL), mixed paragraphs")
    print("Outputs: lesson.html, notes.txt, lesson.json, glossary.json")
    print(f"Reading-time assumption: {WORDS_PER_MINUTE} words per minute")
    print(f"Personal glossary file: {default_store_path()}")
    print("Network access: none (no telemetry, no downloads, no AI models)")
    print("Dependencies: Python standard library only")
    return EXIT_OK


_COMMANDS = {"analyze": cmd_analyze, "process": cmd_process, "glossary": cmd_glossary, "serve": cmd_serve, "batch": cmd_batch, "info": cmd_info}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return an exit status (0 ok, 1 error, 2 usage)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        return _COMMANDS[args.command](args)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return EXIT_OK
    except OSError as exc:
        print(f"error: {exc.strerror or exc}", file=sys.stderr)
        return EXIT_ERROR
