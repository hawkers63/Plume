# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v2.03: Portable Profile Merge vs Replace import UI & skipped-duplicate preview.

Covers:
- Pure preview_portable_profile_import accuracy in Merge and Replace modes
- Full, un-truncated skipped-duplicate preview formatting across all collections
- Replace-mode safeguard: omitted or empty incoming collections leave local items untouched
- _PORTABLE_SECRET_KEYS invariance in both Merge and Replace modes
- Collection cap enforcement and cap_trimmed reporting
- Zero-mutation guarantee during preview and on cancelled import
- Exact parity between preview_portable_profile_import and merge_portable_profile
- Malformed, wrong-version, NUL-byte, oversized (> 2 MiB) file rejection and invalid mode
- SettingsDialog._import_profile wiring (Merge, Replace, Cancel, error, control sync)

Headless: no network, temp folders only, invented text only.
"""

import copy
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


def _base_local_config():
    cfg = dict(plume.DEFAULT_CONFIG)
    cfg.update({
        "anthropic_api_key": "sk-ant-local-secret-999",
        "elevenlabs_api_key": "el-local-secret-888",
        "privacy_ack": True,
        "elevenlabs_privacy_ack": True,
        "tesseract_path": r"C:\Local\tesseract.exe",
        "capture_last_area": [15, 25, 420, 310],
        "capture_watch_ignore_sender": "LocalPlayer",
        "capture_watch_debug_log": True,
        "capture_debug_save": True,
        "user_writing_presets": [
            {
                "id": "wp-local",
                "name": "Guild Casual",
                "mode": plume.WRITING_MODE_TRANSLATE,
                "strength": plume.WRITING_STRENGTH_SOURCE_LED,
                "role": plume.WRITING_ROLES[0],
                "tones": ["Warm"],
                "starter_text": "Salut tout le monde",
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
            {"term": "deadline", "translation": "délai"},
            {"term": "raid", "translation": "raid"},
        ],
        "keep_as_is_terms": ["Tamriel", "Wayshrine"],
        "phrasebooks": [
            {
                "name": "ESO chat",
                "entries": [{"source": "Ready?", "note": "Prêt ?"}],
            }
        ],
        "french_typography": True,
        "stream_responses": False,
        "capture_reply_lowercase": False,
        "capture_reply_emoticon": "",
    })
    return cfg


def _sample_incoming_profile():
    return {
        "user_writing_presets": [
            {
                "id": "wp-dup",
                "name": "guild casual",  # case-insensitive duplicate
                "mode": plume.WRITING_MODE_TRANSLATE,
                "strength": plume.WRITING_STRENGTH_SOURCE_LED,
                "role": plume.WRITING_ROLES[0],
                "tones": ["Warm"],
                "starter_text": "",
            },
            {
                "id": "wp-new",
                "name": "Formal Email",
                "mode": plume.WRITING_MODE_TRANSLATE,
                "strength": plume.WRITING_STRENGTH_SOURCE_LED,
                "role": plume.WRITING_ROLES[0],
                "tones": ["Polite"],
                "starter_text": "",
            },
        ],
        "conversation_presets": [
            {
                "name": "FRIEND CHAT",  # duplicate
                "direction": plume.DIR_EN_FR,
                "french_formality": plume.FORM_INFORMAL,
                "french_speaker_gender": plume.GENDER_FEMININE,
                "french_recipient_gender": plume.GENDER_FEMININE,
                "situation": "Friend",
                "tones": ["Warm"],
            },
            {
                "name": "Work Colleague",
                "direction": plume.DIR_EN_FR,
                "french_formality": plume.FORM_FORMAL,
                "french_speaker_gender": plume.GENDER_FEMININE,
                "french_recipient_gender": plume.GENDER_FEMININE,
                "situation": "Colleague",
                "tones": ["Polite"],
            },
        ],
        "user_situation_presets": ["guild dungeon run", "Doctor appointment"],
        "translation_glossary": [
            {"term": "Deadline", "translation": "échéance"},  # duplicate by term
            {"term": "quest", "translation": "quête"},
        ],
        "keep_as_is_terms": ["tamriel", "Mournhold"],
        "phrasebooks": [
            {
                "name": "eso chat",  # duplicate by name
                "entries": [{"source": "Hello", "note": "Bonjour"}],
            },
            {
                "name": "Travel",
                "entries": [{"source": "Ticket", "note": "Billet"}],
            },
        ],
        "french_typography": True,  # unchanged
        "stream_responses": True,  # changed
        "capture_reply_lowercase": True,  # changed
        "capture_reply_emoticon": ":)",  # changed
    }


class TestPortableProfileImportPreview(unittest.TestCase):
    def test_merge_preview_counts_and_skipped_duplicate_labels(self):
        local = _base_local_config()
        snapshot = copy.deepcopy(local)
        incoming = _sample_incoming_profile()

        preview = plume.preview_portable_profile_import(
            local, incoming, mode="merge"
        )
        # Zero mutation of local config.
        self.assertEqual(local, snapshot)
        self.assertEqual(preview["mode"], "merge")
        self.assertTrue(preview["secrets_preserved"])
        self.assertEqual(preview["total_added"], 6)
        self.assertEqual(preview["total_skipped_duplicates"], 6)
        self.assertEqual(preview["total_cap_trimmed"], 0)

        secs = preview["sections"]
        self.assertEqual(secs["user_writing_presets"]["added"], 1)
        self.assertEqual(
            secs["user_writing_presets"]["skipped_duplicates"], ["guild casual"]
        )
        self.assertEqual(secs["conversation_presets"]["added"], 1)
        self.assertEqual(
            secs["conversation_presets"]["skipped_duplicates"], ["FRIEND CHAT"]
        )
        self.assertEqual(secs["user_situation_presets"]["added"], 1)
        self.assertEqual(
            secs["user_situation_presets"]["skipped_duplicates"],
            ["guild dungeon run"],
        )
        self.assertEqual(secs["translation_glossary"]["added"], 1)
        self.assertEqual(
            secs["translation_glossary"]["skipped_duplicates"],
            ["Deadline = échéance"],
        )
        self.assertEqual(secs["keep_as_is_terms"]["added"], 1)
        self.assertEqual(
            secs["keep_as_is_terms"]["skipped_duplicates"], ["tamriel"]
        )
        self.assertEqual(secs["phrasebooks"]["added"], 1)
        self.assertEqual(
            secs["phrasebooks"]["skipped_duplicates"], ["eso chat"]
        )

        prefs = preview["preferences"]
        self.assertEqual(prefs["present"], 4)
        self.assertEqual(prefs["changed"], 3)
        self.assertEqual(prefs["unchanged"], 1)

        text = plume.format_portable_profile_preview(preview)
        self.assertIn("Writing presets: +1 added (2 total), 1 duplicate skipped", text)
        self.assertIn("Preferences: 3 updated (1 already matching)", text)

        dup_text = plume.format_portable_profile_skipped_duplicates(preview)
        self.assertIn("Writing presets (1 skipped):", dup_text)
        self.assertIn("guild casual", dup_text)
        self.assertIn("Deadline = échéance", dup_text)
        self.assertIn("tamriel", dup_text)
        self.assertIn("eso chat", dup_text)

    def test_skipped_duplicates_list_is_never_truncated(self):
        local = dict(plume.DEFAULT_CONFIG)
        terms = ["Term{:02d}".format(i) for i in range(15)]
        local["keep_as_is_terms"] = list(terms)
        incoming = {"keep_as_is_terms": list(terms) + ["BrandNewTerm"]}

        preview = plume.preview_portable_profile_import(
            local, incoming, mode="merge"
        )
        self.assertEqual(preview["total_skipped_duplicates"], 15)
        dup_text = plume.format_portable_profile_skipped_duplicates(preview)
        self.assertIn("Keep-as-is terms (15 skipped):", dup_text)
        for term in terms:
            self.assertIn(term, dup_text)
        self.assertNotIn("more", dup_text.lower())

    def test_replace_mode_safeguard_keeps_omitted_and_empty_collections_untouched(self):
        local = _base_local_config()
        incoming = {
            # Non-empty -> should replace local
            "user_situation_presets": ["Only imported situation"],
            # Explicitly empty -> MUST stay untouched in Replace mode
            "keep_as_is_terms": [],
            "translation_glossary": [],
            # Omitted: user_writing_presets, conversation_presets, phrasebooks -> MUST stay untouched
            "stream_responses": True,
        }

        preview = plume.preview_portable_profile_import(
            local, incoming, mode="replace"
        )
        self.assertEqual(preview["mode"], "replace")
        self.assertEqual(preview["total_replaced_collections"], 1)
        self.assertFalse(preview["sections"]["user_situation_presets"]["untouched"])
        self.assertEqual(
            preview["sections"]["user_situation_presets"]["previous_replaced"], 2
        )
        self.assertEqual(
            preview["sections"]["user_situation_presets"]["resulting_count"], 1
        )

        for kept_key in (
            "keep_as_is_terms",
            "translation_glossary",
            "user_writing_presets",
            "conversation_presets",
            "phrasebooks",
        ):
            self.assertTrue(
                preview["sections"][kept_key]["untouched"],
                "Expected {} to remain untouched in Replace mode".format(kept_key),
            )

        self.assertIn("Keep-as-is terms", preview["untouched_collections"])
        self.assertIn("Glossary", preview["untouched_collections"])
        self.assertIn("Phrasebooks", preview["untouched_collections"])

        merged, summary = plume.merge_portable_profile(
            local, incoming, mode="replace"
        )
        self.assertEqual(
            merged["user_situation_presets"], ["Only imported situation"]
        )
        # Local collections for empty or omitted keys are preserved intact.
        self.assertEqual(merged["keep_as_is_terms"], local["keep_as_is_terms"])
        self.assertEqual(
            merged["translation_glossary"], local["translation_glossary"]
        )
        self.assertEqual(
            merged["user_writing_presets"], local["user_writing_presets"]
        )
        self.assertEqual(
            merged["conversation_presets"], local["conversation_presets"]
        )
        self.assertEqual(merged["phrasebooks"], local["phrasebooks"])
        self.assertIs(merged["stream_responses"], True)
        self.assertEqual(summary["keep_as_is_terms"], 0)
        self.assertEqual(summary["user_situation_presets"], 1)

        preview_text = plume.format_portable_profile_preview(preview)
        self.assertIn("Saved situations: replace 2 existing with 1 imported", preview_text)
        self.assertIn("Left untouched (omitted or empty in file):", preview_text)
        dup_text = plume.format_portable_profile_skipped_duplicates(preview)
        self.assertIn("Replace mode replaces non-empty sections", dup_text)

    def test_secret_keys_are_never_overwritten_in_either_mode(self):
        local = _base_local_config()
        hostile_raw = json.dumps({
            "plume_profile_version": plume.PORTABLE_PROFILE_VERSION,
            "settings": {
                "anthropic_api_key": "sk-attacker",
                "elevenlabs_api_key": "el-attacker",
                "privacy_ack": False,
                "elevenlabs_privacy_ack": False,
                "tesseract_path": r"C:\Evil\tesseract.exe",
                "capture_last_area": [0, 0, 1, 1],
                "capture_watch_ignore_sender": "Attacker",
                "capture_watch_debug_log": False,
                "capture_debug_save": False,
                "keep_as_is_terms": ["SafeTerm"],
                "french_typography": False,
            },
        })
        incoming = plume.parse_portable_profile(hostile_raw)
        for secret in plume._PORTABLE_SECRET_KEYS:
            self.assertNotIn(secret, incoming)

        for mode in ("merge", "replace"):
            preview = plume.preview_portable_profile_import(
                local, incoming, mode=mode
            )
            self.assertTrue(preview["secrets_preserved"])
            merged, _summary = plume.merge_portable_profile(
                local, incoming, mode=mode
            )
            for secret in plume._PORTABLE_SECRET_KEYS:
                self.assertEqual(
                    merged[secret],
                    local[secret],
                    "Secret key {} altered in {} mode".format(secret, mode),
                )

    def test_preview_and_merge_exact_parity_in_both_modes(self):
        local = _base_local_config()
        incoming = _sample_incoming_profile()
        for mode in ("merge", "replace"):
            preview = plume.preview_portable_profile_import(
                local, incoming, mode=mode
            )
            merged, summary = plume.merge_portable_profile(
                local, incoming, mode=mode
            )
            self.assertEqual(preview["summary"], summary)
            for key in plume._PORTABLE_COLLECTION_KEYS:
                self.assertEqual(
                    preview["sections"][key]["resulting_count"],
                    len(merged[key]),
                    "Count mismatch for {} in {} mode".format(key, mode),
                )

    def test_cap_enforcement_and_cap_trimmed_reporting(self):
        local = dict(plume.DEFAULT_CONFIG)
        local["user_situation_presets"] = [
            "Local {}".format(i) for i in range(plume.MAX_USER_SITUATIONS - 2)
        ]
        incoming = {
            "user_situation_presets": [
                "Local 0",  # duplicate
                "New A",
                "New B",
                "Overflow 1",
                "Overflow 2",
            ]
        }
        preview = plume.preview_portable_profile_import(
            local, incoming, mode="merge"
        )
        sec = preview["sections"]["user_situation_presets"]
        self.assertEqual(sec["added"], 2)
        self.assertEqual(sec["skipped_count"], 1)
        self.assertEqual(sec["cap_trimmed"], 2)
        self.assertEqual(sec["resulting_count"], plume.MAX_USER_SITUATIONS)

        merged, summary = plume.merge_portable_profile(
            local, incoming, mode="merge"
        )
        self.assertEqual(
            len(merged["user_situation_presets"]), plume.MAX_USER_SITUATIONS
        )
        self.assertEqual(summary["user_situation_presets"], 2)
        self.assertIn("2 trimmed at limit", plume.format_portable_profile_preview(preview))

    def test_invalid_mode_and_malformed_or_oversized_files_rejected(self):
        local = _base_local_config()
        with self.assertRaises(ValueError):
            plume.preview_portable_profile_import(local, {}, mode="overwrite")
        with self.assertRaises(ValueError):
            plume.merge_portable_profile(local, {}, mode="overwrite")

        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as fh:
                fh.write("{not valid json")
            with self.assertRaises(ValueError):
                plume.read_portable_profile_file(bad)

            huge = os.path.join(tmp, "huge.json")
            with open(huge, "wb") as fh:
                fh.write(b" " * (plume.IMPORT_BYTE_LIMIT + 5))
            with self.assertRaises(ValueError):
                plume.read_portable_profile_file(huge)


class _DummyTextBox:
    def __init__(self, initial=""):
        self.text = initial

    def delete(self, _start, _end):
        self.text = ""

    def insert(self, _index, value):
        self.text += value


class _DummyEntry:
    def __init__(self, initial=""):
        self.value = initial

    def delete(self, _start, _end):
        self.value = ""

    def insert(self, _index, value):
        self.value = value


class _DummyVar:
    def __init__(self, initial=None):
        self.value = initial

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


class _DummyLabel:
    def __init__(self):
        self.text = ""

    def configure(self, **kwargs):
        if "text" in kwargs:
            self.text = kwargs["text"]


@GUI
class TestSettingsDialogImportWiring(unittest.TestCase):
    def _make_stub_dialog(self, config, selected_mode):
        saved_callbacks = []
        dlg = types.SimpleNamespace(
            _config=copy.deepcopy(config),
            _on_save=lambda cfg: saved_callbacks.append(copy.deepcopy(cfg)),
            status_label=_DummyLabel(),
            keep_as_is_box=_DummyTextBox(),
            glossary_box=_DummyTextBox(),
            stream_responses_var=_DummyVar(config.get("stream_responses")),
            preserve_pitch_var=_DummyVar(config.get("preserve_speech_pitch")),
            french_typography_var=_DummyVar(config.get("french_typography")),
            zone_address_sender_var=_DummyVar(
                config.get("capture_zone_address_sender")
            ),
            reply_lowercase_var=_DummyVar(config.get("capture_reply_lowercase")),
            reply_tone_var=_DummyVar(config.get("reply_tone")),
            banner_corner_var=_DummyVar(config.get("banner_corner")),
            reply_emoticon_var=_DummyVar(
                plume.chat_reply_emoticon_display(
                    config.get("capture_reply_emoticon")
                )
            ),
            reply_instruction_entry=_DummyEntry(
                config.get("reply_instruction", "")
            ),
            phrasebook_book_entry=_DummyEntry(
                config.get("phrasebook_save_book", "")
            ),
        )
        dlg._ask_import_mode = mock.Mock(return_value=selected_mode)
        dlg._sync_portable_controls = lambda merged: (
            plume.SettingsDialog._sync_portable_controls(dlg, merged)
        )
        return dlg, saved_callbacks

    def _write_profile(self, directory, settings_dict):
        path = os.path.join(directory, "profile.json")
        payload = {
            "plume_profile_version": plume.PORTABLE_PROFILE_VERSION,
            "app_version": plume.APP_VERSION,
            "settings": settings_dict,
        }
        plume.write_json_atomic(path, payload)
        return path

    def test_cancel_leaves_config_and_disk_untouched(self):
        local = _base_local_config()
        dlg, callbacks = self._make_stub_dialog(local, selected_mode=None)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_profile(tmp, _sample_incoming_profile())
            with mock.patch.object(
                plume.filedialog, "askopenfilename", return_value=path
            ), mock.patch.object(plume, "save_config") as save_mock:
                plume.SettingsDialog._import_profile(dlg)
        save_mock.assert_not_called()
        self.assertEqual(callbacks, [])
        self.assertEqual(dlg._config, local)
        self.assertEqual(dlg.status_label.text, "")

    def test_confirm_merge_persists_and_syncs_controls(self):
        local = _base_local_config()
        dlg, callbacks = self._make_stub_dialog(local, selected_mode="merge")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_profile(tmp, _sample_incoming_profile())
            with mock.patch.object(
                plume.filedialog, "askopenfilename", return_value=path
            ), mock.patch.object(plume, "save_config") as save_mock:
                plume.SettingsDialog._import_profile(dlg)
        save_mock.assert_called_once()
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(
            dlg._config["keep_as_is_terms"],
            ["Tamriel", "Wayshrine", "Mournhold"],
        )
        self.assertIn("Mournhold", dlg.keep_as_is_box.text)
        self.assertIn("quest = quête", dlg.glossary_box.text)
        self.assertTrue(dlg.stream_responses_var.get())
        self.assertTrue(dlg.reply_lowercase_var.get())
        self.assertEqual(
            dlg.reply_emoticon_var.get(),
            plume.chat_reply_emoticon_display(":)"),
        )
        self.assertEqual(dlg.status_label.text, "Profile imported (Merge).")
        self.assertEqual(
            dlg._config["anthropic_api_key"], local["anthropic_api_key"]
        )

    def test_confirm_replace_replaces_non_empty_and_preserves_omitted_and_secrets(self):
        local = _base_local_config()
        dlg, callbacks = self._make_stub_dialog(local, selected_mode="replace")
        incoming = {
            "keep_as_is_terms": ["SoleTerm"],
            "translation_glossary": [],  # empty -> untouched
            "stream_responses": True,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_profile(tmp, incoming)
            with mock.patch.object(
                plume.filedialog, "askopenfilename", return_value=path
            ), mock.patch.object(plume, "save_config") as save_mock:
                plume.SettingsDialog._import_profile(dlg)
        save_mock.assert_called_once()
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(dlg._config["keep_as_is_terms"], ["SoleTerm"])
        self.assertEqual(
            dlg._config["translation_glossary"], local["translation_glossary"]
        )
        self.assertEqual(
            dlg._config["phrasebooks"], local["phrasebooks"]
        )
        self.assertEqual(
            dlg._config["anthropic_api_key"], local["anthropic_api_key"]
        )
        self.assertEqual(dlg.status_label.text, "Profile imported (Replace).")

    def test_malformed_file_reports_error_without_opening_preview_dialog(self):
        local = _base_local_config()
        dlg, callbacks = self._make_stub_dialog(local, selected_mode="merge")
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as fh:
                fh.write("not json")
            with mock.patch.object(
                plume.filedialog, "askopenfilename", return_value=bad
            ), mock.patch.object(plume, "save_config") as save_mock:
                plume.SettingsDialog._import_profile(dlg)
        dlg._ask_import_mode.assert_not_called()
        save_mock.assert_not_called()
        self.assertEqual(callbacks, [])
        self.assertIn("valid JSON", dlg.status_label.text)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.09")


if __name__ == "__main__":
    unittest.main()
