# AccessForge

**An offline-first accessibility toolkit for education.**

AccessForge transforms ordinary lesson text (`.txt`, `.md`, `.docx`, or pasted text) into structured, readable study packs. It helps learners navigate long documents, customize their reading experience, and build vocabulary resources—without requiring an internet connection, an account, telemetry, or an AI model.

Built with **zero third-party runtime dependencies**, it supports English (LTR) and Arabic (RTL) out of the box and runs as a local web app, a CLI tool, or a server-free static PWA.

---

### Visual Overview

![Web app, Arabic interface](docs/images/webapp-arabic.png)

| Insights & Readability Analysis | Mobile Responsive View |
| :---: | :---: |
| ![Insights](docs/images/webapp-insights.png) | ![Mobile](docs/images/webapp-mobile.png) |

| Generated Lesson Page | Static PWA (Cream Theme) | Spaced-Repetition Review |
| :---: | :---: | :---: |
| ![Generated lesson](docs/images/english-default.png) | ![Static site](docs/images/v4-static-arabic.png) | ![Review cards](docs/images/v4-review.png) |

---

## Problem Statement

Students frequently encounter learning material as long, dense, and poorly structured documents. This creates significant barriers for:
- **Learners with dyslexia or reading difficulties** who need specialized typography, spacing, and visual guides.
- **People with low vision** who require scalable text, high-contrast palettes, and uncluttered layouts.
- **Students with attention difficulties** who benefit from chunked content and distraction-free focus modes.
- **Arabic-speaking learners** using tools built primarily for English that break right-to-left (RTL) layouts, mixed-direction paragraphs, or connected Arabic script.
- **Learners in low-connectivity environments** who cannot rely on cloud-based reading platforms.

AccessForge addresses the **presentation and navigation** side of this challenge. It divides lessons into manageable sections, generates structured navigation, offers granular reading controls, and supports active vocabulary recall—while strictly preserving the author's original wording.

---

## Key Capabilities

| Area | Capabilities |
| :--- | :--- |
| **Web Application** | Local web interface (`accessforge serve`) with live preview, readability analysis, personal glossary management, and instant ZIP/HTML/EPUB export. |
| **Static PWA Site** | Server-free version (`tools/build_static.py`) powered by a parity-tested JavaScript engine (`static_src/engine.js`) with offline Service Worker support. |
| **Input Formats** | `.txt`, `.md`, `.markdown`, `.docx`, pasted text, and standard input (`stdin`) with automatic UTF-8/UTF-16 encoding detection. |
| **Smart Chunking** | Splits long sections into configurable sizes (50–5,000 words) strictly at paragraph or sentence boundaries without altering a single word. |
| **Reading Analysis** | Word, sentence, and paragraph counts; reading-time estimates; long-paragraph flags; repeated term extraction; and a transparent heuristic difficulty score. |
| **Arabic First-Class Support** | Full RTL interface, per-paragraph direction for mixed-language text, diacritic (*tashkeel*) toggle, and prefix-aware term matching (e.g., *والتبخر*, *بالتبخر*, *للتبخر*). |
| **Vocabulary & Review** | Personal glossary with heuristic candidate-term suggestions, JSON import/export, and browser-based Leitner-box flashcards. |
| **Reading Aids** | Device-voice read-aloud with word/paragraph highlighting, keyboard-controlled reading ruler, one-sentence-per-line mode, and large-print presets. |
| **Teacher Batch Mode** | Processes entire folders of lessons (`accessforge batch`) into individual study packs with a unified index page. |
| **Export Formats** | Self-contained HTML5 page, UTF-8 plain-text notes, JSON metadata, ZIP archives, and EPUB 3 e-books. |

---

## Reading & Accessibility Features

- **Dual Language Interfaces:** Seamless switching between English (LTR) and Arabic (RTL) UIs.
- **Mixed-Content Directionality:** Automatic per-paragraph `dir` detection for documents containing both Arabic and English.
- **Five Calibrated Themes:** Light, Dark, High-Contrast, Cream, and Pale-Blue palettes.
- **Typography Controls:** Adjustable font size (14–32 px), line height (1.2–2.4), and letter spacing (automatically disabled on Arabic text to preserve connected letterforms).
- **Dyslexia-Oriented Fonts:** Supports OpenDyslexic, Atkinson Hyperlegible, and Lexend when installed locally, with a wide-spaced fallback.
- **Keyboard & Assistive Navigation:** Semantic landmarks, skip links, visible focus rings, `Alt+Up/Down` reading ruler control, and `prefers-reduced-motion` support.

---

## Quick Start

### Requirements
- **Python 3.10+** (Developed on Linux; cross-platform standard library only).
- **Zero third-party runtime dependencies.**

### Run Directly from Source

```bash
git clone https://github.com/Deffult/AccessForge.git
cd accessforge

# Launch the local web app in your browser
python3 -m accessforge serve --open
```

By default, the web app runs locally at `http://127.0.0.1:8765`.

### CLI Usage Examples

```bash
# Analyze a document's structure, reading time, and candidate terms
python3 -m accessforge analyze examples/sample_english.md

# Generate a complete offline study pack (HTML, TXT, JSON, EPUB)
python3 -m accessforge process examples/sample_arabic.md --output output/arabic --epub

# Batch-process an entire folder of lessons for a classroom
python3 -m accessforge batch lessons_folder/ --output class_pack/ --epub
```

See [docs/demo.md](docs/demo.md) for a complete walkthrough with sample outputs.

---

## CLI Reference

```text
accessforge [--version] [-v] <command> [options]
```

| Command | Description |
| :--- | :--- |
| `analyze SOURCE` | Print readability statistics, inferred outline, long paragraphs, and candidate terms. |
| `process SOURCE` | Generate a standalone study pack (`-o/--output DIR` required). |
| `batch FOLDER` | Process all lessons in a directory and generate a master `index.html`. |
| `serve` | Start the local HTTP server and web interface (`--host`, `--port`, `--open`). |
| `glossary <action>` | Manage personal vocabulary (`add`, `edit`, `delete`, `list`, `search`, `export`, `import`, `candidates`). |
| `info` | Display version, supported formats, and local privacy guarantees. |

*Note: `SOURCE` accepts a file path, `-` for standard input, or inline text via `--text "..."`.*

### Common Options

| Option | Commands | Description |
| :--- | :--- | :--- |
| `--language {auto,en,ar}` | `analyze`, `process` | Force English/LTR or Arabic/RTL layout (default: auto-detect). |
| `--section-size WORDS` | `analyze`, `process` | Target maximum words per chunk, from `50` to `5000` (default: `300`). |
| `--long-paragraph WORDS` | `analyze`, `process` | Flag paragraphs exceeding this word threshold (default: `120`). |
| `--max-terms N` | `analyze`, `process` | Maximum number of candidate vocabulary terms to extract (default: `30`). |
| `--encoding NAME` | `analyze`, `process` | Force input text encoding (e.g., `cp1256`). |
| `--format {auto,text,markdown}` | `analyze`, `process` | Override format detection from file extension. |
| `--title TEXT` | `analyze`, `process` | Override the detected lesson title. |
| `--json` | `analyze` | Output analysis report as machine-readable JSON. |
| `-o, --output DIR` | `process`, `batch` | Destination directory for generated study packs. |
| `--theme THEME` | `process` | Initial theme (`auto`, `light`, `dark`, `high-contrast`). |
| `--font-size PX` | `process` | Initial font size, `14` to `32` (default: `18`). |
| `--line-spacing X` | `process` | Initial line height, `1.2` to `2.4` (default: `1.7`). |
| `--letter-spacing EM` | `process` | Initial letter spacing, `0` to `0.2` (ignored for Arabic). |
| `--font FONT` | `process` | Initial font family (`default`, `dyslexia`, `serif`). |
| `--epub` | `process`, `batch` | Include an `EPUB 3` e-book in the study pack. |
| `--glossary FILE` | `process` | Embed definitions from a custom JSON glossary file. |
| `--store FILE` | `glossary` | Custom path for the persistent personal glossary JSON store. |

**Exit Codes:** `0` (Success), `1` (Runtime/processing error), `2` (Invalid CLI arguments). Full documentation in [docs/usage.md](docs/usage.md).

---

## Architecture & Pipeline

```text
Input (.txt / .md / .docx / stdin)
│
▼
Parser & Decoder (parser.py, docx_reader.py)
│
▼
Language & Structure Analyzer (language.py, analyzer.py)
│
▼
Boundary-Safe Chunker (chunker.py)
│
▼
Study-Pack Exporter (exporter.py, epub.py, accessibility.py)
└── output/
├── lesson.html     (Self-contained accessible reader)
├── notes.txt       (Clean plain-text study notes)
├── lesson.json     (Structured outline & metrics)
├── glossary.json   (Matched vocabulary & candidates)
└── lesson.epub     (Optional EPUB 3 e-book)
```

### Repository Structure

```text
accessforge/
├── cli.py              # CLI entry point and argument validation
├── parser.py           # File decoding, Markdown/TXT block parsing, heading inference
├── language.py         # Arabic/English detection, RTL direction, sentence segmentation
├── analyzer.py         # Readability statistics, difficulty heuristics, term extraction
├── chunker.py          # Section splitting and table-of-contents generation
├── docx_reader.py      # Dependency-free .docx XML parser
├── epub.py             # Dependency-free EPUB 3 packager
├── batch.py            # Multi-lesson folder processor
├── webapp.py           # Local HTTP server and REST API
├── glossary.py         # Glossary persistence and candidate heuristics
├── lesson.py           # Core orchestration pipeline
├── accessibility.py    # UI localization strings and reading control markup
├── exporter.py         # HTML5, TXT, JSON, and ZIP generators
├── fsutil.py           # Atomic file write utilities
└── templates/          # Inlined HTML/CSS/JS templates

static_src/             # Standalone JavaScript engine & browser .docx reader
tools/build_static.py   # Static site & Service Worker bundler
tests/                  # 16 unit, CLI, parity, and browser test suites
```

See [docs/architecture.md](docs/architecture.md) for detailed design decisions.

---

## Static Site & Python-JS Parity

Build the server-free static web app:

```bash
python3 tools/build_static.py site
```

The `site/` directory contains a complete standalone web application powered by `static_src/engine.js`. Rather than wrapping the backend, it is a full deterministic port verified by `tests/test_static_parity.py`, which runs both engines against English, Arabic, plain-text, and Markdown edge cases to ensure identical HTML, notes, outlines, and analysis figures. A GitHub Pages deployment workflow is included in `.github/workflows/pages.yml`.

---

## Privacy & Security

- **100% Local Execution:** No cloud APIs, external CDNs, analytics, or telemetry.
- **Strict Content Security Policy:** The local server enforces `default-src 'none'` with local-only scripts/styles, binds exclusively to `127.0.0.1`, validates `Origin`/`Host` headers, and caps payload sizes.
- **Client-Side Storage:** Personal glossaries, reading preferences, and Leitner review states remain strictly inside the user's browser `localStorage` or local filesystem.

---

## Testing & Quality Assurance

Run the full standard-library test suite:

```bash
python3 -m unittest discover -s tests -v
```

### Test Coverage & Latest Run
- **Latest Suite Execution:** **258 tests run — 254 passed, 0 failed**, 4 skipped (Playwright browser tests automatically skip when a headless browser binary is absent).
- **Verified Areas:**
- Exact text preservation during chunking (zero wording alterations).
- Arabic RTL rendering, mixed-language paragraph direction, and prefix matching.
- Python ↔ JavaScript static engine output parity.
- `.docx` parsing, `EPUB 3` packaging, and atomic file operations.
- HTTP server security headers, origin validation, and payload limits.

---

## Limitations & Scope

- **Deterministic Heuristics, Not AI:** Difficulty scores, reading times, and candidate terms rely on transparent surface statistics rather than semantic comprehension.
- **Arabic Morphology:** Supports common attached prefixes (*و، ب، ل، ال*) for term matching and word-length rules, but does not perform full morphological stemming or automatic diacritization (*tashkeel*).
- **Input Constraints:** PDF files are not supported (to avoid heavy external dependencies or OCR inaccuracies). Nested Markdown lists and raw inline HTML are flattened or escaped safely.
- **Accessibility Validation:** Automated checks verify contrast ratios, semantic landmarks, labels, and keyboard navigation (see [docs/accessibility-audit.md](docs/accessibility-audit.md)), though formal clinical validation and screen-reader user testing remain future milestones (see [docs/user-testing.md](docs/user-testing.md)).

---

## License

Released under the [MIT License](LICENSE).
