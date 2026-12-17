# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.97: optional Word (.docx) import and export.

Feature-gated python-docx integration: bounded .docx import (2 MiB archive cap,
zip-bomb uncompressed cap, early extraction stop, paragraphs and tables in
document order, line-ending normalisation, NUL rejection, no silent truncation),
intake via Open file / --import / Send to / pasted paths, atomic .docx export
with headings, alternatives and v1.95 inline word-diff runs (strikethrough and
bold, including proofreading diff when present), and plume.spec bundling checks.

Headless: no network, temp folders only, invented text only.
"""

import os
import pathlib
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")
REAL_DOCX = unittest.skipUnless(
    plume.DOCX_AVAILABLE and plume._docx is not None,
    "needs python-docx installed",
)


def _sample_result():
    return {
        "main_translation": "Bonjour, j'ai bien reçu votre message hier.",
        "variations": [
            {
                "translation": "Salut, j'ai reçu ton message hier.",
                "english_meaning_check": "Hi, I got your message yesterday.",
            },
            {
                "translation": "Bonjour, votre message m'est bien parvenu hier.",
                "english_meaning_check": "Hello, your message reached me yesterday.",
            },
            {
                "translation": "Coucou, j'ai bien eu ton message hier.",
                "english_meaning_check": "Hey, I did get your message yesterday.",
            },
            {
                "translation": "Merci, j'ai lu votre message hier.",
                "english_meaning_check": "Thanks, I read your message yesterday.",
            },
            {
                "translation": "Bonjour, j'ai pris connaissance de votre message hier.",
                "english_meaning_check": "Hello, I reviewed your message yesterday.",
            },
        ],
    }


def _make_stub_docx_module(document_factory):
    """Build a minimal fake docx module whose Document(path=None) delegates."""
    return types.SimpleNamespace(Document=document_factory)


class _StubParagraph:
    def __init__(self, text=""):
        self.text = text


class _StubCell:
    def __init__(self, text=""):
        self.text = text


class _StubRow:
    def __init__(self, texts):
        self.cells = [_StubCell(t) for t in texts]


class _StubTable:
    def __init__(self, rows):
        self.rows = [_StubRow(r) for r in rows]


class _StubRun:
    def __init__(self, text=""):
        self.text = text
        self.bold = None
        self.italic = None
        self.font = types.SimpleNamespace(strike=None)


class _StubWriteParagraph:
    def __init__(self, text="", style=None):
        self.style = style
        self.runs = []
        if text:
            self.add_run(text)

    def add_run(self, text=""):
        run = _StubRun(text)
        self.runs.append(run)
        return run

    @property
    def text(self):
        return "".join(r.text for r in self.runs)


class _StubWriteDocument:
    def __init__(self, on_save=None):
        self.headings = []
        self.paragraphs = []
        self._on_save = on_save

    def add_heading(self, text, level=1):
        self.headings.append((level, text))
        p = _StubWriteParagraph(text, style="Heading {}".format(level))
        self.paragraphs.append(p)
        return p

    def add_paragraph(self, text=""):
        p = _StubWriteParagraph(text)
        self.paragraphs.append(p)
        return p

    def save(self, path):
        if self._on_save is not None:
            self._on_save(path, self)
            return
        with open(path, "wb") as fh:
            fh.write(b"PK\x03\x04stub-docx")


# --- 1. Feature-gated behaviour when DOCX_AVAILABLE is False ----------------

class TestDocxUnavailable(unittest.TestCase):
    def test_read_docx_text_gives_exact_install_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "note.docx")
            with open(path, "wb") as fh:
                fh.write(b"not-a-docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                    mock.patch.object(plume, "_docx", None):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 2000)
        self.assertEqual(
            str(ctx.exception),
            "Word (.docx) import needs python-docx. Install it with: "
            "pip install python-docx",
        )

    def test_read_import_text_on_docx_gives_exact_install_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "note.docx")
            with open(path, "wb") as fh:
                fh.write(b"not-a-docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                    mock.patch.object(plume, "_docx", None):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_import_text(path, 2000)
        self.assertEqual(
            str(ctx.exception),
            "Word (.docx) import needs python-docx. Install it with: "
            "pip install python-docx",
        )

    def test_export_result_to_docx_gives_clear_install_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                    mock.patch.object(plume, "_docx", None):
                with self.assertRaises(ValueError) as ctx:
                    plume.export_result_to_docx(path, "Hello", _sample_result())
            self.assertFalse(os.path.exists(path))
        self.assertEqual(
            str(ctx.exception),
            "Word (.docx) export needs python-docx. Install it with: "
            "pip install python-docx",
        )

    def test_dialogs_unchanged_without_python_docx(self):
        with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                mock.patch.object(plume, "_docx", None):
            self.assertEqual(
                plume.open_source_filetypes(),
                [("Text and Markdown", "*.txt *.md"), ("All files", "*.*")],
            )
            self.assertEqual(
                plume.export_result_filetypes(),
                [("Markdown study sheet", "*.md")],
            )

    def test_txt_and_md_imports_unchanged_without_python_docx(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = os.path.join(tmp, "hello.txt")
            md_path = os.path.join(tmp, "hello.md")
            with open(txt_path, "wb") as fh:
                fh.write("Bonjour, café !".encode("utf-8"))
            with open(md_path, "wb") as fh:
                fh.write("# Titre\r\nLigne deux".encode("utf-8"))
            with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                    mock.patch.object(plume, "_docx", None):
                self.assertEqual(
                    plume.read_import_text(txt_path, 2000), "Bonjour, café !"
                )
                self.assertEqual(
                    plume.read_import_text(md_path, 2000), "# Titre\nLigne deux"
                )


# --- 2. .docx import: stub & zip tests (always run) -------------------------

class TestDocxImportStubsAndGuards(unittest.TestCase):
    def _touch(self, tmp, name, data=b"stub"):
        path = os.path.join(tmp, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_size_cap_refused_before_opening_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "huge.docx", b"x" * (plume.IMPORT_BYTE_LIMIT + 1))
            opener = mock.Mock()
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", _make_stub_docx_module(opener)):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 10_000_000)
            opener.assert_not_called()
            self.assertIn("2 MiB", str(ctx.exception))

    def test_zip_bomb_uncompressed_cap_refused_before_opening(self):
        # A tiny compressed zip whose single entry inflates past the guard.
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bomb.docx")
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("word/document.xml", b"A" * (1024 * 1024))
            opener = mock.Mock()
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", _make_stub_docx_module(opener)), \
                    mock.patch.object(plume, "DOCX_MAX_UNCOMPRESSED_BYTES", 512 * 1024):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 2000)
            opener.assert_not_called()
            self.assertIn("too large", str(ctx.exception).lower())

    def test_early_extraction_stop_avoids_reading_huge_paragraph_stream(self):
        yielded = []

        class _ExplodingDoc:
            def iter_inner_content(self):
                for idx in range(50_000):
                    yielded.append(idx)
                    yield _StubParagraph("word{}".format(idx))

        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "many.docx")
            stub = _make_stub_docx_module(lambda _p: _ExplodingDoc())
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 25)
            # Stopped right after crossing 25 chars (not 50,000 paragraphs).
            self.assertLess(len(yielded), 15)
            self.assertIn("limit of 25", str(ctx.exception))

    def test_early_extraction_stop_across_large_table_row(self):
        touched = []

        class _LazyCells:
            def __iter__(self):
                for idx in range(10_000):
                    touched.append(idx)
                    yield _StubCell("cell{}".format(idx))

        class _WideTableDoc:
            def iter_inner_content(self):
                row = types.SimpleNamespace(cells=_LazyCells())
                yield types.SimpleNamespace(rows=[row])

        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "wide.docx")
            stub = _make_stub_docx_module(lambda _p: _WideTableDoc())
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError):
                    plume.read_docx_text(path, 20)
            self.assertLess(len(touched), 10)

    def test_nul_character_rejected_in_paragraph(self):
        class _NulDoc:
            def iter_inner_content(self):
                yield _StubParagraph("before\x00after")

        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "nul.docx")
            stub = _make_stub_docx_module(lambda _p: _NulDoc())
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 2000)
            self.assertIn("null", str(ctx.exception).lower())

    def test_nul_character_rejected_in_table_cell(self):
        class _NulTableDoc:
            def iter_inner_content(self):
                yield _StubTable([["ok", "bad\x00cell"]])

        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "nultbl.docx")
            stub = _make_stub_docx_module(lambda _p: _NulTableDoc())
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 2000)
            self.assertIn("null", str(ctx.exception).lower())

    def test_fallback_paragraphs_then_tables_for_minimal_stub(self):
        minimal_doc = types.SimpleNamespace(
            paragraphs=[_StubParagraph("Line one\r\nLine two"), _StubParagraph("   ")],
            tables=[_StubTable([["Alpha", "Beta"], ["", ""]])],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "minimal.docx")
            stub = _make_stub_docx_module(lambda _p: minimal_doc)
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                text = plume.read_docx_text(path, 2000)
        self.assertEqual(text, "Line one\nLine two\nAlpha | Beta")

    def test_missing_file_and_directory_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = _make_stub_docx_module(mock.Mock())
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError):
                    plume.read_docx_text(os.path.join(tmp, "missing.docx"), 2000)
                with self.assertRaises(ValueError):
                    plume.read_docx_text(tmp, 2000)

    def test_corrupt_opener_error_maps_to_clear_message(self):
        def _boom(_path):
            raise RuntimeError("broken zip xml")

        with tempfile.TemporaryDirectory() as tmp:
            path = self._touch(tmp, "bad.docx", b"not a real zip")
            stub = _make_stub_docx_module(_boom)
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(ValueError) as ctx:
                    plume.read_docx_text(path, 2000)
            self.assertIn("could not be read", str(ctx.exception).lower())


# --- 3. .docx import with real python-docx ----------------------------------

@REAL_DOCX
class TestDocxImportReal(unittest.TestCase):
    def test_reads_paragraphs_and_tables_in_true_document_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ordered.docx")
            doc = plume._docx.Document()
            doc.add_paragraph("Premier paragraphe — café.")
            doc.add_paragraph("   ")  # blank paragraph ignored
            tbl = doc.add_table(rows=2, cols=2)
            tbl.cell(0, 0).text = "Joueur Un"
            tbl.cell(0, 1).text = "Prêt ?"
            tbl.cell(1, 0).text = "Aaa Bbb"
            tbl.cell(1, 1).text = "Oui, allons-y !"
            doc.add_paragraph("Deuxième paragraphe après le tableau.")
            tbl2 = doc.add_table(rows=1, cols=2)
            tbl2.cell(0, 0).text = "Fin"
            tbl2.cell(0, 1).text = ""
            doc.add_paragraph("Dernière ligne.")
            doc.save(path)

            got = plume.read_import_text(path, 2000)

        self.assertEqual(
            got,
            "\n".join([
                "Premier paragraphe — café.",
                "Joueur Un | Prêt ?",
                "Aaa Bbb | Oui, allons-y !",
                "Deuxième paragraphe après le tableau.",
                "Fin",
                "Dernière ligne.",
            ]),
        )

    def test_merged_table_cells_are_not_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "merged.docx")
            doc = plume._docx.Document()
            tbl = doc.add_table(rows=2, cols=2)
            merged = tbl.cell(0, 0).merge(tbl.cell(0, 1))
            merged.text = "Header spanning two columns"
            tbl.cell(1, 0).text = "Same"
            tbl.cell(1, 1).text = "Same"
            doc.save(path)

            got = plume.read_docx_text(path, 2000)

        self.assertEqual(got, "Header spanning two columns\nSame | Same")

    def test_normalises_line_endings_inside_paragraphs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "breaks.docx")
            doc = plume._docx.Document()
            doc.add_paragraph("Line one\nLine two")
            doc.save(path)
            self.assertEqual(plume.read_docx_text(path, 2000), "Line one\nLine two")

            # Raw CRLF / CR text returned by a document block is normalised.
            crlf_doc = types.SimpleNamespace(
                iter_inner_content=lambda: [
                    _StubParagraph("Alpha\r\nBeta\rGamma"),
                ]
            )
            stub = _make_stub_docx_module(lambda _s: crlf_doc)
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                got = plume.read_docx_text(path, 2000)
        self.assertEqual(got, "Alpha\nBeta\nGamma")

    def test_over_limit_text_rejected_without_silent_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "long.docx")
            doc = plume._docx.Document()
            doc.add_paragraph("A" * 60)
            doc.save(path)

            with self.assertRaises(ValueError) as ctx:
                plume.read_docx_text(path, 30)
        self.assertIn("limit of 30", str(ctx.exception))

    def test_exact_limit_text_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "exact.docx")
            doc = plume._docx.Document()
            doc.add_paragraph("1234567890")
            doc.save(path)

            self.assertEqual(plume.read_docx_text(path, 10), "1234567890")

    def test_empty_docx_rejected_by_validate_source_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "empty.docx")
            plume._docx.Document().save(path)
            with self.assertRaises(ValueError) as ctx:
                plume.read_docx_text(path, 2000)
        self.assertIn("phrase to translate", str(ctx.exception).lower())

    def test_damaged_and_non_word_files_give_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Plain bytes with .docx suffix
            raw_path = os.path.join(tmp, "plain.docx")
            with open(raw_path, "wb") as fh:
                fh.write(b"just plain text, not a docx")
            with self.assertRaises(ValueError) as ctx1:
                plume.read_docx_text(raw_path, 2000)
            self.assertIn("could not be read", str(ctx1.exception).lower())

            # 2. Valid zip archive without Word XML structure
            zip_path = os.path.join(tmp, "notword.docx")
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("hello.txt", "hi")
            with self.assertRaises(ValueError) as ctx2:
                plume.read_docx_text(zip_path, 2000)
            self.assertIn("could not be read", str(ctx2.exception).lower())

    def test_uppercase_docx_extension_routed_through_read_import_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "UPPER.DOCX")
            doc = plume._docx.Document()
            doc.add_paragraph("Salut tout le monde")
            doc.save(path)
            self.assertEqual(
                plume.read_import_text(path, 2000), "Salut tout le monde"
            )


# --- 4. Intake routes: --import, Send to, pasted paths ----------------------

class TestDocxIntakePaths(unittest.TestCase):
    def test_parse_import_path_accepts_flag_and_bare_docx(self):
        path, extra = plume.parse_import_path(
            ["plume.py", "--import", r"D:\notes\letter.docx"]
        )
        self.assertEqual(path, r"D:\notes\letter.docx")
        self.assertFalse(extra)

        path2, extra2 = plume.parse_import_path(
            ["plume.py", r"D:\notes\DRAFT.DOCX"]
        )
        self.assertEqual(path2, r"D:\notes\DRAFT.DOCX")
        self.assertFalse(extra2)

    def test_parse_import_path_flags_extra_file_with_docx(self):
        path, extra = plume.parse_import_path(
            ["plume.py", r"D:\first.docx", r"D:\second.txt"]
        )
        self.assertEqual(path, r"D:\first.docx")
        self.assertTrue(extra)

    def test_send_to_command_passes_docx_through_import_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"APPDATA": tmp}):
                plume.set_send_to_shortcut(True)
                with open(plume.send_to_cmd_path(), "r", encoding="ascii") as fh:
                    body = fh.read()
        self.assertIn('--import "%~1"', body)
        # Simulated invocation produced by Plume.cmd for a .docx target:
        path, extra = plume.parse_import_path(
            ["plume.py", "--import", r"D:\My Docs\note.docx"]
        )
        self.assertEqual(path, r"D:\My Docs\note.docx")
        self.assertFalse(extra)

    def test_looks_like_importable_path_accepts_existing_docx(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.docx")
            open(path, "wb").close()
            self.assertEqual(plume.looks_like_importable_path(path), path)
            self.assertEqual(
                plume.looks_like_importable_path('"{}"'.format(path)), path
            )
            self.assertEqual(
                plume.looks_like_importable_path(os.path.join(tmp, "absent.docx")),
                "",
            )

    def test_open_and_export_filetypes_include_docx_when_available(self):
        stub = _make_stub_docx_module(mock.Mock())
        with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                mock.patch.object(plume, "_docx", stub):
            open_types = plume.open_source_filetypes()
            export_types = plume.export_result_filetypes()
        self.assertTrue(any("*.docx" in pat for _label, pat in open_types))
        self.assertIn(("Word document", "*.docx"), export_types)


# --- 5. .docx export: content, inline diff runs, atomic write ---------------

class TestDocxExportStubAndAtomicity(unittest.TestCase):
    def test_export_atomic_write_and_cleanup_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "existing.docx")
            with open(target, "wb") as fh:
                fh.write(b"original-content")

            def _fail_save(tmp_path, _doc):
                with open(tmp_path, "wb") as fh:
                    fh.write(b"partial-garbage")
                raise OSError("disk full")

            stub = _make_stub_docx_module(lambda: _StubWriteDocument(_fail_save))
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(OSError):
                    plume.export_result_to_docx(target, "Hello", _sample_result())

            # Existing file untouched and no .tmp sibling left behind.
            with open(target, "rb") as fh:
                self.assertEqual(fh.read(), b"original-content")
            self.assertEqual(os.listdir(tmp), ["existing.docx"])

    def test_failed_write_for_new_file_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "new_export.docx")

            def _fail_save(tmp_path, _doc):
                with open(tmp_path, "wb") as fh:
                    fh.write(b"half")
                raise RuntimeError("write crashed")

            stub = _make_stub_docx_module(lambda: _StubWriteDocument(_fail_save))
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(RuntimeError):
                    plume.export_result_to_docx(target, "Hello", _sample_result())

            self.assertEqual(os.listdir(tmp), [])

    def test_export_uses_temp_sibling_and_os_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "study.docx")
            stub = _make_stub_docx_module(lambda: _StubWriteDocument())
            replace_calls = []
            real_replace = os.replace

            def _spy_replace(src, dst):
                replace_calls.append((src, dst))
                return real_replace(src, dst)

            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub), \
                    mock.patch.object(plume.os, "replace", side_effect=_spy_replace):
                plume.export_result_to_docx(target, "Hello", _sample_result())

            self.assertEqual(len(replace_calls), 1)
            src, dst = replace_calls[0]
            self.assertEqual(dst, target)
            self.assertEqual(os.path.dirname(src), tmp)
            self.assertTrue(src.endswith(".tmp"))
            self.assertEqual(os.listdir(tmp), ["study.docx"])

    def test_stub_export_builds_inline_diff_with_strike_and_bold(self):
        captured = {}

        def _capture_save(tmp_path, doc):
            captured["doc"] = doc
            with open(tmp_path, "wb") as fh:
                fh.write(b"ok")

        stub = _make_stub_docx_module(lambda: _StubWriteDocument(_capture_save))
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "proof.docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                plume.export_result_to_docx(
                    target,
                    "I receive the mail tomorrow.",
                    _sample_result(),
                    situation="Friendly note to Player One",
                    pre_correction="I recieve teh mail tomorow.",
                )

        doc = captured["doc"]
        heading_titles = [title for _lvl, title in doc.headings]
        self.assertEqual(
            heading_titles,
            [
                "Plume translation",
                "Source",
                "English corrections",
                "Main translation",
                "Alternatives",
                "Diff",
            ],
        )
        # Find the proofreading diff paragraph (right after "English corrections").
        texts = [p.text for p in doc.paragraphs]
        idx = texts.index("English corrections") + 1
        proof_para = doc.paragraphs[idx]
        struck = [r.text for r in proof_para.runs if r.font.strike]
        bolded = [r.text for r in proof_para.runs if r.bold]
        self.assertEqual(struck, ["recieve teh", "tomorow"])
        self.assertEqual(bolded, ["receive the", "tomorrow"])


@REAL_DOCX
class TestDocxExportReal(unittest.TestCase):
    def test_real_docx_contains_headings_alternatives_and_inline_diffs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "study_sheet.docx")
            plume.export_result_to_docx(
                path,
                "Hello, I received your message yesterday.",
                _sample_result(),
                situation="Polite email to a neighbour",
                pre_correction="Helo, I recieved your message yestarday.",
            )
            self.assertEqual(os.listdir(tmp), ["study_sheet.docx"])
            doc = plume._docx.Document(path)

        paras = doc.paragraphs
        texts = [p.text for p in paras]
        self.assertIn("Plume translation", texts)
        self.assertIn("Situation: Polite email to a neighbour", texts)
        self.assertIn("Source", texts)
        self.assertIn("Hello, I received your message yesterday.", texts)
        self.assertIn("English corrections", texts)
        self.assertIn("Main translation", texts)
        self.assertIn("Bonjour, j'ai bien reçu votre message hier.", texts)
        self.assertIn("Alternatives", texts)
        self.assertIn("Diff", texts)

        # All five alternatives + italic meaning checks present.
        alt_start = texts.index("Alternatives") + 1
        alt_paras = paras[alt_start : alt_start + 5]
        self.assertEqual(len(alt_paras), 5)
        for idx, para in enumerate(alt_paras, start=1):
            self.assertTrue(para.text.startswith("{}.".format(idx)))
            italic_runs = [r.text for r in para.runs if r.italic]
            self.assertEqual(len(italic_runs), 1)
            self.assertTrue(italic_runs[0].startswith("\u2014 "))

        # Proofreading inline diff uses Word strikethrough + bold runs.
        proof_para = paras[texts.index("English corrections") + 1]
        self.assertEqual(
            [r.text for r in proof_para.runs if r.font.strike],
            ["Helo", "recieved", "yestarday"],
        )
        self.assertEqual(
            [r.text for r in proof_para.runs if r.bold],
            ["Hello", "received", "yesterday"],
        )

        # Trailing inline diff paragraph also has Word strikethrough + bold runs.
        diff_para = paras[texts.index("Diff") + 2]
        self.assertTrue(any(r.font.strike for r in diff_para.runs))
        self.assertTrue(any(r.bold for r in diff_para.runs))

    def test_real_docx_without_proofreading_omits_english_corrections(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plain_sheet.docx")
            plume.export_result_to_docx(
                path,
                "Good morning!",
                _sample_result(),
            )
            doc = plume._docx.Document(path)
        texts = [p.text for p in doc.paragraphs]
        self.assertNotIn("English corrections", texts)
        self.assertFalse(any(t.startswith("Situation:") for t in texts))
        self.assertIn("Diff", texts)

    def test_real_docx_strips_xml_illegal_control_chars_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ctrl.docx")
            result = _sample_result()
            result["main_translation"] = "Bonjour\x00\x07 ami"
            plume.export_result_to_docx(path, "Hello\x0b friend", result)
            doc = plume._docx.Document(path)
        joined = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Hello friend", joined)
        self.assertIn("Bonjour ami", joined)


# --- 6. App wiring & plume.spec tests ---------------------------------------

@GUI
class TestAppDocxWiring(unittest.TestCase):
    def _fake_app(self):
        app = types.SimpleNamespace(
            _import_busy=False,
            _current_main="Bonjour tout le monde",
            _current_result=_sample_result(),
            _result_source_text="Hello everyone",
            _result_situation="Friendly greeting",
            _pre_correction_text="Helo everyone",
            advisory=types.SimpleNamespace(
                text="",
                shown=False,
                configure=None,
                grid=None,
            ),
            _begin_file_import=mock.Mock(),
        )
        app.advisory.configure = lambda **kw: setattr(
            app.advisory, "text", kw.get("text", "")
        )
        app.advisory.grid = lambda: setattr(app.advisory, "shown", True)
        return app

    def test_open_source_file_uses_docx_gated_filetypes(self):
        app = self._fake_app()
        with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                mock.patch.object(plume, "_docx", None), \
                mock.patch.object(
                    plume.filedialog, "askopenfilename", return_value=""
                ) as ask:
            plume.PlumeApp._open_source_file(app)
        self.assertEqual(
            ask.call_args.kwargs["filetypes"],
            [("Text and Markdown", "*.txt *.md"), ("All files", "*.*")],
        )

    def test_export_current_result_dispatches_docx_and_md(self):
        app = self._fake_app()
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = os.path.join(tmp, "out.docx")
            md_path = os.path.join(tmp, "out.md")

            with mock.patch.object(
                plume.filedialog, "asksaveasfilename", return_value=docx_path
            ), mock.patch.object(plume, "export_result_to_docx") as exp_docx:
                plume.PlumeApp._export_current_result(app)
            exp_docx.assert_called_once()
            args, kwargs = exp_docx.call_args
            self.assertEqual(args[0], docx_path)
            self.assertEqual(args[1], "Hello everyone")
            self.assertEqual(args[2]["main_translation"], "Bonjour tout le monde")
            self.assertEqual(kwargs["situation"], "Friendly greeting")
            self.assertEqual(kwargs["pre_correction"], "Helo everyone")

            with mock.patch.object(
                plume.filedialog, "asksaveasfilename", return_value=md_path
            ):
                plume.PlumeApp._export_current_result(app)
            self.assertTrue(os.path.isfile(md_path))
            with open(md_path, "r", encoding="utf-8") as fh:
                self.assertIn("Bonjour tout le monde", fh.read())

    def test_export_current_result_surfaces_missing_docx_advisory(self):
        app = self._fake_app()
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = os.path.join(tmp, "out.docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                    mock.patch.object(plume, "_docx", None), \
                    mock.patch.object(
                        plume.filedialog, "asksaveasfilename", return_value=docx_path
                    ):
                plume.PlumeApp._export_current_result(app)
        self.assertTrue(app.advisory.shown)
        self.assertIn("pip install python-docx", app.advisory.text)


class TestBuildSpecDocx(unittest.TestCase):
    SPEC = (ROOT / "plume.spec").read_text(encoding="utf-8")

    def test_spec_bundles_python_docx_and_keeps_pystray_guard(self):
        self.assertIn("import pystray", self.SPEC)
        self.assertIn("pystray._win32", self.SPEC)
        self.assertIn("import docx", self.SPEC)
        self.assertIn('collect_data_files("docx")', self.SPEC)
        line = next(
            l for l in self.SPEC.splitlines() if l.startswith("hiddenimports")
        )
        self.assertIn('"docx"', line)
        self.assertIn('"pystray._win32"', line)

    def test_spec_stops_with_clear_error_when_docx_missing(self):
        guard = self.SPEC[
            self.SPEC.index("try:\n    import docx") : self.SPEC.index("docx_datas")
        ]
        with mock.patch.dict(sys.modules, {"docx": None}):
            with self.assertRaises(SystemExit) as ctx:
                exec(compile(guard, "plume.spec", "exec"), {})
        self.assertIn("python-docx", str(ctx.exception))
        self.assertIn("pip install", str(ctx.exception))


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "1.99")


if __name__ == "__main__":
    unittest.main()
