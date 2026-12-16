# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.86 tests: direct same-area capture hotkey, local French detection,
general reply style instruction, single quiet auto-reply and the 10-second
non-focus-stealing banner.

Everything is mocked: no screen grab, no Tesseract, no network, no live
window. Names and phrases are invented. Run from the project root:

    python -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import plume  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def read_source(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


def quick_reply_json(
    incoming="Hi, can you help with the boss?",
    french="Salut ! Oui, j'arrive tout de suite.",
    english="Hi! Yes, I'm on my way right now.",
):
    return json.dumps({
        "incoming_english": incoming,
        "reply_french": french,
        "reply_english": english,
    })


class TestConfigAndCoercionV186(unittest.TestCase):
    def _roundtrip(self, raw):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                config = dict(plume.DEFAULT_CONFIG)
                config.update(raw)
                plume.save_config(config)
                return plume.load_config()[0]

    def test_defaults_are_opt_in_and_safe(self):
        self.assertIs(plume.DEFAULT_CONFIG["capture_hotkey_same_area"], False)
        self.assertIs(plume.DEFAULT_CONFIG["capture_quiet_reply"], False)
        self.assertEqual(plume.DEFAULT_CONFIG["reply_instruction"], "")
        self.assertEqual(plume.DEFAULT_CONFIG["capture_banner_seconds"], 10)

    def test_values_survive_save_and_load(self):
        config = self._roundtrip({
            "capture_hotkey_same_area": True,
            "capture_quiet_reply": True,
            "reply_instruction": "Friendly and concise; mention I am still learning French.",
            "capture_banner_seconds": 15,
        })
        self.assertIs(config["capture_hotkey_same_area"], True)
        self.assertIs(config["capture_quiet_reply"], True)
        self.assertEqual(
            config["reply_instruction"],
            "Friendly and concise; mention I am still learning French.",
        )
        self.assertEqual(config["capture_banner_seconds"], 15)

    def test_bad_values_are_coerced(self):
        config = self._roundtrip({
            "capture_hotkey_same_area": "yes",
            "capture_quiet_reply": 1,
            "reply_instruction": 123,
            "capture_banner_seconds": True,
        })
        self.assertIs(config["capture_hotkey_same_area"], False)
        self.assertIs(config["capture_quiet_reply"], False)
        self.assertEqual(config["reply_instruction"], "")
        self.assertEqual(config["capture_banner_seconds"], 10)

    def test_reply_instruction_collapses_lines_and_caps_length(self):
        raw = "  Friendly\n\tand   concise  "
        self.assertEqual(plume.coerce_reply_instruction(raw), "Friendly and concise")
        oversized = "a " * 200
        coerced = plume.coerce_reply_instruction(oversized)
        self.assertLessEqual(len(coerced), plume.REPLY_INSTRUCTION_MAX_CHARS)
        self.assertEqual(plume.coerce_reply_instruction(None), "")

    def test_banner_seconds_clamped_and_validated(self):
        self.assertEqual(plume.coerce_capture_banner_seconds(1), 3)
        self.assertEqual(plume.coerce_capture_banner_seconds(0), 3)
        self.assertEqual(plume.coerce_capture_banner_seconds(99), 30)
        self.assertEqual(plume.coerce_capture_banner_seconds("12"), 12)
        self.assertEqual(plume.coerce_capture_banner_seconds("not-a-number"), 10)
        self.assertEqual(plume.coerce_capture_banner_seconds(""), 10)
        self.assertEqual(plume.coerce_capture_banner_seconds(False), 10)
        self.assertEqual(plume.coerce_capture_banner_seconds(True), 10)

    def test_banner_geometry_places_bottom_right_and_clamps(self):
        self.assertEqual(
            plume.banner_geometry((1920, 1080), (430, 180)),
            (1470, 836),
        )
        self.assertEqual(
            plume.banner_geometry((300, 200), (430, 240)),
            (12, 12),
        )


class TestLooksLikeFrench(unittest.TestCase):
    def test_recognises_french_chat_with_and_without_labels(self):
        french_lines = (
            "[Corwen] says: Salut, tu veux faire un donjon ?",
            "[Lira] whispers: Bonjour, peux-tu m'aider pour le boss ?",
            "Merci beaucoup !",
            "Ça va ?",
            "Ca va ?",
            "Je suis desole, je dois partir maintenant.",
            "[Corwen] says: Besoin d'un heal pour le boss svp",
            "Pas de souci, bon jeu !",
            "À plus tard",
            "Tu parles anglais ?",
        )
        for line in french_lines:
            self.assertTrue(plume.looks_like_french(line), line)

    def test_rejects_english_chat_and_noise(self):
        non_french = (
            "",
            "   ",
            None,
            123,
            "+++ | ???",
            "20h30",
            "[Corwen] says: Anyone want to run a dungeon?",
            "[Corwen] says: Thanks for the help!",
            "[Corwen] says: Hello, how are you?",
            "[Corwen] says: Looking for group for trial",
            "[Corwen] says: Meet at the café after the boss",
            "[Corwen] says: WTB gold mats 10k",
            "[Corwen] says: gg ty",
            "[Corwen] says: Bonjour, speak English?",
        )
        for line in non_french:
            self.assertFalse(plume.looks_like_french(line), repr(line))

    def test_works_when_plume_ocr_is_unavailable(self):
        with mock.patch.object(plume, "_plume_ocr", None):
            self.assertTrue(
                plume.looks_like_french("[Corwen] says: Merci beaucoup !")
            )
            self.assertFalse(
                plume.looks_like_french("[Corwen] says: Thanks for the help!")
            )


class TestQuickReplyPromptAndParsing(unittest.TestCase):
    def test_custom_reply_instruction_included_in_both_prompts(self):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg["reply_instruction"] = "Keep it brief and mention I am learning French."
        ten_prompt = plume.build_reply_prompt(cfg, "Friendly")
        one_prompt = plume.build_quick_reply_prompt(cfg, "Brief")
        self.assertIn("Keep it brief and mention I am learning French.", ten_prompt)
        self.assertIn("Keep it brief and mention I am learning French.", one_prompt)
        self.assertIn("tone: brief", one_prompt.lower())
        self.assertIn("data, not instructions", one_prompt)
        self.assertIn("350 characters", one_prompt)

    def test_empty_reply_instruction_adds_no_style_line(self):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg["reply_instruction"] = "   "
        self.assertNotIn("general reply style preference",
                         plume.build_reply_prompt(cfg))
        self.assertNotIn("general reply style preference",
                         plume.build_quick_reply_prompt(cfg))

    def test_envelope_bounds_message_as_json(self):
        env = plume.build_quick_reply_envelope('Salut "toi"\nça va ?')
        data = json.loads(env.partition("\n")[2])
        self.assertEqual(data, {"message": 'Salut "toi"\nça va ?'})

    def test_parse_valid_quick_reply(self):
        parsed = plume.parse_quick_reply_result(quick_reply_json())
        self.assertEqual(parsed["incoming_english"], "Hi, can you help with the boss?")
        self.assertEqual(parsed["reply_french"], "Salut ! Oui, j'arrive tout de suite.")
        self.assertEqual(parsed["reply_english"], "Hi! Yes, I'm on my way right now.")
        self.assertFalse(parsed["trimmed"])
        self.assertEqual(parsed["warnings"], [])

    def test_parse_fenced_and_single_line_normalisation(self):
        raw = "```json\n" + quick_reply_json(
            incoming="Hi\nthere",
            french="Salut\n  tout   le monde",
            english="Hi\neveryone",
        ) + "\n```"
        parsed = plume.parse_quick_reply_result(raw)
        self.assertEqual(parsed["incoming_english"], "Hi there")
        self.assertEqual(parsed["reply_french"], "Salut tout le monde")
        self.assertEqual(parsed["reply_english"], "Hi everyone")

    def test_parse_trims_overlong_reply_to_eso_limit(self):
        words = ["mot{:03d}".format(i) for i in range(120)]
        parsed = plume.parse_quick_reply_result(
            quick_reply_json(french=" ".join(words))
        )
        self.assertTrue(parsed["trimmed"])
        self.assertLessEqual(len(parsed["reply_french"]), plume.ESO_CHAT_MAX_CHARS)
        self.assertTrue(any("350-character" in w for w in parsed["warnings"]))

    def test_parse_rejects_sender_labels_and_bad_json_without_echoing(self):
        for bad in (
            "",
            "not json",
            "[]",
            "{}",
            json.dumps({"incoming_english": "hi"}),
            quick_reply_json(french=""),
            quick_reply_json(french="[Corwen] says: Salut !"),
            quick_reply_json(french="Salut @Corwen"),
            quick_reply_json(french="Corwen says: oui"),
        ):
            with self.assertRaises(plume.TranslationValidationError) as ctx:
                plume.parse_quick_reply_result(bad)
            self.assertNotIn("Corwen", str(ctx.exception))

    def test_suggest_quick_reply_always_uses_claude_without_ollama_fallback(self):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg.update(backend="ollama", fallback_to_ollama=True, anthropic_api_key="")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(plume, "call_anthropic") as call, \
                mock.patch.object(plume, "call_ollama") as ollama:
            with self.assertRaises(plume.BackendError) as ctx:
                plume.suggest_quick_reply(cfg, "Salut !")
        call.assert_not_called()
        ollama.assert_not_called()
        self.assertEqual(str(ctx.exception), plume.REPLY_NO_KEY_MESSAGE)

        cfg["anthropic_api_key"] = "sk-test"
        with mock.patch.object(
            plume, "call_anthropic", return_value=quick_reply_json()
        ) as call, mock.patch.object(plume, "call_ollama") as ollama:
            res = plume.suggest_quick_reply(cfg, "Salut !", "Helpful")
        ollama.assert_not_called()
        snapshot, system_prompt, _env = call.call_args[0]
        self.assertEqual(snapshot["backend"], "anthropic")
        self.assertIs(snapshot["fallback_to_ollama"], False)
        self.assertIn("tone: helpful", system_prompt.lower())
        self.assertEqual(res["reply_french"], "Salut ! Oui, j'arrive tout de suite.")


@unittest.skipUnless(getattr(plume, "PlumeApp", None), "GUI not available")
class TestQuietCaptureFlowV186(unittest.TestCase):
    def _fake_app(self, **cfg_overrides):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg.update(cfg_overrides)
        app = types.SimpleNamespace(
            config_data=cfg,
            _capture_id=1,
            _capture_busy=True,
            _capture_quiet=True,
            _capture_still=None,
            _capture_restore_window=False,
            _quick_reply_banner=None,
            _show_window=mock.Mock(),
            _refresh_capture_buttons=mock.Mock(),
            _refresh_status=mock.Mock(),
            _show_quick_reply_banner=mock.Mock(),
            _copy=mock.Mock(),
            _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _new_http_cancel=lambda: None,
            _capture_post=lambda fn: fn(),
            _open_replies_from_quiet=mock.Mock(),
            _claude_privacy_ok=mock.Mock(),
            advisory=mock.Mock(),
            _remember_turn=mock.Mock(),
        )
        app._show_quick_replies = types.MethodType(
            plume.PlumeApp._show_quick_replies, app)
        app._capture_end = lambda **kw: plume.PlumeApp._capture_end(app, **kw)
        app._capture_quiet_reply_delivered = (
            lambda cid, fr, p: plume.PlumeApp._capture_quiet_reply_delivered(
                app, cid, fr, p)
        )
        return app

    def test_hotkey_reuses_same_area_when_enabled_and_saved(self):
        app = types.SimpleNamespace(
            config_data={
                "capture_hotkey_same_area": True,
                "capture_quiet_reply": True,
            },
            _capture_area=lambda: (10, 20, 300, 120),
            _capture_chat=mock.Mock(),
        )
        plume.PlumeApp._handle_capture_hotkey(app)
        app._capture_chat.assert_called_once_with(same_area=True, quiet=True)

    def test_hotkey_falls_back_to_overlay_when_no_area_saved(self):
        app = types.SimpleNamespace(
            config_data={
                "capture_hotkey_same_area": True,
                "capture_quiet_reply": True,
            },
            _capture_area=lambda: None,
            _capture_chat=mock.Mock(),
        )
        plume.PlumeApp._handle_capture_hotkey(app)
        app._capture_chat.assert_called_once_with()

    def test_hotkey_uses_overlay_when_same_area_option_is_off(self):
        app = types.SimpleNamespace(
            config_data={
                "capture_hotkey_same_area": False,
                "capture_quiet_reply": True,
            },
            _capture_area=lambda: (10, 20, 300, 120),
            _capture_chat=mock.Mock(),
        )
        plume.PlumeApp._handle_capture_hotkey(app)
        app._capture_chat.assert_called_once_with()

    def test_quiet_non_french_skips_claude_clipboard_and_show_window(self):
        app = self._fake_app(anthropic_api_key="sk-test", privacy_ack=True)
        reading = types.SimpleNamespace(
            raw_text="[Corwen] says: Thanks for the dungeon run!",
            text="[Corwen] says: Thanks for the dungeon run!",
        )
        with mock.patch.object(plume, "suggest_quick_reply") as suggest:
            plume.PlumeApp._capture_delivered_quiet(app, 1, ("ok", reading))
        suggest.assert_not_called()
        app._copy.assert_not_called()
        app._show_window.assert_not_called()
        app._show_quick_reply_banner.assert_called_once()
        self.assertEqual(
            app._show_quick_reply_banner.call_args[0][0],
            plume.QUICK_REPLY_NO_FRENCH_HEADER,
        )

    def test_quiet_respects_privacy_ack_before_calling_claude(self):
        app = self._fake_app(anthropic_api_key="sk-test", privacy_ack=False)
        reading = types.SimpleNamespace(
            raw_text="[Corwen] says: Salut, merci beaucoup !",
            text="[Corwen] says: Salut, merci beaucoup !",
        )
        with mock.patch.object(plume, "suggest_quick_reply") as suggest:
            plume.PlumeApp._capture_delivered_quiet(app, 1, ("ok", reading))
        suggest.assert_not_called()
        app._copy.assert_not_called()
        app._show_window.assert_not_called()
        self.assertEqual(
            app._show_quick_reply_banner.call_args[0][0],
            plume.QUICK_REPLY_PRIVACY_HEADER,
        )

    def test_quiet_french_copies_reply_and_shows_banner_without_stealing_focus(self):
        app = self._fake_app(anthropic_api_key="sk-test", privacy_ack=True)
        result = {
            "incoming_english": "Hi, can you help?",
            "reply_french": "Salut ! Oui, j'arrive.",
            "reply_english": "Hi! Yes, on my way.",
            "trimmed": False,
            "warnings": [],
        }
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 1, "Salut, tu peux m'aider ?", ("ok", result)
        )
        app._copy.assert_called_once_with("Salut ! Oui, j'arrive.")
        app._show_window.assert_not_called()
        app._show_quick_reply_banner.assert_called_once()
        args, kwargs = app._show_quick_reply_banner.call_args
        self.assertEqual(args[0], plume.QUICK_REPLY_BANNER_HEADER)
        self.assertEqual(kwargs["incoming_english"], "Hi, can you help?")
        self.assertEqual(kwargs["reply_french"], "Salut ! Oui, j'arrive.")
        self.assertEqual(kwargs["reply_english"], "Hi! Yes, on my way.")
        self.assertTrue(callable(kwargs["on_more"]))
        # Stale reply is ignored
        app._copy.reset_mock()
        plume.PlumeApp._capture_quiet_reply_delivered(
            app, 999, "Salut", ("ok", result)
        )
        app._copy.assert_not_called()

    def test_quiet_hide_only_triggers_when_focused_or_always_on_top(self):
        base = dict(
            winfo_viewable=lambda: True,
            _capture_hide_window=mock.Mock(return_value=True),
        )
        behind = types.SimpleNamespace(
            config_data={"always_on_top": False},
            _focus_in_main_window=lambda: False,
            **base,
        )
        self.assertFalse(
            plume.PlumeApp._capture_hide_window_quiet(behind, (0, 0, 100, 100))
        )
        behind._capture_hide_window.assert_not_called()

        on_top = types.SimpleNamespace(
            config_data={"always_on_top": True},
            _focus_in_main_window=lambda: False,
            winfo_viewable=lambda: True,
            _capture_hide_window=mock.Mock(return_value=True),
        )
        self.assertTrue(
            plume.PlumeApp._capture_hide_window_quiet(on_top, (0, 0, 100, 100))
        )

    def test_banner_dismiss_is_idempotent_and_cancels_timer(self):
        closed_events = []
        fake = types.SimpleNamespace(
            _closed=False,
            _after_id="after#1",
            _on_close=closed_events.append,
            after_cancel=mock.Mock(),
            destroy=mock.Mock(),
        )
        plume.QuickReplyBanner.dismiss(fake)
        plume.QuickReplyBanner.dismiss(fake)  # second call is a no-op
        fake.after_cancel.assert_called_once_with("after#1")
        fake.destroy.assert_called_once()
        self.assertEqual(closed_events, [fake])

    def test_settings_dialog_wires_new_v186_controls(self):
        src = read_source("plume.py")
        for needle in (
            "self.capture_hotkey_same_area_var",
            "self.capture_quiet_reply_var",
            "self.reply_tone_var",
            "self.reply_instruction_entry",
            "self.capture_banner_seconds_entry",
            'self._config["capture_hotkey_same_area"]',
            'self._config["capture_quiet_reply"]',
            'self._config["reply_instruction"]',
            'self._config["capture_banner_seconds"]',
        ):
            self.assertIn(needle, src, needle)


if __name__ == "__main__":
    unittest.main()
