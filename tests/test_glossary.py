import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from accessforge.glossary import (
    Glossary, GlossaryError, MAX_DEFINITION_LENGTH, default_store_path, extract_candidates,
)
from accessforge.parser import parse_text


class GlossaryOperationsTests(unittest.TestCase):
    def test_add_get_and_empty_definition_allowed(self):
        g = Glossary()
        entry = g.add("Mitochondria")
        self.assertEqual(entry.definition, "")
        self.assertFalse(entry.is_defined)
        self.assertIn("mitochondria", g)
        self.assertEqual(g.get("  MITOCHONDRIA ").term, "Mitochondria")

    def test_duplicates_empty_and_long(self):
        g = Glossary()
        g.add("Cell", "A unit of life.")
        with self.assertRaisesRegex(GlossaryError, "already exists"):
            g.add("cell")
        with self.assertRaisesRegex(GlossaryError, "empty"):
            g.add("   ")
        with self.assertRaises(GlossaryError):
            g.add("x" * 201)
        with self.assertRaises(GlossaryError):
            g.add("big", "d" * (MAX_DEFINITION_LENGTH + 1))

    def test_edit_rename_and_delete(self):
        g = Glossary()
        g.add("Cel", "typo")
        g.edit("cel", definition="Fixed.", notes="n", new_term="Cell", lesson="Bio")
        self.assertNotIn("cel", g)
        entry = g.get("cell")
        self.assertEqual((entry.definition, entry.notes, entry.lessons), ("Fixed.", "n", ["Bio"]))
        g.add("Other")
        with self.assertRaisesRegex(GlossaryError, "already exists"):
            g.edit("cell", new_term="OTHER")
        self.assertEqual(g.delete("Cell").term, "Cell")
        with self.assertRaisesRegex(GlossaryError, "not found"):
            g.get("cell")
        with self.assertRaises(GlossaryError):
            g.delete("cell")

    def test_search(self):
        g = Glossary()
        g.add("Chlorophyll", "Green pigment in leaves.")
        g.add("Stomata", "Pores.", notes="see leaf diagram")
        g.add("الماء", "سائل أساسي للحياة")
        self.assertEqual([e.term for e in g.search("green")], ["Chlorophyll"])
        self.assertEqual([e.term for e in g.search("LEAF")], ["Stomata"])
        self.assertEqual([e.term for e in g.search("للحياة")], ["الماء"])
        self.assertEqual(g.search("zzz"), [])
        self.assertEqual(g.search("  "), [])

    def test_arabic_lookup_ignores_diacritics(self):
        g = Glossary()
        g.add("التَّبَخُّر", "تحول الماء إلى بخار")
        self.assertIn("التبخر", g)

    def test_lesson_association(self):
        g = Glossary()
        g.add("A", lesson="L1")
        g.add("B")
        g.associate("B", "L2")
        g.associate("B", "L2")
        self.assertEqual([e.term for e in g.entries("L1")], ["A"])
        self.assertEqual(g.get("B").lessons, ["L2"])

    def test_find_in_text_whole_words(self):
        g = Glossary()
        g.add("cell")
        g.add("DNA")
        found = [e.term for e in g.find_in_text("Each Cell has DNA, not cellular walls.")]
        self.assertEqual(found, ["cell", "DNA"])
        self.assertEqual(g.find_in_text("cellular only"), [])


class GlossaryPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_json_with_arabic(self):
        g = Glossary()
        g.add("Cell", "A unit of life.", lesson="Bio")
        g.add("الخلية", "وحدة بناء الكائن الحي", notes="ملاحظة")
        path = g.save(self.dir / "sub" / "g.json")
        raw = path.read_text(encoding="utf-8")
        self.assertIn("الخلية", raw)  # not escaped to \uXXXX
        loaded = Glossary.load(path)
        self.assertEqual(loaded.to_dict(), g.to_dict())
        data = json.loads(raw)
        self.assertEqual((data["format"], data["version"]), ("accessforge-glossary", 1))

    def test_missing_file_is_empty_unless_required(self):
        self.assertEqual(len(Glossary.load(self.dir / "none.json")), 0)
        with self.assertRaisesRegex(GlossaryError, "not found"):
            Glossary.load(self.dir / "none.json", must_exist=True)

    def test_invalid_files(self):
        cases = {
            "bad.json": ("{not json", "invalid JSON"),
            "type.json": ('{"entries": "x"}', "entries"),
            "ver.json": ('{"version": 99, "entries": []}', "version"),
            "fmt.json": ('{"format": "other", "entries": []}', "format"),
            "item.json": ('{"entries": [1]}', "not an object"),
            "term.json": ('{"entries": [{"definition": "x"}]}', "term"),
            "def.json": ('{"entries": [{"term": "a", "definition": 5}]}', "text"),
            "les.json": ('{"entries": [{"term": "a", "lessons": "x"}]}', "lessons"),
            "dup.json": ('{"entries": [{"term": "a"}, {"term": "A"}]}', "already exists"),
        }
        for name, (content, message) in cases.items():
            with self.subTest(name=name):
                path = self.dir / name
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(GlossaryError, message):
                    Glossary.load(path)

    def test_non_utf8_file(self):
        path = self.dir / "l.json"
        path.write_bytes(b'{"entries": [{"term": "caf\xe9"}]}')
        with self.assertRaisesRegex(GlossaryError, "UTF-8"):
            Glossary.load(path)

    def test_empty_file_and_bare_list(self):
        (self.dir / "empty.json").write_text("  ", encoding="utf-8")
        self.assertEqual(len(Glossary.load(self.dir / "empty.json")), 0)
        (self.dir / "list.json").write_text('[{"term": "a", "definition": "b"}]', encoding="utf-8")
        self.assertEqual(Glossary.load(self.dir / "list.json").get("a").definition, "b")

    def test_save_to_unwritable_location(self):
        blocker = self.dir / "file"
        blocker.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(GlossaryError, "cannot write"):
            Glossary().save(blocker / "g.json")

    def test_no_temp_files_left_behind(self):
        Glossary().save(self.dir / "g.json")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["g.json"])

    def test_merge_policies(self):
        base = Glossary()
        base.add("a", "mine")
        base.add("b", "")
        incoming = Glossary()
        incoming.add("a", "theirs", lesson="L")
        incoming.add("b", "filled")
        incoming.add("c", "new")
        incoming.add("d", "")
        added, updated, skipped = base.merge(incoming)
        self.assertEqual((added, updated, skipped), (2, 1, 1))
        self.assertEqual(base.get("a").definition, "mine")
        self.assertEqual(base.get("a").lessons, ["L"])
        self.assertEqual(base.get("b").definition, "filled")
        added, updated, skipped = base.merge(incoming, overwrite=True)
        self.assertEqual(base.get("a").definition, "theirs")
        self.assertEqual(base.get("d").definition, "")  # empty never erases/creates definitions

    def test_default_store_path_env(self):
        with mock.patch.dict(os.environ, {"ACCESSFORGE_GLOSSARY": "/tmp/x/g.json"}):
            self.assertEqual(default_store_path(), Path("/tmp/x/g.json"))
        env = {k: v for k, v in os.environ.items() if k != "ACCESSFORGE_GLOSSARY"}
        env["XDG_DATA_HOME"] = "/tmp/xdg"
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(default_store_path(), Path("/tmp/xdg/accessforge/glossary.json"))


class CandidateTests(unittest.TestCase):
    def doc(self, text):
        return parse_text(text, fmt="markdown")

    def test_acronym_emphasis_long_words(self):
        doc = self.doc("## A\n\nThe **stomata** open. DNA and RNA matter, but THE is a stopword. "
                       "Photosynthesis, chloroplasts, chloroplasts and everything happen quickly.\n")
        got = {c.term: c for c in extract_candidates(doc)}
        self.assertEqual(got["stomata"].reasons, ["emphasised in the source"])
        self.assertIn("DNA", got)
        self.assertIn("RNA", got)
        self.assertNotIn("THE", got)
        self.assertEqual(got["chloroplasts"].count, 2)
        self.assertNotIn("quickly", got)  # ordinary -ly word

    def test_emphasised_terms_sort_first_then_frequency(self):
        doc = self.doc("## A\n\nphotosynthesis photosynthesis photosynthesis and **ribosome** appear.\n")
        terms = [c.term for c in extract_candidates(doc)]
        self.assertEqual(terms[0], "ribosome")
        self.assertEqual(terms[1], "photosynthesis")

    def test_arabic_candidates(self):
        doc = self.doc("## أ\n\nتسمى هذه العملية **النتح** وهي مهمة. الكلوروفيل مادة خضراء. الماء مهم.\n")
        got = {c.term for c in extract_candidates(doc)}
        self.assertIn("النتح", got)
        self.assertIn("الكلوروفيل", got)
        self.assertNotIn("الماء", got)

    def test_max_terms_and_validation(self):
        doc = self.doc("## A\n\n" + " ".join(f"**term{i}**" for i in range(10)) + "\n")
        self.assertEqual(len(extract_candidates(doc, 3)), 3)
        self.assertEqual(extract_candidates(doc, 0), [])
        with self.assertRaises(ValueError):
            extract_candidates(doc, -1)

    def test_code_and_headings_ignored(self):
        doc = self.doc("## Extraordinarily Complicated\n\nplain words only.\n\n```\nSUPERCALIFRAGILISTIC ABC\n```\n")
        self.assertEqual(extract_candidates(doc), [])

    def test_candidates_never_get_definitions(self):
        doc = self.doc("## A\n\nThe **ribosome** and ATP.\n")
        g = Glossary()
        added = g.add_candidates(extract_candidates(doc), "Lesson")
        self.assertEqual(added, 2)
        for entry in g.entries():
            self.assertEqual(entry.definition, "")
            self.assertEqual(entry.source, "candidate")
            self.assertEqual(entry.lessons, ["Lesson"])
        self.assertEqual(g.add_candidates(extract_candidates(doc), "Other"), 0)
        self.assertEqual(g.get("atp").lessons, ["Lesson", "Other"])


if __name__ == "__main__":
    unittest.main()
