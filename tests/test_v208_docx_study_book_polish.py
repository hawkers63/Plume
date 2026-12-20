"""Deterministic offline tests for Plume v2.08 (.docx study-book layout polish).

Covers:
- Direction resolution for real History entries (source_language -> target_language),
  explicit direction strings, single-language fallback, and XML control stripping.
- ISO-8601 timestamp formatting for study-book metadata lines.
- Word / LibreOffice layout polish in export_history_to_docx():
  balanced page margins, Calibri 10.5 pt Normal typography, running header on
  continuation pages, PAGE / NUMPAGES OOXML footer fields, keep_with_next
  anti-orphan guards, subtle OOXML bottom borders, hanging-indent Alternatives
  and saved Notes blocks, empty-book handling, and atomic writes.
- Graceful degradation when a minimal mock _docx.Document stub is supplied.
- Explicit freeze guard for all 12 WATCH_GATE_* constants and APP_VERSION == "2.08".
"""

import os
import tempfile
import types
import unittest
from unittest import mock

import plume

REAL_DOCX = unittest.skipUnless(
    plume.DOCX_AVAILABLE and plume._docx is not None,
    "python-docx is not installed in this environment",
)


def _sample_real_history_entries():
    """Return realistic History entries matching make_history_entry()."""
    return [
        {
            "id": "entry-1",
            "timestamp": "2026-12-20T14:35:12",
            "source_language": "English",
            "target_language": "French",
            "language_confidence": "high",
            "language_note": "",
            "source_text": "Could we move the meeting to Thursday?",
            "situation": "Polite email to a colleague",
            "main_translation": "Pourrions-nous d\u00e9placer la r\u00e9union \u00e0 jeudi ?",
            "variations": [
                {
                    "translation": "Est-ce qu'on peut reporter la r\u00e9union \u00e0 jeudi ?",
                    "english_meaning_check": "Can we postpone the meeting to Thursday?",
                },
                {
                    "translation": "Serait-il possible de d\u00e9caler la r\u00e9union \u00e0 jeudi ?",
                    "english_meaning_check": "",
                },
            ],
            "notes": [
                "Use 'd\u00e9placer' for a general reschedule.",
                "   ",
                42,
                "Use 'reporter' when moving to a later date.",
            ],
            "favourite": True,
        },
        {
            "id": "entry-2",
            "timestamp": "2026-12-20T15:02:00Z",
            "source_language": "French",
            "target_language": "English",
            "source_text": "Merci beaucoup pour votre aide.",
            "situation": "",
            "main_translation": "Thank you very much for your help.",
            "variations": [],
            "notes": [],
            "favourite": False,
        },
    ]


class TestDocxStudyBookHelpers(unittest.TestCase):
    def test_direction_prefers_explicit_then_language_pair_then_fallback(self):
        self.assertEqual(
            plume._docx_study_book_direction({
                "direction": "Custom \u2192 Direction",
                "source_language": "English",
                "target_language": "French",
            }),
            "Custom \u2192 Direction",
        )
        self.assertEqual(
            plume._docx_study_book_direction({
                "source_language": "English",
                "target_language": "French",
            }),
            "English \u2192 French",
        )
        self.assertEqual(
            plume._docx_study_book_direction({"source_language": "French"}),
            "French",
        )
        self.assertEqual(
            plume._docx_study_book_direction({"target_language": "English"}),
            "English",
        )
        self.assertEqual(plume._docx_study_book_direction({}), "Translation")
        self.assertEqual(
            plume._docx_study_book_direction({
                "source_language": "Eng\x00lish",
                "target_language": "Fr\x07ench",
            }),
            "English \u2192 French",
        )

    def test_timestamp_formatting_normalises_iso_and_preserves_custom(self):
        self.assertEqual(
            plume._docx_format_study_timestamp("2026-12-20T14:35:12"),
            "2026-12-20 14:35",
        )
        self.assertEqual(
            plume._docx_format_study_timestamp("2026-12-20T09:05:00.123456Z"),
            "2026-12-20 09:05",
        )
        self.assertEqual(
            plume._docx_format_study_timestamp("2026-12-20 18:45:00+00:00"),
            "2026-12-20 18:45",
        )
        self.assertEqual(
            plume._docx_format_study_timestamp("20 December 2026"),
            "20 December 2026",
        )
        self.assertEqual(plume._docx_format_study_timestamp(""), "")
        self.assertEqual(plume._docx_format_study_timestamp(None), "")


@REAL_DOCX
class TestDocxStudyBookLayoutPolish(unittest.TestCase):
    def test_page_setup_typography_headers_footers_and_core_properties(self):
        entries = _sample_real_history_entries()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "study_book.docx")
            plume.export_history_to_docx(path, entries, title="Revision Book")
            self.assertEqual(os.listdir(tmp), ["study_book.docx"])
            doc = plume._docx.Document(path)

        self.assertEqual(doc.core_properties.title, "Revision Book")
        self.assertEqual(doc.core_properties.author, plume.APP_NAME)

        normal = doc.styles["Normal"]
        self.assertEqual(normal.font.name, "Calibri")
        self.assertAlmostEqual(normal.font.size.pt, 10.5, places=1)
        self.assertAlmostEqual(normal.paragraph_format.line_spacing, 1.15, places=2)
        self.assertTrue(normal.paragraph_format.widow_control)

        section = doc.sections[0]
        self.assertAlmostEqual(section.top_margin.cm, 2.0, places=1)
        self.assertAlmostEqual(section.bottom_margin.cm, 2.0, places=1)
        self.assertAlmostEqual(section.left_margin.cm, 2.2, places=1)
        self.assertAlmostEqual(section.right_margin.cm, 2.2, places=1)
        self.assertTrue(section.different_first_page_header_footer)

        # Continuation-page header carries the study-book title.
        self.assertEqual(section.header.paragraphs[0].text, "Revision Book")

        # Both first-page and continuation footers include PAGE and NUMPAGES fields.
        for footer in (section.first_page_footer, section.footer):
            xml = footer.paragraphs[0]._p.xml
            self.assertIn("PAGE", xml)
            self.assertIn("NUMPAGES", xml)
            self.assertIn("Page ", footer.paragraphs[0].text)

    def test_real_history_entries_render_direction_timestamp_alternatives_and_notes(self):
        entries = _sample_real_history_entries()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "real_history.docx")
            plume.export_history_to_docx(path, entries, title="My Study Book")
            doc = plume._docx.Document(path)

        by_text = {p.text: p for p in doc.paragraphs}
        self.assertIn("My Study Book", by_text)
        self.assertIn("2 entries", by_text)
        self.assertIn("\u2605 1. English \u2192 French", by_text)
        self.assertIn("2026-12-20 14:35", by_text)
        self.assertIn("Situation: Polite email to a colleague", by_text)
        self.assertIn("Source: Could we move the meeting to Thursday?", by_text)
        self.assertIn(
            "Main translation: Pourrions-nous d\u00e9placer la r\u00e9union \u00e0 jeudi ?",
            by_text,
        )
        self.assertIn("Alternatives:", by_text)
        self.assertIn("Notes:", by_text)
        self.assertIn("\u2022 Use 'd\u00e9placer' for a general reschedule.", by_text)
        self.assertIn("\u2022 Use 'reporter' when moving to a later date.", by_text)
        self.assertIn("2. French \u2192 English", by_text)
        self.assertIn("2026-12-20 15:02", by_text)

        # Anti-orphan keep_with_next on headings, metadata labels and section headers.
        for key in (
            "My Study Book",
            "\u2605 1. English \u2192 French",
            "2026-12-20 14:35",
            "Situation: Polite email to a colleague",
            "Source: Could we move the meeting to Thursday?",
            "Alternatives:",
            "Notes:",
            "2. French \u2192 English",
        ):
            self.assertTrue(
                by_text[key].paragraph_format.keep_with_next,
                f"Expected keep_with_next=True on {key!r}",
            )

        # Subtle OOXML bottom borders on metadata banner and entry headings.
        self.assertIn("pBdr", by_text["2 entries"]._p.xml)
        self.assertIn("pBdr", by_text["\u2605 1. English \u2192 French"]._p.xml)

        # Alternatives use real hanging indentation rather than leading double spaces.
        alt_paras = [
            p for p in doc.paragraphs
            if p.text.startswith("1. Est-ce qu'on peut reporter")
        ]
        self.assertEqual(len(alt_paras), 1)
        alt_p = alt_paras[0]
        self.assertFalse(alt_p.text.startswith("  "))
        self.assertGreater(alt_p.paragraph_format.left_indent.pt, 0)
        self.assertLess(alt_p.paragraph_format.first_line_indent.pt, 0)
        self.assertIn("\u2014 Can we postpone the meeting to Thursday?", alt_p.text)

        # Notes also use hanging indentation and ignore blank/non-string notes.
        note_p = by_text["\u2022 Use 'd\u00e9placer' for a general reschedule."]
        self.assertGreater(note_p.paragraph_format.left_indent.pt, 0)
        self.assertLess(note_p.paragraph_format.first_line_indent.pt, 0)
        self.assertFalse(any("42" in p.text for p in doc.paragraphs))

    def test_empty_entries_renders_clean_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "empty.docx")
            plume.export_history_to_docx(path, [], title="Empty Book")
            doc = plume._docx.Document(path)
        texts = [p.text for p in doc.paragraphs]
        self.assertIn("Empty Book", texts)
        self.assertIn("0 entries", texts)
        self.assertIn("No entries to display.", texts)


class TestDocxStubSafety(unittest.TestCase):
    def test_minimal_stub_document_completes_without_styling_errors(self):
        saved = []

        class _MinimalPara:
            def __init__(self):
                self.runs = []

            def add_run(self, text=""):
                r = types.SimpleNamespace(text=text, bold=None, italic=None)
                self.runs.append(r)
                return r

        class _MinimalDoc:
            def add_heading(self, text, level=1):
                return _MinimalPara()

            def add_paragraph(self, text=""):
                return _MinimalPara()

            def save(self, tmp_path):
                with open(tmp_path, "wb") as fh:
                    fh.write(b"stub-docx")
                saved.append(tmp_path)

        stub = types.SimpleNamespace(Document=lambda: _MinimalDoc())
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "stub.docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                plume.export_history_to_docx(
                    target, _sample_real_history_entries(), title="Stub Book"
                )
            self.assertTrue(os.path.isfile(target))
            self.assertEqual(os.listdir(tmp), ["stub.docx"])
        self.assertEqual(len(saved), 1)


class TestVersionAndWatchGateFreeze(unittest.TestCase):
    def test_app_version_is_208(self):
        self.assertEqual(plume.APP_VERSION, "2.08")

    def test_all_12_watch_gate_constants_remain_frozen(self):
        expected = {
            "WATCH_GATE_ADVERT_KEYWORDS": 3,
            "WATCH_GATE_ERRATIC_CASE_FLIPS": 2,
            "WATCH_GATE_MAX_LINK_SHARE": 0.6,
            "WATCH_GATE_MAX_LOW_CONF_SHARE": 0.5,
            "WATCH_GATE_MAX_NOISY_SHARE": 0.3,
            "WATCH_GATE_MAX_SYMBOL_RATIO": 0.4,
            "WATCH_GATE_MIN_LETTERS": 3,
            "WATCH_GATE_MIN_LONG_WORD": 3,
            "WATCH_GATE_MIN_REAL_RATIO": 0.4,
            "WATCH_GATE_MIN_WORD_CONF": 40,
            "WATCH_GATE_REAL_RATIO_MIN_WORDS": 3,
            "WATCH_GATE_SINGLE_SIGNAL_FRENCH_RATIO": 0.5,
        }
        actual = {
            name: getattr(plume, name)
            for name in dir(plume)
            if name.startswith("WATCH_GATE_")
        }
        self.assertEqual(len(actual), 12)
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
