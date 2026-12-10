# Accessibility audit (automated)

Run against version 0.4.0 in headless Chromium. All checks are part of the test suite
(`tests/test_v4_browser.py`, `tests/test_accessibility.py`, `tests/test_browser.py`) and run on every build.

**This is not a WCAG conformance claim.** axe-core could not be used in the build environment (no network), so
the checks below are our own, narrower rules. They do not replace a screen-reader pass or testing with disabled students.

## What is checked

| Check | Where |
| --- | --- |
| Every input, select, textarea has an accessible name | web app (all 5 tabs, English and Arabic, server and static), lesson page (English, Arabic) |
| No empty buttons or links; iframes have titles; images have `alt` | same |
| No duplicate ids; exactly one `h1`; no skipped heading levels; tabs point to existing panels | same |
| `lang`, `dir` and `title` present | same |
| Contrast of text, muted text, links, highlighted terms (WCAG ratios) for all six lesson themes | `ThemeContrastTests`: text on background at least 7:1 (AAA), other text at least 4.5:1, borders and focus ring at least 3:1 |
| Every visible reading-settings control is keyboard-reachable; reduced-motion respected | lesson page |
| The audit itself detects deliberately broken markup | `AuditSelfTest` |
| Tab keyboard model (arrow keys, Home, End), RTL-aware | web app |
| Diacritics, sentence-per-line and ruler toggles are reversible and do not change the wording | lesson page |

## What is not covered

* Screen readers (NVDA, VoiceOver, TalkBack): not tested.
* Tests with students, teachers or people with dyslexia, low vision or motor impairments: not done.
* Browsers other than Chromium, and real devices (only emulated phone widths).
* Contrast of the web-app shell (not the lesson page) is chosen by hand; its dark mode is not covered by an automated ratio test.
* Quality of Arabic speech depends on the voices installed on the device; not evaluated.

## How to extend it

Add axe-core by vendoring `axe.min.js` into the test environment and calling `axe.run()` in `tests/test_v4_browser.py`
on the same pages; keep the self-test so a silent failure of the audit is noticed.
