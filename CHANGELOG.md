# Changelog

## 0.4.0

Added
* **Static site** (`python3 tools/build_static.py`): the whole web app with a JavaScript engine, no server needed, installable and offline (service worker). Deploys to GitHub Pages with `.github/workflows/pages.yml`.
* **Review tab**: flashcards from the student's own glossary (term to definition or the reverse) with Leitner-style spacing, stored in the browser.
* **Arabic tools**: show/hide diacritics (tashkeel); glossary terms also match with the proclitics و ف ب ك ل ال (for example "والتبخر", "للتبخر").
* **Reading aids**: one sentence per line, cream and pale-blue themes, large-print mode for printing.
* **Word input** (`.docx`, standard library only) in the CLI, server and static site.
* **EPUB 3 export** (`process --epub`, web app, batch).
* **Teacher mode**: `accessforge batch FOLDER -o OUT` writes one pack per lesson plus an accessible `index.html`.
* Automated accessibility checks (labels, headings, ids, theme contrast, keyboard reach) and JavaScript/Python parity tests.

Changed
* `.docx` is now a supported input type (it was rejected before).

## 0.3.0 and 0.2.0

Web app (`accessforge serve`), read aloud and reading ruler.

## 0.1.0

Command-line toolkit, standalone accessible lesson page, glossary.
