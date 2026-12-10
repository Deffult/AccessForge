"""Script detection, text direction and light-weight tokenisation.

Everything here is a heuristic based on Unicode character ranges. Non-Arabic
text is treated as English / left-to-right; other right-to-left scripts such
as Hebrew are not specially supported.
"""

from __future__ import annotations

import re
import unicodedata

_ARABIC_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)

#: Arabic combining marks (harakat etc.) and the tatweel elongation character.
_MARKS = "ؐ-ًؚ-ٰٟۖ-ۭ"
TATWEEL = "ـ"
_MARKS_RE = re.compile(f"[{_MARKS}{TATWEEL}]")

_LETTER = rf"(?:[^\W_]|[{_MARKS}{TATWEEL}])"

#: A "word": letters/digits (any script) including Arabic marks, optionally
#: joined by an apostrophe or hyphen.
WORD_RE = re.compile(rf"{_LETTER}+(?:['’\-]{_LETTER}+)*")

_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?؟۔…]+[\"'”’)\]»]*(\s+)")

_ABBREVIATIONS = frozenset(
    {
        "e.g", "i.e", "dr", "mr", "mrs", "ms", "prof", "vs", "fig",
        "approx", "cf", "inc", "ltd", "sr", "jr",
    }
)

_ARABIC_PREFIX_RE = re.compile("^(?:وال|بال|لل|ال)")


#: Optional Arabic proclitics before a word: و/ف + ب/ك/ل + ال (for example "والتبخر", "بالماء", "للطلاب").
ARABIC_PREFIX_PATTERN = r"(?:[وف]?(?:لل|[بكل]?(?:ال)?))"


def has_arabic(text: str) -> bool:
    """Return True if ``text`` contains at least one Arabic letter."""
    return any(c.isalpha() and _in_arabic_block(ord(c)) for c in text)


def term_regex(escaped_term: str, raw_term: str) -> str:
    """Regex for a glossary term; Arabic terms also match with common prefixes attached."""
    if not has_arabic(raw_term):
        return escaped_term
    plain = ARABIC_PREFIX_PATTERN + escaped_term
    if escaped_term.startswith("ال") and len(escaped_term) > 2:
        # "لل" is the contraction of ل + ال: "للتبخر" is a form of "التبخر"
        return f"(?:{plain}|[وف]?لل{escaped_term[2:]})"
    return plain


def prefix_variants(word: str, max_prefix: int = 5) -> list[str]:
    """The word followed by the shorter forms with 0 to ``max_prefix`` leading letters removed."""
    variants = [word[i:] for i in range(0, min(max_prefix, max(len(word) - 1, 0)) + 1)]
    return variants + ["ال" + v[2:] for v in variants if v.startswith("لل") and len(v) > 2]


def _in_arabic_block(code_point: int) -> bool:
    return any(lo <= code_point <= hi for lo, hi in _ARABIC_RANGES)


def is_arabic_char(char: str) -> bool:
    """Return True if ``char`` lies in an Arabic Unicode block."""
    return bool(char) and _in_arabic_block(ord(char[0]))


def count_scripts(text: str) -> tuple[int, int]:
    """Count alphabetic characters as ``(arabic, other)``."""
    arabic = other = 0
    for char in text:
        if char.isalpha():
            if _in_arabic_block(ord(char)):
                arabic += 1
            else:
                other += 1
    return arabic, other


def detect_language(text: str) -> str:
    """Classify ``text`` as ``"ar"``, ``"en"``, ``"mixed"`` or ``"unknown"``.

    ``"en"`` means "predominantly non-Arabic letters" and is assumed English.
    Thresholds: >= 70 % Arabic letters is ``"ar"``, <= 30 % is ``"en"``.
    """
    arabic, other = count_scripts(text)
    total = arabic + other
    if total == 0:
        return "unknown"
    ratio = arabic / total
    if ratio >= 0.7:
        return "ar"
    if ratio <= 0.3:
        return "en"
    return "mixed"


def detect_direction(text: str) -> str:
    """Return ``"rtl"`` if Arabic letters outnumber other letters, else ``"ltr"``."""
    arabic, other = count_scripts(text)
    return "rtl" if arabic > other else "ltr"


def dominant_language(text: str) -> str:
    """Return ``"ar"`` or ``"en"`` depending on the majority script."""
    return "ar" if detect_direction(text) == "rtl" else "en"


def strip_marks(text: str) -> str:
    """Remove Arabic diacritics and tatweel."""
    return _MARKS_RE.sub("", text)


def normalize_term(term: str) -> str:
    """Return a canonical key for matching glossary terms.

    NFKC normalisation, Arabic diacritics/tatweel removed, alef/yeh variants
    unified, whitespace collapsed and case folded.
    """
    value = unicodedata.normalize("NFKC", term)
    value = strip_marks(value)
    value = (
        value.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ى", "ي")
    )
    return " ".join(value.split()).casefold()


def words(text: str) -> list[str]:
    """Split ``text`` into words (letters/digits, any script)."""
    return WORD_RE.findall(text)


def count_words(text: str) -> int:
    """Number of words in ``text``."""
    return len(WORD_RE.findall(text))


def arabic_stem(word: str) -> str:
    """Strip Arabic marks and a leading definite-article style prefix."""
    return _ARABIC_PREFIX_RE.sub("", strip_marks(word))


def _is_false_boundary(candidate: str, rest: str) -> bool:
    match = re.search(r"(\S+)$", candidate)
    if not match:
        return False
    token = match.group(1).strip("\"'“”‘’()[]").rstrip(".!?")
    lowered = token.lower()
    if lowered in _ABBREVIATIONS:
        return True
    if len(token) == 1 and token.isalpha() and token.isupper():
        return True  # an initial such as "J."
    return rest[:1].islower()


def split_sentences(text: str) -> list[str]:
    """Split ``text`` into sentences with a rule-based splitter.

    Recognises ``. ! ?``, the Arabic question mark and full stop, and the
    ellipsis. Common abbreviations, initials and sentences followed by a
    lowercase letter are not split. Words are never altered; only the
    whitespace between sentences is dropped.
    """
    text = text.strip()
    if not text:
        return []
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(text):
        end = match.start(1)
        candidate = text[start:end]
        if _is_false_boundary(candidate, text[match.end(1):]):
            continue
        sentences.append(candidate)
        start = match.end(1)
    tail = text[start:]
    if tail.strip():
        sentences.append(tail)
    return sentences
