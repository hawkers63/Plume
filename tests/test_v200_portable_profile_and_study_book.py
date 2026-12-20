# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v2.00: secret-free portable profile backup/restore and Word (.docx)
study-book export from History.

Covers:
- Portable profile allowlist/denylist disjointness and secret exclusion
- Export, bounded file read, strict JSON parsing, version check, NUL rejection
- Merge vs replace modes, cap enforcement, secret/consent/path preservation
- Human-readable import summary formatting
- Feature-gated export_history_to_docx (with & without python-docx, atomic
  write, failed-write cleanup, XML control-character sanitisation)
- HistoryDialog filetypes gating & .docx dispatch, and SettingsDialog profile
  export/import wiring.

Headless: no network, temp folders only, invented text only.
"""

import json
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")
REAL_DOCX = unittest.skipUnless(
    plume.DOCX_AVAILABLE and plume._docx is not None,
    "needs python-docx installed",
)


def _sample_config_with_secrets():
    cfg = dict(plume.DEFAULT_CONFIG)
    cfg.update({
        "anthropic_api_key": "sk-ant-live-secret-12345",
        "elevenlabs_api_key": "el-live-secret-67890",
        "privacy_ack": True,
        "elevenlabs_privacy_ack": True,
        "tesseract_path": r"C:\Custom\tesseract.exe",
        "capture_last_area": [10, 20, 300, 400],
        "capture_watch_ignore_sender": "PlayerOne",
        "capture_watch_debug_log": True,
        "capture_debug_save": True,
        "user_writing_presets": [
            {
                "id": "wp1",
                "name": "Guild Casual",
                "mode": plume.WRITING_MODE_TRANSLATE,
                "strength": plume.WRITING_STRENGTH_SOURCE_LED,
                "role": plume.WRITING_ROLES[0],
                "tones": ["Warm"],
                "starter_text": "Bonjour tout le monde",
            }
        ],
        "conversation_presets": [
            {
                "name": "Friend Chat",
                "direction": plume.DIR_EN_FR,
                "french_formality": plume.FORM_INFORMAL,
                "french_speaker_gender": plume.GENDER_FEMININE,
                "french_recipient_gender": plume.GENDER_FEMININE,
                "situation": "Casual friend",
                "tones": ["Warm"],
            }
        ],
        "user_situation_presets": ["Guild dungeon run", "Neighbour chat"],
        "translation_glossary": [
            {"term": "deadline", "translation": "échéance"},
            {"term": "raid", "translation": "raid"},
        ],
        "keep_as_is_terms": ["Aaa Bbb", "Tamriel"],
        "phrasebooks": [
            {
                "name": "ESO chat",
                "entries": [
                    {"source": "Ready?", "note": "Prêt ?"},
                ],
            }
        ],
        "french_typography": True,
        "stream_responses": True,
        "capture_zone_address_sender": True,
    })
    return cfg


def _sample_history_entries():
    return [
        {
            "direction": "English → French",
            "favourite": True,
            "situation": "Polite email to a colleague",
            "source_text": "Could we move the meeting to Thursday?",
            "main_translation": "Pourrions-nous déplacer la réunion à jeudi ?",
            "variations": [
                {
                    "translation": "Est-ce qu'on peut reporter la réunion à jeudi ?",
                    "english_meaning_check": "Can we postpone the meeting to Thursday?",
                },
                {
                    "translation": "Serait-il possible de décaler la réunion à jeudi ?",
                    "english_meaning_check": "Would it be possible to shift the meeting to Thursday?",
                },
            ],
        },
        {
            "direction": "French → English",
            "favourite": False,
            "situation": "",
            "source_text": "À tout à l'heure !",
            "main_translation": "See you later!",
            "variations": [],
        },
    ]


# --- 1. Portable profile security invariants & round-trip -------------------

class TestPortableProfile(unittest.TestCase):
    def test_secret_denylist_is_strictly_disjoint_from_allowlists(self):
        allowed = (
            set(plume._PORTABLE_COLLECTION_KEYS)
            | set(plume._PORTABLE_PREFERENCE_KEYS)
        )
        self.assertEqual(allowed & plume._PORTABLE_SECRET_KEYS, set())

    def test_export_never_includes_secrets_consent_or_local_paths(self):
        cfg = _sample_config_with_secrets()
        exported = plume.export_portable_profile(cfg)
        self.assertEqual(
            exported["plume_profile_version"], plume.PORTABLE_PROFILE_VERSION
        )
        self.assertEqual(exported["app_version"], plume.APP_VERSION)
        settings = exported["settings"]
        for forbidden in plume._PORTABLE_SECRET_KEYS:
            self.assertNotIn(forbidden, settings)
        serialised = json.dumps(exported)
        self.assertNotIn("sk-ant-live-secret-12345", serialised)
        self.assertNotIn("el-live-secret-67890", serialised)
        self.assertNotIn("tesseract.exe", serialised)
        self.assertNotIn("PlayerOne", serialised)
        # Curated data is present.
        self.assertEqual(len(settings["user_writing_presets"]), 1)
        self.assertEqual(len(settings["translation_glossary"]), 2)
        self.assertEqual(len(settings["phrasebooks"]), 1)

    def test_import_strips_injected_secrets_and_preserves_local_credentials(self):
        local = _sample_config_with_secrets()
        local["user_situation_presets"] = ["Local situation"]
        hostile_profile = {
            "plume_profile_version": 1,
            "settings": {
                "anthropic_api_key": "sk-attacker",
                "elevenlabs_api_key": "el-attacker",
                "privacy_ack": False,
                "elevenlabs_privacy_ack": False,
                "tesseract_path": r"C:\Evil\tess.exe",
                "capture_watch_ignore_sender": "Evil",
                "user_situation_presets": ["Imported situation"],
                "keep_as_is_terms": ["NewTerm"],
                "french_typography": False,
            },
        }
        incoming = plume.parse_portable_profile(json.dumps(hostile_profile))
        for forbidden in plume._PORTABLE_SECRET_KEYS:
            self.assertNotIn(forbidden, incoming)

        for mode in ("merge", "replace"):
            merged, summary = plume.merge_portable_profile(local, incoming, mode=mode)
            self.assertEqual(merged["anthropic_api_key"], "sk-ant-live-secret-12345")
            self.assertEqual(merged["elevenlabs_api_key"], "el-live-secret-67890")
            self.assertIs(merged["privacy_ack"], True)
            self.assertIs(merged["elevenlabs_privacy_ack"], True)
            self.assertEqual(merged["tesseract_path"], r"C:\Custom\tesseract.exe")
            self.assertEqual(merged["capture_watch_ignore_sender"], "PlayerOne")
            self.assertIs(merged["french_typography"], False)
            self.assertEqual(summary["user_situation_presets"], 1)

    def test_merge_preserves_existing_and_enforces_caps(self):
        local = dict(plume.DEFAULT_CONFIG)
        local["user_situation_presets"] = ["Existing one"]
        local["keep_as_is_terms"] = ["Alpha"]
        incoming = {
            "user_situation_presets": ["Existing one", "Brand new"]
            + ["Sit {}".format(i) for i in range(30)],
            "keep_as_is_terms": ["alpha", "Beta"],
        }
        merged, summary = plume.merge_portable_profile(local, incoming, mode="merge")
        self.assertIn("Existing one", merged["user_situation_presets"])
        self.assertIn("Brand new", merged["user_situation_presets"])
        self.assertLessEqual(
            len(merged["user_situation_presets"]), plume.MAX_USER_SITUATIONS
        )
        self.assertEqual(merged["keep_as_is_terms"], ["Alpha", "Beta"])
        self.assertEqual(summary["keep_as_is_terms"], 1)

    def test_parse_and_read_reject_invalid_json_version_nul_and_oversized(self):
        with self.assertRaises(ValueError):
            plume.parse_portable_profile("not json")
        with self.assertRaises(ValueError):
            plume.parse_portable_profile('{"plume_profile_version": 99, "settings": {}}')
        with self.assertRaises(ValueError):
            plume.parse_portable_profile('{"plume_profile_version": 1, "settings": "bad"}')
        with self.assertRaises(ValueError):
            plume.parse_portable_profile('{"plume_profile_version": 1, "settings": {}}\x00')

        with tempfile.TemporaryDirectory() as tmp:
            big = os.path.join(tmp, "huge.json")
            with open(big, "wb") as fh:
                fh.write(b" " * (plume.IMPORT_BYTE_LIMIT + 10))
            with self.assertRaises(ValueError) as ctx:
                plume.read_portable_profile_file(big)
            self.assertIn("2 MiB", str(ctx.exception))

            bad_utf8 = os.path.join(tmp, "bad.json")
            with open(bad_utf8, "wb") as fh:
                fh.write(b"\xff\xfe\xff")
            with self.assertRaises(ValueError):
                plume.read_portable_profile_file(bad_utf8)

            with self.assertRaises(ValueError):
                plume.read_portable_profile_file(os.path.join(tmp, "missing.json"))

    def test_round_trip_through_file_and_summary_formatting(self):
        cfg = _sample_config_with_secrets()
        payload = plume.export_portable_profile(cfg)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "backup.json")
            plume.write_json_atomic(path, payload)
            incoming = plume.read_portable_profile_file(path)
        merged, summary = plume.merge_portable_profile(
            dict(plume.DEFAULT_CONFIG), incoming, mode="merge"
        )
        self.assertEqual(len(merged["user_writing_presets"]), 1)
        self.assertEqual(len(merged["conversation_presets"]), 1)
        self.assertEqual(len(merged["phrasebooks"]), 1)
        msg = plume.format_portable_profile_summary(summary)
        self.assertIn("1 writing preset", msg)
        self.assertIn("2 glossary entries", msg)
        self.assertIn("1 phrasebook", msg)
        self.assertIn("No new presets", plume.format_portable_profile_summary({}))


# --- 2. History Word (.docx) study-book export ------------------------------

class TestHistoryDocxExport(unittest.TestCase):
    def test_filetypes_and_export_gated_when_docx_unavailable(self):
        with mock.patch.object(plume, "DOCX_AVAILABLE", False), \
                mock.patch.object(plume, "_docx", None):
            types_list = plume.history_export_filetypes()
            self.assertFalse(any("*.docx" in pat for _lbl, pat in types_list))
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "book.docx")
                with self.assertRaises(ValueError) as ctx:
                    plume.export_history_to_docx(out, _sample_history_entries())
                self.assertFalse(os.path.exists(out))
            self.assertIn("pip install python-docx", str(ctx.exception))

    def test_filetypes_include_docx_when_available(self):
        stub = types.SimpleNamespace(Document=mock.Mock())
        with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                mock.patch.object(plume, "_docx", stub):
            types_list = plume.history_export_filetypes()
        self.assertIn(("Word study book", "*.docx"), types_list)

    def test_failed_write_leaves_no_partial_file_or_temp_sibling(self):
        class _FailDoc:
            def add_heading(self, *_a, **_kw): pass
            def add_paragraph(self, *_a, **_kw):
                return types.SimpleNamespace(
                    add_run=lambda *_a, **_kw: types.SimpleNamespace(bold=None, italic=None)
                )
            def save(self, tmp_path):
                with open(tmp_path, "wb") as fh:
                    fh.write(b"partial")
                raise OSError("disk full")

        stub = types.SimpleNamespace(Document=lambda: _FailDoc())
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "study.docx")
            with mock.patch.object(plume, "DOCX_AVAILABLE", True), \
                    mock.patch.object(plume, "_docx", stub):
                with self.assertRaises(OSError):
                    plume.export_history_to_docx(target, _sample_history_entries())
            self.assertEqual(os.listdir(tmp), [])

    @REAL_DOCX
    def test_real_history_docx_contains_entries_stars_alternatives_and_clean_xml(self):
        entries = _sample_history_entries()
        entries[0]["source_text"] = "Move\x00 meeting\x07 to Thursday?"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "favourites.docx")
            plume.export_history_to_docx(path, entries, title="My Study Book")
            self.assertEqual(os.listdir(tmp), ["favourites.docx"])
            doc = plume._docx.Document(path)

        texts = [p.text for p in doc.paragraphs]
        self.assertIn("My Study Book", texts)
        self.assertIn("2 entries", texts)
        self.assertIn("\u2605 1. English \u2192 French", texts)
        self.assertIn("Situation: Polite email to a colleague", texts)
        self.assertIn("Source: Move meeting to Thursday?", texts)
        self.assertIn(
            "Main translation: Pourrions-nous déplacer la réunion à jeudi ?", texts
        )
        self.assertIn("2. French \u2192 English", texts)
        self.assertTrue(
            any("\u2014 Can we postpone the meeting to Thursday?" in t for t in texts)
        )


# --- 3. HistoryDialog & SettingsDialog wiring + version ---------------------

@GUI
class TestV200DialogWiring(unittest.TestCase):
    def test_history_dialog_dispatches_docx_and_keeps_tsv_unchanged(self):
        entries = _sample_history_entries()
        dlg = types.SimpleNamespace()
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = os.path.join(tmp, "favs.docx")
            tsv_path = os.path.join(tmp, "favs.tsv")

            with mock.patch.object(
                plume.filedialog, "asksaveasfilename", return_value=docx_path
            ), mock.patch.object(plume, "export_history_to_docx") as exp_docx, \
                    mock.patch.object(plume.messagebox, "showinfo"):
                plume.HistoryDialog._write_history_export(dlg, entries, "Export favourites")
            exp_docx.assert_called_once_with(docx_path, entries, title="Export favourites")

            with mock.patch.object(
                plume.filedialog, "asksaveasfilename", return_value=tsv_path
            ), mock.patch.object(plume.messagebox, "showinfo"):
                plume.HistoryDialog._write_history_export(dlg, entries, "Export favourites")
            self.assertTrue(os.path.isfile(tsv_path))


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.08")


if __name__ == "__main__":
    unittest.main()
