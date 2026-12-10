# Architecture

## Data flow

```text
file / --text / stdin
        |  parser.read_source + decode_bytes   (validate, detect encoding, strip control chars)
        v
   Document  (title, blocks: heading | paragraph | list | code)      parser.parse_text
        |
        +--> analyzer.analyze_document  -> AnalysisReport (stats, outline, long paragraphs,
        |                                   complexity, repeated terms, candidate terms)
        +--> chunker.chunk_document     -> Sections (+ heading depth/path, parts) -> TOC
        v
     Lesson  (lesson.build_lesson)    page language + direction chosen here
        |
        v
  exporter.export_study_pack  --> lesson.html  notes.txt  lesson.json  glossary.json
        ^
        +-- glossary.Glossary (student definitions) + accessibility.ReadingSettings
```

## Modules

| Module | Responsibility | Notes |
| --- | --- | --- |
| `parser` | Decode and parse input into `Block`s | Keeps original wording; joins hard-wrapped lines; infers plain-text headings and flags them; `heading_depths` makes heading levels contiguous |
| `language` | Script/direction detection, sentence splitting, term normalisation | Unicode ranges only; Arabic marks are part of "words" so diacritics are never split |
| `analyzer` | Statistics and the complexity score | Formula documented on `Complexity`; no randomness, no clock |
| `chunker` | Sections of at most N words | Order: heading boundary, block boundary, sentence boundary. Never splits a sentence, code block or list item |
| `glossary` | Store, validation, merge, candidates | Keys are normalised (case, Arabic marks, alef/yeh variants). Candidates have empty definitions |
| `accessibility` | Settings validation, UI strings (en/ar), controls markup, config JSON | JS strings travel in a JSON block, escaped for `<script>` |
| `exporter` | HTML/text/JSON generation and file writing | HTML escaped by default; inline Markdown is a small whitelist; atomic writes |
| `cli` | Commands and argument validation | Errors are caught at one place and printed as `error: ...` |
| `templates/*` | Page markup, CSS, JS | Inlined into one file at export time |

## Design decisions

* **Standard library only.** Installation is `git clone` and run. Nothing to download,
  nothing that can break offline.
* **Deterministic output.** No timestamps in JSON, sorted glossary, stable ids (`s1`, `s2`
  ...), so exports can be diffed and tested exactly.
* **Self-contained, locked-down page.** CSS and JS are inline, there are no external
  assets, and a Content-Security-Policy (`default-src 'none'`, inline style/script only)
  makes the "no network" claim enforceable by the browser. Without JavaScript the lesson
  is still fully readable; only the settings panel and progress bar need scripting.
* **Native controls.** Range, select, checkbox and button elements give keyboard and
  screen-reader behaviour for free. Changes are announced through a polite live region.
* **Direction per block.** The page has a dominant direction; each paragraph, list and
  heading gets its own `dir` (and `lang` if different) so mixed documents do not get
  jumbled punctuation. Inline Latin runs inside Arabic text are handled by the browser's
  bidirectional algorithm.
* **Arabic-aware typography.** Letter-spacing is forced to zero for Arabic (`:lang(ar)`),
  because spacing separates joined letters. Word spacing and line height still apply.
* **Honest heuristics.** Everything inferred (headings, difficulty, terms) is labelled as
  such in the CLI, JSON (`inferred`, `method`, `notice`) and HTML footer.
* **Never invent definitions.** The only way a definition appears is through the student's
  glossary or an imported file. Candidate terms are stored with `""`.

## Extending

* New input format: add a reader that produces a `Document` (see `parse_text`).
* New language: extend `language.py` (ranges, stop-words), add a `UI_STRINGS` entry (the
  tests check that every language has the same keys and placeholders).
* New theme: add CSS variables under `:root[data-theme="..."]` and the name to `THEMES`.

## Web app

`webapp.py` wraps the same pipeline in `http.server`: `POST /api/process` (analysis, notes and a
preview URL), `/api/analyze`, `/api/pack` (ZIP) and `GET /preview/<token>`. Generated pages are held
in a small in-memory store (12 entries), never on disk, and framed with `sandbox="allow-scripts"`.
The app page has no inline script or style so a strict CSP works. Origin and Host checks defend
against cross-site and DNS-rebinding requests. Uploads are decoded as UTF-8, with a Windows-1256
fallback for older Arabic files. Read aloud and the reading ruler are implemented in `lesson.js`
so they also work in exported files.

## Static site (0.4.0)

`tools/build_static.py` copies the web app and `static_src/engine.js` into `site/`. `assets.js` carries the
Python-owned assets (interface strings, lesson template, CSS, JS, pre-rendered controls) so there is one source of
truth. The engine ports parser, chunker, analyzer, glossary matching, renderers, ZIP (stored entries) and EPUB.
`tests/test_static_parity.py` runs both implementations on the same inputs and compares output; a failing diff means
the port drifted and the Python behaviour is the one to match.

## Other 0.4.0 modules

`docx_reader.py` (ZIP + XML, size limits, DTD/entity refusal), `epub.py` (deterministic EPUB 3 with NCX fallback and
RTL page progression), `batch.py` (folder to packs and `index.html`). Arabic prefix matching lives in `language.py`
(`ARABIC_PREFIX_PATTERN`, `term_regex`, `prefix_variants`) and is shared by the glossary and the highlighter.
