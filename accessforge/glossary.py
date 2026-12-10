"""Local glossary manager and transparent candidate-term heuristics.

AccessForge never writes definitions. Terms found by heuristics are stored
with an empty definition; only the student (or an imported file) supplies one.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .fsutil import atomic_write_text
from .language import WORD_RE, arabic_stem, is_arabic_char, normalize_term, term_regex
from .parser import CODE, HEADING, Document

logger = logging.getLogger(__name__)

FORMAT_NAME = "accessforge-glossary"
FORMAT_VERSION = 1
MAX_TERM_LENGTH = 200
MAX_DEFINITION_LENGTH = 5000

STOPWORDS_EN = frozenset(
    """a about above after again all also an and any are as at be because been before being between
    both but by can could did do does doing down during each few for from further had has have having
    he her here hers him his how i if in into is it its just may me more most my no nor not now of
    off on once only or other our out over own same she should so some such than that the their them
    then there these they this those through to too under until up very was we were what when where
    which while who whom why will with would you your""".split()
)
STOPWORDS_AR = frozenset(
    """في من على إلى الى عن هذا هذه ذلك تلك التي الذي الذين أن ان إن كان كانت يكون تكون مع أو او و ثم
    قد لا ما هو هي هم كل بين عند حتى بعد قبل أي لكن إذا اذا عندما حيث أيضا أيضًا فقط هناك لذلك
    وهي وهو التى كما بها به له لها منها فيها""".split()
)
STOPWORDS = STOPWORDS_EN | {normalize_term(w) for w in STOPWORDS_AR}

LONG_WORD_LATIN = 10
LONG_WORD_ARABIC = 7
#: Long English words ending like this are usually ordinary vocabulary, so they are skipped.
ORDINARY_SUFFIXES = ("ly", "ing", "ed", "ness")

_BOLD_TERM_RE = re.compile(r"\*\*([^*\n]{2,60}?)\*\*|__([^_\n]{2,60}?)__")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")


class GlossaryError(ValueError):
    """Raised for invalid glossary operations or files."""


@dataclass
class Entry:
    """One glossary entry. An empty ``definition`` means "not defined yet"."""

    term: str
    definition: str = ""
    lessons: list[str] = field(default_factory=list)
    notes: str = ""
    source: str = "manual"

    @property
    def key(self) -> str:
        return normalize_term(self.term)

    @property
    def is_defined(self) -> bool:
        return bool(self.definition.strip())

    def to_dict(self) -> dict[str, object]:
        return {
            "term": self.term,
            "definition": self.definition,
            "lessons": sorted(self.lessons),
            "notes": self.notes,
            "source": self.source,
        }


@dataclass
class Candidate:
    """A term that may be unfamiliar, with the heuristic that selected it."""

    term: str
    count: int
    reasons: list[str]

    def to_dict(self) -> dict[str, object]:
        return {"term": self.term, "count": self.count, "reasons": list(self.reasons)}


# --------------------------------------------------------------------------
# Candidate extraction
# --------------------------------------------------------------------------


def _is_alpha_word(word: str) -> bool:
    return not any(ch.isdigit() for ch in word) and any(ch.isalpha() for ch in word)


def extract_candidates(doc: Document, max_terms: int = 30) -> list[Candidate]:
    """Suggest terms a student may want to define, using visible rules only.

    A term is suggested when it is:

    * **emphasised**: written in bold in Markdown (``**term**``);
    * an **acronym**: 2-6 capital ASCII letters (for example ``ATP``);
    * a **long word**: >= 10 Latin letters (ignoring words ending in -ly,
      -ing, -ed or -ness), or >= 7 Arabic letters after removing a leading
      "al-" style prefix.

    Common stop-words are ignored. The list is a starting point, not a claim
    about what is actually difficult for a particular student.
    """
    if max_terms < 0:
        raise ValueError("max_terms must be >= 0")
    counts: Counter[str] = Counter()
    surfaces: dict[str, Counter[str]] = {}
    reasons: dict[str, list[str]] = {}

    def note(surface: str, reason: str) -> None:
        key = normalize_term(surface)
        if not key or key in STOPWORDS:
            return
        surfaces.setdefault(key, Counter())[surface] += 1
        bucket = reasons.setdefault(key, [])
        if reason not in bucket:
            bucket.append(reason)

    for block in doc.blocks:
        if block.kind in (CODE, HEADING):
            continue
        if block.markup:
            for match in _BOLD_TERM_RE.finditer(block.text):
                surface = " ".join((match.group(1) or match.group(2)).split())
                if len(surface.split()) <= 6:
                    note(surface, "emphasised in the source")
        for match in WORD_RE.finditer(block.plain):
            word = match.group(0)
            if not _is_alpha_word(word):
                continue
            key = normalize_term(word)
            counts[key] += 1
            if "-" in word or "'" in word or "’" in word:
                continue
            if word.isascii():
                if word.isupper() and 2 <= len(word) <= 6:
                    note(word, "acronym")
                elif len(word) >= LONG_WORD_LATIN and not word.lower().endswith(ORDINARY_SUFFIXES):
                    note(word, "long word")
            elif is_arabic_char(word[0]):
                if len(arabic_stem(word)) >= LONG_WORD_ARABIC:
                    note(word, "long word")

    candidates: list[Candidate] = []
    for key, why in reasons.items():
        surface = surfaces[key].most_common(1)[0][0]
        if surface.isascii() and " " not in surface and not surface.isupper():
            surface = surface.lower()
        count = counts.get(key) or surfaces[key].total()
        candidates.append(Candidate(term=surface, count=count, reasons=why))
    candidates.sort(
        key=lambda c: (
            "emphasised in the source" not in c.reasons,
            -c.count,
            normalize_term(c.term),
        )
    )
    return candidates[:max_terms]


# --------------------------------------------------------------------------
# Glossary store
# --------------------------------------------------------------------------


def default_store_path() -> Path:
    """Where the CLI keeps the personal glossary (override with --store).

    ``$ACCESSFORGE_GLOSSARY`` wins, then ``$XDG_DATA_HOME/accessforge`` and
    finally ``~/.local/share/accessforge``.
    """
    override = os.environ.get("ACCESSFORGE_GLOSSARY")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".local" / "share"
    return root / "accessforge" / "glossary.json"


class Glossary:
    """An in-memory glossary keyed by normalised term."""

    def __init__(self, entries: Iterable[Entry] = ()) -> None:
        self._entries: dict[str, Entry] = {}
        for entry in entries:
            self._entries[entry.key] = entry

    # ----- basic access --------------------------------------------------

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, term: object) -> bool:
        return isinstance(term, str) and normalize_term(term) in self._entries

    def entries(self, lesson: str | None = None) -> list[Entry]:
        """Entries sorted by term, optionally only those tied to ``lesson``."""
        items = sorted(self._entries.values(), key=lambda e: e.key)
        if lesson is not None:
            items = [e for e in items if lesson in e.lessons]
        return items

    def get(self, term: str) -> Entry:
        try:
            return self._entries[normalize_term(term)]
        except KeyError:
            raise GlossaryError(f"term not found: {term!r}") from None

    def copy(self) -> "Glossary":
        return Glossary(
            Entry(e.term, e.definition, list(e.lessons), e.notes, e.source)
            for e in self._entries.values()
        )

    # ----- modification --------------------------------------------------

    @staticmethod
    def _check_term(term: str) -> str:
        if not isinstance(term, str) or not term.strip():
            raise GlossaryError("term must not be empty")
        term = " ".join(term.split())
        if len(term) > MAX_TERM_LENGTH:
            raise GlossaryError(f"term is longer than {MAX_TERM_LENGTH} characters")
        return term

    @staticmethod
    def _check_definition(definition: str) -> str:
        if not isinstance(definition, str):
            raise GlossaryError("definition must be text")
        if len(definition) > MAX_DEFINITION_LENGTH:
            raise GlossaryError(f"definition is longer than {MAX_DEFINITION_LENGTH} characters")
        return definition.strip()

    def add(
        self,
        term: str,
        definition: str = "",
        lesson: str | None = None,
        notes: str = "",
        source: str = "manual",
    ) -> Entry:
        """Add a term. The definition may be empty.

        Raises:
            GlossaryError: if the term is empty, too long or already present.
        """
        term = self._check_term(term)
        definition = self._check_definition(definition)
        key = normalize_term(term)
        if key in self._entries:
            raise GlossaryError(f"term already exists: {self._entries[key].term!r} (use edit)")
        entry = Entry(term, definition, [lesson] if lesson else [], notes.strip(), source)
        self._entries[key] = entry
        return entry

    def edit(
        self,
        term: str,
        definition: str | None = None,
        notes: str | None = None,
        new_term: str | None = None,
        lesson: str | None = None,
    ) -> Entry:
        """Change an entry. ``None`` leaves a field as it is."""
        entry = self.get(term)
        if definition is not None:
            entry.definition = self._check_definition(definition)
        if notes is not None:
            entry.notes = notes.strip()
        if lesson and lesson not in entry.lessons:
            entry.lessons.append(lesson)
        if new_term is not None:
            new_term = self._check_term(new_term)
            new_key = normalize_term(new_term)
            if new_key != entry.key and new_key in self._entries:
                raise GlossaryError(f"term already exists: {self._entries[new_key].term!r}")
            del self._entries[entry.key]
            entry.term = new_term
            self._entries[entry.key] = entry
        if entry.is_defined and entry.source == "candidate":
            entry.source = "manual"
        return entry

    def delete(self, term: str) -> Entry:
        """Remove and return an entry."""
        entry = self.get(term)
        del self._entries[entry.key]
        return entry

    def associate(self, term: str, lesson: str) -> None:
        """Record that ``term`` is used in ``lesson``."""
        entry = self.get(term)
        if lesson not in entry.lessons:
            entry.lessons.append(lesson)

    def add_candidates(self, candidates: Iterable[Candidate], lesson: str) -> int:
        """Add undefined entries for new candidate terms; return how many were new."""
        added = 0
        for cand in candidates:
            if cand.term in self:
                self.associate(cand.term, lesson)
            else:
                self.add(cand.term, "", lesson=lesson, source="candidate")
                added += 1
        return added

    # ----- searching -----------------------------------------------------

    def search(self, query: str) -> list[Entry]:
        """Case-insensitive substring search over terms, definitions and notes."""
        needle = normalize_term(query)
        if not needle:
            return []
        return [
            e
            for e in self.entries()
            if needle in e.key
            or needle in normalize_term(e.definition)
            or needle in normalize_term(e.notes)
        ]

    def find_in_text(self, text: str) -> list[Entry]:
        """Entries whose term appears (as a whole word/phrase) in ``text``."""
        found = []
        haystack = text.casefold()
        for entry in self.entries():
            pattern = r"(?<!\w)" + term_regex(re.escape(entry.term.casefold()), entry.term) + r"(?!\w)"
            if re.search(pattern, haystack):
                found.append(entry)
        return found

    # ----- persistence ---------------------------------------------------

    def to_dict(self) -> dict[str, object]:
        return {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "entries": [e.to_dict() for e in self.entries()],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"

    @classmethod
    def from_dict(cls, data: object, source: str = "glossary") -> "Glossary":
        """Validate parsed JSON and build a glossary.

        Accepts the AccessForge format or a bare list of entry objects.

        Raises:
            GlossaryError: for any structural or type problem.
        """
        if isinstance(data, dict):
            if data.get("format") not in (None, FORMAT_NAME):
                raise GlossaryError(f"{source}: unexpected format {data.get('format')!r}")
            version = data.get("version", FORMAT_VERSION)
            if version != FORMAT_VERSION:
                raise GlossaryError(f"{source}: unsupported glossary version {version!r}")
            raw_entries = data.get("entries")
        else:
            raw_entries = data
        if not isinstance(raw_entries, list):
            raise GlossaryError(f"{source}: expected an 'entries' list")
        glossary = cls()
        for index, raw in enumerate(raw_entries, start=1):
            where = f"{source}: entry {index}"
            if not isinstance(raw, dict):
                raise GlossaryError(f"{where} is not an object")
            term = raw.get("term")
            if not isinstance(term, str):
                raise GlossaryError(f"{where} needs a text 'term'")
            definition = raw.get("definition", "")
            notes = raw.get("notes", "")
            lessons = raw.get("lessons", [])
            if not isinstance(definition, str) or not isinstance(notes, str):
                raise GlossaryError(f"{where}: 'definition' and 'notes' must be text")
            if not isinstance(lessons, list) or not all(isinstance(x, str) for x in lessons):
                raise GlossaryError(f"{where}: 'lessons' must be a list of text")
            source_tag = raw.get("source", "imported")
            try:
                entry = glossary.add(
                    term, definition, notes=notes,
                    source=source_tag if isinstance(source_tag, str) else "imported",
                )
            except GlossaryError as exc:
                raise GlossaryError(f"{where}: {exc}") from None
            entry.lessons = sorted(set(lessons))
        return glossary

    @classmethod
    def load(cls, path: str | Path, must_exist: bool = False) -> "Glossary":
        """Load a glossary file; a missing file gives an empty glossary unless ``must_exist``."""
        file_path = Path(path)
        if not file_path.exists():
            if must_exist:
                raise GlossaryError(f"glossary file not found: {file_path}")
            return cls()
        try:
            raw = file_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise GlossaryError(f"{file_path}: not valid UTF-8 text") from None
        except OSError as exc:
            raise GlossaryError(f"cannot read {file_path}: {exc.strerror or exc}") from None
        if not raw.strip():
            return cls()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise GlossaryError(
                f"{file_path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
            ) from None
        return cls.from_dict(data, source=str(file_path))

    def save(self, path: str | Path) -> Path:
        """Write the glossary as JSON (UTF-8, atomic)."""
        file_path = Path(path)
        try:
            atomic_write_text(file_path, self.to_json())
        except OSError as exc:
            raise GlossaryError(f"cannot write {file_path}: {exc.strerror or exc}") from None
        return file_path

    def merge(self, other: "Glossary", overwrite: bool = False) -> tuple[int, int, int]:
        """Merge ``other`` into this glossary.

        Returns ``(added, updated, skipped)``. Existing entries are kept
        unless ``overwrite`` is true; empty incoming definitions never erase
        existing ones. Lesson associations are always combined.
        """
        added = updated = skipped = 0
        for incoming in other.entries():
            existing = self._entries.get(incoming.key)
            if existing is None:
                self._entries[incoming.key] = Entry(
                    incoming.term, incoming.definition, list(incoming.lessons),
                    incoming.notes, incoming.source,
                )
                added += 1
                continue
            existing.lessons = sorted(set(existing.lessons) | set(incoming.lessons))
            if overwrite and incoming.is_defined:
                existing.definition = incoming.definition
                if incoming.notes:
                    existing.notes = incoming.notes
                updated += 1
            elif not existing.is_defined and incoming.is_defined:
                existing.definition = incoming.definition
                updated += 1
            else:
                skipped += 1
        return added, updated, skipped
