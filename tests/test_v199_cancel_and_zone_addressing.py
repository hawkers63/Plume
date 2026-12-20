# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.99: non-destructive translation cancel, zone + @Name addressing, and
release-exe build pipeline fix.

Covers sanitise_chat_sender, chat_sender_of, format_zone_addressed_reply
(copy-time only, channel gating, double-prefix guard, ESO 350-char word trim),
capture_zone_address_sender config coercion, non-destructive
_cancel_active_translation (preserves draft, signals _http_cancel, restores
partial streaming preview), QuickComposeBar @Name toggle pill, ShortcutsDialog
Esc entry, and .github/workflows/build-exe.yml python-docx installation guard.

Headless: no network, temp folders only, invented names/text only.
"""

import json
import pathlib
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


# --- 1. Zone chat sender sanitisation & copy-time @Name addressing ----------

class TestZoneAddressingHelpers(unittest.TestCase):
    def test_sanitise_chat_sender_accepts_clean_handles_and_two_word_names(self):
        self.assertEqual(plume.sanitise_chat_sender("PlayerOne"), "PlayerOne")
        self.assertEqual(plume.sanitise_chat_sender("@Player_One"), "Player_One")
        self.assertEqual(plume.sanitise_chat_sender("  Aaa Bbb  "), "Aaa Bbb")
        self.assertEqual(plume.sanitise_chat_sender("Jean-Luc.99"), "Jean-Luc.99")

    def test_sanitise_chat_sender_rejects_ocr_noise_and_unsafe_strings(self):
        for bad in (
            "",
            " ",
            None,
            123,
            "A",
            "7onc:",
            "Bad|Name",
            "Line1\nLine2",
            "slash/cmd",
            "back\\slash",
            "@" * 4,
            "A" * 40,
            "One Two Three Words",
        ):
            self.assertEqual(plume.sanitise_chat_sender(bad), "", repr(bad))

    def test_chat_sender_of_extracts_sanitised_sender_from_zone_label(self):
        self.assertEqual(
            plume.chat_sender_of("[PlayerOne] zone: Salut tout le monde !"),
            "PlayerOne",
        )
        self.assertEqual(
            plume.chat_sender_of("[Aaa Bbb] 7onc: Besoin d'aide ?"),
            "Aaa Bbb",
        )
        self.assertEqual(plume.chat_sender_of("Just plain French text"), "")

    def test_format_zone_addressed_reply_respects_enabled_and_channel(self):
        # Off by default -> unchanged.
        self.assertEqual(
            plume.format_zone_addressed_reply(
                "Merci beaucoup !", "PlayerOne", channel="zone", enabled=False
            ),
            "Merci beaucoup !",
        )
        # Say / yell / empty channel -> never prefixed even when enabled.
        for ch in ("", "say", "yell", "unknown"):
            self.assertEqual(
                plume.format_zone_addressed_reply(
                    "Merci !", "PlayerOne", channel=ch, enabled=True
                ),
                "Merci !",
            )
        # Zone / group / guild / officer -> prefixed cleanly.
        for ch in ("zone", "group", "guild", "officer", "ZONE"):
            self.assertEqual(
                plume.format_zone_addressed_reply(
                    "Merci beaucoup !", "PlayerOne", channel=ch, enabled=True
                ),
                "@PlayerOne Merci beaucoup !",
            )

    def test_format_zone_addressed_reply_avoids_double_prefix(self):
        self.assertEqual(
            plume.format_zone_addressed_reply(
                "@PlayerOne Merci !", "PlayerOne", channel="zone", enabled=True
            ),
            "@PlayerOne Merci !",
        )
        self.assertEqual(
            plume.format_zone_addressed_reply(
                "@playerone salut !", "PlayerOne", channel="zone", enabled=True
            ),
            "@playerone salut !",
        )

    def test_format_zone_addressed_reply_trims_cleanly_to_eso_limit(self):
        long_reply = " ".join(["bonjour"] * 60)  # > 350 chars
        out = plume.format_zone_addressed_reply(
            long_reply, "PlayerOne", channel="zone", enabled=True, max_chars=350
        )
        self.assertTrue(out.startswith("@PlayerOne "))
        self.assertLessEqual(len(out), 350)
        # Whole-word trim: does not cut mid-"bonjour".
        self.assertTrue(out.endswith("bonjour"))

    def test_format_zone_addressed_reply_ignores_garbled_sender(self):
        self.assertEqual(
            plume.format_zone_addressed_reply(
                "Salut !", "Bad|OCR:Name", channel="zone", enabled=True
            ),
            "Salut !",
        )


# --- 2. Config key & Shortcuts reference ------------------------------------

class TestV199ConfigAndShortcuts(unittest.TestCase):
    def test_capture_zone_address_sender_defaults_false_and_matches_example(self):
        self.assertIs(plume.DEFAULT_CONFIG["capture_zone_address_sender"], False)
        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8")
        )
        self.assertIn("capture_zone_address_sender", example)
        self.assertIs(example["capture_zone_address_sender"], False)

    def test_load_config_coerces_capture_zone_address_sender(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(plume, "config_dir", return_value=tmp):
                cfg = dict(plume.DEFAULT_CONFIG, capture_zone_address_sender=True)
                plume.save_config(cfg)
                loaded, err = plume.load_config()
                self.assertIsNone(err)
                self.assertIs(loaded["capture_zone_address_sender"], True)

                raw = dict(plume.DEFAULT_CONFIG, capture_zone_address_sender="invalid")
                with open(plume.config_path(), "w", encoding="utf-8") as fh:
                    json.dump(raw, fh)
                loaded2, _ = plume.load_config()
                self.assertIs(loaded2["capture_zone_address_sender"], False)

    def test_shortcuts_include_esc_cancel(self):
        pairs = dict(plume.KEYBOARD_SHORTCUTS)
        self.assertIn("Esc", pairs)
        self.assertIn("cancel", pairs["Esc"].lower())


# --- 3. Non-destructive in-flight translation cancel & compose wiring -------

@GUI
class TestV199AppCancelAndCompose(unittest.TestCase):
    def _fake_app(self):
        events = []
        cancel_ev = threading.Event()
        app = types.SimpleNamespace(
            _translating_active=True,
            _request_id=7,
            _stream_preview_rid=7,
            _current_main="Previous translation",
            _http_cancel=cancel_ev,
            _set_primary_text=lambda txt: events.append(("primary", txt)),
            _clear_quick_followup=mock.Mock(),
            _refresh_status=mock.Mock(),
            translate_btn=types.SimpleNamespace(
                configure=mock.Mock(), grid=mock.Mock(), grid_remove=mock.Mock()
            ),
            cancel_translate_btn=types.SimpleNamespace(
                grid=mock.Mock(), grid_remove=mock.Mock()
            ),
            correct_btn=types.SimpleNamespace(configure=mock.Mock()),
            reply_btn=types.SimpleNamespace(configure=mock.Mock()),
            use_as_input_btn=types.SimpleNamespace(configure=mock.Mock()),
            input_box=types.SimpleNamespace(delete=mock.Mock()),
            situation_entry=types.SimpleNamespace(delete=mock.Mock()),
        )
        app._new_http_cancel = lambda: plume.PlumeApp._new_http_cancel(app)
        app._restore_stream_preview_if_needed = (
            lambda rid: plume.PlumeApp._restore_stream_preview_if_needed(app, rid)
        )
        return app, cancel_ev, events

    def test_cancel_active_translation_keeps_draft_and_cancels_stream(self):
        app, old_cancel, events = self._fake_app()
        plume.PlumeApp._cancel_active_translation(app)

        self.assertFalse(app._translating_active)
        self.assertEqual(app._request_id, 8)  # old rid=7 is now stale
        self.assertTrue(old_cancel.is_set())  # active stream/retry aborted
        self.assertIsNot(app._http_cancel, old_cancel)
        # Partial preview restored to prior translation.
        self.assertEqual(events, [("primary", "Previous translation")])
        self.assertIsNone(app._stream_preview_rid)
        # Draft widgets were NEVER cleared.
        app.input_box.delete.assert_not_called()
        app.situation_entry.delete.assert_not_called()
        # Cancel button hidden and Translate restored.
        app.cancel_translate_btn.grid_remove.assert_called_once()
        app.translate_btn.grid.assert_called_once()
        app.translate_btn.configure.assert_called_once_with(
            state="normal", text="Translate"
        )
        app._refresh_status.assert_called_once_with(state="Translation cancelled.")

    def test_cancel_is_noop_when_idle(self):
        app, old_cancel, events = self._fake_app()
        app._translating_active = False
        plume.PlumeApp._cancel_active_translation(app)
        self.assertFalse(old_cancel.is_set())
        self.assertEqual(app._request_id, 7)
        self.assertEqual(events, [])

    def test_compose_delivered_applies_copy_time_at_name_when_enabled(self):
        copied = []
        banner_calls = []
        thread = plume.ConversationThread()
        app = types.SimpleNamespace(
            _compose_id=3,
            config_data=dict(plume.DEFAULT_CONFIG, privacy_ack=True),
            _watch_last_copied_reply="",
            _thread=thread,
            _compose_close=mock.Mock(),
            _copy=copied.append,
            _show_quick_reply_banner=lambda *a, **kw: banner_calls.append((a, kw)),
        )
        payload = ("ok", {"french": "Merci beaucoup !", "english": "Thank you very much!"})
        plume.PlumeApp._compose_delivered(
            app, 3, payload, address_info=("PlayerOne", "zone", True)
        )
        self.assertEqual(copied, ["@PlayerOne Merci beaucoup !"])
        self.assertEqual(app._watch_last_copied_reply, "@PlayerOne Merci beaucoup !")
        self.assertEqual(banner_calls[0][1]["reply_french"], "@PlayerOne Merci beaucoup !")
        # Thread memory keeps un-prefixed French text.
        ctx_cfg = dict(app.config_data, privacy_ack=True)
        lines = thread.context(ctx_cfg)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["text"], "Merci beaucoup !")
        self.assertNotIn("@PlayerOne", lines[0]["text"])

    def test_compose_delivered_leaves_reply_unprefixed_when_disabled(self):
        copied = []
        app = types.SimpleNamespace(
            _compose_id=4,
            config_data=dict(plume.DEFAULT_CONFIG),
            _watch_last_copied_reply="",
            _thread=plume.ConversationThread(),
            _compose_close=mock.Mock(),
            _copy=copied.append,
            _show_quick_reply_banner=mock.Mock(),
        )
        payload = ("ok", {"french": "Salut !", "english": "Hi!"})
        plume.PlumeApp._compose_delivered(
            app, 4, payload, address_info=("PlayerOne", "zone", False)
        )
        self.assertEqual(copied, ["Salut !"])


# --- 4. Release build-exe workflow dependency guard & version ---------------

class TestBuildExeWorkflowGuard(unittest.TestCase):
    def test_build_exe_workflow_installs_all_spec_guarded_packages(self):
        workflow = (ROOT / ".github" / "workflows" / "build-exe.yml").read_text(
            encoding="utf-8"
        )
        for pkg in ("pyinstaller", "pystray", "Pillow", "python-docx"):
            self.assertIn(pkg, workflow)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.07")


if __name__ == "__main__":
    unittest.main()
