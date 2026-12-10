# Demo walkthrough

This walkthrough uses the sample lessons in `examples/`. All output below was
produced by running exactly these commands from the repository root (Python
3.13, Linux); nothing is edited except removing blank trailing lines.
No network access is needed at any step.

## 1. Import a lesson

AccessForge reads `.txt` and `.md` files (UTF-8, UTF-8 with BOM, UTF-16 with BOM),
direct text (`--text`) and standard input (`-`). Importing happens as part of every
command; a bad file gives a clear message instead of a traceback:

```console
$ python -m accessforge analyze examples/missing.md
error: file not found: examples/missing.md
```

## 2. Analyze its structure

```console
$ python -m accessforge analyze examples/sample_english.md
AccessForge analysis: How Plants Make Food: An Introduction to Photosynthesis
Source: examples/sample_english.md
Language: English (LTR layout)

Statistics
  Words:        578
  Sentences:    41
  Paragraphs:   9 (+ 6 list items)
  Headings:     8
  Reading time: about 3 min at 200 words/min
  Avg sentence: 13.4 words (1 sentence(s) over 35 words)

Reading difficulty (heuristic): moderate, score 39/100
  average word length 4.6 letters, long words 17%
  Flesch Reading Ease (English, approximate): 65
  Note: Heuristic estimate from sentence length and word length. It does not measure understanding, topic difficulty or any individual's reading ability.

Outline
  - Why plants need light (87 words)
  - What a plant needs (68 words)
  - Where it happens (0 words)
    - Inside the leaf (55 words)
    - Stomata and gas exchange (51 words)
  - The process step by step (181 words)
  - Common questions (60 words)
  - Key points to remember (47 words)

Long paragraphs (over 120 words): 1
  #7: 171 words, 6 sentences - "Photosynthesis can be described in two stages. In the first stage, li…"

Repeated terms (3+ occurrences)
  light (12), plant (9), oxygen (8), energy (7), plants (7), water (7), green (6), leaves (6), photosynthesis (6), carbon (5)

Candidate terms to look up (heuristic; no definitions are generated)
  - photosynthesis x6: emphasised in the source, long word
  - glucose x5: emphasised in the source
  - chlorophyll x3: emphasised in the source, long word
  - chloroplasts x3: emphasised in the source, long word
  - stomata x2: emphasised in the source
  - ATP x2: acronym
  - artificial x1: long word
  - chloroplast x1: long word
  - experiments x1: long word
  - respiration x1: long word
  - scientists x1: long word
  - structures x1: long word
  - temperature x1: long word
  - windowsill x1: long word
```

Things to notice:

* the long paragraph under "The process step by step" is flagged (171 words, threshold 120);
* "Where it happens" has 0 words of its own because its text sits under the sub-headings;
* candidate terms are *suggestions* (bold terms, acronyms, long words), and no
  definitions are produced;
* the difficulty line is explicitly labelled a heuristic.

## 3. Generate accessible HTML (and the rest of the study pack)

```console
$ python -m accessforge process examples/sample_english.md --output output/english --glossary examples/sample_glossary.json --section-size 150
Study pack for "How Plants Make Food: An Introduction to Photosynthesis" written to output/english
  lesson.html
  notes.txt
  lesson.json
  glossary.json
578 words in 9 section(s); EN (LTR); difficulty (heuristic): moderate
Open output/english/lesson.html in any web browser (no internet needed).

$ python -m accessforge process examples/sample_arabic.md --output output/arabic --glossary examples/sample_glossary.json
Study pack for "دورة الماء في الطبيعة" written to output/arabic
  lesson.html
  notes.txt
  lesson.json
  glossary.json
316 words in 9 section(s); AR (RTL); difficulty (heuristic): moderate
Open output/arabic/lesson.html in any web browser (no internet needed).

$ ls output/english
glossary.json
lesson.html
lesson.json
notes.txt
```

`--glossary examples/sample_glossary.json` supplies the *student's* definitions.
Terms in the lesson that have no definition are listed in `glossary.json` with an
empty `"definition"` for the student to fill in.

## 4. View the lesson with accessibility controls

Open the file in any browser (no server needed):

```console
$ xdg-open output/english/lesson.html     # or double-click it
```

Then try, using only the keyboard:

1. Press **Tab**: the first stop is the "Skip to lesson" link; **Enter** jumps to the lesson.
2. **Tab** to **Reading settings** and press **Enter** to open the panel.
3. On the font-size slider press **→**: the text grows one pixel at a time. Try the line-spacing slider too.
4. Change **Theme** to *High contrast* or *Dark*; change **Font** to *Dyslexia-friendly*
   (uses OpenDyslexic, Atkinson Hyperlegible, Lexend or Comic Sans if installed; wider word
   spacing is applied either way, and the panel says which font is in use).
5. Tick **Focus mode** to hide the contents list and term boxes.
6. Press **Escape** to close the panel; scroll and watch the progress bar and the highlighted
   entry in **Contents**.
7. Open `output/arabic/lesson.html`: the page is right-to-left with an Arabic interface.

Screenshots generated from these exact pages:

| English, default | English, high contrast + dyslexia option + larger text |
| --- | --- |
| ![English default](images/english-default.png) | ![High contrast](images/english-high-contrast-settings.png) |

| Arabic (RTL), dark theme | English on a 390 px wide phone |
| --- | --- |
| ![Arabic RTL](images/arabic-rtl-dark.png) | ![Mobile](images/english-mobile.png) |

## 5. Export a study pack and manage the glossary

`process` already wrote the study pack:

```text
output/english/
├── lesson.html      standalone accessible page (CSS and JS inline, works offline)
├── notes.txt        clean plain-text study notes
├── lesson.json      structured lesson metadata
└── glossary.json    terms (your definitions + undefined candidates)
```

Manage your personal glossary and export it:

```console
$ python -m accessforge glossary add --term "stomata" --definition "Tiny pores on leaves." --lesson "Plants"
Added: stomata: Tiny pores on leaves.  [lessons: Plants]
$ python -m accessforge glossary export --output output/my_glossary.json
Exported 1 term(s) to output/my_glossary.json
```
