"""Deterministic offline tests for Plume v2.09 (.docx study-book layout fixes).

Covers the three defects reproduced in a rendered v2.08 study book:
- entry headings stranded by an over-long keep_with_next chain,
- PAGE / NUMPAGES results ignoring the 9 pt muted footer style,
- wrapped Alternatives and Notes lines not aligning with their first line.
"""

import os
import tempfile
import unittest

import plume


@unittest.skipUnless(
    plume.DOCX_AVAILABLE and plume._docx is not None,
    "python-docx is not installed in this environment",
)
class TestStudyBookLayoutFixes(unittest.TestCase):
    def setUp(self):
        entry = {
            "timestamp": "2026-12-20T14:35:12",
            "source_language": "English",
            "target_language": "French",
            "situation": "Invented example",
            "source_text": "Long source. " * 40,
            "main_translation": "Longue traduction. " * 40,
            "variations": [
                {"translation": "Variante {}".format(n),
                 "english_meaning_check": "Meaning" if n % 2 else ""}
                for n in range(1, 13)
            ],
            "notes": ["First note", "Second note"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "book.docx")
            plume.export_history_to_docx(path, [entry], title="Book")
            self.doc = plume._docx.Document(path)

    def _para(self, prefix):
        return next(p for p in self.doc.paragraphs if p.text.startswith(prefix))

    def test_keep_chain_ends_at_source(self):
        for prefix in ("1. English", "2026-12-20", "Situation: ",
                       "Alternatives:", "Notes:"):
            self.assertTrue(
                self._para(prefix).paragraph_format.keep_with_next, prefix)
        for prefix in ("Source: ", "Main translation: "):
            self.assertFalse(
                self._para(prefix).paragraph_format.keep_with_next, prefix)

    def test_page_fields_carry_the_footer_style(self):
        from docx.oxml.ns import qn

        section = self.doc.sections[0]
        for footer in (section.first_page_footer, section.footer):
            para = footer.paragraphs[0]
            label = para.runs[0]._r.rPr
            fields = para._p.findall(qn("w:fldSimple"))
            self.assertEqual(
                [f.get(qn("w:instr")) for f in fields], ["PAGE", "NUMPAGES"])
            for field in fields:
                runs = field.findall(qn("w:r"))
                self.assertEqual(len(runs), 1)
                self.assertEqual(runs[0].rPr.xml, label.xml)
                self.assertTrue(runs[0].text)

    def test_list_markers_use_a_tab_to_the_hanging_indent(self):
        markers = ["{}.\tVariante {}".format(n, n) for n in range(1, 13)]
        markers += ["\u2022\tFirst note", "\u2022\tSecond note"]
        for marker in markers:
            pfmt = self._para(marker).paragraph_format
            self.assertEqual(pfmt.left_indent.pt, 28)
            self.assertEqual(pfmt.first_line_indent.pt, -18)


class TestVersion(unittest.TestCase):
    def test_app_version_is_211(self):
        self.assertEqual(plume.APP_VERSION, "2.11")


if __name__ == "__main__":
    unittest.main()
