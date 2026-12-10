# AccessForge: project description

**One line:** an offline toolkit that turns plain lessons, in English or Arabic, into
structured study packs with an accessible, adjustable reading page.

**Who it helps:** students who struggle with long, dense documents (for example readers with
dyslexia or low vision, second-language readers, Arabic-speaking students who need correct
right-to-left layout) and students without reliable internet.

**What it does:** imports `.txt`/`.md`/pasted text, finds structure, splits long sections at
sentence and paragraph boundaries without changing wording, estimates difficulty with a
published formula, suggests unfamiliar terms by visible rules, and exports a standalone HTML
page (font size, line spacing, letter spacing, themes including high contrast, dyslexia-oriented
font option, focus mode, skip link, section navigation, progress indicator), plain-text notes,
JSON metadata and a glossary. Definitions come only from the student.

**How it is built:** Python 3.10+ standard library only, deterministic rules, no network, no
AI models, no telemetry; a locked-down Content-Security-Policy on the output page; 200+
automated tests including a headless-browser check that the controls really work.

**Why offline matters:** reading tools that need accounts, uploads or a connection exclude
the students who need them most, and lesson text should not have to leave a student's device.

**What it is not:** it does not understand, simplify or summarise content; it has no clinical
validation, no learning-outcome evidence, no WCAG certification and no screen-reader user
testing yet.

**Next steps:** user testing with students and teachers; screen-reader and WCAG review;
a bundled openly licensed readable font; Arabic morphology-aware term matching; DOCX/PDF
input; nested lists; optional text-to-speech hooks using local engines.
