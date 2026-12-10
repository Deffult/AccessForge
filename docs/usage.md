# Usage guide

## Web app

```bash
python3 -m accessforge serve --open
```

1. Paste text, drop a `.txt`/`.md` file or pick an example.
2. The **Preview** tab shows the study page as you type; change theme, font, size and spacing above it.
3. **Insights** shows statistics, a difficulty estimate (heuristic), long paragraphs, outline and
   candidate terms; press *Add to glossary* and write your own definition.
4. **Glossary** is stored in your browser; import/export JSON compatible with the command line.
5. **Export** downloads the ZIP study pack, the page, the notes, or opens the page for printing/PDF.

Inside the lesson page: *Read aloud* (local voices), *Reading ruler* (Reading settings panel) and the
existing size, spacing, theme and focus controls. Use `--host` only if you understand that others on
the network could then use the app.

## Teacher mode, Word files and EPUB

```bash
python3 -m accessforge batch lessons/ -o class-pack --epub     # one pack per lesson + class-pack/index.html
python3 -m accessforge process lesson.docx -o out --epub       # Word input, EPUB output
```

Lessons that cannot be read are listed on the index page and the command still finishes the others.
`-r` also looks in sub-folders; folder names are made unique automatically.

## Everyday workflow

1. **Look at the lesson** (nothing is written):

   ```bash
   python3 -m accessforge analyze lesson.md
   python3 -m accessforge analyze lesson.md --json > report.json
   ```

2. **Build the study pack:**

   ```bash
   python3 -m accessforge process lesson.md --output output/lesson1
   ```

   Useful options: `--section-size 200` for shorter sections, `--theme high-contrast`,
   `--font-size 24`, `--line-spacing 2`, `--font dyslexia`, `--language ar`.

3. **Open `output/lesson1/lesson.html`** in a browser. Readers can change every setting in
   the page itself; the command-line values are only the starting point.

4. **Add your own definitions**, then rebuild so they appear next to the terms:

   ```bash
   python3 -m accessforge glossary candidates lesson.md          # suggestions only
   python3 -m accessforge glossary add --term "chlorophyll" --definition "my own words" --lesson "Plants"
   python3 -m accessforge glossary export --output my_glossary.json
   python3 -m accessforge process lesson.md -o output/lesson1 --glossary my_glossary.json
   ```

   You can also edit `output/lesson1/glossary.json` directly: undefined terms have
   `"definition": ""`. Fill them in and pass the file back with `--glossary`.

## Input

* Files ending in `.txt`, `.md` or `.markdown`, up to 5 MB.
* Direct text: `--text "# Title\n\n## Part\n\nSome words."` (use `$'...'` in bash for newlines).
* Standard input: `cat lesson.md | python3 -m accessforge analyze -`
* Text is read as UTF-8 (BOM allowed) or UTF-16 with BOM. Invalid UTF-8 produces a warning
  and `U+FFFD` replacement characters; mostly invalid input is refused with a hint. For
  other encodings use `--encoding`, for example `--encoding cp1256` for Windows Arabic.
* Markdown headings (`#`, or underlined with `===`/`---`) give the structure. In plain
  `.txt` files AccessForge also recognises "Chapter 1"/"الدرس 1", `1.2 Title`, ALL-CAPS lines
  and short unpunctuated lines before body text; these are marked **inferred** in warnings
  and the outline. If the guess is wrong, add `#` headings or use `--format markdown`.

## Reading the generated page

| Control | What it does |
| --- | --- |
| Font size (slider, A−, A+) | 14 to 32 px |
| Line spacing | 1.2 to 2.4 |
| Letter spacing | 0 to 0.2 em; never applied to Arabic text |
| Theme | automatic (follows the system), light, dark, high contrast |
| Font | default, dyslexia-friendly (uses an installed font and wider spacing; the panel says which), serif |
| Focus mode | hides the contents list, term boxes and summary line |
| Highlight glossary terms | toggles the highlight of defined terms |
| Reset to defaults | back to the values chosen when the page was generated |

Keyboard: **Tab** / **Shift+Tab** move between controls and links, **Enter** follows a link,
**Space** toggles checkboxes, arrow keys move sliders, **Escape** closes the settings
panel. The first Tab stop is a "Skip to lesson" link. Choosing a section from *Contents*
moves keyboard focus to that section's heading. Settings are remembered in the browser.

## Glossary commands

| Command | Example |
| --- | --- |
| add | `glossary add --term Cell --definition "..." --lesson Biology` (prompts if `--term` is omitted) |
| edit | `glossary edit cell --definition "..." --rename Cells` |
| delete | `glossary delete cell` |
| list | `glossary list`, `glossary list --lesson Biology`, `glossary list --undefined` |
| search | `glossary search green` (terms, definitions and notes) |
| export | `glossary export --output g.json` (stdout if no path) |
| import | `glossary import g.json [--overwrite]` (existing definitions are kept unless `--overwrite`; empty incoming definitions never erase yours) |
| candidates | `glossary candidates lesson.md [--add]` |

All glossary commands accept `--store FILE`. Terms match ignoring case, Arabic diacritics
and alef/yeh variants. File format:

```json
{ "format": "accessforge-glossary", "version": 1,
  "entries": [ { "term": "...", "definition": "...", "lessons": ["..."], "notes": "...", "source": "manual" } ] }
```

## Output files

| File | Contents |
| --- | --- |
| `lesson.html` | standalone page (works offline, no external files) |
| `notes.txt` | clean text: title, contents, sections, glossary |
| `lesson.json` | title, language, statistics, complexity (with method), outline, sections, long paragraphs, candidate terms, warnings |
| `glossary.json` | your entries that occur in the lesson plus candidates with empty definitions |

Existing files with these names in the output folder are replaced; other files are left alone.

## Troubleshooting

| Message | Meaning / fix |
| --- | --- |
| `error: unsupported file type '.pdf' ...` | convert to `.txt` or `.md` first |
| `error: ... is empty` / `no readable text` | the file has no text |
| `error: ... not valid UTF-8 text ... --encoding` | pass the right `--encoding` |
| `warning: N heading(s) were inferred ...` | check headings in a plain-text file |
| `error: ... output path ... not a directory` | choose another `--output` |
| Settings are not remembered | the browser blocks `localStorage` (private mode); everything else works |
